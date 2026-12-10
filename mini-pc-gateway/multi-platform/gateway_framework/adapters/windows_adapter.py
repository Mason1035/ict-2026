"""Windows x64 mini-PC host adapter wrapping mini-pc-gateway/hotspot + windows."""

from __future__ import annotations

from typing import Any

from ..interfaces import CredentialVault, GatewayHostAdapter, HotspotProvider, UplinkSelector
from ..models import (
    GatewayConfig,
    GatewayRole,
    PlatformProfile,
    StationPeer,
    UplinkCandidate,
    UplinkKind,
)

WINDOWS_X64_PROFILE = PlatformProfile(
    profile_id="windows-x64",
    display_name="Windows 10/11 x64 小主机现场网关（3.1）",
    os_family="windows",
    architectures=("amd64",),
    soc_examples=("Intel N100 / N95 / Core Mini-PC", "AMD Ryzen Mini-PC"),
    role=GatewayRole.ACTIVE_FIELD_GATEWAY,
    ap_backend="WinRT Wi-Fi Direct / 移动热点 2.4 GHz (mini-pc-gateway/hotspot/Program.cs)",
    vault_backend="Windows DPAPI ProtectedData (seal_windows.go)",
    uplink_backend="GetAdaptersAddresses + IP_UNICAST_IF (windows/uplink/path_windows.go)",
    verified_on_hardware=True,
    notes="当前实验室主用现场网关：支持 2.4 GHz 热点、8 位机器码审批、多网卡切换与云端蜂鸣器消音。",
)


class WindowsHotspotStub(HotspotProvider):
    """Describes the .NET WinRT hotspot front-end hosted in Program.cs."""

    def __init__(self, ap_ip: str = "192.168.137.1") -> None:
        self._ap_ip = ap_ip

    def ap_interface_ip(self) -> str:
        return self._ap_ip

    def list_associated_peers(self) -> list[StationPeer]:
        return []


class WindowsDpapiVaultDescriptor(CredentialVault):
    """Descriptor pointing to DPAPI sealing implemented in seal_windows.go."""

    def load(self) -> GatewayConfig | None:
        return None

    def save(self, cfg: GatewayConfig) -> None:
        raise NotImplementedError("Windows DPAPI sealing is executed by ZhishaoGateway.exe")

    def validate_security(self) -> tuple[bool, str]:
        return True, "Handled natively via Windows DPAPI (%LOCALAPPDATA%\\ZhishaoEdge\\gateway.config)"


class WindowsUplinkDescriptor(UplinkSelector):
    """Descriptor for the native Winsock IP_UNICAST_IF uplink selector."""

    def discover_candidates(self) -> list[UplinkCandidate]:
        return [UplinkCandidate(name="windows-auto-uplink", kind=UplinkKind.ETHERNET, gateway_ip="auto", metric=1)]


class WindowsMiniPcAdapter(GatewayHostAdapter):
    """Adapter record and launch specification for Windows x64 mini-PCs."""

    def __init__(self, ap_ip: str = "192.168.137.1") -> None:
        self.profile = WINDOWS_X64_PROFILE
        self.hotspot = WindowsHotspotStub(ap_ip=ap_ip)
        self.vault = WindowsDpapiVaultDescriptor()
        self.uplink = WindowsUplinkDescriptor()

    def core_launch_spec(self, cfg: GatewayConfig) -> dict[str, Any]:
        cfg.validate()
        return {
            "mode": "windows-desktop-field",
            "gui_entrypoint": "mini-pc-gateway/hotspot/FieldGateway.csproj",
            "core_binary": "ZhishaoGateway.exe field",
            "core_source": "mini-pc-gateway/windows/main.go",
            "mqtt_listen": cfg.bind_address,
            "cloud_server": cfg.server,
            "gateway_id": cfg.gateway,
            "site_id": cfg.site,
        }
