"""
Logging setup — console (colorized) + optional rotating file handler.
"""
from __future__ import annotations

import logging
import logging.handlers
import sys


def setup_logger(level: str = "INFO", log_file: str = "") -> logging.Logger:
    """
    Configure the root logger.

    Args:
        level:    One of DEBUG / INFO / WARNING / ERROR.
        log_file: Path for the rotating log file. Pass "" to disable.

    Returns:
        The configured root logger.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(numeric_level)

    fmt = "[%(asctime)s] [%(levelname)-8s] [%(name)s] %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    # Console handler — use colorlog if available, plain otherwise
    try:
        import colorlog  # type: ignore

        color_fmt = (
            "%(log_color)s[%(asctime)s] [%(levelname)-8s]%(reset)s"
            " [%(name)s] %(message)s"
        )
        console_handler = colorlog.StreamHandler(sys.stdout)
        console_handler.setFormatter(
            colorlog.ColoredFormatter(
                color_fmt,
                datefmt=datefmt,
                log_colors={
                    "DEBUG": "cyan",
                    "INFO": "green",
                    "WARNING": "yellow",
                    "ERROR": "red",
                    "CRITICAL": "bold_red",
                },
            )
        )
    except ImportError:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(logging.Formatter(fmt, datefmt=datefmt))

    root.addHandler(console_handler)

    if log_file:
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,  # 5 MB
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(logging.Formatter(fmt, datefmt=datefmt))
        root.addHandler(file_handler)

    return root
