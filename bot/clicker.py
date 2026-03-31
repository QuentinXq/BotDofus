"""
Human-like mouse movement and clicking.

Uses pyautogui with easeInOutQuad tweening plus random pixel jitter
to avoid perfectly mechanical cursor paths.
"""
from __future__ import annotations

import logging
import os
import random
import time
from typing import Tuple

# Ensure DISPLAY is set before importing pyautogui (needed when running
# in environments where the variable might not be inherited).
os.environ.setdefault("DISPLAY", ":0")

import pyautogui  # noqa: E402

# Disable the built-in inter-call pause — we manage all timing manually.
pyautogui.PAUSE = 0
# Keep the failsafe: moving the mouse to a screen corner aborts the bot.
pyautogui.FAILSAFE = True

logger = logging.getLogger(__name__)


def human_move_and_click(
    abs_x: int,
    abs_y: int,
    move_duration_min: float,
    move_duration_max: float,
    click_offset_range: int,
    double_click: bool = False,
) -> None:
    """
    Move the mouse to (*abs_x*, *abs_y*) with human-like randomness and click.

    A small random pixel offset is added to the target to avoid always
    landing on the exact same pixel.  The movement duration is randomised
    within [move_duration_min, move_duration_max].  A brief hesitation
    pause is inserted between the move and the click.

    Args:
        abs_x:               Target X in absolute screen coordinates.
        abs_y:               Target Y in absolute screen coordinates.
        move_duration_min:   Minimum mouse travel time in seconds.
        move_duration_max:   Maximum mouse travel time in seconds.
        click_offset_range:  Maximum pixel jitter applied to the target.
        double_click:        Use double-click instead of single click.
    """
    offset_x = random.randint(-click_offset_range, click_offset_range)
    offset_y = random.randint(-click_offset_range, click_offset_range)
    target_x = abs_x + offset_x
    target_y = abs_y + offset_y

    duration = random.uniform(move_duration_min, move_duration_max)

    pyautogui.moveTo(target_x, target_y, duration=duration, tween=pyautogui.easeInOutQuad)

    # Brief hesitation before clicking (mimics human reaction time)
    time.sleep(random.uniform(0.03, 0.12))

    if double_click:
        pyautogui.doubleClick()
        logger.debug("Double-clicked at (%d, %d)", target_x, target_y)
    else:
        pyautogui.click()
        logger.debug("Clicked at (%d, %d)", target_x, target_y)


def window_to_screen_coords(
    window_x: int,
    window_y: int,
    rel_x: int,
    rel_y: int,
) -> Tuple[int, int]:
    """
    Convert detection coordinates (relative to the captured window region)
    to absolute screen coordinates.

    Args:
        window_x: Absolute X of the window's top-left corner.
        window_y: Absolute Y of the window's top-left corner.
        rel_x:    Detection X within the window frame.
        rel_y:    Detection Y within the window frame.

    Returns:
        (abs_x, abs_y) in screen coordinates.
    """
    return window_x + rel_x, window_y + rel_y
