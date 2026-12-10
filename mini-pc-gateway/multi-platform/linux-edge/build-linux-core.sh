#!/usr/bin/env bash
# Cross-compile helper for building the shared Go gateway core (mini-pc-gateway/windows/)
# targeting domestic Linux edge boards (ARM64, LoongArch64, RISC-V 64, x86_64).
#
# NOTE: Before running a headless Linux gateway in production on target hardware,
# add a Linux entry mode (e.g. `linux-field`) in mini-pc-gateway/windows/ beside
# `mac_desktop.go` to read the 0600 config file and stdin peer-sync JSON lines,
# and run hardware RF + multi-uplink acceptance on the target board.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GO_CORE_DIR="${SCRIPT_DIR}/../../windows"
OUT_DIR="${SCRIPT_DIR}/dist"

mkdir -p "${OUT_DIR}"
cd "${GO_CORE_DIR}"

TARGETS=(
  "arm64:zhishao-gateway-linux-arm64"
  "amd64:zhishao-gateway-linux-amd64"
  "loong64:zhishao-gateway-linux-loong64"
  "riscv64:zhishao-gateway-linux-riscv64"
)

for entry in "${TARGETS[@]}"; do
  arch="${entry%%:*}"
  out_name="${entry##*:}"
  echo "Building GOOS=linux GOARCH=${arch} -> ${OUT_DIR}/${out_name}"
  GOOS=linux GOARCH="${arch}" CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o "${OUT_DIR}/${out_name}" .
done

echo "Done. Cross-compiled binaries in ${OUT_DIR}"
