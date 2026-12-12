#!/bin/bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
umask 022  # systemd DynamicUser must be able to read the unpacked public assets
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
server=${ICT_SSH_TARGET:-zhishao-fangzai}
[[ "$server" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.@-]*$ ]] || { echo "SSH 目标格式不正确。" >&2; exit 2; }
site=https://123.249.30.2
mode=${1:---check-page}
[[ $# -le 1 ]] || exit 2
ssh_options=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8)
case "$mode" in
    --check|--publish|--check-page|--publish-page|--package-page) ;;
    --check-cloud|--publish-cloud)
        cloud_file=${ICT_CLOUD_FILE:?请使用 scripts/huawei_cloud.py}
        unset ICT_CLOUD_FILE
        [[ -s "$cloud_file" && "${ICT_CLOUD_ECS_IP:-}" =~ ^[0-9.]+$ ]] || exit 2
        # Refuse a mismatched SSH alias before transmitting application credentials.
        /usr/bin/ssh -T "${ssh_options[@]}" "$server" \
            "ip -o -4 addr show | awk '{print \$4}' | cut -d/ -f1 | grep -Fxq '$ICT_CLOUD_ECS_IP'" \
            || { echo 'SSH 目标与开通时的 ECS 内网地址不符，或 SSH 不可用。' >&2; exit 1; }
        ;;
    *) printf '用法：%s [--check-page | --package-page | --check | --publish]。云服务请使用 scripts/huawei_cloud.py。\n' "$0" >&2; exit 2 ;;
esac

# Check the existing release before building or transmitting a candidate.
if [[ "$mode" != --package-page && ( "$mode" == *-page || "$mode" == *-cloud ) ]]; then
    /usr/bin/ssh -T "${ssh_options[@]}" "$server" \
        'test -L /opt/ict-2026/current && test -s /opt/ict-2026/current/apps/geohazard-demo/dist/index.html && systemctl is-active --quiet ict-2026-demo.service' \
        || { echo 'SSH 或当前站点检查未通过。请核对已授权的 SSH 配置和现有服务。未上传候选版。' >&2; exit 1; }
fi

for command in node npm; do
    command -v "$command" >/dev/null || { printf '找不到 %s\n' "$command" >&2; exit 1; }
done

build=$(mktemp -d "${TMPDIR:-/tmp}/ict-web-build.XXXXXXXX")
trap 'rm -rf -- "$build"' EXIT
source_dir="$build/source"
mkdir "$source_dir"
export COPYFILE_DISABLE=1
source_paths=(
    apps/geohazard-demo
    algorithm/B_revised
    edge_intake
    platform_backend/config
    platform_backend/pyproject.toml
    platform_backend/src
)
if [[ "$mode" == --publish || "$mode" == --check ]]; then source_paths+=(mini-pc-gateway/cloud); fi

if [[ "$mode" == --package-page ]]; then
    # A portable package can leave this machine. Only include committed application files.
    commit=$(git -C "$root" rev-parse HEAD)
    printf '正在从当前 Git 提交构建 CloudShell 网站验收包…\n'
    git -C "$root" archive "$commit" -- "${source_paths[@]}" | /usr/bin/tar -xf - -C "$source_dir"
else
    printf '正在构建当前工作副本…\n'
    /usr/bin/tar --no-xattrs --no-acls \
        --exclude=node_modules --exclude=dist --exclude=__pycache__ --exclude=.DS_Store \
        --exclude=.git --exclude=.env --exclude='.env.*' --exclude='*.egg-info' \
        --exclude='*.env' --exclude='*.pem' --exclude='*.key' --exclude='*.private.json' \
        --exclude='*.sqlite*' --exclude='*.db' -C "$root" -cf - "${source_paths[@]}" \
        | /usr/bin/tar -xf - -C "$source_dir"
fi
(
    cd "$source_dir/apps/geohazard-demo"
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci --prefer-offline --no-audit --no-fund
    if [[ "$mode" == *-cloud || "$mode" == *-page ]]; then
        npm run build:cloud
    else
        npm run build
    fi
)

if [[ "$mode" == --package-page ]]; then
    printf '%s\n' "$commit" > "$source_dir/SOURCE_BASE_COMMIT"
elif [[ -f "$root/SOURCE_COMMIT" ]]; then
    cp "$root/SOURCE_COMMIT" "$source_dir/SOURCE_BASE_COMMIT"
else
    git -C "$root" rev-parse HEAD > "$source_dir/SOURCE_BASE_COMMIT"
fi
content=(algorithm/B_revised edge_intake platform_backend/{config,pyproject.toml,src} SOURCE_BASE_COMMIT)
if [[ "$mode" == *-cloud || "$mode" == *-page ]]; then
    content+=(apps/geohazard-demo/dist/assets/zhishao-cloud)
else
    content+=(apps/geohazard-demo/{public,dist} mini-pc-gateway/cloud)
fi
/usr/bin/tar --no-xattrs --no-acls -C "$source_dir" -czf "$build/web.tar.gz" "${content[@]}"
(cd "$build" && /usr/bin/shasum -a 256 web.tar.gz > SHA256SUMS)

if [[ "$mode" == --package-page ]]; then
    # Fix the action in the uploaded entry point. It accepts no options or binding files.
    {
        echo '#!/usr/bin/env bash'
        echo '[[ $# == 0 ]] || exit 2'
        echo 'set -- "$(cd -- "$(dirname -- "$0")" && pwd -P)" --check-page'
        cat "$root/scripts/deploy-web-server.sh"
    } > "$build/check.sh"
    mkdir -p "$root/work"
    out=$(mktemp -d "$root/work/cloudshell.XXXXXXXX")
    bundle="$out/zhishao-check-${out##*.}.tar.gz"
    /usr/bin/tar --no-xattrs --no-acls -C "$build" -czf "$bundle" web.tar.gz SHA256SUMS check.sh
    printf '仅网站验收包已生成，尚未上传或部署。\n%s\n' "$bundle"
    exit 0
fi

printf '正在上传到华为云…\n'
remote_stage=$(/usr/bin/ssh -T "${ssh_options[@]}" "$server" 'mktemp -d /var/tmp/ict-2026-web.XXXXXXXX')
if [[ ! "$remote_stage" =~ ^/var/tmp/ict-2026-web\.[[:alnum:]]+$ ]]; then
    printf '服务器未返回有效的暂存目录。\n' >&2
    exit 1
fi
files=("$build/web.tar.gz" "$build/SHA256SUMS")
if [[ "$mode" == *-cloud ]]; then files+=("$cloud_file"); fi
if ! /usr/bin/scp -q "${ssh_options[@]}" "${files[@]}" "$server:$remote_stage/"; then
    /usr/bin/ssh -T "${ssh_options[@]}" "$server" "rm -rf -- '$remote_stage'" || true
    exit 1
fi
/usr/bin/ssh -T "${ssh_options[@]}" "$server" "bash -s -- '$remote_stage' '$mode'" \
    < "$root/scripts/deploy-web-server.sh"

if [[ "$mode" == --publish* ]]; then
    if curl --fail --silent --show-error --max-time 15 "$site/api/v1/health" >/dev/null; then
        printf '公网检查通过。演示站：%s/\n' "$site"
        if [[ "$mode" == --publish-cloud || "$mode" == --publish-page ]]; then
            printf '云服务与四站观测：%s/assets/zhishao-cloud/index.html\n' "$site"
        fi
    else
        printf '服务器已发布并通过站内 HTTPS 检查，但这台 Mac 的公网复查失败：%s/\n' "$site" >&2
        exit 1
    fi
fi
