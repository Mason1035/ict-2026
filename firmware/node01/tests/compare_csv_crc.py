"""Time the production CRC routines on archived segments, with no card or device access."""
import argparse
import ctypes
import hashlib
import json
import re
import shutil
import statistics
import subprocess
import time
import zlib
import os
from pathlib import Path


def _find_esp_common(project, candidate):
    idf_path = os.environ.get("IDF_PATH")
    if idf_path:
        p = Path(idf_path) / "components/esp_common/include"
        if p.is_dir():
            return p
    for base in (candidate, project):
        for parent in base.resolve().parents:
            p = parent / "esp55/esp-idf-v5.5.3/components/esp_common/include"
            if p.is_dir():
                return p
    return candidate.resolve().parent / "esp55/esp-idf-v5.5.3/components/esp_common/include"


def compile_crc(project, directory, label, candidate):
    source = project / "components/node_storage/diagnostic_log.cpp"
    unit = directory / (label + ".cpp")
    unit.write_text(f'#include "{source.as_posix()}"\n' + """
extern "C" __declspec(dllexport) std::uint32_t replay(const char* data, const std::uint32_t* ends, unsigned count) {
    std::uint32_t state = 0xffffffffU;
    std::uint32_t start = 0;
    for (unsigned chunk = 0; chunk < count; ++chunk) {
        state = node::storage::update_crc(state, data + start, ends[chunk] - start);
        start = ends[chunk];
    }
    return ~state;
}
""", encoding="utf8")
    dll = directory / (label + ".dll")
    includes = [project / "components" / sub / "include" for sub in
                ("node_storage", "node_drivers", "node_board", "node_contracts")]
    includes.append(_find_esp_common(project, candidate))
    config_dir = project / "build-v01/config"
    if not (config_dir / "sdkconfig.h").is_file():
        config_dir = candidate / "build-v01/config"
    subprocess.run(["g++", "-std=c++17", "-O2", "-shared", "-static-libstdc++", "-static-libgcc",
                    *["-I" + str(path) for path in includes], "-I" + str(config_dir),
                    str(unit), "-o", str(dll)], check=True)
    return dll


_DLL_DIRS_ADDED = []


def load_crc(dll):
    if os.name == "nt" and hasattr(os, "add_dll_directory"):
        gxx = shutil.which("g++")
        for cand in ([Path(gxx).resolve().parent] if gxx else []) + [dll.resolve().parent]:
            if cand.is_dir():
                _DLL_DIRS_ADDED.append(os.add_dll_directory(str(cand)))
    library = ctypes.CDLL(str(dll))
    library.replay.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint]
    library.replay.restype = ctypes.c_uint32
    return library


def replay(library, corpus, mode):
    start = time.perf_counter_ns()
    values = []
    for raw, ends, _ in corpus:
        chunks = ends[mode]
        values.append(library.replay(raw, chunks, len(chunks)))
    elapsed = (time.perf_counter_ns() - start) / 1e6
    assert values == [expected for _, _, expected in corpus]
    return elapsed


