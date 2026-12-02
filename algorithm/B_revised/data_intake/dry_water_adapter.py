"""2026-12-02 干土-自来水相对湿润指数适配器。输入工程观测，不改写冻结 Telemetry。"""
from __future__ import annotations

import json
from pathlib import Path

from .dry_water_20261202 import UNIT, VERSION, relative_wetness_index

_DEFAULT_PARAMS_PATH = Path(__file__).with_name("dry_water_20261202.parameters.json")


def load_parameters(path: str | Path | None = None) -> dict:
    """Load and verify the audited dry_water_20261202 parameters JSON."""
    target = Path(path) if path else _DEFAULT_PARAMS_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    expected = json.loads(_DEFAULT_PARAMS_PATH.read_text(encoding="utf-8"))
    if data != expected:
        raise ValueError("只接受当前已审计版本；新参数须重新审计")
    return data


def evaluate_observation(
    *,
    channel: int,
    raw: int | float | None,
    valid: bool,
    firmware_sha256: str | None,
    parameters: dict | None = None,
) -> dict:
    """Evaluate a single raw soil observation against the audited 2026-12-02 dry/water endpoints."""
    expected = load_parameters()
    p = expected if parameters is None else parameters
    if p != expected:
        raise ValueError("参数未通过当前版本审核")
    if type(valid) is not bool:
        raise ValueError("valid必须是布尔值")
    if type(channel) is not int or channel not in (0, 1, 2):
        raise ValueError("非法通道")

    flags: list[str] = []
    if firmware_sha256 != p["firmware_elf_sha256"]:
        flags.append("FIRMWARE_NOT_APPLICABLE")
    if not valid:
        flags.append("INVALID_OBSERVATION")

    value = None
    raw_index = None
    if not flags:
        result = relative_wetness_index(channel, raw, p["parameters"])
        value = result["value"]
        raw_index = result["raw_index"]
        flags = result["flags"]

    return {
        "schema": "B.dry_water.research_result.v1",
        "version": VERSION,
        "channel": channel,
        "raw": raw,
        "w_rel_pct": value,
        "w_rel_pct_unclipped": raw_index,
        "unit": UNIT,
        "quality_flags": flags,
        "vwc_pct": None,
        "risk_eligible": False,
        "fusion_eligible": False,
        "status": "SANDBOX_RELATIVE_INDEX_ONLY",
        "source_audits": p["source_audits"],
    }
