# NODE-01 新 SD 卡 `SK64G` 实板验证证据（2026-11-27，WDT 修复版 `0.2.2-live-sd-decoupled`）

> **重要硬件里程碑备注**：**自 2026-11-27 本次实板测试（`boot_id = 23 / 24`）起，后续全部 NODE-01 实板验证均已换用新 64 GB MicroSD 卡 `SK64G`（卷标 `NODE01SD`）**；此前 PR #31（`boot_id <= 21`）使用的均是旧金士顿 32 GB 卡（`SD32G`）。

本目录为 PR #31 留下的 `NEED_HARDWARE_RETEST` 第一项（**"换新 SD 卡补跑 WDT 修复版干净有卡 45s+ 且 `files_verified >= 1`、`errors = 0`"**）提供原始串口证据与主机侧脱敏摘录，全目录经扫描确认零密码/密钥并统一采用 LF（`\n`）换行入库。

- **状态与边界**：**`TEST_ONLY / REAL_SENSOR_DIAGNOSTIC / NEED_HARDWARE_RETEST`**。本次仅验证新 SD 卡挂载、分段写入与回读闭环以及与旧卡延迟对比；**本时段局域网 MQTT Broker 未启动（`COMM wifi=1 mqtt=0`），仍未包含 Atlas HTTP 入库核对、装盒标定、三档水泵称重、7 场沙盘或 `GPIO6/14` 测试**。线上 `RiskTask / AlarmTask` 继续维持 `UNARMED`、`hardware_enabled=false`、`risk.* = null`。

---

## 一、被测固件与新 SD 卡规格

1. **被测固件（未重新编译，沿用 PR #31 已归档的 WDT 修复版）**：
   - 版本：`0.2.2-live-sd-decoupled`（配置组合：`sdkconfig.defaults;config/live-mqtt-r4-fix.defaults`，仓库根目录 `firmware/node01/sdkconfig` 仍保持无网基线未改）
   - BIN 大小 / SHA-256：`867968` B / `7f410f44f68ac26011d46cdd317594320537232ea86ce5cf199d733006b0947d`
   - App ELF SHA-256：`ad03a533db89b30980d737056bd3e438bc25c286ed3200ad6b72ba3bd79bc751`
2. **新 MicroSD 卡预处理与硬件识别**：
   - 主机侧预处理（2026-11-27 17:09）：将出厂 `exFAT` 重新分区格式化为 **MBR 单主分区 30 GiB（`30720` MB / `32,212,254,720` B）、起始偏移 `16,777,216` B（16 MiB 对齐）、`FAT32`、`32 KB` 簇（`AllocationUnitSize = 32768`）、卷标 `NODE01SD`**，保留剩余 ~29.5 GiB 未分配作卡内主控 OP 预留区；主机 `WriteThrough` 4 MiB 写入与回读 SHA-256 一致（`fa99a881a280f59e09cb860ba25c0f139ac952a3373d782740e1c22a9369d63e`）。
   - 板端 `sdmmc_card_print_info`：`Name: SK64G`、`Type: SDHC`、`Speed: 1.00 MHz (limit: 1.00 MHz)`、`Size: 60906MB`、`CSD: ver=2, sector_size=512, capacity=124735488 read_bl_len=9`。

---

## 二、2 份原始串口证据明细（精确按日志实值）

| 序号 | 原始日志 | 时长 / LF字节 | `boot_id` | 关键实测结论 |
|---:|---|---|---:|---|
| 1 | [uart_022_wdtfix_new_sd_sk64g_55s.log](./uart_022_wdtfix_new_sd_sk64g_55s.log) | 55.16 s / `60197` B | `24` | **干净有卡回归通过（`files_verified >= 1`, `errors = 0`）**：无 `SD_STARTUP_DEGRADED`，`SD_MOUNT` 耗时 `1.14 s`、`SD_OPEN` `6.2 ms` 直入采集；`t=33.5 s` 首段 `/sdcard/N0000010.CSV`（4000 行 `531082` B `crc32=f20b0025`）校验通过，`t=44.8 s` Health 汇报 **`SD active=1 files_verified=1 errors=0 uncertain=0 replay=0`**、**`SD_FAILURE` 全 `0`**；`t=53.1 s` 第二段 `/sdcard/N0000011.CSV`（4000 行 `536695` B `crc32=c6cd0c8a`）亦回读通过。`WDT=0`；`IMU_TOP 100.01 Hz / IMU_TOE 99.45 Hz (err=0)`、`SOIL 83/83/83 (err=0)`、`I2C errors=0`、`FLOW queue_drop=0 (peak=174)`；Wi-Fi 获取 IP `10.75.180.61`（该时段局域网 Broker `10.75.156.148:1883` 未开，`COMM wifi=1 mqtt=0`）。 |
| 2 | [uart_022_wdtfix_new_sd_sk64g_cold_passive_25s.log](./uart_022_wdtfix_new_sd_sk64g_cold_passive_25s.log) | 25.02 s（无复位被动窗 `t=131..152 s`） / `18222` B | `23`（推断） | **冷启长时稳态客观观察**：至 `t=142.7 s` 已采集 `28979` 行、`files_verified=5`（含 `N0000007.CSV` 校验通过）、`WDT=0`、`IMU_TOP 100.00 Hz / IMU_TOE 99.44 Hz`、`SOIL 280/280/280 (err=0)`、`I2C errors=0`、`FLOW queue_drop=0 (peak=571)`；**但长时累计出现过 `errors=2`（`SD_FAILURE verify=1 recovery=1`、`uncertain=6016`、`replay=225`、`append max_us=620080`、`over100ms=33`）后由 `RecoveryWriter` 自动重挂恢复**，如实记录不隐藏。 |

---

## 三、与旧卡 `SD32G` 同条件（~45 s 窗口）延迟对比

| 对比项 | 旧卡 `SD32G`（45.05 s 冷启 `uart_022_wdtfix_with_sd_cold_boot_45s.log`） | 新卡 `SK64G`（本次 `uart_022_wdtfix_new_sd_sk64g_55s.log` @ `44.9 s`） |
|---|---|---|
| `append` 样本数 `n` | `5008` | `8439` |
| `append` >100 ms 次数 | `122`（含 `over300ms=4, over500ms=2`） | **`1`**（`over300ms=0, over500ms=0`） |
| `append` 最大耗时 `max_us` | `990909` | **`116878`** |
| `flush_periodic` >100 ms | `18 / 18`（`max_us=257881`） | **`0 / 31`**（`max_us=74021`） |
| 队列峰值 `peak` / `STORAGE_PRESSURE` | `2772` / 触发高压告警（`entries=1`） | **`174`** / 未触发（`entries=0`） |
| `files_verified` / `errors` | `0` / `1`（45 s 截断在校验中） | **`1` / `0`**（至 `53.1 s` 达两段 8000 行全过） |

---

## 四、剩余待办边界（未变化）

1. **Atlas HTTP 入库核对**：需在 LAN MQTT Broker（`10.75.156.148:1883`）与 `127.0.0.1:8000` SSH 隧道同时就绪后补充入库计数确认。
2. **28 号装盒与标定计划**：三档水泵 30 s 称重、4 项单路校验、7 场沙盘、`GPIO6/14 hardware_profile` 与长时 `SDSPI_POLL_FAST_SPIN_US` 调优评估均按原计划推进；在此之前线上继续维持 `UNARMED`。
