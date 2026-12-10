"""Abstract interfaces for pluggable gateway host adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .models import (
    EIGHT_DIGIT_CODE_RE,
    ControlCommand,
    GatewayConfig,
    PlatformProfile,
    StationPeer,
    UplinkCandidate,
)


class HotspotProvider(ABC):
    """Host-specific 2.4 GHz AP and wireless peer discovery backend."""

    @abstractmethod
    def ap_interface_ip(self) -> str:
        """Return the IPv4 address bound to the local 2.4 GHz AP interface."""

    @abstractmethod
    def list_associated_peers(self) -> list[StationPeer]:
        """Return active wireless clients as StationPeer(id, local_ip, remote_ip)."""

    def ap_diagnostics(self) -> dict[str, Any]:
        """Return non-secret AP diagnostics for health reporting."""
        return {"ap_ip": self.ap_interface_ip(), "peer_count": len(self.list_associated_peers())}


class CredentialVault(ABC):
    """Host-specific protected storage for gateway Token and site binding."""

    @abstractmethod
    def load(self) -> GatewayConfig | None:
        """Load stored configuration, or return None if unconfigured."""

    @abstractmethod
    def save(self, cfg: GatewayConfig) -> None:
        """Persist validated configuration securely."""

    @abstractmethod
    def validate_security(self) -> tuple[bool, str]:
        """Check OS-level protection status for stored credentials."""


class UplinkSelector(ABC):
    """Host-specific uplink discovery and cooldown failover selector."""

    def __init__(self, cooldown_seconds: float = 30.0) -> None:
        if cooldown_seconds <= 0:
            raise ValueError("cooldown_seconds must be positive")
        self.cooldown_seconds = float(cooldown_seconds)
        self._retry_after: dict[str, float] = {}

    @abstractmethod
    def discover_candidates(self) -> list[UplinkCandidate]:
        """Discover active uplink candidates excluding loopback and AP interfaces."""

    def mark_failed(self, iface_name: str, now: float | None = None) -> None:
        """Place a failed uplink interface into cooldown."""
        import time

        ts = time.monotonic() if now is None else float(now)
        self._retry_after[iface_name] = ts + self.cooldown_seconds

    def select_ordered(self, now: float | None = None) -> list[UplinkCandidate]:
        """Return non-cooling active candidates ordered by priority, metric, and name."""
        import time

        ts = time.monotonic() if now is None else float(now)
        eligible = [
            c
            for c in self.discover_candidates()
            if c.active and ts >= self._retry_after.get(c.name, 0.0)
        ]
        return sorted(eligible, key=lambda c: c.priority_rank)


class GatewayHostAdapter(ABC):
    """Unified host adapter bridging a target OS/board to the shared gateway core."""

    profile: PlatformProfile
    hotspot: HotspotProvider
    vault: CredentialVault
    uplink: UplinkSelector

    def build_peer_sync_command(self) -> ControlCommand:
        """Build a 'peers' command synchronizing associated hotspot clients."""
        return ControlCommand(action="peers", peers=tuple(self.hotspot.list_associated_peers()))

    def build_approve_command(self, device_key: str, machine_code: str) -> ControlCommand:
        """Build an 'approve' command after checking 8-digit machine code syntax."""
        if not device_key:
            raise ValueError("device_key is required")
        if not EIGHT_DIGIT_CODE_RE.match(machine_code):
            raise ValueError("machine_code must be an 8-digit string")
        return ControlCommand(action="approve", key=device_key, code=machine_code)

    def build_revoke_command(self, device_key: str) -> ControlCommand:
        """Build a 'revoke' command to block a paired board."""
        if not device_key:
            raise ValueError("device_key is required")
        return ControlCommand(action="revoke", key=device_key)

    @abstractmethod
    def core_launch_spec(self, cfg: GatewayConfig) -> dict[str, Any]:
        """Describe how this host launches or connects to the shared gateway core."""

    def health_summary(self) -> dict[str, Any]:
        """Return unified diagnostic summary without leaking secrets."""
        vault_ok, vault_msg = self.vault.validate_security()
        ordered = self.uplink.select_ordered()
        return {
            "profile_id": self.profile.profile_id,
            "role": self.profile.role.value,
            "verified_on_hardware": self.profile.verified_on_hardware,
            "ap": self.hotspot.ap_diagnostics(),
            "vault_ok": vault_ok,
            "vault_detail": vault_msg,
            "uplinks": [c.name for c in ordered],
        }
