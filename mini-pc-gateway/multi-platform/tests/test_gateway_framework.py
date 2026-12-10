"""Unit tests for the multi-device field gateway adapter framework."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from gateway_framework import (  # noqa: E402
    ControlCommand,
    GatewayConfig,
    GatewayRole,
    GatewaySnapshot,
    StationPeer,
    UplinkKind,
    cli,
    create_adapter,
    detect_host_profile,
    list_profiles,
)
from gateway_framework.adapters import (  # noqa: E402
    LinuxApProvider,
    LinuxEdgeGatewayAdapter,
    LinuxFileVault,
    LinuxUplinkSelector,
    classify_linux_iface,
    parse_ip_neigh_json,
    parse_ip_route_json,
    parse_iw_station_dump,
    parse_proc_net_arp,
)


class RegistryAndDetectionTests(unittest.TestCase):
    def test_all_profiles_registered_and_atlas_is_legacy_optional(self) -> None:
        profiles = {p.profile_id: p for p in list_profiles()}
        expected = {
            "windows-x64",
            "macos-universal",
            "linux-rk3568-rk3588",
            "linux-rdk-x5",
            "linux-loongarch-generic",
            "linux-generic-sbc",
            "atlas-200i-dk-a2",
        }
        self.assertEqual(set(profiles), expected)
        self.assertEqual(profiles["atlas-200i-dk-a2"].role, GatewayRole.LEGACY_OPTIONAL_COMPUTE)
        self.assertEqual(profiles["windows-x64"].role, GatewayRole.ACTIVE_FIELD_GATEWAY)
        self.assertEqual(profiles["macos-universal"].role, GatewayRole.ACTIVE_FIELD_GATEWAY)

    def test_detect_host_profile_never_defaults_to_atlas(self) -> None:
        self.assertEqual(detect_host_profile("Windows", "AMD64").profile_id, "windows-x64")
        self.assertEqual(detect_host_profile("Darwin", "arm64").profile_id, "macos-universal")
        self.assertEqual(detect_host_profile("Linux", "aarch64", "rk3588").profile_id, "linux-rk3568-rk3588")
        self.assertEqual(detect_host_profile("Linux", "aarch64", "horizon-rdk-x5").profile_id, "linux-rdk-x5")
        self.assertEqual(detect_host_profile("Linux", "loongarch64").profile_id, "linux-loongarch-generic")
        self.assertEqual(detect_host_profile("Linux", "riscv64").profile_id, "linux-loongarch-generic")
        generic = detect_host_profile("Linux", "aarch64")
        self.assertEqual(generic.profile_id, "linux-generic-sbc")
        self.assertNotEqual(generic.profile_id, "atlas-200i-dk-a2")


class ControlProtocolCompatibilityTests(unittest.TestCase):
    def test_control_command_matches_devices_go_schema(self) -> None:
        peer = StationPeer(id="dc:da:0c:11:22:33", local_ip="192.168.137.1", remote_ip="192.168.137.66")
        cmd = ControlCommand(action="peers", peers=(peer,))
        parsed = json.loads(cmd.to_json_line())
        self.assertEqual(
            parsed,
            {
                "Action": "peers",
                "Key": "",
                "Code": "",
                "Peers": [{"ID": "dc:da:0c:11:22:33", "Local": "192.168.137.1", "Remote": "192.168.137.66"}],
            },
        )

    def test_approve_validation_and_snapshot_roundtrip(self) -> None:
        adapter = create_adapter("linux-rk3568-rk3588")
        approve = adapter.build_approve_command("dc:da:0c:11:22:33|N01-112233|NODE-01", "01234567")
        self.assertEqual(approve.action, "approve")
        self.assertEqual(approve.code, "01234567")
        with self.assertRaises(ValueError):
            adapter.build_approve_command("key", "1234")  # not 8 digits

        snap = GatewaySnapshot.from_json_line(
            '{"Routes":{"telemetry":{"Path":"eth0","State":"200"}},"Devices":[{"Key":"k"}],"Pending":1,"Uploaded":9,"Rejected":0}'
        )
        self.assertEqual(snap.pending, 1)
        self.assertEqual(snap.uploaded, 9)
        self.assertEqual(snap.routes["telemetry"]["Path"], "eth0")


class LinuxEdgeParsersAndAdaptersTests(unittest.TestCase):
    def test_iw_and_ip_neigh_and_proc_arp_parsers(self) -> None:
        iw_out = """
