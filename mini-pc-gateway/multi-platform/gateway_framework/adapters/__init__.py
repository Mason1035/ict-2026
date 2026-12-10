"""Host adapters for Windows, macOS, domestic Linux edge boards, and legacy Atlas."""

from .atlas_legacy_adapter import ATLAS_LEGACY_PROFILE, AtlasLegacyAdapter
from .linux_edge_adapter import (
    GENERIC_LINUX_PROFILE,
    LOONGARCH_EDGE_PROFILE,
    RDK_X5_PROFILE,
    ROCKCHIP_EDGE_PROFILE,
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
from .macos_adapter import MACOS_UNIVERSAL_PROFILE, MacOsGatewayAdapter
from .windows_adapter import WINDOWS_X64_PROFILE, WindowsMiniPcAdapter

__all__ = [
    "ATLAS_LEGACY_PROFILE",
    "AtlasLegacyAdapter",
    "GENERIC_LINUX_PROFILE",
    "LOONGARCH_EDGE_PROFILE",
    "LinuxApProvider",
    "LinuxEdgeGatewayAdapter",
    "LinuxFileVault",
    "LinuxUplinkSelector",
    "MACOS_UNIVERSAL_PROFILE",
    "MacOsGatewayAdapter",
    "RDK_X5_PROFILE",
    "ROCKCHIP_EDGE_PROFILE",
    "WINDOWS_X64_PROFILE",
    "WindowsMiniPcAdapter",
    "classify_linux_iface",
    "parse_ip_neigh_json",
    "parse_ip_route_json",
    "parse_iw_station_dump",
    "parse_proc_net_arp",
]
