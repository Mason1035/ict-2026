"""Compile driver read and write paths against scripted SD transactions."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


def definition(text, name):
    match = re.search(rf"^(?:static )?(?:esp_err_t|void|bool) {name}\([^;{{]*\)\s*\n\{{", text, re.M)
    if match is None:
        raise ValueError(f"Missing driver function {name}")
    return text[match.start():text.index("\n}", match.end()) + 2]


here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--driver", type=Path, default=here.parents[1] / "components/esp_driver_sdspi/src")
parser.add_argument("--cc", default="gcc")
args = parser.parse_args()
host = (args.driver / "sdspi_host.c").read_text(encoding="utf8")
private = (args.driver / "sdspi_private.h").read_text(encoding="utf8")
transaction = (args.driver / "sdspi_transaction.c").read_text(encoding="utf8")
busy_type = re.search(r"typedef struct \{\s*uint32_t zero_bytes;[^}]*\} sdspi_busy_info_t;", host).group()

with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    wire = private[private.index("#define TOKEN_BLOCK_START "):private.index("void make_hw_cmd")]
    (work / "wire.inc").write_text(wire + "\n" + busy_type, encoding="utf8")
    functions = [definition(transaction, "make_hw_cmd")]
    for name in ("r1_read_err_to_esp_err", "shift_cmd_response", "poll_busy_detail", "poll_busy_ex",
                 "start_command_default", "poll_data_token_ex", "start_command_read_blocks"):
        functions.append(definition(host, name))
    (work / "driver.inc").write_text("\n\n".join(functions), encoding="utf8")
    exe = work / ("read_test.exe" if os.name == "nt" else "read_test")
    subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(work),
                    str(here / "card_test.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    sdmmc = (here.parents[1] / "components/sdmmc/sdmmc_cmd.c").read_text(encoding="utf8")
    (work / "init.inc").write_text(definition(sdmmc, "sdmmc_send_cmd_go_idle_state"), encoding="utf8")
    exe = work / ("init_test.exe" if os.name == "nt" else "init_test")
    subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(work),
                    str(here / "init_test.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    (work / "write.inc").write_text(
        "\n\n".join(definition(sdmmc, name) for name in ("sdmmc_write_sectors_dma", "sdmmc_write_sectors")),
        encoding="utf8",
    )
    exe = work / ("write_test.exe" if os.name == "nt" else "write_test")
    subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(work),
                    str(here / "write_test.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    wr_funcs = [definition(transaction, "make_hw_cmd")]
    for name in ("r1_read_err_to_esp_err", "shift_cmd_response", "poll_busy_detail",
                 "record_write_busy", "start_command_write_blocks"):
        wr_funcs.append(definition(host, name))
    (work / "write_rsp.inc").write_text("\n\n".join(wr_funcs), encoding="utf8")
    exe = work / ("write_rsp_test.exe" if os.name == "nt" else "write_rsp_test")
    subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(work),
                    str(here / "write_rsp_test.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    sdmmc_io = (here.parents[1] / "components/sdmmc/sdmmc_io.c").read_text(encoding="utf8")
    io_align_funcs = [
        definition(sdmmc_io, "sdmmc_io_reset"),
        definition(sdmmc, "sdmmc_get_status"),
        definition(host, "sdspi_host_check_buffer_alignment"),
    ]
    (work / "io_align.inc").write_text("\n\n".join(io_align_funcs), encoding="utf8")
    exe = work / ("io_reset_test.exe" if os.name == "nt" else "io_reset_test")
    subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(work),
                    str(here / "io_reset_test.c"), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
