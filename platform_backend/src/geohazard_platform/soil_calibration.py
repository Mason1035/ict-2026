"""Versioned display adapter; never writes Telemetry VWC or risk."""
from algorithm.B_revised.data_intake.air_water_adapter import (
    evaluate_observation as evaluate_air_water,
    load_parameters as load_air_water_parameters,
)
from algorithm.B_revised.data_intake.dry_water_adapter import (
    evaluate_observation as evaluate_dry_water,
    load_parameters as load_dry_water_parameters,
)

DEFAULT_PROFILE = "dry_water_20261202"
CHANNELS = {"top": 0, "middle": 1, "toe": 2}
ADAPTERS = {
    "dry_water_20261202": (load_dry_water_parameters, evaluate_dry_water),
    "air_water_20261122": (load_air_water_parameters, evaluate_air_water),
}


def load_parameters(profile: str = DEFAULT_PROFILE):
    if profile not in ADAPTERS:
        raise ValueError(f"Unknown soil calibration profile: {profile}")
    loader, _ = ADAPTERS[profile]
    return loader()


def endpoint_pair(channel_params: dict) -> tuple[float, float]:
    dry_val = channel_params["raw_dry"] if "raw_dry" in channel_params else channel_params["raw_air"]
    return dry_val, channel_params["raw_water"]


def evaluate(soil, context=None):
    context = context or {}
    profile = context.get("calibration_profile") or DEFAULT_PROFILE
    if profile not in ADAPTERS:
        raise ValueError(f"Unknown soil calibration profile: {profile}")
    loader, evaluator = ADAPTERS[profile]
    parameters = loader()
    firmware = context.get("firmware_elf_sha256")
    values = {}
    flags = []
    for name, channel in CHANNELS.items():
        result = evaluator(
            channel=channel,
            raw=soil[name + "_raw"],
            valid=True,
            firmware_sha256=firmware,
            parameters=parameters,
        )
        values[name] = result["w_rel_pct"]
        flags.extend(f"soil.{name}:{flag}" for flag in result["quality_flags"])
    return values, flags, {
        "profile": profile,
        "version": parameters["version"],
        "unit": parameters["unit"],
        "firmware_elf_sha256": firmware,
        "applicable": firmware == parameters["firmware_elf_sha256"],
        "parameter_match": firmware == parameters["firmware_elf_sha256"],
        "hardware_verified": False,
        "verification_status": "UNVERIFIED_OPERATOR_DECLARATION",
        "evidence": context.get("firmware_evidence", "not_provided"),
        "vwc_calibrated": False,
        "risk_eligible": False,
        "fusion_eligible": False,
    }
