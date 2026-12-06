#!/usr/bin/env bash
set -Eeuo pipefail

stage=${1:?missing staging path}
mode=${2:?missing release mode}
if [[ ! "$stage" =~ ^/var/tmp/ict-2026-web\.[[:alnum:]]+$ || ! -d "$stage" ]]; then
    exit 2
fi
[[ "$mode" == --check || "$mode" == --publish ]]

base=/opt/ict-2026
current="$base/current"
service=ict-2026-demo.service
site=https://123.249.30.2
port=18000
release=
previous=
pointer=
candidate=
keep_release=false

check_health() {
    local attempt
    for attempt in {1..12}; do
        if curl --fail --silent --max-time 3 "$1/api/v1/health" \
            | python3 -c 'import json, sys; h=json.load(sys.stdin); sys.exit(0 if h.get("status")=="ok" and not h.get("demo_error") else 1)' 2>/dev/null; then
            return 0
        fi
        sleep 1
    done
    printf '后端健康检查未通过：%s/api/v1/health\n' "$1" >&2
    return 1
}

switch_to() {
    ln -s -- "$1" "$pointer" && mv -Tf -- "$pointer" "$current"
}

cleanup() {
    local status=$?
    trap - EXIT
    set +e
    if [[ -n "$candidate" ]]; then systemctl stop "$candidate"; fi
    if [[ -n "$pointer" ]]; then rm -f -- "$pointer"; fi
    if [[ "$status" -ne 0 && -n "$release" && "$(readlink -f "$current")" == "$release" ]]; then
        printf '新版本未通过验收，正在切回上一版。\n' >&2
        if switch_to "$previous" && systemctl restart "$service" && check_health http://127.0.0.1:8000; then
            printf '上一版已恢复。\n' >&2
        else
            keep_release=true
            printf '回退后的健康检查失败，请查看 %s 的日志。\n' "$service" >&2
        fi
    fi
    if [[ -n "$release" && "$keep_release" == false && "$(readlink -f "$current")" != "$release" ]]; then
        rm -rf -- "$release"
    fi
    rm -rf -- "$stage"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

exec 9>"$base/.web-deploy.lock"
flock -w 90 9
previous=$(readlink -f "$current")
[[ "$previous" == "$base/releases/"* && -x "$previous/.venv/bin/python" ]]
systemctl is-active --quiet "$service"
(cd "$stage" && sha256sum --check SHA256SUMS)

release=$(mktemp -d "$base/releases/web-$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
chmod 0755 "$release"
name=${release##*/}
pointer="$base/.current-$name"
tar --extract --gzip --file "$stage/web.tar.gz" --directory "$release" --no-same-owner --no-same-permissions
dist="$release/apps/geohazard-demo/dist/index.html"
test -s "$dist"

python3 -m venv "$release/.venv"
python="$release/.venv/bin/python"
requirements=platform_backend/pyproject.toml
if cmp -s "$previous/$requirements" "$release/$requirements"; then
    previous_packages=$("$previous/.venv/bin/python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    packages=$("$python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    cp -a -- "$previous_packages/." "$packages/"
    "$python" -m pip --disable-pip-version-check install --quiet --no-index --no-deps --no-build-isolation --editable "$release/platform_backend"
else
    "$python" -m pip --isolated install --disable-pip-version-check --index-url https://mirrors.huaweicloud.com/repository/pypi/simple \
        --prefer-binary --timeout 30 --retries 3 --editable "$release/platform_backend"
fi
"$python" -m pip check
"$python" - "$release/platform_backend/src/geohazard_platform/__init__.py" <<'PY'
from pathlib import Path
import sys
import geohazard_platform

if Path(geohazard_platform.__file__).resolve() != Path(sys.argv[1]).resolve():
    raise SystemExit('The candidate Python environment is loading a different release.')
PY

runtime="ict-2026-preflight-$name"
test -z "$(ss -lntH "sport = :$port")"
candidate="$runtime.service"
systemd-run --quiet --collect --unit="$candidate" --working-directory="$release" \
    --property=DynamicUser=yes --property="RuntimeDirectory=$runtime" --property=RuntimeDirectoryMode=0700 \
    --property=ProtectSystem=strict --property=ProtectHome=yes --property=IPAddressDeny=any --property=IPAddressAllow=localhost \
    --setenv=GEOHAZARD_HOST=127.0.0.1 --setenv="GEOHAZARD_PORT=$port" --setenv="GEOHAZARD_DATA_DIR=/run/$runtime" \
    --setenv=GEOHAZARD_DEMO=1 --setenv=GEOHAZARD_ACL=off --setenv=PYTHONDONTWRITEBYTECODE=1 --setenv=OPENBLAS_NUM_THREADS=1 \
    "$python" -m uvicorn geohazard_platform.main:app --host 127.0.0.1 --port "$port" --no-proxy-headers
if ! check_health "http://127.0.0.1:$port" || ! curl -fsS --max-time 5 "http://127.0.0.1:$port/" | cmp - "$dist"; then
    journalctl -u "$candidate" -n 24 --no-pager
    exit 1
fi
systemctl stop "$candidate"
candidate=

edge="$release/mini-pc-gateway/cloud"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release:$edge" "$python" - <<'PY'
import pathlib, tempfile, secrets
from gateway_api import make_app
from field_keys import FieldStore
with tempfile.TemporaryDirectory() as folder:
    path=pathlib.Path(folder)/'test.sqlite3'
    make_app(path,secrets.token_urlsafe(32))
    FieldStore(path).initialize()
PY
if [[ -f "$edge/zhishao-windows-x64.zip" ]]; then
    "$python" -m zipfile -t "$edge/zhishao-windows-x64.zip"
else
    test -s /opt/ict-windows-edge/zhishao-windows-x64.zip
fi
if [[ "$mode" == --check ]]; then
    printf '检查通过：云端候选版首页和后端均可用。\n'
    exit 0
fi

switch_to "$release"
systemctl restart "$service"
check_health http://127.0.0.1:8000
tls=(--noproxy '*' --connect-to '123.249.30.2:443:127.0.0.1:443' --fail --silent --show-error --max-time 8)
curl "${tls[@]}" "$site/" | cmp - "$dist"
curl "${tls[@]}" "$site/api/v1/health" >/dev/null
bash "$edge/install.sh"
keep_release=true
printf '已发布 %s，服务器 HTTPS 检查通过。\n' "$name"
