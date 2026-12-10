"""Legacy / optional Ascend compute adapter preserving existing Atlas 200I DK A2 work."""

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

ATLAS_LEGACY_PROFILE = PlatformProfile(
    profile_id="atlas-200i-dk-a2",
    display_name="华为 Atlas 200I DK A2（可选昇腾算力 / 历史参考节点）",
    os_family="linux",
    architectures=("arm64",),
    soc_examples=("Ascend 310B4 / CANN 7.0.RC1",),
    role=GatewayRole.LEGACY_OPTIONAL_COMPUTE,
    ap_backend="N/A（已不再作为默认现场 Wi-Fi 网关；历史使用独立路由器 + Mosquitto）",
    vault_backend="/etc/geohazard-platform.env (deploy/board/platform.env.example)",
    uplink_backend="eth0 有线局域网 / 回环服务",
    verified_on_hardware=True,
    notes="项目已去 Atlas 默认网关绑定；完整保留 deploy/board/ 与 pyACL 代码作为可选边缘推理算力参考。",
)


class _AtlasNoHotspot(HotspotProvider):
    def ap_interface_ip(self) -> str:
        return "127.0.0.1"

    def list_associated_peers(self) -> list[StationPeer]:
        return []


class _AtlasEnvVault(CredentialVault):
    def load(self) -> GatewayConfig | None:
        return None

    def save(self, cfg: GatewayConfig) -> None:
        raise NotImplementedError("Atlas platform service uses deploy/board/platform.env.example")

    def validate_security(self) -> tuple[bool, str]:
        return True, "Legacy reference only: see deploy/board/platform.env.example"


class _AtlasUplink(UplinkSelector):
    def discover_candidates(self) -> list[UplinkCandidate]:
        return [UplinkCandidate(name="eth0", kind=UplinkKind.ETHERNET, gateway_ip="lan", metric=100)]


class AtlasLegacyAdapter(GatewayHostAdapter):
    """Preserves Atlas 200I DK A2 metadata as optional Ascend NPU compute."""

    def __init__(self) -> None:
        self.profile = ATLAS_LEGACY_PROFILE
        self.hotspot = _AtlasNoHotspot()
        self.vault = _AtlasEnvVault()
        self.uplink = _AtlasUplink()

    def core_launch_spec(self, cfg: GatewayConfig) -> dict[str, Any]:
        return {
            "mode": "legacy-optional-ascend-compute",
            "default_field_gateway": False,
            "systemd_unit": "deploy/board/geohazard-platform.service",
            "start_script": "deploy/board/start-platform.sh",
            "backend_package": "platform_backend/src/geohazard_platform",
            "note": "Atlas 200I DK A2 保留为可选昇腾 NPU 算力节点，不作为项目默认现场网关。",
        }
