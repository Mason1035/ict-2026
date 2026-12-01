# NODE-01 闪迪 `SK64G` 热复位修复与 28 分 15 秒连续采存读卡核验归档（2026-12-01，`0.2.5-sandisk-1mhz-hotreset`）

本目录归档 `NODE-01` 针对新 64 GB 闪迪 MicroSD 卡（`SK64G`，卷标 `NODE01SD`，FAT32 / 32 KB 簇）完成的 **驱动/运行时修复实板冷热复位压测、28 分 15 秒连续采存压测及 PC 端只读逐文件读卡核验** 证据。全目录经扫描确认零 Wi-Fi/MQTT 密钥与零 NVS 原始镜像，并统一采用 LF（`\n`）换行与 `SHA256SUMS.txt` 锁定。

- **状态与边界**：**`REAL_SENSOR_DIAGNOSTIC / OFFLINE_SD_ENDURANCE_VERIFIED`**。
  - 本次验证配置为离线全速传感器采存配置（`sdkconfig.defaults;config/live-mqtt-r4-fix.defaults;config/sd-retest-offline.defaults`，`network=0`），用于彻底闭环 `2026-11-27` 长时被动窗暴露的 `SK64G` 多扇区写偶发超时与热复位挂载/I2C 从机未稳问题。
  - 线上 `RiskTask / AlarmTask` 在三方会签与装盒标定冻结前继续维持 `UNARMED`、`hardware_enabled=false`、`risk.* = null`。
  - 88 份原始工程诊断 CSV（共 `47,923,522 B`）与原始串口二进制流保留在本机 `C:\Users\LQY\Documents\Codex\S1C2\hardware-20261201-134758-1_gcz11n\`，不直接提交至公开 Git 仓库；其逐文件字节数、行数、起止序号、CRC32 与 SHA-256 已完整固化于 [pc-card-check.json](./pc-card-check.json)。

---

## 一、被测固件与烧录校验身份

| 项目 | 实测记录值 |
|---|---|
| 固件版本（`PROJECT_VER`） | `0.2.5-sandisk-1mhz-hotreset` |
| 构建工具链 | ESP-IDF `v5.5.3` |
| App BIN 大小 / SHA-256 | `372,880 B` / `a5f27e72462b128e922bb1f706a7bad7e8627eb6621f606e81d24ba044e966bd` |
| App ELF SHA-256 | `060aaf7331b9124df3024528344940e646aa9145026447f2be9e7da0d6312146` |
| `factory` 分区写后回读 SHA-256 | `9f579261aa4d4ba532aeb8cdcc92089738b2f5c675bdf2844dd5c33263363553` |
| 保护区校验（[app-write-result.json](./app-write-result.json)） | `protected_prefix_unchanged=true`（Bootloader / 分区表 / NVS 未改动），`factory_tail_unchanged=true` |
| 被测 MicroSD 卡 | SanDisk `SK64G`（SDHC 兼容 MBR 30 GiB FAT32 主分区，16 MiB 对齐，32 KB 簇，SDSPI `1.00 MHz`） |

---

## 二、实板验证核心结果汇总

### 1. 冷启动 + 热 `RST` 压力复测（[events-reset_stress.log](./events-reset_stress.log)）
- 覆盖 **3 次 USB 断电重插冷启动 + 6 次运行中按 `RST` 热复位**（其中含在 `verify_4KiB` 读盘校验中途强行按 `RST` 打断）。
- **挂载通过率：`9 / 9`（100%）一次 `SD_MOUNT` 成功**：
  - 3 次冷启动耗时 `322–333 ms`；
  - 5 次常规热复位耗时 `154–176 ms`；
  - 1 次读盘校验中途热复位触发 `CMD52 POST_CS_BUSY` 保护后，经 160 时钟 `go_idle_clockout` 清空残余状态，于 `1.15 s` 一次挂载成功（远低于 `12000 ms` 启动门限）。
- 全程 **0 次 `SD_SPI_CMD0` 失败重试、0 次 `IMU_INIT_FAILED / ADS1115` 启动阻塞、`SD errors=0`、`queue_drop=0`**。

### 2. 28 分 15 秒连续采存压测 + PC 端只读读卡核验（[events-endurance_6m.log](./events-endurance_6m.log)、[PC_SD_CHECK_ZH.md](./PC_SD_CHECK_ZH.md)、[pc-card-check.json](./pc-card-check.json)）
- **连续落盘规模**：不间断生成 **88 个 CSV 文件（`N0000228.CSV` 至 `N0000315.CSV`）**，总计 **`47,923,522 B`**。
- **序列连续性**：共保存 **`348,256` 条完整记录**，`acquisition_index` 从 **`0` 严格连续递增至 `348,255`**（跨 88 个文件 **0 缺号、0 重复、0 乱序、0 残缺行**），覆盖板端采集时长 **`1,695.007 s`（28 分 15.0 秒）**。
- **传感器通道有效性与错误统计**：
  - `IMU_TOP (0x68)`：`169,503` 条 `Valid` / `0` 条异常（约 `100.00 Hz`）；
  - `IMU_TOE (0x69)`：`168,582` 条 `Valid` / `0` 条异常（约 `99.46 Hz`）；
  - `SOIL (ADS1115 A0/A1/A2)`：`3,391 / 3,390 / 3,390` 条 `Valid` / `0` 条异常（每路约 `2.00 Hz`）。
- **板端串口 vs PC 读卡逐段 CRC32 对账**：
  - 串口监听阶段结束前（`t=821.7 s`）：`FLOW produced=168,153 queue_drop=0 peak=789/16384`，`files_verified=41`，`verify_4KiB calls=5477 fail=0`，`SD_FAILURE` 全 `0`，`I2C errors=0`，单行 CRC 均值 `17.8 us`。
  - 两段串口日志捕获到的 **全部 30 个 `SD_VERIFY_BEGIN` 文件段（`N0000228..N0000235` 与 `N0000248..N0000269`）**，其板端预期字节数、行数、CRC32 与 PC 只读实算结果 **30 / 30（100%）逐位吻合**。
  - 拔电尾段 `N0000315.CSV` 完整落盘 `256` 行（索引 `348000..348255`，`37,678 B`，`crc32=5930fd38`，以 `\n` 正常结尾）。

---

## 三、供 `challengecup-2027` 证据台账（`05_evidence` / `16_submission`）直接引用的核验口径

| 台账关联项 | 本归档可支撑的准确事实表述 | 严守的诚实边界 |
|---|---|---|
| `G13 / W1`（完整 SD 回读与长时持久化证据） | `NODE-01`（`0.2.5-sandisk-1mhz-hotreset`）在双 IMU（~100 Hz×2）+ 三路土壤（2 Hz×3）真实传感器并发负载下，已完成 **9/9 冷热复位挂载通过** 与 **28 分 15 秒（1,695.0 s）连续写卡无丢样实测**，生成 88 个 CSV（`348,256` 行连续索引 `0..348255`），串口记录的 30 段板端 CRC32 与 PC 读卡复算 **30/30 逐位一致** | 本轮为离线诊断模式（`network=0`），不冒充同步开启 MQTT + Atlas HTTP 入库对账；断电瞬间未监听串口，不声称 `348255` 之后 RAM 队列无未刷盘新样本；工程诊断 CSV 不等同于已装盒物理标定后的正式沙盘实验集 |

---

## 四、目录文件清单

- [app-write-result.json](./app-write-result.json)：`COM7` App-only（`0x10000`）烧录与前后保护区只读回读哈希凭证。
- [events-reset_stress.log](./events-reset_stress.log)：3 次冷启 + 6 次热 `RST` 压力测试关键串口事件提取日志。
- [events-endurance_6m.log](./events-endurance_6m.log)：连续耐久运行串口监听窗口（至 `t=821.7 s`、`files_verified=41`）关键健康与校验事件日志。
- [PC_SD_CHECK_ZH.md](./PC_SD_CHECK_ZH.md)：PC 端 `E:` 盘 88 个 CSV 逐段核验报告（含读卡器 `Event ID 51` 客观说明）。
- [pc-card-check.json](./pc-card-check.json)：88 个 CSV（`N0000228.CSV..N0000315.CSV`）逐文件字节数、行数、序号范围、CRC32、SHA-256 与串口对账 JSON 清单。
- [SHA256SUMS.txt](./SHA256SUMS.txt)：本目录归档文件 LF 版 SHA-256 校验表。
