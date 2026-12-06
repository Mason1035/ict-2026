"""Create one private fleet profile, then embed matching constants in both builds."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def write_private(path, text):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        f.write(text)
    os.replace(f.name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument(
        "--label",
        metavar="STA_MAC",
        help="print the device ID and 8-digit label offline",
    )
    parser.add_argument(
        "--create", action="store_true", help="create once; refuses to overwrite"
    )
    args = parser.parse_args()
    if args.create:
        private = dict(
            ssid="Zhishao-Field",
            wifi=secrets.token_urlsafe(24),
            user="zhishao-node",
            mqtt=secrets.token_urlsafe(32),
            pairing=secrets.token_hex(32),
        )
        with os.fdopen(
            os.open(args.profile, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as f:
            json.dump(private, f)
    p = json.loads(args.profile.read_text())
    for key, minimum, maximum in [
        ("ssid", 1, 32),
        ("wifi", 8, 63),
        ("user", 1, 64),
        ("mqtt", 16, 96),
        ("pairing", 64, 64),
    ]:
        if (
            not isinstance(p.get(key), str)
            or not minimum <= len(p[key]) <= maximum
            or not re.fullmatch(r"[A-Za-z0-9_.-]+", p[key])
        ):
            parser.error("invalid field: " + key)
    if not re.fullmatch("[0-9a-f]{64}", p["pairing"]):
        parser.error("pairing must be a 256-bit lowercase hex key")
    if args.label:
        mac = args.label.lower()
        if mac.startswith("n01-"):
            mac = mac[4:]
        mac = mac.replace(":", "").replace("-", "")
        if not re.fullmatch(r"[0-9a-f]{12}", mac):
            parser.error("expected the six-byte ESP32 Wi-Fi STA MAC")
        device = "N01-" + mac
        digest = hmac.digest(
            bytes.fromhex(p["pairing"]), ("label-v1/" + device).encode(), "sha256"
        )
        code = int.from_bytes(digest[:4], "big") % 100_000_000
        print(f"{device}  {code:08d}")
        return
    p["auth_key"] = hmac.new(
        bytes.fromhex(p["pairing"]), b"node-auth-v1", hashlib.sha256
    ).hexdigest()
    # Deliberately give the UI only the Wi-Fi values, the broker only MQTT and pairing material.
    comm = ROOT / "firmware/node01/components/node_comm"
    gateway = ROOT / "mini-pc-gateway"
    cpp = ["#pragma once", "namespace node::comm::field_profile {"]
    for key in ("ssid", "wifi", "user", "mqtt", "auth_key"):
        cpp.append(f'inline constexpr char {key}[] = "{p[key]}";')
    write_private(comm / "field_credentials.generated.hpp", "\n".join(cpp + ["}", ""]))
    write_private(
        gateway / "windows/field_credentials_generated.go",
        "package main\n\nfunc init() {\n"
        + f'\tfleet = fieldCredentials{{user: "{p["user"]}", password: "{p["mqtt"]}", pairing: "{p["pairing"]}"}}\n}}\n',
    )
    write_private(
        gateway / "hotspot/FieldCredentials.g.cs",
        "namespace Zhishao.Field;\ninternal static class FieldCredentials {\n"
        + f'    internal const string Ssid="{p["ssid"]}", Password="{p["wifi"]}";\n}}\n',
    )
    print("Prepared ESP32, Windows hotspot and broker build inputs.")


if __name__ == "__main__":
    main()
