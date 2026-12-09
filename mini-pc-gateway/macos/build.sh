#!/bin/bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
profile=${1:?用法：build.sh 批次配置.json 输出目录}
dest=${2:?请提供输出目录}
mkdir -p "$dest"
dest=$(cd "$dest" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/zhishao-mac.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
app="$work/智哨现场网关.app"
contents="$app/Contents"
mkdir -p "$contents"/{MacOS,Helpers,Resources} "$work/broker"
cp "$root/windows/"*.go "$root/windows/go.mod" "$root/windows/go.sum" "$root/windows/software-probe.json" "$work/broker/"
cp -R "$root/windows/uplink" "$work/broker/"
# Prepare only the release inputs needed on Mac, in a private build directory.
python3 - "$profile" "$work/broker/field_credentials_generated.go" "$contents/Resources/Hotspot.plist" <<'PY'
import json, pathlib, plistlib, re, sys
p = json.loads(pathlib.Path(sys.argv[1]).read_text())
for key, length in {'ssid':(1,32),'wifi':(8,63),'user':(1,64),'mqtt':(16,96)}.items():
    value = p[key]
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',value) or not length[0]<=len(value)<=length[1]: raise SystemExit('invalid field '+key)
if not re.fullmatch('[0-9a-f]{64}',p['pairing']): raise SystemExit('invalid pairing field')
pathlib.Path(sys.argv[2]).write_text('package main\nfunc init(){fleet=fieldCredentials{user:%s,password:%s,pairing:%s}}\n'%tuple(json.dumps(p[k]) for k in ('user','mqtt','pairing')))
pathlib.Path(sys.argv[3]).write_bytes(plistlib.dumps({k:p[k] for k in ('ssid','wifi')}))
PY
cp "$root/macos/Info.plist" "$contents/Info.plist"
cp "$root/THIRD-PARTY-NOTICES.txt" "$contents/Resources/"
go_tool=${GO_BIN:-go}
for arch in arm64 x86_64; do
  go_arch=$arch; [[ "$arch" != x86_64 ]] || go_arch=amd64
  (cd "$work/broker" && GOOS=darwin GOARCH="$go_arch" CGO_ENABLED=0 "$go_tool" build -mod=readonly -trimpath -ldflags='-s -w' -o "$work/receiver-$arch" .)
  xcrun swiftc -swift-version 5 -O -parse-as-library -target "$arch-apple-macos14.0" -module-cache-path "$work/swift-cache" "$root/macos/"*.swift -o "$work/app-$arch"
done
lipo -create "$work/receiver-arm64" "$work/receiver-x86_64" -output "$contents/Helpers/ZhishaoReceiver"
lipo -create "$work/app-arm64" "$work/app-x86_64" -output "$contents/MacOS/ZhishaoField"
codesign -s - --force "$contents/Helpers/ZhishaoReceiver"
codesign -s - --force "$app"
codesign --verify --strict --deep "$app"
ditto -c -k --keepParent --norsrc "$app" "$work/zhishao-field-3.0.1-macos-universal.zip"
# The archive is replaced only after the complete signed bundle passes verification.
install -m 0600 "$work/zhishao-field-3.0.1-macos-universal.zip" "$dest/.mac-gateway-$$.zip"
mv "$dest/.mac-gateway-$$.zip" "$dest/zhishao-field-3.0.1-macos-universal.zip"
