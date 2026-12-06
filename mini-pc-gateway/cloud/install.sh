#!/bin/bash
# Install on the existing Huawei ICT demo host; run as root from the cloud source folder.
set -euo pipefail
cd -- "$(dirname -- "$0")"
base=/opt/ict-windows-edge
site=/etc/nginx/sites-available/ict-2026-demo
unit=ict-windows-edge.service
package=zhishao-field-3.0-windows-x64.zip
exec 9>/run/ict-windows-edge-install.lock
flock -w 30 9
platform=$(readlink -f /opt/ict-2026/current)
test -x "$platform/.venv/bin/python"
test -f "$platform/edge_intake/__init__.py"
install -d -m 0755 "$base"
backup=$(mktemp -d /var/backups/ict-edge-XXXXXXXX)
cp -p "$site" "$backup/site"
for name in gateway_api.py management.py field_keys.py keys.html nginx-edge.conf platform "$package"; do
    if [[ -e "$base/$name" ]]; then cp -a "$base/$name" "$backup/"; fi
done
if [[ -f "/etc/systemd/system/$unit" ]]; then cp -p "/etc/systemd/system/$unit" "$backup/$unit"; fi
was_active=0; was_enabled=0
if systemctl is-active --quiet "$unit"; then was_active=1; fi
if systemctl is-enabled --quiet "$unit" 2>/dev/null; then was_enabled=1; fi
rollback() {
    result=$?; trap - EXIT; [[ $result -ne 0 ]] || return 0
    set +e
    cp -p "$backup/site" "$site"
    systemctl stop "$unit"
    if [[ $was_enabled == 0 ]]; then systemctl disable "$unit"; fi
    for name in gateway_api.py management.py field_keys.py keys.html nginx-edge.conf platform "$package"; do
        if [[ -e "$backup/$name" ]]; then cp -aT --remove-destination "$backup/$name" "$base/$name"; else rm -f "$base/$name"; fi
    done
    if [[ -f "$backup/$unit" ]]; then cp -p "$backup/$unit" "/etc/systemd/system/$unit"; else rm -f "/etc/systemd/system/$unit"; fi
    systemctl daemon-reload
    nginx -t && systemctl reload nginx
    if [[ $was_active == 1 ]]; then systemctl start "$unit"; fi
    exit "$result"
}
trap rollback EXIT
if [[ ! -f /etc/ict-windows-edge.env ]]; then
    ( umask 077; python3 -c 'import secrets; print("EDGE_TOKEN="+secrets.token_urlsafe(32))' > /etc/ict-windows-edge.env )
fi
chmod 0600 /etc/ict-windows-edge.env
if ! grep -q '^EDGE_ADMIN=' /etc/ict-windows-edge.env; then
    python3 -c 'import secrets; print("EDGE_ADMIN="+secrets.token_urlsafe(36))' >> /etc/ict-windows-edge.env
fi
python3 - "$backup" <<'PY'
import pathlib,sqlite3,sys
for path in pathlib.Path('/var/lib/ict-windows-edge').glob('*.sqlite3'):
    with sqlite3.connect(path) as src, sqlite3.connect(pathlib.Path(sys.argv[1])/path.name) as dest:
        src.backup(dest)
PY
ln -sfnT "$platform" "$base/platform"
install -m 0644 gateway_api.py management.py field_keys.py keys.html nginx-edge.conf "$base/"
if [[ -f "$package" ]]; then
    install -m 0644 "$package" "$base/download.tmp"
    mv -f "$base/download.tmp" "$base/$package"
fi
test -s "$base/$package"
install -m 0644 "$unit" /etc/systemd/system/
systemctl daemon-reload
systemctl restart "$unit"
ready=0
for i in $(seq 1 40); do
    if [[ $(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.1:18083/api/v1/edge/status) == 401 ]]; then ready=1; break; fi
    sleep 0.5
done
[[ $ready == 1 ]]
python3 - "$site" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); old=p.read_text(); insert='    include /opt/ict-windows-edge/nginx-edge.conf;\n'; anchor='    location /api/ {'
if insert not in old:
    if old.count(anchor)!=1 or 'listen 443 ssl' not in old.split(anchor,1)[0]: raise SystemExit('Expected HTTPS demo virtual host')
    p.write_text(old.replace(anchor,insert+'\n'+anchor,1))
PY
nginx -t
systemctl reload nginx
check=(--noproxy '*' --connect-to '123.249.30.2:443:127.0.0.1:443' --silent --show-error --max-time 8)
for i in $(seq 1 20); do
    code=$(curl "${check[@]}" -o /dev/null -w '%{http_code}' https://123.249.30.2/api/v1/edge/status)
    if [[ $code == 401 ]]; then break; fi
    sleep 0.5
done
[[ $code == 401 ]] || { echo "HTTPS status returned $code" >&2; exit 1; }
curl "${check[@]}" --fail https://123.249.30.2/api/v1/health >/dev/null
# Reload returns before every nginx worker serves the new route.
for i in $(seq 1 24); do
    stream_code=$(curl "${check[@]}" -o /dev/null -w '%{http_code}' https://123.249.30.2/api/v1/edge/streams)
    [[ $stream_code == 200 ]] && break
    sleep 0.5
done
[[ $stream_code == 200 ]] || { echo "HTTPS streams returned $stream_code" >&2; exit 1; }
curl "${check[@]}" --fail https://123.249.30.2/gateway-keys | cmp - keys.html
[[ $(curl "${check[@]}" -o /dev/null -w '%{http_code}' https://123.249.30.2/api/v1/edge/downloads/windows-x64) == 401 ]]
[[ $(curl "${check[@]}" -o /dev/null -w '%{http_code}' https://123.249.30.2/downloads/zhishao-windows-x64.zip) == 410 ]]
systemctl enable "$unit"
rm -f -- "$base/zhishao-windows-x64.zip"
printf 'Installed %s, backup %s\n' "$unit" "$backup"
