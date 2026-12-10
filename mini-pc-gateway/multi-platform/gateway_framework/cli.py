"""CLI entrypoint for inspecting and verifying multi-device gateway adapters."""

from __future__ import annotations

import argparse
import json
import sys

from .adapters.linux_edge_adapter import (
    LinuxApProvider,
    LinuxEdgeGatewayAdapter,
    LinuxUplinkSelector,
)
from .models import ControlCommand, GatewayConfig, GatewaySnapshot, StationPeer
from .registry import create_adapter, detect_host_profile, list_profiles


def _cmd_list() -> int:
    print(f"{'Profile ID':24s} | {'Role':23s} | {'HW Verified':11s} | {'Display Name'}")
    print("-" * 92)
    for p in list_profiles():
        print(f"{p.profile_id:24s} | {p.role.value:23s} | {str(p.verified_on_hardware):11s} | {p.display_name}")
    return 0


def _cmd_detect(board_hint: str) -> int:
    profile = detect_host_profile(board_hint=board_hint)
    print(
        json.dumps(
            {
                "profile_id": profile.profile_id,
                "display_name": profile.display_name,
                "role": profile.role.value,
                "architectures": list(profile.architectures),
                "verified_on_hardware": profile.verified_on_hardware,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_check_protocol() -> int:
    sample_iw = """Station dc:da:0c:11:22:33 (on wlan0)
\tinactive time:\t120 ms
\tsignal:\t-42 dBm
"""
    sample_neigh = json.dumps(
        [
            {"dst": "192.168.137.66", "lladdr": "DC:DA:0C:11:22:33", "dev": "wlan0", "state": ["REACHABLE"]},
            {"dst": "192.168.137.99", "lladdr": "aa:bb:cc:dd:ee:ff", "dev": "wlan0", "state": ["FAILED"]},
        ]
    )
    sample_routes = json.dumps(
        [
            {"dev": "wlan0", "gateway": "192.168.137.1", "metric": 100},
            {"dev": "wlan1", "gateway": "192.168.1.1", "metric": 600},
            {"dev": "eth0", "gateway": "10.0.0.1", "metric": 100},
            {"dev": "wwan0", "gateway": "10.64.64.64", "metric": 700},
        ]
    )

    def fake_runner(cmd: list[str]) -> str:
        if cmd[:2] == ["iw", "dev"]:
            return sample_iw
        if cmd[:3] == ["ip", "-j", "neigh"]:
            return sample_neigh
        if cmd[:4] == ["ip", "-j", "-4", "route"]:
            return sample_routes
        raise RuntimeError(f"Unexpected command: {cmd}")

    ap = LinuxApProvider(ap_iface="wlan0", ap_ip="192.168.137.1", cmd_runner=fake_runner)
    peers = ap.list_associated_peers()
    assert peers == [StationPeer(id="dc:da:0c:11:22:33", local_ip="192.168.137.1", remote_ip="192.168.137.66")]

    uplink = LinuxUplinkSelector(excluded_ifaces=("wlan0",), cmd_runner=fake_runner)
    ordered = [c.name for c in uplink.select_ordered(now=100.0)]
    assert ordered == ["eth0", "wlan1", "wwan0"], ordered
    uplink.mark_failed("eth0", now=100.0)
    after_fail = [c.name for c in uplink.select_ordered(now=105.0)]
    assert after_fail == ["wlan1", "wwan0"], after_fail

    cmd = ControlCommand(action="peers", peers=tuple(peers)).to_json_line()
    parsed = json.loads(cmd)
    assert parsed["Action"] == "peers" and parsed["Peers"][0]["Remote"] == "192.168.137.66"

    snap = GatewaySnapshot.from_json_line('{"Pending":2,"Uploaded":10,"Rejected":0,"Devices":[{"Key":"k1"}]}')
    assert snap.pending == 2 and snap.uploaded == 10 and len(snap.devices) == 1

    print("check-protocol: OK (peers, uplink failover, ControlCommand & Snapshot verified)")
    return 0


def _cmd_render_linux_config(profile_id: str, gateway: str, site: str) -> int:
    adapter = create_adapter(profile_id)
    if not isinstance(adapter, LinuxEdgeGatewayAdapter):
        print(f"Profile {profile_id!r} is not a Linux edge board profile", file=sys.stderr)
        return 2
    cfg = GatewayConfig(
        token="zfg_REPLACE_WITH_GATEWAY_TOKEN_FROM_WEB_CONSOLE",
        server="https://123.249.30.2/api/v1/edge/",
        gateway=gateway,
        site=site,
    )
    print(json.dumps(adapter.core_launch_spec(cfg), ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-device field gateway framework CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List supported gateway host profiles")
    det = sub.add_parser("detect", help="Detect host profile")
    det.add_argument("--hint", default="", help="Optional board hint (e.g., rk3588, rdk-x5)")
    sub.add_parser("check-protocol", help="Run offline protocol and Linux parser sanity checks")
    rnd = sub.add_parser("render-linux-config", help="Render sanitized launch spec for a Linux edge profile")
    rnd.add_argument("--profile", default="linux-rk3568-rk3588")
    rnd.add_argument("--gateway", default="GW-EDGE-01")
    rnd.add_argument("--site", default="LAB-SANDBOX-01")

    args = parser.parse_args(argv)
    if args.command == "list":
        return _cmd_list()
    if args.command == "detect":
        return _cmd_detect(args.hint)
    if args.command == "check-protocol":
        return _cmd_check_protocol()
    if args.command == "render-linux-config":
        return _cmd_render_linux_config(args.profile, args.gateway, args.site)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