def build_synthetic_corpus(segments=14, rows_per_segment=4000):
    corpus = []
    header = (
        "# NODE01_ENGINEERING_DIAGNOSTIC_V1; not experiment CSV; not training data; calibration=TODO_CALIBRATION\n"
        "# timestamp_ms unavailable; acquisition_index boot-local diagnostic only, NOT formal message seq\n"
        "# SYNTHETIC_TEST_ONLY_BENCHMARK\n"
        "kind,channel,acquisition_index,attempted_uptime_us,acquired_uptime_us,timestamp_ms,time_synced,validity,error,"
        "ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw,ax_mps2,ay_mps2,az_mps2,gx_dps,gy_dps,gz_dps,soil_raw\n"
    )
    for seg in range(segments):
        lines = [header]
        base_idx = seg * rows_per_segment
        for row in range(rows_per_segment):
            idx = base_idx + row
            t_us = 2_000_000 + idx * 5_000
            if row % 100 == 50:
                ch = (row // 100) % 3
                soil_val = 20500 + ((idx * 7 + seg * 13) % 400)
                lines.append(f"soil,{ch},{idx},{t_us},{t_us + 2100},,false,Valid,0,,,,,,,,,,,,,{soil_val}\n")
            else:
                ch = row & 1
                ax = ((idx * 17 + seg) % 400) - 200
                ay = ((idx * 31 + seg) % 400) - 200
                az = 4096 + ((idx * 11) % 60) - 30
                gx = ((idx * 13) % 80) - 40
                gy = ((idx * 19) % 80) - 40
                gz = ((idx * 23) % 80) - 40
                lines.append(
                    f"imu,{ch},{idx},{t_us},{t_us + 180},,false,Valid,0,"
                    f"{ax},{ay},{az},{gx},{gy},{gz},"
                    f"{ax * 0.0023942:.9g},{ay * 0.0023942:.9g},{az * 0.0023942:.9g},"
                    f"{gx * 0.0152588:.9g},{gy * 0.0152588:.9g},{gz * 0.0152588:.9g},\n"
                )
        raw = "".join(lines).encode("utf8")
        expected = zlib.crc32(raw)
        rows = [match.end() for match in re.finditer(b"\n", raw)]
        assert rows[-1] == len(raw)
        offsets = [rows, [*range(4096, len(raw), 4096), len(raw)]]
        corpus.append((raw, [(ctypes.c_uint32 * len(values))(*values) for values in offsets], expected))
    return corpus


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kingston", type=Path, required=True)
    parser.add_argument("--sandisk", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=False)
    parser.add_argument("--result", type=Path, required=False)
    parser.add_argument("--compile-only", action="store_true")
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    candidate = Path(__file__).resolve().parents[1]
    function_file = Path("components/node_storage/diagnostic_log.cpp")
    assert (args.kingston / function_file).read_bytes() == (args.sandisk / function_file).read_bytes()
    directory = candidate / "host-crc" / "benchmark"
    if args.compile_only:
        directory.mkdir(parents=True, exist_ok=True)
        for project, label in ((args.kingston, "baseline"), (candidate, "candidate")):
            compile_crc(project.resolve(), directory, label, candidate)
        print(json.dumps({"compiled": True, "directory": str(directory)}))
        return
    if not args.result:
        parser.error("--result is required unless --compile-only is set")
    if args.synthetic:
        if not (directory / "baseline.dll").is_file() or not (directory / "candidate.dll").is_file():
            directory.mkdir(parents=True, exist_ok=True)
            for project, label in ((args.kingston, "baseline"), (candidate, "candidate")):
                compile_crc(project.resolve(), directory, label, candidate)
        corpus = build_synthetic_corpus()
        source_kind = "SYNTHETIC_CSV_PARITY_AND_TIMING_BENCHMARK"
    else:
        if not args.evidence:
            parser.error("--evidence is required unless --compile-only or --synthetic is set")
        manifest = json.loads((args.evidence / "pc-card-check.json").read_text())
        corpus = []
        for entry in manifest["segments"]:
            raw = (args.evidence / "sd_original" / entry["file"]).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
            expected = zlib.crc32(raw)
            assert f"{expected:08x}" == entry["crc32"]
            rows = [match.end() for match in re.finditer(b"\n", raw)]
            assert rows[-1] == len(raw)
            offsets = [rows, [*range(4096, len(raw), 4096), len(raw)]]
            corpus.append((raw, [(ctypes.c_uint32 * len(values))(*values) for values in offsets], expected))
        source_kind = "ARCHIVED_SD_EVIDENCE"
    libs = [load_crc(directory / (name + ".dll")) for name in ("baseline", "candidate")]
    result = {"source": source_kind, "test_only": args.synthetic, "parity_verified": True,
              "files": len(corpus), "bytes": sum(len(item[0]) for item in corpus),
              "compiler": subprocess.check_output([shutil.which("g++"), "-dumpfullversion"], text=True).strip(),
              "iterations": 8, "unit": "ms"}
    for mode, key in enumerate(("row_chunks", "4KiB_chunks")):
        observations = [[], []]
        for lib in libs:
            replay(lib, corpus, mode)
        for repeat in range(8):
            for index in ((0, 1) if repeat % 2 == 0 else (1, 0)):
                observations[index].append(replay(libs[index], corpus, mode))
        old, new = map(statistics.median, observations)
        result[key] = dict(baseline=observations[0], candidate=observations[1],
                           median_baseline=old, median_candidate=new, speedup=old / new)
    args.result.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result))


if __name__ == "__main__":
    run()
