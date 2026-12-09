"""Use the firmware's host detector to replay the four audited sandbox captures."""
import argparse
import csv
import json
from pathlib import Path
from subprocess import run

from .replay_sandbox_wetting_20261209 import RUNS, SUSPECT_RUN, read_capture

# The repository's 2026-11-12 unapproved six-face fit, for offline comparison only.
SIX_FACE = (
    ((-0.032463, -0.037342, 0.205098), (0.986139, 0.995651, 0.982664)),
    ((-0.011333, 0.019595, 0.079393), (0.998191, 0.991976, 0.994073)),
)
STATE_NAMES = ("NORMAL", "LED", "BUZZER", "COLLECTING", "UNAVAILABLE")
SITES = ("TOP", "TOE")


def read_imus(csv_path, start_us, duration_us):
    readings = [[], []]
    with csv_path.open(encoding="ascii", newline="") as stream:
        for row in csv.DictReader(line for line in stream if not line.startswith("#")):
            if row["kind"] != "imu":
                continue
            site = int(row["channel"])
            if row["validity"] == "Valid" and row["error"] == "0":
                time_us = int(row["acquired_uptime_us"]) - start_us
                acceleration = tuple(float(row[f"a{axis}_mps2"]) for axis in "xyz")
            else:
                time_us = int(row["attempted_uptime_us"]) - start_us
                acceleration = None
            if 0 <= time_us < duration_us:
                readings[site].append((time_us, acceleration))
    for samples in readings:
        if not samples or any(b[0] < a[0] for a, b in zip(samples, samples[1:])):
            raise ValueError("missing or unordered IMU observations")
    return readings


def ticks(imus, soil, duration_us, phase_ms, six_face, mask_ain0):
    imu_index = [-1, -1]
    soil_index = -1
    sweeps = [
        (max(item[0] for item in sweep), [item[2] for item in sweep])
        for sweep in zip(*soil)
    ]
    for now_ms in range(phase_ms, duration_us // 1000, 100):
        now_us = now_ms * 1000
        line = [now_ms]
        for site, samples in enumerate(imus):
            index = imu_index[site]
            while index + 1 < len(samples) and samples[index + 1][0] <= now_us:
                index += 1
            imu_index[site] = index
            time, acc = samples[index] if index >= 0 else (-1, None)
            if acc is None or now_us - time > 30_000:
                line.extend((-1, 0, 0, 0))
            else:
                if six_face:
                    offset, scale = SIX_FACE[site]
                    acc = tuple((a - o) / s for a, o, s in zip(acc, offset, scale))
                line.extend((time // 1000, *acc))
        while soil_index + 1 < len(sweeps) and sweeps[soil_index + 1][0] <= now_us:
            soil_index += 1
        if soil_index < 0:
            line.extend((-1, -1, -1, -1))
        else:
            time, raw = sweeps[soil_index]
            line.extend((time // 1000, -1 if mask_ain0 else raw[0], *raw[1:]))
        yield now_ms, " ".join(map(str, line))


def summarize(exe, frames, readout_mode):
    input_text = "".join(f"{line}\n" for _, line in frames)
    output = run([exe, "replay"], input=input_text, text=True, capture_output=True, check=True)
    rows = output.stdout.splitlines()
    if len(rows) != len(frames):
        raise ValueError("runner returned the wrong number of samples")
    peaks = [None, None]
    unavailable = [0, 0]
    imu_triggers = [0, 0]
    transitions = []
    for (time_ms, _), row in zip(frames, rows):
        state, sources, _, soil, top, top_deg, toe, toe_deg = row.split()
        state, sources, soil = int(state), int(sources), int(soil)
        if not transitions or (STATE_NAMES[state], sources) != (
            transitions[-1]["state"], transitions[-1]["sources"]
        ):
            transitions.append({"time_ms": time_ms, "state": STATE_NAMES[state], "sources": sources})
        if soil in (1, 2) and (state != soil or sources != 4):
            raise ValueError(f"{readout_mode}: combined output differs from soil-only replay at {time_ms}")
        for site, (site_state, angle) in enumerate(((int(top), float(top_deg)), (int(toe), float(toe_deg)))):
            unavailable[site] += site_state == 4
            imu_triggers[site] += site_state in (1, 2)
            if angle >= 0:
                if peaks[site] is None or angle > peaks[site]["degrees"]:
                    peaks[site] = {"degrees": angle, "time_ms": time_ms}
    return {
        "samples": len(rows),
        "peak_relative_tilt": dict(zip(SITES, peaks)),
        "unavailable_ticks": dict(zip(SITES, unavailable)),
        "imu_alarm_ticks": dict(zip(SITES, imu_triggers)),
        "output_transitions": transitions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_sd", type=Path)
    parser.add_argument("host_runner", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = {"scope": "TEST_ONLY", "source_bits": {"TOP": 1, "TOE": 2, "SOIL": 4}, "runs": {}}
    for name, (pwm, rain_ms, crc) in RUNS.items():
        capture = read_capture(args.raw_sd, name, crc)
        csv_path = next(args.raw_sd.glob(f"*/{name}.CSV"))
        end = json.loads(csv_path.with_suffix(".END").read_bytes())
        imus = read_imus(csv_path, end["start_us"], end["actual_duration_us"])
        cases = {}
        for corrected in (False, True):
            for phase in (0, 25, 50, 75):
                mode = f"{'six_face_offline' if corrected else 'firmware_mps2'}_{phase}ms"
                frames = list(ticks(imus, capture["channels"], end["actual_duration_us"],
                                    phase, corrected, name == SUSPECT_RUN))
                cases[mode] = summarize(args.host_runner.resolve(), frames, mode)
                if any(cases[mode]["imu_alarm_ticks"].values()):
                    raise ValueError(f"{name} {mode}: unexpected IMU trigger in rainfall data")
        result["runs"][name] = {
            "rain_pwm": pwm,
            "rain_start_ms_estimate": rain_ms,
            "sha256": capture["sha256"],
            "ain0_masked_in_replay": name == SUSPECT_RUN,
            "cases": cases,
        }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
