"""Replay the 2026-12-09 SANDBOX-01 SD originals and emit a separate AIN0 fixture."""
import argparse
from bisect import bisect_left
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import median
from zlib import crc32

from .dry_water_adapter import load_parameters
from .sandbox_wetting import Detector, State

# Relative to EXPERIMENT_BEGIN, from the operator clocks and the recorded PC receive times.
RUNS = {
    "N0001557": (0, None, "eb75a691"),
    "N0001559": (50, 51_616, "3b98bcbc"),
    "N0001560": (70, 34_430, "c021c89b"),
    "N0001561": (100, 35_558, "727679a1"),
}
SUSPECT_RUN = "N0001561"


def read_capture(root: Path, name: str, expected_crc: str):
    files = list(root.glob(f"*/{name}.CSV"))
    if len(files) != 1:
        raise ValueError(f"{name}: expected one original CSV")
    path = files[0]
    blob = path.read_bytes()
    end = json.loads(path.with_suffix(".END").read_bytes())
    beg = json.loads(path.with_suffix(".BEG").read_bytes())
    crc = f"{crc32(blob):08x}"
    lines = [line for line in blob.decode("ascii").splitlines() if not line.startswith("#")]
    rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
    if (
        not blob.endswith(b"\n")
        or crc != expected_crc
        or end["csv_crc32"] != crc
        or end["csv_bytes"] != len(blob)
        or end["verified_rows"] != len(rows)
        or not end["csv_verified"]
        or beg["experiment_id"] != end["experiment_id"]
        or beg["elf_sha256"] != end["elf_sha256"]
        or any(None in row or None in row.values() or int(row["acquisition_index"]) != i
               for i, row in enumerate(rows))
    ):
        raise ValueError(f"{name}: capture integrity failed")
    channels = [[] for _ in range(3)]
    for row in rows:
        if row["kind"] != "soil":
            continue
        ch = int(row["channel"])
        if row["validity"] != "Valid" or row["error"] != "0":
            raise ValueError(f"{name}: this replay expects the audited valid transport records")
        relative_us = int(row["acquired_uptime_us"]) - end["start_us"]
        channels[ch].append((relative_us, int(row["acquisition_index"]), int(row["soil_raw"])))
    if [len(channel) for channel in channels] != [240] * 3:
        raise ValueError(f"{name}: soil rows differ from audited evidence")
    for sweep in zip(*channels):
        times = [row[0] for row in sweep]
        if min(times) < 0 or max(times) - min(times) >= 250_000:
            raise ValueError(f"{name}: soil sweep alignment failed")

    return {
        "channels": channels,
        "run": end["experiment_id"],
        "sha256": sha256(blob).hexdigest(),
        "crc32": crc,
        "rows": len(rows),
        "elf_sha256": end["elf_sha256"],
    }


def fixture(captures):
    ref = captures["N0001559"]["channels"][0]
    prior = captures["N0001560"]["channels"][0]
    prev_rain = RUNS["N0001560"][1] * 1000
    ref_rain = RUNS["N0001559"][1] * 1000
    target_rain = RUNS[SUSPECT_RUN][1] * 1000
    ref_base = median(raw for t, _, raw in ref if ref_rain - 10_000_000 <= t < ref_rain)
    prior_base = median(raw for t, _, raw in prior if prev_rain - 10_000_000 <= t < prev_rain)
    offsets = [time - ref_rain for time, _, _ in ref]

    def estimate(offset):
        if offset < offsets[0]:
            return ref_base
        i = bisect_left(offsets, offset)
        if i == len(offsets):
            return ref[-1][2]
        if i == 0:
            return ref[0][2]
        fraction = (offset - offsets[i - 1]) / (offsets[i] - offsets[i - 1])
        return ref[i - 1][2] + fraction * (ref[i][2] - ref[i - 1][2])

    rows = [
        {
            "t_us": time,
            "acquisition_index": index,
            "observed_raw": raw,
            "simulated_raw": round(prior_base + estimate(time - target_rain) - ref_base),
        }
        for time, index, raw in captures[SUSPECT_RUN]["channels"][0]
    ]
    return {
        "source": "SYNTHETIC",
        "scope": "TEST_ONLY",
        "risk_eligible": False,
        "calibration_eligible": False,
        "channel": "AIN0",
        "target_run": captures[SUSPECT_RUN]["run"],
        "target_csv_sha256": captures[SUSPECT_RUN]["sha256"],
        "observed_quality": "CONTACT_SUSPECT_OPERATOR_OBSERVATION",
        "method": "Shift the rain-aligned 50% AIN0 delta to the 70% pre-rain median. "
                  "Linear interpolation. Hold the final 50% value outside its rain-after window. "
                  "A scenario for software tests with no claim about actual 100% measurements.",
        "references": {
            key: captures[key]["sha256"] for key in ("N0001559", "N0001560")
        },
        "samples": rows,
    }


def replay(capture, calibration, *, ignore_ain0=False, simulated=None):
    detector = Detector()
    transitions = [{"time_ms": 0, "state": State.COLLECTING.name}]
    for n, sweep in enumerate(zip(*capture["channels"])):
        now = max(item[0] for item in sweep) // 1000
        raw = [item[2] for item in sweep]
        if simulated is not None:
            raw[0] = simulated[n]["simulated_raw"]
        normalized = []
        for channel, value in enumerate(raw):
            params = calibration[str(channel)]
            normalized.append(
                None if (ignore_ain0 and channel == 0) or value < 5000
                else 100.0 * (params["raw_dry"] - value) / params["span"]
            )
        state = detector.observe(now, tuple(normalized))
        if state.name != transitions[-1]["state"]:
            transitions.append({"time_ms": now, "state": state.name})
    return transitions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_sd", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    captures = {
        name: read_capture(args.raw_sd, name, crc) for name, (_, _, crc) in RUNS.items()
    }
    parameters = load_parameters()
    simulated = fixture(captures)
    runs = {}
    for name, capture in captures.items():
        rain_pwm, rain_start, _ = RUNS[name]
        runs[name] = {k: v for k, v in capture.items() if k != "channels"}
        runs[name].update(
            rain_pwm=rain_pwm,
            rain_start_ms=rain_start,
            observed_with_quality_mask=replay(
                capture, parameters["parameters"], ignore_ain0=name == SUSPECT_RUN
            ),
        )
    runs[SUSPECT_RUN]["observed_without_mask_diagnostic"] = replay(
        captures[SUSPECT_RUN], parameters["parameters"]
    )
    runs[SUSPECT_RUN]["synthetic_stress_only"] = replay(
        captures[SUSPECT_RUN], parameters["parameters"], simulated=simulated["samples"]
    )
    report = {
        "scope": "TEST_ONLY",
        "calibration_reference": parameters["version"],
        "calibration_cross_firmware_validation": "NOT_PERFORMED",
        "risk_eligible": False,
        "runs": runs,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for name, artifact in (("N0001561_AIN0_SYNTHETIC_TEST_ONLY.json", simulated),
                           ("REPLAY_TEST_ONLY.json", report)):
        (args.output / name).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
