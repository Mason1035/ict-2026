"""Linux edge board adapter for domestic SBCs (RK3568/RK3588, RDK X5, LoongArch, RISC-V)."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Any, Callable

from ..interfaces import CredentialVault, GatewayHostAdapter, HotspotProvider, UplinkSelector
from ..models import (
    GatewayConfig,
    GatewayRole,
    PlatformProfile,
    StationPeer,
    UplinkCandidate,
    UplinkKind,
)

ROCKCHIP_EDGE_PROFILE = PlatformProfile(
    profile_id="linux-rk3568-rk3588",
    display_name="国产 Rockchip Linux 边缘板（RK3568 / RK3588）",
    os_family="linux",
    architectures=("arm64",),
    soc_examples=("鲁班猫 LubanCat-2/4", "香橙派 Orange Pi 5", "泰山派 / 迅为 RK3568"),
    role=GatewayRole.FRAMEWORK_READY,
    ap_backend="hostapd 2.4GHz + dnsmasq + iw/ip-neigh (LinuxApProvider)",
    vault_backend="0600 JSON 凭据库 /etc/zhishao-gateway/gateway.json (LinuxFileVault)",
    uplink_backend="ip -j route show default + 优先级冷却池 (LinuxUplinkSelector)",
    verified_on_hardware=False,
    notes="TODO_HARDWARE_TEST：软件适配与单元测试已完成；实体板 Wi-Fi AP 射频与多上行待实测。",
)

RDK_X5_PROFILE = PlatformProfile(
    profile_id="linux-rdk-x5",
    display_name="地瓜机器人 / 地平线 RDK X5 边缘开发板",
    os_family="linux",
    architectures=("arm64",),
    soc_examples=("D-Robotics RDK X5 (Ubuntu ARM64)",),
    role=GatewayRole.FRAMEWORK_READY,
    ap_backend="hostapd 2.4GHz + dnsmasq + iw/ip-neigh (LinuxApProvider)",
    vault_backend="0600 JSON 凭据库 /etc/zhishao-gateway/gateway.json (LinuxFileVault)",
    uplink_backend="ip -j route show default + 优先级冷却池 (LinuxUplinkSelector)",
    verified_on_hardware=False,
    notes="TODO_HARDWARE_TEST：软件适配与单元测试已完成；RDK X5 无线网卡 AP 并发与实板入库待实测。",
)

LOONGARCH_EDGE_PROFILE = PlatformProfile(
    profile_id="linux-loongarch-generic",
    display_name="龙芯 LoongArch / 国产 RISC-V Linux 工控边缘板",
    os_family="linux",
    architectures=("loong64", "riscv64"),
    soc_examples=("龙芯 2K1000LA / 2K2000 / 3A5000 工控机", "RISC-V Linux SBC"),
    role=GatewayRole.FRAMEWORK_READY,
    ap_backend="hostapd 2.4GHz + dnsmasq + iw/ip-neigh (LinuxApProvider)",
    vault_backend="0600 JSON 凭据库 /etc/zhishao-gateway/gateway.json (LinuxFileVault)",
    uplink_backend="ip -j route show default + 优先级冷却池 (LinuxUplinkSelector)",
    verified_on_hardware=False,
    notes="TODO_HARDWARE_TEST：依赖 Go 1.22+ 交叉编译（loong64 / riscv64），待实体工控机装机验收。",
)

GENERIC_LINUX_PROFILE = PlatformProfile(
    profile_id="linux-generic-sbc",
    display_name="通用 Linux 边缘主机（ARM64 / x86_64）",
    os_family="linux",
    architectures=("arm64", "amd64"),
    soc_examples=("飞腾派 / 全志 H616 / 通用工控小主机",),
    role=GatewayRole.FRAMEWORK_READY,
    ap_backend="hostapd 2.4GHz + dnsmasq + iw/ip-neigh (LinuxApProvider)",
    vault_backend="0600 JSON 凭据库 /etc/zhishao-gateway/gateway.json (LinuxFileVault)",
    uplink_backend="ip -j route show default + 优先级冷却池 (LinuxUplinkSelector)",
    verified_on_hardware=False,
    notes="TODO_HARDWARE_TEST：适用于运行 systemd + nl80211 的任意标准 Linux 发行版。",
)

_STATION_RE = re.compile(r"^Station\s+([0-9A-Fa-f:]{17})\b")
_EXCLUDED_UPLINK_PREFIXES = ("lo", "docker", "veth", "br-", "virbr", "zt", "tailscale")
CommandRunner = Callable[[list[str]], str]


def _default_cmd_runner(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=5)
    return proc.stdout


def _normalize_mac(mac: str) -> str:
    return mac.strip().lower()


def _is_valid_ipv4(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.strip())
        return addr.version == 4 and not addr.is_loopback
    except ValueError:
        return False


def parse_iw_station_dump(text: str) -> set[str]:
    """Parse `iw dev <ap_iface> station dump` output into normalized MAC addresses."""
    macs: set[str] = set()
    for line in text.splitlines():
        m = _STATION_RE.match(line.strip())
        if m:
            macs.add(_normalize_mac(m.group(1)))
    return macs


def parse_ip_neigh_json(raw_json: str, iface: str | None = None) -> dict[str, str]:
    """Parse `ip -j neigh show dev <ap_iface>` into `{mac_lower: ipv4}`."""
    if not raw_json.strip():
        return {}
    entries = json.loads(raw_json)
    mapping: dict[str, str] = {}
    for entry in entries:
        if iface and entry.get("dev") not in (None, iface):
            continue
        state = {s.upper() for s in (entry.get("state") or [])}
        if state & {"FAILED", "INCOMPLETE"}:
            continue
        mac = entry.get("lladdr")
        dst = entry.get("dst")
        if isinstance(mac, str) and isinstance(dst, str) and _is_valid_ipv4(dst):
            mapping[_normalize_mac(mac)] = dst.strip()
    return mapping


def parse_proc_net_arp(text: str, iface: str | None = None) -> dict[str, str]:
    """Fallback parser for `/proc/net/arp` lines."""
    mapping: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 6:
            continue
        ip_addr, _hw_type, flags, mac, _mask, dev = parts[:6]
        if flags == "0x0":
            continue
        if iface and dev != iface:
            continue
        if _is_valid_ipv4(ip_addr) and len(mac) == 17:
            mapping[_normalize_mac(mac)] = ip_addr
    return mapping


def classify_linux_iface(name: str) -> UplinkKind:
    """Classify a Linux network interface name into an UplinkKind."""
    n = name.lower()
    if n.startswith(("wwan", "rmnet", "cdc", "ppp", "modem")):
        return UplinkKind.CELLULAR
    if n.startswith(("usb", "rndis", "enx")):
        return UplinkKind.USB_TETHER
    if n.startswith(("wlan", "wl")):
        return UplinkKind.WIFI
    if n.startswith(("eth", "enp", "eno", "ens", "end")):
        return UplinkKind.ETHERNET
    return UplinkKind.OTHER


def parse_ip_route_json(raw_json: str, excluded_ifaces: set[str] | None = None) -> list[UplinkCandidate]:
    """Parse `ip -j -4 route show default` output into UplinkCandidate list."""
    if not raw_json.strip():
        return []
    excluded = set(excluded_ifaces or ())
    routes = json.loads(raw_json)
    seen: set[str] = set()
    candidates: list[UplinkCandidate] = []
    for route in routes:
        dev = str(route.get("dev") or "").strip()
        gw = str(route.get("gateway") or "").strip()
        if not dev or dev in excluded or dev in seen:
            continue
        if dev.startswith(_EXCLUDED_UPLINK_PREFIXES):
            continue
        if not _is_valid_ipv4(gw):
            continue
        seen.add(dev)
        metric = int(route.get("metric") or 100)
        candidates.append(
            UplinkCandidate(
                name=dev,
                kind=classify_linux_iface(dev),
                gateway_ip=gw,
                metric=metric,
                active=True,
            )
        )
    return candidates


class LinuxApProvider(HotspotProvider):
    """Discover associated ESP32 clients on a Linux hostapd AP interface."""

    def __init__(
        self,
        ap_iface: str = "wlan0",
        ap_ip: str = "192.168.137.1",
        cmd_runner: CommandRunner | None = None,
    ) -> None:
        self.ap_iface = ap_iface
        self._ap_ip = ap_ip
        self._run = cmd_runner or _default_cmd_runner

    def ap_interface_ip(self) -> str:
        return self._ap_ip

    def list_associated_peers(self) -> list[StationPeer]:
        iw_out = self._run(["iw", "dev", self.ap_iface, "station", "dump"])
        associated_macs = parse_iw_station_dump(iw_out)
        if not associated_macs:
            return []
        neigh_out = self._run(["ip", "-j", "neigh", "show", "dev", self.ap_iface])
        mac_to_ip = parse_ip_neigh_json(neigh_out, iface=self.ap_iface)
        peers: list[StationPeer] = []
        for mac in sorted(associated_macs):
            remote_ip = mac_to_ip.get(mac)
            if remote_ip:
                peers.append(StationPeer(id=mac, local_ip=self._ap_ip, remote_ip=remote_ip))
        return peers


class LinuxFileVault(CredentialVault):
    """Store gateway credentials as a 0600 JSON config file on Linux edge boards."""

    def __init__(self, path: str | Path = "/etc/zhishao-gateway/gateway.json") -> None:
        self.path = Path(path)

    def load(self) -> GatewayConfig | None:
        if not self.path.exists():
            return None
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        cfg = GatewayConfig(
            token=str(raw.get("token") or ""),
            server=str(raw.get("server") or "https://123.249.30.2/api/v1/edge/"),
            gateway=str(raw.get("gateway") or ""),
            site=str(raw.get("site") or ""),
            bind_address=str(raw.get("bind_address") or "0.0.0.0:1883"),
            data_dir=str(raw.get("data_dir") or "/var/lib/zhishao-gateway"),
        )
        cfg.validate()
        return cfg

    def save(self, cfg: GatewayConfig) -> None:
        cfg.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "token": cfg.token.strip(),
            "server": cfg.server,
            "gateway": cfg.gateway,
            "site": cfg.site,
            "bind_address": cfg.bind_address,
            "data_dir": cfg.data_dir or "/var/lib/zhishao-gateway",
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        tmp.replace(self.path)
        if os.name == "posix":
            os.chmod(self.path, 0o600)

    def validate_security(self) -> tuple[bool, str]:
        if not self.path.exists():
            return False, f"Config file not found: {self.path}"
        if os.name != "posix":
            return True, f"Config file exists (POSIX 0600 enforced on Linux target): {self.path}"
        mode = stat.S_IMODE(self.path.stat().st_mode)
        if mode & 0o077:
            return False, f"Insecure permissions {oct(mode)} on {self.path}; expected 0600"
        return True, f"0600 permissions verified on {self.path}"


class LinuxUplinkSelector(UplinkSelector):
    """Discover and rank Linux IPv4 uplinks via `ip -j -4 route show default`."""

    def __init__(
        self,
        excluded_ifaces: tuple[str, ...] = ("wlan0",),
        cooldown_seconds: float = 30.0,
        cmd_runner: CommandRunner | None = None,
    ) -> None:
        super().__init__(cooldown_seconds=cooldown_seconds)
        self.excluded_ifaces = set(excluded_ifaces)
        self._run = cmd_runner or _default_cmd_runner

    def discover_candidates(self) -> list[UplinkCandidate]:
        raw = self._run(["ip", "-j", "-4", "route", "show", "default"])
        return parse_ip_route_json(raw, excluded_ifaces=self.excluded_ifaces)


class LinuxEdgeGatewayAdapter(GatewayHostAdapter):
    """Host adapter for domestic Linux edge boards running hostapd + systemd."""

    def __init__(
        self,
        profile: PlatformProfile = ROCKCHIP_EDGE_PROFILE,
        ap_iface: str = "wlan0",
        ap_ip: str = "192.168.137.1",
        config_path: str | Path = "/etc/zhishao-gateway/gateway.json",
        cmd_runner: CommandRunner | None = None,
    ) -> None:
        self.profile = profile
        self.hotspot = LinuxApProvider(ap_iface=ap_iface, ap_ip=ap_ip, cmd_runner=cmd_runner)
        self.vault = LinuxFileVault(path=config_path)
        self.uplink = LinuxUplinkSelector(excluded_ifaces=(ap_iface,), cmd_runner=cmd_runner)

    def core_launch_spec(self, cfg: GatewayConfig) -> dict[str, Any]:
        cfg.validate()
        return {
            "mode": "linux-edge-headless",
            "profile_id": self.profile.profile_id,
            "systemd_unit": "mini-pc-gateway/multi-platform/linux-edge/zhishao-gateway.service",
            "hostapd_template": "mini-pc-gateway/multi-platform/linux-edge/hostapd-24g.conf.example",
            "dnsmasq_template": "mini-pc-gateway/multi-platform/linux-edge/dnsmasq-ap.conf.example",
            "mqtt_listen": f"{self.hotspot.ap_interface_ip()}:1883",
            "cloud_server": cfg.server,
            "gateway_id": cfg.gateway,
            "site_id": cfg.site,
            "config_path": self.vault.path.as_posix(),
        }
