#!/bin/bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
server=zhishao-fangzai
site=https://123.249.30.2
mode=${1:---publish}
if [[ $# -gt 1 || ( "$mode" != --publish && "$mode" != --check ) ]]; then
    printf '用法：%s [--check]\n' "$0" >&2
    exit 2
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
    mini-pc-gateway/cloud
)

printf '正在构建桌面源码…\n'
/usr/bin/tar --no-xattrs --no-acls \
    --exclude=node_modules --exclude=dist --exclude=__pycache__ --exclude=.DS_Store \
    --exclude=.git --exclude=.env --exclude='.env.*' --exclude='*.egg-info' \
    --exclude='*.sqlite*' --exclude='*.db' -C "$root" -cf - "${source_paths[@]}" \
    | /usr/bin/tar -xf - -C "$source_dir"
(
    cd "$source_dir/apps/geohazard-demo"
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci --no-audit --no-fund
    npm run build
)

if [[ -f "$root/SOURCE_COMMIT" ]]; then
    cp "$root/SOURCE_COMMIT" "$source_dir/SOURCE_BASE_COMMIT"
else
    git -C "$root" rev-parse HEAD > "$source_dir/SOURCE_BASE_COMMIT"
fi
/usr/bin/tar --no-xattrs --no-acls -C "$source_dir" -czf "$build/web.tar.gz" \
    algorithm/B_revised apps/geohazard-demo/{public,dist} edge_intake \
    platform_backend/{config,pyproject.toml,src} mini-pc-gateway/cloud SOURCE_BASE_COMMIT
(cd "$build" && /usr/bin/shasum -a 256 web.tar.gz > SHA256SUMS)

ssh_options=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8)
printf '正在上传到华为云…\n'
remote_stage=$(/usr/bin/ssh -T "${ssh_options[@]}" "$server" 'mktemp -d /var/tmp/ict-2026-web.XXXXXXXX')
if [[ ! "$remote_stage" =~ ^/var/tmp/ict-2026-web\.[[:alnum:]]+$ ]]; then
    printf '服务器未返回有效的暂存目录。\n' >&2
    exit 1
fi
if ! /usr/bin/scp -q "${ssh_options[@]}" "$build/web.tar.gz" "$build/SHA256SUMS" "$server:$remote_stage/"; then
    /usr/bin/ssh -T "${ssh_options[@]}" "$server" "rm -rf -- '$remote_stage'" || true
    exit 1
fi
/usr/bin/ssh -T "${ssh_options[@]}" "$server" "bash -s -- '$remote_stage' '$mode'" \
    < "$root/scripts/deploy-web-server.sh"

if [[ "$mode" == --publish ]]; then
    if curl --fail --silent --show-error --max-time 15 "$site/api/v1/health" >/dev/null; then
        printf '公网检查通过。演示站：%s/\n' "$site"
    else
        printf '服务器已发布并通过站内 HTTPS 检查，但这台 Mac 的公网复查失败：%s/\n' "$site" >&2
        exit 1
    fi
fi
