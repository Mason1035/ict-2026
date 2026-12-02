"""NODE01 20261202 干土-自来水相对湿润指数标定；保留原始 RAW 与超界标记，不写 Telemetry VWC。"""
from __future__ import annotations

import math

VERSION = "NODE01_DRY_WATER_20261202"
UNIT = "dry_soil_water_relative_wetness_index"


def relative_wetness_index(channel: int, raw: int | float | None, parameters: dict) -> dict:
    """Compute per-channel dry-soil (0) to tap-water (100) relative wetness index."""
    if type(channel) is not int or channel not in (0, 1, 2):
        raise ValueError("channel必须为0/1/2整数")
    if raw is None:
        return {"value": None, "raw_index": None, "raw": None, "flags": ["MISSING"], "unit": UNIT}
    if type(raw) not in (int, float) or not math.isfinite(raw) or not -32768 <= raw <= 32767:
        raise ValueError("raw必须为有效ADS1115有限读数或None")

    p = parameters[str(channel)]
    dry, water = p["raw_dry"], p["raw_water"]
    if type(dry) not in (int, float) or type(water) not in (int, float):
        raise ValueError("端点无效")
    if not all(math.isfinite(x) for x in (dry, water)) or dry <= water:
        raise ValueError("端点无效")

    raw_index = 100.0 * (dry - raw) / (dry - water)
    if raw > dry:
        flags = ["OUT_OF_RANGE_DRY", "CLIPPED"]
    elif raw < water:
        flags = ["OUT_OF_RANGE_WET", "CLIPPED"]
    else:
        flags = []

    return {
        "value": max(0.0, min(100.0, raw_index)),
        "raw_index": raw_index,
        "raw": raw,
        "flags": flags,
        "unit": UNIT,
    }
