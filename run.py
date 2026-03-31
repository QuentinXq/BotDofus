#!/usr/bin/env python3
"""
Dofus 2.x Auto-Farming Bot
===========================
Automatically detects and collects harvestable resources on the current map.

Usage:
    python run.py
    python run.py --config path/to/config.yaml

Stop the bot at any time by pressing the configured exit_key (default: F10)
or by moving the mouse to a screen corner (pyautogui failsafe).
"""
from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Dofus 2.x Auto-Farming Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        metavar="PATH",
        help="Path to the YAML configuration file (default: config.yaml)",
    )
    args = parser.parse_args()

    # Imports are deferred so that argparse --help works without all deps installed
    from bot.config_loader import load_config
    from bot.core import BotRunner
    from bot.logger import setup_logger

    try:
        config = load_config(args.config)
    except FileNotFoundError:
        print(f"Error: config file not found: {args.config}", file=sys.stderr)
        sys.exit(1)
    except (ValueError, KeyError) as exc:
        print(f"Error: invalid config — {exc}", file=sys.stderr)
        sys.exit(1)

    setup_logger(config.logging.level, config.logging.log_file)

    bot = BotRunner(config)

    try:
        bot.setup()
    except RuntimeError as exc:
        import logging
        logging.getLogger(__name__).error("Setup failed: %s", exc)
        sys.exit(1)

    try:
        bot.run()
    except KeyboardInterrupt:
        import logging
        logging.getLogger(__name__).info("Interrupted by Ctrl+C — exiting.")


if __name__ == "__main__":
    main()
