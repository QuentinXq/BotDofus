"""
Main bot loop — orchestrates window capture, detection, and clicking.
"""
from __future__ import annotations

import logging
import random
import time
from typing import Optional

import keyboard

from bot.clicker import human_move_and_click, window_to_screen_coords
from bot.config_loader import AppConfig
from bot.detector import Detection, TemplateMap, load_templates, run_detection
from bot.window import (
    WindowInfo,
    bring_window_to_front,
    capture_window,
    find_window_by_process,
    find_window_by_title,
    refresh_window,
)

logger = logging.getLogger(__name__)


class BotRunner:
    """
    Encapsulates the full lifecycle of the farming bot:
      setup() → run() → _stop() (via hotkey)
    """

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.running: bool = False
        self._window: Optional[WindowInfo] = None
        self._templates: TemplateMap = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def setup(self) -> None:
        """
        Locate the game window, load templates, and register the exit hotkey.
        Raises RuntimeError if the window cannot be found.
        """
        self._window = self._find_game_window()
        if self._window is None:
            raise RuntimeError(
                f"Game window not found. Make sure Dofus is running "
                f"(looking for title containing '{self.config.window.name}')."
            )

        logger.info(
            "Found game window: '%s' (wid=%d) at (%d,%d) size %dx%d",
            self._window.title,
            self._window.wid,
            self._window.x,
            self._window.y,
            self._window.width,
            self._window.height,
        )

        bring_window_to_front(self._window.wid)

        self._templates = load_templates(self.config.detection.template_dir)

        if not self._templates and self.config.detection.method == "template_only":
            raise RuntimeError(
                "No template images found but detection.method is 'template_only'. "
                "Add PNG files under the templates/ directory or change the method."
            )

        keyboard.add_hotkey(self.config.bot.exit_key, self._stop)
        logger.info("Press %s at any time to stop the bot.", self.config.bot.exit_key)

    def run(self) -> None:
        """Start the main scan-and-click loop (blocks until stopped)."""
        self.running = True
        logger.info("Bot started. Scanning every %.1fs.", self.config.bot.scan_interval_seconds)

        while self.running:
            try:
                self._scan_and_click()
            except Exception:
                logger.exception("Unexpected error in scan cycle — backing off 2s")
                time.sleep(2.0)
                continue

            if self.running:
                time.sleep(self.config.bot.scan_interval_seconds)

        logger.info("Bot stopped cleanly.")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _find_game_window(self) -> Optional[WindowInfo]:
        """Try title first, then process name as fallback."""
        window = find_window_by_title(self.config.window.name)
        if window is None:
            logger.debug(
                "Window not found by title '%s', trying process name '%s'",
                self.config.window.name,
                self.config.window.process_name,
            )
            window = find_window_by_process(self.config.window.process_name)
        return window

    def _scan_and_click(self) -> None:
        """
        One full scan cycle:
          1. Refresh window geometry (handles window moves by the user).
          2. Capture a screenshot of the game window.
          3. Run resource detection.
          4. Click each detected resource up to max_resources_per_scan.
        """
        assert self._window is not None

        # Re-query geometry in case the window was moved since last cycle
        self._window = refresh_window(self._window, self.config.window.name)

        frame = capture_window(self._window)

        detections = run_detection(frame, self._templates, self.config.detection)

        if not detections:
            logger.debug("No resources detected this cycle.")
            return

        logger.info("Detected %d resource(s) this cycle.", len(detections))

        max_clicks = self.config.bot.max_resources_per_scan
        for det in detections[:max_clicks]:
            if not self.running:
                break
            self._click_detection(det)

    def _click_detection(self, det: Detection) -> None:
        """Convert window-relative coords to screen coords and click."""
        assert self._window is not None

        abs_x, abs_y = window_to_screen_coords(
            self._window.x, self._window.y, det.x, det.y
        )

        logger.info(
            "Collecting %s at window(%d,%d) → screen(%d,%d) [%s, conf=%.2f]",
            det.label,
            det.x,
            det.y,
            abs_x,
            abs_y,
            det.method,
            det.confidence,
        )

        human_move_and_click(
            abs_x,
            abs_y,
            self.config.mouse.move_duration_min,
            self.config.mouse.move_duration_max,
            self.config.mouse.click_offset_range,
            self.config.mouse.double_click,
        )

        # Wait for the collection animation before moving on
        wait = random.uniform(
            self.config.bot.collection_wait_min,
            self.config.bot.collection_wait_max,
        )
        logger.debug("Waiting %.1fs for collection animation…", wait)
        time.sleep(wait)

    def _stop(self) -> None:
        """Hotkey callback — signal the main loop to exit."""
        logger.info("Stop signal received (%s pressed).", self.config.bot.exit_key)
        self.running = False
