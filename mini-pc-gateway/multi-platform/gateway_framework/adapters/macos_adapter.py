"""macOS host adapter wrapping mini-pc-gateway/macos + windows/mac_desktop.go."""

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

MACOS_UNIVERSAL_PROFILE = PlatformProfile(
    profile_id="macos-universal",
    display_name="macOS 现场网关（Apple Silicon / Intel）",
    os_family="darwin",
    architectures=("arm64", "x86_64"),
    soc_examples=("Apple M-series Mac mini", "Intel Mac"),
    role=GatewayRole.ACTIVE_FIELD_GATEWAY,
    ap_backend="macOS 互联网共享 bridge100+ (mini-pc-gateway/macos/Network.swift)",
    vault_backend="macOS Keychain (mini-pc-gateway/macos/Vault.swift)",
    uplink_backend="macOS 系统默认路由 (mac_desktop.go)",
    verified_on_hardware=True,
    notes="已发布 macOS 3.0.1 通用客户端；通过 stdin 管道向共享 Go 核心传入 bridge 接口与 Token。",
)


class MacOsHotspotStub(HotspotProvider):
    """Describes macOS Internet Sharing bridge100+ discovery."""

    def __init__(self, bridge_ip: str = "192.168.2.1") -> None:
        self._bridge_ip = bridge_ip

    def ap_interface_ip(self) -> str:
        return self._bridge_ip

    def list_associated_peers(self) -> list[StationPeer]:
        return []


class MacOsKeychainDescriptor(CredentialVault):
    """Descriptor pointing to Keychain storage in Vault.swift."""

    def load(self) -> GatewayConfig | None:
        return None

    def save(self, cfg: GatewayConfig) -> None:
        raise NotImplementedError("macOS Keychain storage is executed by the SwiftUI host app")

    def validate_security(self) -> tuple[bool, str]:
        return True, "Handled natively via macOS Keychain (mini-pc-gateway/macos/Vault.swift)"


class MacOsUplinkDescriptor(UplinkSelector):
    """Descriptor for macOS system-routed uplink."""

    def discover_candidates(self) -> list[UplinkCandidate]:
        return [UplinkCandidate(name="macos-system-route", kind=UplinkKind.OTHER, gateway_ip="auto", metric=10)]


class MacOsGatewayAdapter(GatewayHostAdapter):
    """Adapter record and launch specification for macOS hosts."""

    def __init__(self, bridge_ip: str = "192.168.2.1") -> None:
        self.profile = MACOS_UNIVERSAL_PROFILE
        self.hotspot = MacOsHotspotStub(bridge_ip=bridge_ip)
        self.vault = MacOsKeychainDescriptor()
        self.uplink = MacOsUplinkDescriptor()

    def core_launch_spec(self, cfg: GatewayConfig) -> dict[str, Any]:
        cfg.validate()
        return {
            "mode": "mac-field",
            "gui_entrypoint": "mini-pc-gateway/macos/App.swift",
            "core_command": "ZhishaoGateway mac-field",
            "core_source": "mini-pc-gateway/windows/mac_desktop.go",
            "mqtt_listen": f"{self.hotspot.ap_interface_ip()}:1883",
            "cloud_server": cfg.server,
            "gateway_id": cfg.gateway,
            "site_id": cfg.site,
        }
