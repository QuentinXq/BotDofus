"""
Configuration loading — parses config.yaml into typed dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import yaml


@dataclass
class ColorRange:
    name: str
    hsv_lower: Tuple[int, int, int]
    hsv_upper: Tuple[int, int, int]


@dataclass
class BotConfig:
    scan_interval_seconds: float
    collection_wait_min: float
    collection_wait_max: float
    exit_key: str
    max_resources_per_scan: int


@dataclass
class WindowConfig:
    name: str
    process_name: str


@dataclass
class DetectionConfig:
    method: str
    template_confidence: float
    template_dir: str
    color_fallback: bool
    color_ranges: Dict[str, ColorRange] = field(default_factory=dict)


@dataclass
class MouseConfig:
    move_duration_min: float
    move_duration_max: float
    click_offset_range: int
    double_click: bool


@dataclass
class LoggingConfig:
    level: str
    log_file: str


@dataclass
class AppConfig:
    bot: BotConfig
    window: WindowConfig
    detection: DetectionConfig
    mouse: MouseConfig
    logging: LoggingConfig


def load_config(path: str = "config.yaml") -> AppConfig:
    """
    Load and validate config.yaml. Returns a fully-typed AppConfig.
    Raises FileNotFoundError if path missing, ValueError on invalid values.
    """
    with open(path, "r") as fh:
        raw = yaml.safe_load(fh)

    b = raw["bot"]
    bot = BotConfig(
        scan_interval_seconds=float(b["scan_interval_seconds"]),
        collection_wait_min=float(b["collection_wait_min"]),
        collection_wait_max=float(b["collection_wait_max"]),
        exit_key=str(b["exit_key"]),
        max_resources_per_scan=int(b["max_resources_per_scan"]),
    )

    w = raw["window"]
    window = WindowConfig(
        name=str(w["name"]),
        process_name=str(w["process_name"]),
    )

    d = raw["detection"]
    valid_methods = {"template_first", "template_only", "color_only"}
    if d["method"] not in valid_methods:
        raise ValueError(f"detection.method must be one of {valid_methods}")

    color_ranges = _parse_color_ranges(d.get("color_ranges") or {})
    detection = DetectionConfig(
        method=str(d["method"]),
        template_confidence=float(d["template_confidence"]),
        template_dir=str(d["template_dir"]),
        color_fallback=bool(d["color_fallback"]),
        color_ranges=color_ranges,
    )

    m = raw["mouse"]
    mouse = MouseConfig(
        move_duration_min=float(m["move_duration_min"]),
        move_duration_max=float(m["move_duration_max"]),
        click_offset_range=int(m["click_offset_range"]),
        double_click=bool(m["double_click"]),
    )

    lg = raw["logging"]
    logging_cfg = LoggingConfig(
        level=str(lg["level"]).upper(),
        log_file=str(lg.get("log_file") or ""),
    )

    return AppConfig(
        bot=bot,
        window=window,
        detection=detection,
        mouse=mouse,
        logging=logging_cfg,
    )


def _parse_color_ranges(raw: dict) -> Dict[str, ColorRange]:
    result: Dict[str, ColorRange] = {}
    for name, vals in raw.items():
        lower = tuple(int(v) for v in vals["hsv_lower"])
        upper = tuple(int(v) for v in vals["hsv_upper"])
        result[name] = ColorRange(
            name=name,
            hsv_lower=lower,  # type: ignore[arg-type]
            hsv_upper=upper,  # type: ignore[arg-type]
        )
    return result
