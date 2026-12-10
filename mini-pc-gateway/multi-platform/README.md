# 多设备现场网关适配框架（`mini-pc-gateway/multi-platform`）

本目录落实 [ADR-0001：去 Atlas 默认网关绑定，建立多设备现场网关适配架构](../../docs/decisions/ADR-0001-multi-device-gateway-architecture.md)，使「智哨防灾」的现场采集网关能够以**统一协议核心 + 可插拔宿主适配器**的方式支持多种网关硬件：

- **Windows 10/11 x64 小主机**（当前实验室主用现场网关，已实机运行 3.0/3.1）
- **macOS 主机**（Apple Silicon / Intel 通用，已发布 3.0.1）
- **国产 Linux 边缘计算板**（Rockchip RK3568/RK3588、地瓜 RDK X5、龙芯 LoongArch / RISC-V、通用 ARM64/x86_64 Linux 宿主，已完成软件框架与离线单测）
- **华为 Atlas 200I DK A2**：保留完整历史代码（`deploy/board/`、`platform_backend/`），正式定位为**可选昇腾算力 / 历史兼容参考节点**，不再作为项目默认现场网关

---

## 一、整体架构

```mermaid
flowchart LR
    N["NODE-01 采集节点 (ESP32-S3)<br/>MQTT over 2.4GHz AP + zhifang.telemetry.v2"]

    subgraph GW["多设备现场网关（统一核心协议 + 可插拔宿主层）"]
        H["宿主适配层 (gateway_framework)<br/>• Windows: WinRT Hotspot + DPAPI + IP_UNICAST_IF<br/>• macOS: Internet Sharing + Keychain<br/>• 国产 Linux 边缘板: hostapd/iw + 0600 文件 + ip-route"]
        C["共享网关核心契约 (mini-pc-gateway/windows)<br/>• 8 位机器码审批 & bbolt 持久化队列<br/>• 多上行冷却切换 & 蜂鸣器云端按次消音"]
        H <-->|"JSON-lines (Action/Key/Code/Peers & Snapshot)"| C
    end

    CL["华为云网关接入 (/api/v1/edge/*)"]
    AT["Atlas 200I DK A2 (可选算力 / 历史保留)<br/>deploy/board/ + platform_backend/"]

    N -->|TCP 1883| C
    C -->|HTTPS Bearer zfg_...| CL
    N -. 历史/可选局域网算力 .- AT
```

---

## 二、支持的网关宿主矩阵

| `profile_id` | 宿主设备类型 | 架构 | 定位与验证状态 | 实现入口 |
| --- | --- | --- | --- | --- |
| `windows-x64` | Windows 10/11 x64 小主机 | `amd64` | **主用现场网关**（已实测热点与云端密钥） | `mini-pc-gateway/hotspot/` + `windows/` |
| `macos-universal` | macOS（Apple Silicon / Intel） | `arm64`, `x86_64` | **现役现场网关**（已发布 3.0.1 客户端） | `mini-pc-gateway/macos/` + `windows/mac_desktop.go` |
| `linux-rk3568-rk3588` | 国产 Rockchip Linux 边缘板（鲁班猫/香橙派/泰山派等） | `arm64` | **框架就绪（`TODO_HARDWARE_TEST`）** | `adapters/linux_edge_adapter.py` + `linux-edge/` |
| `linux-rdk-x5` | 地瓜机器人 / 地平线 RDK X5 | `arm64` | **框架就绪（`TODO_HARDWARE_TEST`）** | `adapters/linux_edge_adapter.py` + `linux-edge/` |
| `linux-loongarch-generic` | 龙芯 LoongArch / RISC-V 工控边缘板 | `loong64`, `riscv64` | **框架就绪（`TODO_HARDWARE_TEST`）** | `adapters/linux_edge_adapter.py` + `linux-edge/` |
| `linux-generic-sbc` | 通用 Linux 边缘主机（飞腾派等） | `arm64`, `amd64` | **框架就绪（`TODO_HARDWARE_TEST`）** | `adapters/linux_edge_adapter.py` + `linux-edge/` |
| `atlas-200i-dk-a2` | 华为 Atlas 200I DK A2 | `arm64` | **可选算力 / 历史保留**（不再作默认网关） | `deploy/board/` + `platform_backend/` |

---

## 三、快速运行与验证

无任何第三方 Python 依赖（纯 Python 3.11+ 标准库）：

```bash
# 在仓库根目录执行
PYTHONPATH=mini-pc-gateway/multi-platform python -m gateway_framework.cli list
PYTHONPATH=mini-pc-gateway/multi-platform python -m gateway_framework.cli detect
PYTHONPATH=mini-pc-gateway/multi-platform python -m gateway_framework.cli check-protocol
PYTHONPATH=mini-pc-gateway/multi-platform python -m gateway_framework.cli render-linux-config --profile linux-rk3568-rk3588

# 运行单元测试
python -m unittest discover -s mini-pc-gateway/multi-platform/tests -v
```

---

## 四、如何新增一款国产边缘板支持

1. **检查硬件能力**：确认目标板支持 `nl80211` 2.4 GHz AP 模式（`hostapd`）、标准 `iproute2`（`ip -j neigh` / `ip -j -4 route`）以及 Go 目标架构（`arm64` / `loong64` / `riscv64` / `amd64`）。
2. **注册 `PlatformProfile`**：在 `gateway_framework/adapters/linux_edge_adapter.py` 与 `gateway_framework/registry.py` 中添加板卡描述及 `detect_host_profile` 识别规则（如果该板有定制 Wi-Fi 驱动或专有热点工具，只需继承 `HotspotProvider` 覆写 `list_associated_peers`）。
3. **补充模板与实板验收**：参考 `linux-edge/` 中的 `hostapd-24g.conf.example`、`dnsmasq-ap.conf.example`、`zhishao-gateway.service` 和 `build-linux-core.sh`，在目标板上完成射频、配对、多上行切换与入云实测后更新 `verified_on_hardware`。

---

## 五、诚实边界声明

- 本目录新增的多设备宿主抽象、Linux AP 终端发现解析器（`iw` + `ip -j neigh`）、`0600` 凭据库、多上行冷却选择器以及控制协议序列化，已通过**离线单元测试与模拟输出校验**；
- 国产 Linux 边缘板上的**实际无线驱动兼容性、2.4 GHz 热点并发稳定性、多网卡出口实测以及 Go `linux-field` 命令行入口的实板联调**仍标记为 `TODO_HARDWARE_TEST`，不在本轮声称已完成真机验收。
