"""Registry and host auto-detection for multi-device field gateways."""

from __future__ import annotations

import platform

from .adapters import (
    ATLAS_LEGACY_PROFILE,
    GENERIC_LINUX_PROFILE,
    LOONGARCH_EDGE_PROFILE,
    MACOS_UNIVERSAL_PROFILE,
    RDK_X5_PROFILE,
    ROCKCHIP_EDGE_PROFILE,
    WINDOWS_X64_PROFILE,
    AtlasLegacyAdapter,
    LinuxEdgeGatewayAdapter,
    MacOsGatewayAdapter,
    WindowsMiniPcAdapter,
)
from .interfaces import GatewayHostAdapter
from .models import PlatformProfile

_PROFILES: dict[str, PlatformProfile] = {
    p.profile_id: p
    for p in (
        WINDOWS_X64_PROFILE,
        MACOS_UNIVERSAL_PROFILE,
        ROCKCHIP_EDGE_PROFILE,
        RDK_X5_PROFILE,
        LOONGARCH_EDGE_PROFILE,
        GENERIC_LINUX_PROFILE,
        ATLAS_LEGACY_PROFILE,
    )
}


def list_profiles() -> list[PlatformProfile]:
    """Return all registered gateway host profiles in display order."""
    return list(_PROFILES.values())


def get_profile(profile_id: str) -> PlatformProfile:
    """Lookup a platform profile by ID."""
    if profile_id not in _PROFILES:
        raise KeyError(f"Unknown gateway profile: {profile_id!r}")
    return _PROFILES[profile_id]


def create_adapter(profile_id: str, **kwargs) -> GatewayHostAdapter:
    """Instantiate the host adapter for a registered profile_id."""
    profile = get_profile(profile_id)
    if profile_id == WINDOWS_X64_PROFILE.profile_id:
        return WindowsMiniPcAdapter(**kwargs)
    if profile_id == MACOS_UNIVERSAL_PROFILE.profile_id:
        return MacOsGatewayAdapter(**kwargs)
    if profile_id == ATLAS_LEGACY_PROFILE.profile_id:
        return AtlasLegacyAdapter()
    return LinuxEdgeGatewayAdapter(profile=profile, **kwargs)


def detect_host_profile(
    system: str | None = None,
    machine: str | None = None,
    board_hint: str = "",
) -> PlatformProfile:
    """
    Detect the recommended field gateway profile for the current host.
    Atlas 200I DK A2 is never returned as the default field gateway.
    """
    sys_name = (system or platform.system()).strip().lower()
    arch = (machine or platform.machine()).strip().lower()
    hint = board_hint.strip().lower()

    if sys_name == "windows":
        return WINDOWS_X64_PROFILE
    if sys_name == "darwin":
        return MACOS_UNIVERSAL_PROFILE
    if "rdk" in hint or "horizon" in hint or "x5" in hint:
        return RDK_X5_PROFILE
    if "rk35" in hint or "rockchip" in hint or "lubancat" in hint or "orangepi" in hint:
        return ROCKCHIP_EDGE_PROFILE
    if any(k in arch for k in ("loong", "riscv")):
        return LOONGARCH_EDGE_PROFILE
    return GENERIC_LINUX_PROFILE
