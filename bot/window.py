"""
Window discovery and screen capture.

Uses xdotool to find the Dofus window by title/process on Linux,
then mss for fast region-based screen capture.
"""
from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from typing import Optional

import mss
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class WindowInfo:
    wid: int
    title: str
    x: int
    y: int
    width: int
    height: int


def find_window_by_title(title_substring: str) -> Optional[WindowInfo]:
    """
    Find a window whose title contains *title_substring* using xdotool.
    Returns the first match, or None if not found.
    """
    try:
        result = subprocess.run(
            ["xdotool", "search", "--name", title_substring],
            capture_output=True,
            text=True,
            timeout=5,
        )
        wids = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if not wids:
            return None

        wid = int(wids[0])
        return _build_window_info(wid, title_substring)
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError) as exc:
        logger.debug("find_window_by_title failed: %s", exc)
        return None


def find_window_by_process(process_name: str) -> Optional[WindowInfo]:
    """
    Fallback: find a window by matching the owning process name.
    Uses wmctrl -l -p combined with pgrep.
    """
    try:
        pgrep = subprocess.run(
            ["pgrep", "-f", process_name],
            capture_output=True,
            text=True,
            timeout=5,
        )
        pids = {line.strip() for line in pgrep.stdout.splitlines() if line.strip()}
        if not pids:
            return None

        wmctrl = subprocess.run(
            ["wmctrl", "-l", "-p"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        # wmctrl output: <wid_hex>  <desktop>  <pid>  <host>  <title>
        for line in wmctrl.stdout.splitlines():
            parts = line.split(None, 4)
            if len(parts) < 5:
                continue
            wid_hex, _desktop, pid, _host, title = parts
            if pid in pids:
                try:
                    wid = int(wid_hex, 16)
                    return _build_window_info(wid, title.strip())
                except ValueError:
                    continue
        return None
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        logger.debug("find_window_by_process failed: %s", exc)
        return None


def _build_window_info(wid: int, title: str) -> Optional[WindowInfo]:
    """Query xdotool for geometry and return a WindowInfo."""
    geo = get_window_geometry(wid)
    if geo is None:
        return None
    x, y, width, height = geo
    return WindowInfo(wid=wid, title=title, x=x, y=y, width=width, height=height)


def get_window_geometry(wid: int) -> Optional[tuple[int, int, int, int]]:
    """
    Return (x, y, width, height) for window *wid* using xdotool.
    Returns None on failure.
    """
    try:
        result = subprocess.run(
            ["xdotool", "getwindowgeometry", "--shell", str(wid)],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            return None

        values: dict[str, int] = {}
        for line in result.stdout.splitlines():
            if "=" in line:
                key, _, val = line.partition("=")
                try:
                    values[key.strip()] = int(val.strip())
                except ValueError:
                    pass

        return (
            values["X"],
            values["Y"],
            values["WIDTH"],
            values["HEIGHT"],
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, KeyError) as exc:
        logger.debug("get_window_geometry failed for wid=%d: %s", wid, exc)
        return None


def bring_window_to_front(wid: int) -> None:
    """Raise and focus the window so it receives click events."""
    try:
        subprocess.run(
            ["xdotool", "windowactivate", "--sync", str(wid)],
            timeout=5,
            check=False,
        )
        logger.debug("Brought window %d to front", wid)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        logger.warning("bring_window_to_front failed: %s", exc)


def capture_window(window: WindowInfo) -> np.ndarray:
    """
    Capture the screen region occupied by *window*.

    Returns a BGR numpy array (uint8) ready for OpenCV processing.
    mss captures in BGRA; the alpha channel is dropped.
    """
    with mss.mss() as sct:
        monitor = {
            "top": window.y,
            "left": window.x,
            "width": window.width,
            "height": window.height,
        }
        screenshot = sct.grab(monitor)
        # BGRA → BGR (drop alpha)
        frame = np.array(screenshot)[:, :, :3]
    return frame


def refresh_window(window: WindowInfo, title: str) -> WindowInfo:
    """
    Re-query geometry for an existing window (user may have moved it).
    Returns updated WindowInfo, or the original if the query fails.
    """
    geo = get_window_geometry(window.wid)
    if geo is None:
        return window
    x, y, width, height = geo
    return WindowInfo(wid=window.wid, title=title, x=x, y=y, width=width, height=height)