Station DC:DA:0C:AA:BB:CC (on wlan0)
\tinactive time:\t40 ms
Station 11:22:33:44:55:66 (on wlan0)
\tinactive time:\t80 ms
"""
        macs = parse_iw_station_dump(iw_out)
        self.assertEqual(macs, {"dc:da:0c:aa:bb:cc", "11:22:33:44:55:66"})

        neigh_json = json.dumps(
            [
                {"dst": "192.168.137.88", "lladdr": "dc:da:0c:aa:bb:cc", "dev": "wlan0", "state": ["REACHABLE"]},
                {"dst": "192.168.137.99", "lladdr": "11:22:33:44:55:66", "dev": "wlan0", "state": ["FAILED"]},
                {"dst": "fe80::1", "lladdr": "dc:da:0c:aa:bb:cc", "dev": "wlan0", "state": ["REACHABLE"]},
            ]
        )
        neigh_map = parse_ip_neigh_json(neigh_json, iface="wlan0")
        self.assertEqual(neigh_map, {"dc:da:0c:aa:bb:cc": "192.168.137.88"})

        arp_text = (
            "IP address       HW type     Flags       HW address            Mask     Device\n"
            "192.168.137.88   0x1         0x2         dc:da:0c:aa:bb:cc     *        wlan0\n"
            "192.168.137.99   0x1         0x0         11:22:33:44:55:66     *        wlan0\n"
        )
        self.assertEqual(parse_proc_net_arp(arp_text, iface="wlan0"), {"dc:da:0c:aa:bb:cc": "192.168.137.88"})

        def fake_run(cmd: list[str]) -> str:
            if cmd[:2] == ["iw", "dev"]:
                return iw_out
            return neigh_json

        ap = LinuxApProvider(ap_iface="wlan0", ap_ip="192.168.137.1", cmd_runner=fake_run)
        peers = ap.list_associated_peers()
        self.assertEqual(peers, [StationPeer(id="dc:da:0c:aa:bb:cc", local_ip="192.168.137.1", remote_ip="192.168.137.88")])

    def test_uplink_classification_priority_and_cooldown(self) -> None:
        self.assertEqual(classify_linux_iface("eth0"), UplinkKind.ETHERNET)
        self.assertEqual(classify_linux_iface("enp3s0"), UplinkKind.ETHERNET)
        self.assertEqual(classify_linux_iface("wlan1"), UplinkKind.WIFI)
        self.assertEqual(classify_linux_iface("wwan0"), UplinkKind.CELLULAR)
        self.assertEqual(classify_linux_iface("usb0"), UplinkKind.USB_TETHER)

        routes_json = json.dumps(
            [
                {"dev": "lo", "gateway": "127.0.0.1", "metric": 1},
                {"dev": "wlan0", "gateway": "192.168.137.1", "metric": 10},
                {"dev": "docker0", "gateway": "172.17.0.1", "metric": 10},
                {"dev": "wwan0", "gateway": "10.10.0.1", "metric": 50},
                {"dev": "wlan1", "gateway": "192.168.1.1", "metric": 400},
                {"dev": "eth0", "gateway": "192.168.2.1", "metric": 200},
            ]
        )
        parsed = parse_ip_route_json(routes_json, excluded_ifaces={"wlan0"})
        self.assertEqual({c.name for c in parsed}, {"eth0", "wlan1", "wwan0"})

        selector = LinuxUplinkSelector(
            excluded_ifaces=("wlan0",),
            cooldown_seconds=30.0,
            cmd_runner=lambda _cmd: routes_json,
        )
        self.assertEqual([c.name for c in selector.select_ordered(now=100.0)], ["eth0", "wlan1", "wwan0"])
        selector.mark_failed("eth0", now=100.0)
        self.assertEqual([c.name for c in selector.select_ordered(now=110.0)], ["wlan1", "wwan0"])
        self.assertEqual([c.name for c in selector.select_ordered(now=131.0)], ["eth0", "wlan1", "wwan0"])

    def test_linux_file_vault_and_adapter_launch_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "gateway.json"
            vault = LinuxFileVault(cfg_path)
            self.assertIsNone(vault.load())

            cfg = GatewayConfig(token="zfg_test_token_1234567890", gateway="GW-RK3588-01", site="LAB-01")
            vault.save(cfg)
            loaded = vault.load()
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.gateway, "GW-RK3588-01")
            ok, _msg = vault.validate_security()
            self.assertTrue(ok)

            with self.assertRaises(ValueError):
                vault.save(GatewayConfig(token="short", gateway="GW-1", site="SITE-1"))

            adapter = create_adapter("linux-rdk-x5", config_path=cfg_path)
            self.assertIsInstance(adapter, LinuxEdgeGatewayAdapter)
            spec = adapter.core_launch_spec(cfg)
            self.assertEqual(spec["profile_id"], "linux-rdk-x5")
            self.assertEqual(spec["mode"], "linux-edge-headless")
            self.assertEqual(
                adapter_default_path := create_adapter("linux-rk3568-rk3588").core_launch_spec(cfg)["config_path"],
                "/etc/zhishao-gateway/gateway.json",
            )

    def test_atlas_legacy_launch_spec_and_cli_commands(self) -> None:
        atlas = create_adapter("atlas-200i-dk-a2")
        spec = atlas.core_launch_spec(GatewayConfig(token="zfg_dummy_token_1234567890"))
        self.assertFalse(spec["default_field_gateway"])

        self.assertEqual(cli.main(["list"]), 0)
        self.assertEqual(cli.main(["detect"]), 0)
        self.assertEqual(cli.main(["check-protocol"]), 0)
        self.assertEqual(cli.main(["render-linux-config", "--profile", "linux-rk3568-rk3588"]), 0)


if __name__ == "__main__":
    unittest.main()
