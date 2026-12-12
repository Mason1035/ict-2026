#!/usr/bin/env bash
set -Eeuo pipefail

stage=${1:?missing staging path}
mode=${2:?missing release mode}
if [[ ! "$stage" =~ ^/var/tmp/ict-2026-web\.[[:alnum:]]+$ || ! -d "$stage" ]]; then
    exit 2
fi
overlay=false
bind_cloud=false
case "$mode" in
    --check|--publish) ;;
    --check-page|--publish-page) overlay=true ;;
    --check-cloud|--publish-cloud) overlay=true; bind_cloud=true ;;
    *) exit 2 ;;
esac

base=/opt/ict-2026
current="$base/current"
service=ict-2026-demo.service
site=https://123.249.30.2
port=18000
tls=(--noproxy '*' --connect-to '123.249.30.2:443:127.0.0.1:443' --fail --silent --show-error --max-time 8)
release=
previous=
pointer=
candidate=
keep_release=false
web=apps/geohazard-demo
cloud_path=/assets/zhishao-cloud/index.html
cloud_env=/etc/ict-2026-cloud.env
dropin=/etc/systemd/system/$service.d/90-zhishao-cloud.conf
config_changed=false
allowed=localhost
candidate_env=(--setenv=GEOHAZARD_CLOUD_PREVIEW=1)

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

check_cloud() {
    local address=$1 preview=$2 attempt
    shift 2
    for attempt in {1..20}; do
        if curl -fsS --max-time 5 "$@" "$address/api/v1/health" |
            python3 -c 'import json, sys
c=json.load(sys.stdin).get("cloud", {})
sys.exit(0 if c.get("mode")=="huaweicloud" and c.get("state")=="connected" and c.get("preview") is (sys.argv[1]=="yes") else 1)' "$preview" &&
            curl -fsS --max-time 8 "$@" "$address/api/v1/dashboard?include_cloud=true" |
            python3 -c 'import json, sys
c=json.load(sys.stdin).get("cloud", {})
stations={s["device_id"] for s in c.get("stations", []) if s["points"]}
sys.exit(0 if c.get("via")=="redis" and stations=={f"MOCK-SLOPE-0{i}" for i in range(1,5)} else 1)'; then
            printf '四站 PostgreSQL 归档和 Redis 读回通过。\n'
            return 0
        fi
        sleep 1
    done
    printf '四站云服务验收未通过，请核对 RDS、DCS 网络及服务状态。\n' >&2
    return 1
}

check_edge() {
    local package=zhishao-field-3.0-windows-x64.zip
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release:$edge" "$python" - <<'PY'
import pathlib, tempfile, secrets
from gateway_api import make_app
from field_keys import FieldStore
with tempfile.TemporaryDirectory() as folder:
    path=pathlib.Path(folder)/'test.sqlite3'
    make_app(path,secrets.token_urlsafe(32))
    FieldStore(path).initialize()
PY
    if [[ -f "$edge/$package" ]]; then
        "$python" -m zipfile -t "$edge/$package"
    else
        test -s "/opt/ict-windows-edge/$package"
    fi
    if [[ "$mode" == --check ]]; then
        printf '检查通过：云端候选版首页和后端均可用。\n'
        exit 0
    fi
}

check_page() {
    local address=$1 asset folder="$release/$web/dist${cloud_path%/*}"
    shift
    # Check actual scripts and styles too, including when the proxy returns a 200 HTML fallback.
    for asset in "$folder/index.html" "$folder"/*.js "$folder"/*.css; do
        test -s "$asset"
        curl -fsS --max-time 8 "$@" "$address${cloud_path%/*}/${asset##*/}" | cmp - "$asset"
    done
}

