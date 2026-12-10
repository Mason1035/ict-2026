"""Core data models for the multi-device field gateway framework."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
EIGHT_DIGIT_CODE_RE = re.compile(r"^\d{8}$")


class GatewayRole(str, Enum):
    """Deployment posture of a host platform profile."""

    ACTIVE_FIELD_GATEWAY = "active_field_gateway"
    FRAMEWORK_READY = "framework_ready"
    LEGACY_OPTIONAL_COMPUTE = "legacy_optional_compute"


class UplinkKind(str, Enum):
    """Supported terrestrial and backup uplink interface categories."""

    ETHERNET = "ethernet"
    WIFI = "wifi"
    CELLULAR = "cellular"
    USB_TETHER = "usb_tether"
    OTHER = "other"
    SATELLITE = "satellite"


UPLINK_PRIORITY: dict[UplinkKind, int] = {
    UplinkKind.ETHERNET: 0,
    UplinkKind.WIFI: 1,
    UplinkKind.CELLULAR: 2,
    UplinkKind.USB_TETHER: 2,
    UplinkKind.OTHER: 3,
    UplinkKind.SATELLITE: 4,
}


@dataclass(frozen=True)
class PlatformProfile:
    """Descriptor for a supported gateway host class."""

    profile_id: str
    display_name: str
    os_family: str
    architectures: tuple[str, ...]
    soc_examples: tuple[str, ...]
    role: GatewayRole
    ap_backend: str
    vault_backend: str
    uplink_backend: str
    verified_on_hardware: bool
    notes: str = ""


@dataclass
class GatewayConfig:
    """Gateway identity and cloud relay configuration."""

    token: str
    server: str = "https://123.249.30.2/api/v1/edge/"
    gateway: str = ""
    site: str = ""
    bind_address: str = "0.0.0.0:1883"
    data_dir: str = ""

    def validate(self) -> None:
        token = self.token.strip()
        if not token or (not token.startswith("zfg_") and len(token) < 32):
            raise ValueError("Gateway token must start with 'zfg_' or be at least 32 chars.")
        if self.gateway and not SEGMENT_RE.match(self.gateway):
            raise ValueError(f"Invalid gateway identifier: {self.gateway!r}")
        if self.site and not SEGMENT_RE.match(self.site):
            raise ValueError(f"Invalid site identifier: {self.site!r}")


@dataclass(frozen=True)
class StationPeer:
    """Wireless peer bound to both hotspot local IP and client remote IP."""

    id: str
    local_ip: str
    remote_ip: str

    def to_core_dict(self) -> dict[str, str]:
        """Match mini-pc-gateway/windows/devices.go:peer JSON field names."""
        return {"ID": self.id, "Local": self.local_ip, "Remote": self.remote_ip}


@dataclass(frozen=True)
class UplinkCandidate:
    """Candidate IPv4 uplink interface discovered on the host."""

    name: str
    kind: UplinkKind
    gateway_ip: str
    metric: int = 100
    active: bool = True

    @property
    def priority_rank(self) -> tuple[int, int, str]:
        return (UPLINK_PRIORITY.get(self.kind, 99), self.metric, self.name)


@dataclass(frozen=True)
class ControlCommand:
    """Host-to-core JSON-lines command compatible with devices.go:controlCommand."""

    action: str
    key: str = ""
    code: str = ""
    peers: tuple[StationPeer, ...] = ()

    def to_core_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "Action": self.action,
            "Key": self.key,
            "Code": self.code,
            "Peers": [p.to_core_dict() for p in self.peers],
        }
        return payload

    def to_json_line(self) -> str:
        return json.dumps(self.to_core_dict(), ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class GatewaySnapshot:
    """Core-to-host status snapshot compatible with devices.go:snapshot."""

    devices: tuple[dict[str, Any], ...] = ()
    routes: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending: int = 0
    uploaded: int = 0
    rejected: int = 0

    @classmethod
    def from_json_line(cls, line: str) -> "GatewaySnapshot":
        raw = json.loads(line)
        return cls(
            devices=tuple(raw.get("Devices") or ()),
            routes=dict(raw.get("Routes") or {}),
            pending=int(raw.get("Pending") or 0),
            uploaded=int(raw.get("Uploaded") or 0),
            rejected=int(raw.get("Rejected") or 0),
        )
