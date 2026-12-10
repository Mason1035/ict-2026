"""Multi-device field gateway host adapter framework."""

from .interfaces import (
    CredentialVault,
    GatewayHostAdapter,
    HotspotProvider,
    UplinkSelector,
)
from .models import (
    ControlCommand,
    GatewayConfig,
    GatewayRole,
    GatewaySnapshot,
    PlatformProfile,
    StationPeer,
    UplinkCandidate,
    UplinkKind,
)
from .registry import create_adapter, detect_host_profile, get_profile, list_profiles

__all__ = [
    "ControlCommand",
    "CredentialVault",
    "GatewayConfig",
    "GatewayHostAdapter",
    "GatewayRole",
    "GatewaySnapshot",
    "HotspotProvider",
    "PlatformProfile",
    "StationPeer",
    "UplinkCandidate",
    "UplinkKind",
    "UplinkSelector",
    "create_adapter",
    "detect_host_profile",
    "get_profile",
    "list_profiles",
]