bind_services() {
    if [[ -f "$cloud_env" ]]; then cp -p "$cloud_env" "$stage/old.env"; fi
    if [[ -f "$dropin" ]]; then cp -p "$dropin" "$stage/old.conf"; fi
    printf '[Service]\nEnvironmentFile=%s\nIPAddressAllow=%s\n' "$cloud_env" "$allowed" > "$stage/cloud.conf"
    config_changed=true
    install -m 0600 "$stage/cloud.env" "$cloud_env"
    install -D -m 0644 "$stage/cloud.conf" "$dropin"
    systemctl daemon-reload
}

restore_services() {
    if [[ -f "$stage/old.env" ]]; then cp -p "$stage/old.env" "$cloud_env"; else rm -f "$cloud_env"; fi
    if [[ -f "$stage/old.conf" ]]; then cp -p "$stage/old.conf" "$dropin"; else rm -f "$dropin"; fi
    systemctl daemon-reload
}

cleanup() {
    local status=$?
    trap - EXIT
    set +e
    if [[ -n "$candidate" ]]; then systemctl stop "$candidate"; fi
    if [[ -n "$pointer" ]]; then rm -f -- "$pointer"; fi
    if [[ "$status" -ne 0 && "$config_changed" == true ]]; then restore_services; fi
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

exec 9>>"$base/.web-deploy.lock"
flock -w 90 9
previous=$(readlink -f "$current")
[[ "$previous" == "$base/releases/"* && -x "$previous/.venv/bin/python" ]]
systemctl is-active --quiet "$service"
if [[ "$mode" == --publish-page && ( -e "$cloud_env" || -e "$dropin" ) ]]; then
    echo '当前已有云服务绑定，请使用完整云服务验收流程，保留原有配置。' >&2
    exit 1
fi
(cd "$stage" && sha256sum --check SHA256SUMS)

release=$(mktemp -d "$base/releases/web-$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
chmod 0755 "$release"
name=${release##*/}
pointer="$base/.current-$name"
if [[ "$overlay" == true ]]; then
    # The live site's frontend may be newer than main. Keep its entire build.
    test -s "$previous/$web/dist/index.html"
    curl "${tls[@]}" "$site/" | cmp - "$previous/$web/dist/index.html"
    mkdir -p "$release/$web"
    cp -a "$previous/$web/dist" "$previous/$web/public" "$release/$web/"
    # Never overlay files through a link into the live release.
    [[ ! -L "$release/$web/dist" && ! -L "$release/$web/dist/assets" ]]
    rm -rf -- "$release/$web/dist/assets/zhishao-cloud"
fi
tar --extract --gzip --file "$stage/web.tar.gz" --directory "$release" --no-same-owner --no-same-permissions
dist="$release/$web/dist/index.html"
test -s "$dist"
if [[ "$overlay" == true ]]; then
    cmp "$previous/$web/dist/index.html" "$dist"
    test -s "$release/$web/dist$cloud_path"
fi
if [[ "$bind_cloud" == true ]]; then
    chmod 0600 "$stage/cloud.env"
    pg=$(sed -n 's/^GEOHAZARD_RDS_HOST=//p' "$stage/cloud.env")
    dcs=$(sed -n 's/^GEOHAZARD_DCS_HOST=//p' "$stage/cloud.env")
    [[ "$pg" =~ ^[0-9.]+$ && "$dcs" =~ ^[0-9.]+$ ]]
    allowed="localhost $pg/32 $dcs/32"
    candidate_env+=(--property="EnvironmentFile=$stage/cloud.env")
fi

requirements=platform_backend/pyproject.toml
base_dependencies_match() {
    python3 -B - "$previous/$requirements" "$release/$requirements" <<'PY'
import sys, tomllib
from pathlib import Path

def runtime(path):
    project = tomllib.loads(Path(path).read_text())["project"]
    return project["requires-python"], project["dependencies"]

sys.exit(0 if runtime(sys.argv[1]) == runtime(sys.argv[2]) else 1)
PY
}

# Web-only preflight can use installed libraries read-only. Never publish a release
# that depends on another release's environment. Cloud checks need the cloud extras.
candidate_path=
if [[ "$mode" == --check-page ]] && base_dependencies_match; then
    python="$previous/.venv/bin/python"
    candidate_path="$release/platform_backend/src:$release"
    candidate_env+=("--setenv=PYTHONPATH=$candidate_path")
    printf '候选版只读复用当前 Python 依赖。\n'
else
    python3 -m venv "$release/.venv"
    python="$release/.venv/bin/python"
    extras=
    if [[ "$bind_cloud" == true || -f "$cloud_env" ]]; then extras='[cloud]'; fi
    if cmp -s "$previous/$requirements" "$release/$requirements" &&
        "$previous/.venv/bin/python" -c 'import setuptools' >/dev/null 2>&1 &&
        { [[ -z "$extras" ]] || "$previous/.venv/bin/python" -c 'import psycopg, redis' >/dev/null 2>&1; }; then
        previous_packages=$("$previous/.venv/bin/python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
        packages=$("$python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
        cp -a -- "$previous_packages/." "$packages/"
        "$python" -m pip --disable-pip-version-check install --quiet --no-index --no-deps --no-build-isolation --editable "$release/platform_backend"
    else
        "$python" -m pip --isolated install --no-cache-dir --disable-pip-version-check --index-url https://mirrors.huaweicloud.com/repository/pypi/simple \
            --prefer-binary --timeout 30 --retries 3 --editable "$release/platform_backend$extras"
    fi
    "$python" -m pip check
fi
PYTHONPATH="$candidate_path" "$python" -B - "$release/platform_backend/src/geohazard_platform/__init__.py" <<'PY'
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
    --property=ProtectSystem=strict --property=ProtectHome=yes --property=IPAddressDeny=any --property="IPAddressAllow=$allowed" \
    "${candidate_env[@]}" \
    --setenv=GEOHAZARD_HOST=127.0.0.1 --setenv="GEOHAZARD_PORT=$port" --setenv="GEOHAZARD_DATA_DIR=/run/$runtime" \
    --setenv="GEOHAZARD_RESEARCH_REGISTRY=/run/$runtime/research.sqlite3" \
    --setenv=GEOHAZARD_DEMO=1 --setenv=GEOHAZARD_ACL=off --setenv=PYTHONDONTWRITEBYTECODE=1 --setenv=OPENBLAS_NUM_THREADS=1 \
    "$python" -m uvicorn geohazard_platform.main:app --host 127.0.0.1 --port "$port" --no-proxy-headers
if ! check_health "http://127.0.0.1:$port" || ! curl -fsS --max-time 5 "http://127.0.0.1:$port/" | cmp - "$dist"; then
    echo '候选版健康或首页检查未通过。请在受信任终端核对服务日志。' >&2
    exit 1
fi
if [[ "$overlay" == true ]]; then
    check_page "http://127.0.0.1:$port"
fi
if [[ "$bind_cloud" == true ]]; then check_cloud "http://127.0.0.1:$port" yes; fi
systemctl stop "$candidate"
candidate=

if [[ "$overlay" == true ]]; then
    if [[ "$mode" == --check-* ]]; then
        printf '候选版检查通过，首页保持一致，未切换网站或现场网关。\n'
        exit 0
    fi
    if [[ "$bind_cloud" == true ]]; then bind_services; fi
else
    edge="$release/mini-pc-gateway/cloud"
    check_edge
fi

switch_to "$release"
systemctl restart "$service"
check_health http://127.0.0.1:8000
curl "${tls[@]}" "$site/" | cmp - "$dist"
curl "${tls[@]}" "$site/api/v1/health" >/dev/null
if [[ "$overlay" == true ]]; then
    check_page "$site" "${tls[@]}"
    if [[ "$bind_cloud" == true ]]; then check_cloud "$site" no "${tls[@]}"; fi
else
    bash "$edge/install.sh"
fi
keep_release=true
printf '已发布 %s，服务器 HTTPS 检查通过。\n' "$name"
