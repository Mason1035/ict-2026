# ADR-0001：去 Atlas 默认网关绑定，建立多设备现场网关适配架构

- **状态**：已采纳（软件架构框架与实验室基线生效；国产边缘板硬件实机验收待后续执行）
- **日期**：2026-12-10
- **关联模块**：`mini-pc-gateway/`、`mini-pc-gateway/multi-platform/`、`deploy/board/`、`platform_backend/`

---

## 一、背景

项目早期围绕华为 **Atlas 200I DK A2**（Ascend 310B4 / CANN 7.0.RC1）完成了本地 FastAPI 平台、`pyACL` 离线模型推理以及 `NODE-01` 局域网 MQTT 直连入库验证。

随着项目推进至实验室竞赛验证与面向多场景复制阶段，团队明确了新的现场部署路线：
1. **不再以 Atlas 200I DK A2 作为项目的默认现场采集网关**；
2. 需要让同一套现场采集与云端接入链路（`zhifang.telemetry.v2`、八位机器码设备审批、断网持久化队列、多上行切换、云端蜂鸣器按次消音）能够灵活部署到多种宿主设备上，包括：
   - **Windows 10/11 x64 小主机**（当前实验室主用现场网关）
   - **macOS 主机**（支持 2.4 GHz 互联网共享与网关 Token 绑定）
   - **国产 Linux 边缘计算开发板**（如瑞芯微 RK3568 / RK3588、地平线/地瓜 RDK X5、龙芯 LoongArch / RISC-V 工控板等通用 ARM64 / Loong64 / x86_64 Linux 宿主）

同时，仓库中已沉淀的 Atlas 部署脚本、平台后端和 NPU 实验记录具有完整的工程证据价值，不应粗暴删除。

---

## 二、决策

1. **采用「协议无关共享核心 + 可插拔宿主适配器」的多设备网关架构**：
   - 在 [`mini-pc-gateway/multi-platform/`](../../mini-pc-gateway/multi-platform/README.md) 建立统一的多设备网关适配框架，抽象出 4 项跨平台宿主接口：
     - `HotspotProvider`：2.4 GHz 热点启用与关联无线终端（MAC ↔ IPv4）发现；
     - `CredentialVault`：本地网关 Token 与站点配置的受保护存储；
     - `UplinkSelector`：多物理出口发现、优先级排序（有线 > Wi-Fi > 蜂窝 / USB 共享 > 其他）与 30 秒冷却故障切换；
     - `GatewayHostAdapter`：与 Go 共享网关核心（`mini-pc-gateway/windows/`）兼容的 JSON-lines 控制协议桥接（`Action` / `Key` / `Code` / `Peers` 与状态 `Snapshot`）。
2. **保留全部存量 Atlas 代码并重新定位**：
   - 完整保留 `deploy/board/`、`platform_backend/`、`experiments/atlas_public_sensor_v1/` 及历史实测记录不删除；
   - 在多设备网关注册表中将 `atlas-200i-dk-a2` 明确标记为 `legacy_optional_compute`（**可选昇腾边缘算力 / 历史兼容参考节点**），不再作为默认现场网关或主机检测默认返回值。
3. **保持端侧与云端协议零分支**：
   - `NODE-01` 固件（`0.3.0-field-pairing` 及后续版本）只需通过 DHCP 默认网关（或 DHCP 服务器地址）连接宿主的 TCP `1883`，无需区分网关是 Windows、macOS 还是国产 Linux 边缘板；
   - 云端网关接入接口（`/api/v1/edge/*`）保持统一 Bearer 密钥与站点分区契约不变。

---

## 三、原因

- **降低单硬件耦合与采购成本**：实验室与比赛现场常以轻量小主机或国产低功耗 Linux 边缘板作为现场汇聚节点，不必强绑定昇腾开发板充当 Wi-Fi/MQTT 网关。
- **最大化复用已验证的 Go 网关核心**：`mini-pc-gateway/windows/` 中的 bbolt 持久化队列、设备审批、断网补传、云端蜂鸣器消音与上行池（`uplink.Pool`）已具备非 Windows 构建桩（`route_other.go`、`seal_other.go`、`mac_desktop.go`），只需补充各宿主的网络与凭据适配层即可跨平台扩展。
- **保护团队历史工作与契约边界**：保留 Atlas 侧 `pyACL` 与后端成果，使未来需要纯本地边缘视觉/NPU 推理时仍可作为可选算力节点挂接，同时不破坏 `00_TEAM_SHARED_CONTRACT.pdf` 的既有分工边界。

---

## 四、影响与诚实边界

- **Windows / macOS**：继续沿用现有已验证方案（`hotspot/` + `windows/` 3.1.0、`macos/` + `mac-field`），多设备框架对其提供统一注册描述与接口对齐。
- **国产 Linux 边缘板**：本次已完成抽象框架、`iw`/`ip -j neigh`/`ip -j route` 解析器、`0600` 凭据库、systemd/hostapd/dnsmasq 模板与交叉编译指南的软件实现及单元测试；**实体国产边缘板上的 Wi-Fi 射频热点、驱动兼容性、多上行实测及 Go `linux-field` 入口编译验收标记为 `TODO_HARDWARE_TEST`**。
- **Atlas 代码**：全部保留原位，不改写或删除既有脚本与测试。

---

## 五、证据与关联

- 多设备网关框架与测试：[mini-pc-gateway/multi-platform/README.md](../../mini-pc-gateway/multi-platform/README.md)
- 现场网关总览：[mini-pc-gateway/README.md](../../mini-pc-gateway/README.md)
- Atlas 历史边缘部署基线：[deploy/board/start-platform.sh](../../deploy/board/start-platform.sh)
- 团队最高事实源：[00_TEAM_SHARED_CONTRACT.pdf](../../00_TEAM_SHARED_CONTRACT.pdf)
