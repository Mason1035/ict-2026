# 2026-12-03 项目状态与证据边界（NODE-01 实机可靠性、Atlas 闭环与主线合入）

项目：**智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统**。最高依据为 [00_TEAM_SHARED_CONTRACT.pdf](../00_TEAM_SHARED_CONTRACT.pdf)（文档基线 1.0）；本文日期均为 **Asia/Taipei（UTC+8）**。

---

## 1. 本阶段核心实机与仓库进展（2026-12-01 至 2026-12-03）

| 模块 | 最新验证状态 | 关键证据与指标 | 边界 |
| --- | --- | --- | --- |
| `NODE-01` 固件采集与 SD 存储 | **实机长测通过**（`0.2.7-sandisk-1mhz-auditfix`） | SanDisk `SK64G` 1 MHz 离线 30 min 写入 `53.97 MB`、`96` 个 CSV 校验零错；`SD_SPI_DIAG` 全 `0` 失败；双 IMU `100.00 / 99.44 Hz`、`error=0`、`WDT=0` | 从 ROM 下载模式退出后需冷拔插 USB 5 秒复位 SD；日常软重启与 OTA 重启无需拔插 |
| `NODE-01 → Atlas` 实时遥测闭环 | **实机在线跑通** | `NODE-01-REAL-TEST` 连续写入 Atlas 独立实测库 `real_test.sqlite3`，累计 **`18,567` 条**，`quarantine=0`，`boot_id` 单调递增至 `43` | `REAL / TEST_ONLY` 通道；`PUBACK` 不构成授权清理 SD 的 durable receipt |
| 黑匣子（256 KiB Flash Core Dump） | **实机闭环通过**（`af2405b`） | `0x420000` 256 KiB 分区实机触发 `INJECT NULL_DEREF` → 落盘 `38,816 B` → 重启校验和通过 → 导出反解精准命中 `ota.cpp:151` | 2026-12-03 回滚演练后 `0x420000` 留存一次 `29,184 B` 演练转储，正式外场前可按需清空 |
| 乒乓 A/B 分区 OTA（升级 + 回滚） | **双方向实机通过**（`af2405b`） | ① 正向：`ota_0 → ota_1`（`931,600 B`，SHA-256 校验，30s 健康门禁固化 **`OTA_VALID`**）；② 坏包回滚：`ota_1 → ota_0` 崩溃后 Bootloader 自动回滚回 `ota_1 (VALID)` 并保留坏包 `crash_elf_sha256` | 当前仅测局域网私网 HTTP + 显式 SHA-256 路径；公网 HTTPS/证书轮换待外场部署阶段补测 |
| 土壤增量标定 `dry_water_20261202` | **仓库合入并部署 Atlas**（`8c6bff0`） | 新增 2.0 cm 原样干土 `0` / 19.8℃ 自来水 `100` 展示标定（`PROVISIONAL_DEMO-live-v3-dry-water-display`），完整保留 `air_water_20261122.*` | 仅作工程展示与暂定风险，不构成正式科学标定（`calibration_version=null`） |
| Atlas 后端性能与局域网直连 | **实机修复并在线运行**（`f5493ce`） | 修复 `1.8 GB` `platform.sqlite3` 慢查询：`/api/v1/health` `0.045s`、`/api/v1/devices` `0.007s`、`/api/v1/dashboard` `2.700s`；启用局域网 `0.0.0.0:8000` + Bearer Token 鉴权，`atlas_acl: connected` | 历史 `MOCK` TinyQuake 连接器 `f07f47bd` 因未启模拟源保持 `reconnecting`，不影响实测通道 |
| Web 监测平台（`apps/geohazard-demo`） | **已合入 `main`**（`b69c3a4`） | 队友已更新 `NODE-01` 实测布局、通道读数、测试告警与缺失质量态区分 | 需按 `apps/geohazard-demo` 说明在有 Node 环境重新构建并同步至 Atlas `dist/` |

详细哈希、串口里程碑与 NVS 保护审计记录见：[2026-12-02 / 2026-12-03 实机验证记录](../devlog/李青原/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md)。

---

## 2. 自动化回归摘要

- `platform_backend`（`pytest`）：`298 passed, 22 skipped, 0 failed`（含 `dry_water_20261202` 与 `device_listing` / `provisional_risk.history` 查询优化）。
- `firmware/node01`：`tests/sdspi_read_abort/run.py` `65/65 PASS`；`tests/test_dump_identity.py` `5/5 OK`；`tools/Test-Host.ps1` `31` 个主机单测全部通过；4 组隔离固件（`baseline / dump / full / inject`）ESP-IDF v5.5.3 `0` warning 编译通过。
- `algorithm/B_revised`：`data_intake`、`candidate_features`、`telemetry_v2_intake`、`hardware_handoff` 与 `verify_proposal.py` 全部通过。

---

## 3. 仍未完成或等待外设到齐的阻塞项（诚实边界）

1. **硬件与外设未齐**：LoRa 远距离通信链路、外置摄像头接入、电源（电池/太阳能）与防水外壳装配、土槽/户外实景试验。
2. **科学模型与正式阈值边界不变**：`model_version=null`、`formal_dataset_version=null`、`calibration_version=null`，`vision` 仍为未标定 `opencv_baseline`，暂定风险不触发正式生产告警。
3. **Atlas 前端静态产物同步**：`main@b69c3a4` 包含队友最新前端源码更新；当前 Atlas 与本机均未安装 `node/npm`，需在带 Node 环境构建 `apps/geohazard-demo/dist/` 后再同步至 Atlas。
