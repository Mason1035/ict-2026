# NODE-01 V0.1 集成固件

## 实板联调和离线复验

- 2026 年 12 月 11 日，实板与 Windows 3.1.1 网关完成[首次配对和 12 条缓存补传](../../docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md)。[按次消音记录](../../docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)使用串口 `ALARM TEST` 触发测试告警。
- 12 月 15 日，[PR #41 同场复验](../../docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)使用 4 场既有输入。至少两路探针各自持续达到增幅门槛，闪灯为 +20 个百分点持续 2 秒，蜂鸣为 +50 个百分点持续 3 秒。详见[逐组回放](../../docs/experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json)。
- 下文按日期保留早期构建和故障排查记录。复核当前原型时先看[固件工程索引](../README.md)与[验证记录](../../docs/test_records/README.md)。

## 沙盘联动与云端蜂鸣器消音候选（2026-12-10，PR #39 / PR #41）

截至 2026 年 12 月 10 日，`main` 已整合**现场配对（`0.3.0-field-pairing`）+ 5 态声光告警 + 1.8 寸 ST7735S TFT（`GPIO1/2/40/41/42`，3.3V）+ 双 IMU 相对倾角（`3° / 6°`）+ 土壤湿润增量（PR #41 调至单探针独立保持 `20 / 50` 个百分点）+ 蜂鸣器云端按次消音上报/执行**（[硬件接线与框图](../../docs/wiring/NODE-01/README.md) · [v2.2 3D 外壳](../../hardware/node01_enclosure/README.md)）。

- **交互变更**：实验室原型已取消 `GPIO21` 物理按键接线，消音统一由云端网页点击触发，经网关 3.1 下发至主板关闭 `GPIO6` 后回报同号确认。
- 截至 12 月 10 日，源码候选已通过 ESP-IDF 5.5.3 构建与主机回放测试。当时待验收的实板与云端消音结果见上方 12 月 11 日记录。

## Windows 小主机现场配对版（2026-12-06）

`0.3.0-field-pairing` 供 ESP32-S3 N8R8 搭配 Windows 网关 3.0 使用。先在仓库根运行[私有现场配置生成器](../../mini-pc-gateway/README.md#构建)，再在 `firmware/node01` 的 ESP-IDF 5.5.3 环境中构建。此配置复用实时采集、SD、黑匣子和 A/B OTA，最后一项选择现场网络。

```sh
idf.py -B build-field -DSDKCONFIG="build-field/sdkconfig" -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;config/live-mqtt-r4-fix.defaults;config/reliability-coredump.defaults;config/reliability-ota.defaults;config/windows-field.defaults" build
```

固件自动扫描固定热点，用 DHCP 网关地址连接 TCP 1883。离线热点若省略默认路由，固件会使用同一租约的 DHCP 服务器地址。每块板沿用原 NVS 的 `site`、`device` 和持久化启动计数器，未配置遥测设备编号时使用板号。`FIELD_DEVICE` 输出可用于制签的板号。`IDENTITY_BLOCKED` 表示仅可发现和配对，需按既有身份分配流程修复计数器后重新启动，避免遥测标识重复。在目标板使用原 A/B 分区与保留 NVS 的升级流程。实板验收需检查热点晚启动、断线恢复、断电重连和第一条带正确设备号的云端记录。[Windows 安装及配对步骤](../../mini-pc-gateway/Windows接线与使用.txt)

升级时若串口为 `OTA_BOOT ... state=PENDING_VERIFY`，本版先检查 NVS 中的设备标识和启动计数器，以及两路 IMU 和土壤采集状态，再允许启动无线网络。自启动验证开始约 45 秒内，Wi-Fi、MQTT 和至少一次本地遥测入队均须就绪；第一次输入机器码也占用这段时间。随后需连续稳定 30 秒才能转为 `VALID`。现场遇到回滚时记录 `OTA_ROLLBACK reason=...`。已处于 `VALID` 的设备可以等待操作员完成配对。

## 上一实板基线（2026-12-03：`0.2.7-sandisk-1mhz-auditfix` + 256 KiB 黑匣子 + 乒乓 A/B OTA 实机闭环通过）

- **当前板端运行基线（`ota_1 = VALID`）**：`build_full`（组合 `sdkconfig.defaults;config/live-mqtt-r4-fix.defaults;config/reliability-coredump.defaults;config/reliability-ota.defaults`，BIN `931,600 B`，SHA-256 `f2a3fb2ab8e9afcbcc32dbacdd91f37d05873ce425260788bdf0dbc237944eaa`，ELF SHA-256 `16a9e9f7ba9bbe95cb4581703a658b8f6793dfb6713ccc31a8b7c6633be443fb`）。完整实机哈希与阶段日志索引见 [2026-12-02-node01-reliability-atlas-e2e](../../docs/devlog/李青原/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md)。
- **在 `0.2.6` 基础上合入并完成实机验证的能力（`8c6bff0`、`af2405b`）**：
  1. **`0.2.7` SanDisk 1 MHz 30 分钟耐久基线**：离线压测 `1800.3 s` 写入 `53.97 MB`、`96` 个 CSV 回读校验通过、`errors=0`、`SD_SPI_DIAG` 全 `0` 失败、`IMU_TOP 100.00 Hz / IMU_TOE 99.44 Hz`、`SOIL 3,786/3,786/3,786` 全 `0` 错误、`WDT=0`；联网实时直连 Atlas 独立实测库累计 `18,567` 条、`quarantine=0`。
  2. **256 KiB Flash Core Dump 黑匣子（`partitions_ota_coredump.csv`、`tools/Export-CoreDump.ps1`）**：`coredump@0x420000/256K` 完整避开 `nvs@0x9000/24K` 与 `phy_init@0xf000/4K`。实机通过 `build_inject` 触发 `INJECT NULL_DEREF` → 落盘 `38,816 B` → 重启输出 `COREDUMP_SUMMARY` → 导出反解精准定位 `components/node_reliability/ota.cpp:151`。
  3. **乒乓 A/B 分区 OTA 与健康门禁（`ota_0@0x10000/2M`、`ota_1@0x210000/2M`、`otadata@0x410000/8K`）**：修复了无卡/降级态 `storage_closed()` 120s 假死与双通道控制台（`STDIN_FILENO` + `/dev/secondary`）。实机已同时通过：
     - **正向升级转正**：`ota_0 → ota_1`（安全停采关 SD → 局域网 HTTP 下载 + SHA-256 校验 → 重启 `PENDING_VERIFY` → 30 秒健康门禁通过固化 **`OTA_VALID`**）；
     - **坏包崩溃自动回滚**：`ota_1 (VALID) → ota_0 (PENDING_VERIFY)` 崩溃落盘后，Bootloader 自动回滚加载 `ota_1 (VALID)` 并在 `COREDUMP_SUMMARY` 保留坏包 `crash_elf_sha256`。
- **可复现校验入口**：
  - SDSPI 驱动单测（65 项）：`python tests/sdspi_read_abort/run.py`
  - Core Dump 身份校验单测（5 项）：`python -m unittest tests/test_dump_identity.py`
  - Host C++17 回归测试（31 项）：`powershell -NoProfile -ExecutionPolicy Bypass -File tools/Test-Host.ps1`
  - 正式全功能固件隔离编译：`idf.py -B build-full -DSDKCONFIG="build-full/sdkconfig" -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;config/live-mqtt-r4-fix.defaults;config/reliability-coredump.defaults;config/reliability-ota.defaults" build`

---

## 历史里程碑（2026-12-01 晚：`0.2.6-sandisk-1mhz-writefix`）

- **当前已上板验证基线（离线采集配置 `config/sd-retest-offline.defaults`）**：`0.2.6-sandisk-1mhz-writefix`（ESP-IDF v5.5.3，BIN `374,176 B` SHA-256 `993732621d778a5e70284c5ad709ac099bdc46a9ac247348cc4dbe63edc8203a`，ELF SHA-256 `48666a6a6fd76be533b7db7345b5640acae68aaef946df861b0ca16fe8e26742`）。65 秒热启回归原始串口日志归档见 [2026-12-01-sandisk-s1c3-writefix](../../docs/devlog/李青原/evidence/2026-12-01-sandisk-s1c3-writefix/README.md)；叠加自当日 `0.2.5` 28 分 15 秒耐久基线（[2026-12-01-sandisk-s1c2-verified](../../docs/devlog/李青原/evidence/2026-12-01-sandisk-s1c2-verified/README.md)）。
- **在 `0.2.5` 基础上新增的 5 项深层驱动与取证修复**：
  1. **写后 Data Response Token 延迟轮询（`sdspi_host.c`）**：写完 2 B CRC16 后若首字节为 `0xFF`，按 SD SPI 规范继续轮询最多 `8` 字节（`SDSPI_RESPONSE_MAX_DELAY`）等待 `0xE5`，消除闪迪偶发 `< 5 ms` `WR_DATA_RSP_BAD` 误报（新增 7 项驱动单测 `tests/sdspi_read_abort/write_rsp_test.c`，总计 **36/36 PASS**）。
  2. **`CMD0` 失败主动 `CS=LOW` 排空与 `CMD12` 复位（`sdspi_host.c`）**：新增 `spi_drain_interrupted_transfer()`，仅在 `CMD0 (R1)` 首次失败时触发（正常冷启零开销），拉低 `CS` 刷出 `576 B 0xFF` + `CMD12` + 忙等待 + 160 时钟空闲脉冲，彻底解决热复位打断传输后的 SPI 状态机残留。
  3. **`CMD52` 初始化忙等待截断为 `100 ms`（`sdspi_host.c`）**：避免纯存储卡热启时在未支持的 SDIO 探测上空等 `1000 ms`（实板 `SD_MOUNT` 仅耗时 `278.6 ms`）。
  4. **`CMD13` 与 `CMD17/CMD18` SPI 超时对齐至 `5000 ms`（`sdmmc_cmd.c`）**：防止闪迪 `> 1 s` 内部垃圾回收写尾导致紧随其后的 `CMD13` 状态查询或 `CMD18` 回读校验临界误超时。
  5. **周期健康日志新增 `SD_SPI_DIAG` 持久取证行（`runtime.cpp`）**：每 10 s 输出 `cmd24/18/17/13/12` 计数、`post_cs`、`wr_busy_max_us` 与 `last_fail=(cmd/stage/r1/rx/rc)`。实板 65 s 回归测得 `cmd24=3054/0`、`cmd13=3056/0`、`cmd18=259/0`、`cmd17=400/0`、`cmd12=259/0`、`files_verified=2`、`queue_drop=0`、`SD_FAILURE` 全 `0`。

## 当日耐久基线（2026-12-01：`0.2.5-sandisk-1mhz-hotreset`）

- **当前已上板冻结采集基线（离线全速压测配置 `config/sd-retest-offline.defaults`）**：`0.2.5-sandisk-1mhz-hotreset`（ESP-IDF v5.5.3，BIN `372,880 B` SHA-256 `a5f27e72462b128e922bb1f706a7bad7e8627eb6621f606e81d24ba044e966bd`，ELF SHA-256 `060aaf7331b9124df3024528344940e646aa9145026447f2be9e7da0d6312146`）。完整实板复位、耐久与 PC 端逐文件读卡核验归档见 [2026-12-01-sandisk-s1c2-verified](../../docs/devlog/李青原/evidence/2026-12-01-sandisk-s1c2-verified/README.md) 及 [2026-12-01 开发日志](../../docs/devlog/李青原/2026-12-01.md)。
- **针对闪迪 `SK64G` 长时读写与热复位的 5 项源码修复（保留 `0.2.2-live-sd-decoupled` 全部 `node_logic` 骨架与联网解耦能力）**：
  1. **SPI 单扇区 `CMD24` 拆分写（`components/sdmmc/sdmmc_cmd.c`）**：在 SPI 模式下将多扇区写拆分为单扇区 `CMD24`（DMA 对齐时零额外拷贝），彻底规避闪迪 `SK64G` 在 `CMD25` 多扇区流中的偶发挂死；同时对 `CMD0` 增加最多 2 次 `R1 == 0x01`（`SD_SPI_R1_IDLE_STATE`）校验。
  2. **`CMD18` 多扇区读异常强制 `CMD12` 收尾与 160 时钟热复位排空（`components/esp_driver_sdspi/src/sdspi_host.c`）**：任何读块阶段失败均统一跳至 `finish_read` 发送 `CMD12`（`MMC_STOP_TRANSMISSION`）并校验 `stop_cmd.r1`，防止卡片滞留读流状态；`go_idle_clockout()` 由 80 时钟增至 **160 时钟（20 字节 `0xFF`，`CS=HIGH`）**，确保写/校验中途按 `RST` 后可靠清空卡内残余 SPI 事务。
  3. **编译期 256 项 `constexpr` CRC32 查表（`components/node_storage/diagnostic_log.cpp`）**：由半字节两次查表升级为单字节一次查表，实板单行 CRC 均值降至 `~17.8 us`。
  4. **I2C 主线复位与上电有界重试（`components/node_drivers/i2c_bus.{hpp,cpp}`、`components/node_runtime/runtime.cpp`、`runtime_config.hpp`）**：新增串行化 `I2cBus::reset_bus()`（调用 `i2c_master_bus_reset`），为 `IMU_TOP`、`IMU_TOE`、`ADS1115` 启动初始化增加最多 3 次有界重试（间隔 `20 ms`），并将 `startup_timeout_ms` 放宽至 `12000 ms`，消除热 `RST` 瞬间从机软复位未稳导致的偶发 `ESP_ERR_INVALID_STATE (259)` 启动阻塞。
  5. **新增 SDSPI 驱动异常注入与 PC 对账测试（`tests/sdspi_read_abort/*`、`tests/compare_csv_crc.py`）**：覆盖 `CMD18` 读中止、`CMD0` 初始化恢复、单扇区 `CMD24` 拆分写共 **29/29** 项驱动单测及 CSV 行级 CRC32 对拍工具。
- **`COM7` + 闪迪 `SK64G` 实板验证结果（`REAL_SENSOR_DIAGNOSTIC`，离线模式 `network=0`）**：
  - **冷/热复位压力复测**：3 次冷上电 + 6 次热 `RST`（含 `verify_4KiB` 读盘中途打断）共 **`9/9`（100%）一次挂载成功**，`errors=0`、`queue_drop=0`。
  - **28 分 15 秒连续采存 + PC 读卡核验**：连续生成 **88 个 CSV（`N0000228.CSV..N0000315.CSV`，`47,923,522 B`）**，保存 **`348,256` 条严格连续记录（`0..348255`）**，覆盖 **`1,695.007 s`**（`IMU_TOP 169,503` 条、`IMU_TOE 168,582` 条、三路 `SOIL 3,391 / 3,390 / 3,390` 条，全部 `Valid` 且 `0` 异常）；串口监听窗口内完成读回或启动读回的 **30/30 段 CSV** 与 PC 实算字节数、行数、CRC32 逐位一致。
  - **诚实边界**：本次 `0.2.5` 实板冻结针对离线全速采存压测（`sd-retest-offline.defaults`）；线上 `RiskTask / AlarmTask` 在三方会签与装盒标定冻结前继续维持 `UNARMED`、`hardware_enabled=false`、`risk.* = null`；联网 `live-mqtt-r4-fix.defaults` 配置已同步通过 ESP-IDF 编译校验，待装盒联调时结合隧道核对 Atlas HTTP 入库回执。
- **可复现校验入口**：
  - SDSPI 驱动单测（29 项）：`python tests/sdspi_read_abort/run.py`
  - Host C++17 回归测试：`powershell -NoProfile -ExecutionPolicy Bypass -File tools/Test-Host.ps1`
  - 离线 SD 压测固件隔离编译：`idf.py -B build-offline-check -DSDKCONFIG="build-offline-check/sdkconfig" -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;config/live-mqtt-r4-fix.defaults;config/sd-retest-offline.defaults" build`
  - 实时 Wi-Fi/MQTT 解耦固件隔离编译：`idf.py -B build-live-check -DSDKCONFIG="build-live-check/sdkconfig" -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;config/live-mqtt-r4-fix.defaults" build`

---

## 上一里程碑（2026-11-26 / 11-27：`0.2.2-live-sd-decoupled`）

- **已上板实测基线**：`0.2.1-live-mqtt-r4-fix`（含 `StorageTask` 10 KiB 栈修复、`RecoveryWriter` 退避保留与目录缓存重置、Wi-Fi 射频门控等待及实板冷启动 ~100 s + Atlas `real-test` 连通性验证）。
- **当前代码版本**：`0.2.2-live-sd-decoupled`（Host 单元测试 + 跨语言 C++↔Python `TEST_ONLY` 对拍 + 独立 ESP-IDF 隔离编译 + **`COM7` App-only 实板有卡/无卡/RTS软复位/真冷启动全场景验证，5 份原始无密钥串口日志已归档于 [2026-11-26-live-sd-decoupled](../../docs/devlog/李青原/evidence/2026-11-26-live-sd-decoupled/README.md)**；注意：旧金士顿卡真冷启虽在 `t=8.38s` 后台自动恢复并零错写入 5008 行，45 s 截断时刻处于 `verifying=1` 未跨过完整读回、新闪迪/铠侠 SD 卡长时有卡回读及 Atlas HTTP 入库回执待隧道开启复查、`node_logic` 待物理装盒与会签启用 [`NEED_HARDWARE_RETEST`]）：
  1. **`node_logic` Risk / Alarm 框架骨架（`components/node_logic/include/node/risk_framework.hpp`、`risk_framework.cpp`）**：对齐 `origin/张鹏飞` `2906800`、`f169d37`、`bd962b2`（V0.1 会签草案、补充规范及对拍工具）。采用编译期 IEEE-754 `binary64` 断言与 `-ffp-contract=off`，实现零堆分配因果低通重力滤波及 `CausalBuffer` 滑窗特征管道（`FeaturePipeline`）、折线贡献曲线、`REQUIRE_BOTH_IMU_AND_ALL_THREE_SOIL_V1` 缺测阻塞、`reason_mask` 位构造（仅 `CALIBRATED` 生效、`TEST_ONLY` 保持 `null`）、`DRAFT` 硬拒载、5 态本地报警锁存状态机、CRC32 持久化编解码及 `GPIO21` 单次防误触按键状态机（`LocalButtonGesture`）；线上 `RiskTask / AlarmTask` 在会签冻结前继续维持 `UNARMED`、`hardware_enabled=false` 与 `risk.* = null`。
  2. **独立 C++↔Python `TEST_ONLY` 对拍（`tests/bench_compare_runner.cpp`）**：不复制 `expected.json`，独立计算并导出 3 组合成原始批次与 15 个 `binary64` 边界，通过 B 的 `bench_compare/tool.py compare` 校验零误差 `PASS`。
  3. **实时模式 SD 与 MQTT 启动解耦**：新增 `CONFIG_NODE01_SD_OPTIONAL_FOR_LIVE`（仅在 `DIAG_ACQUISITION && NETWORK_ENABLE && capture_seconds==0 && !SANDBOX_EXPERIMENT && !DIAG_TOE_BENCH && !DIAG_STORAGE_ONLY` 生效）。启动阶段仍先留出 `startup_timeout_ms` 让健康 SD 卡在 Wi-Fi RF 初始化前完成挂载开文件；若超时未就绪，连续联网模式不中断采集与 MQTT 上报（`system.sd_ok=false`），`StorageTask` 在后台继续退避重试；有限时长沙箱与隔离标定模式维持严格 SD 门控不变。
  4. **无卡退避防 `IDLE0 task_wdt` 修复（`components/esp_driver_sdspi/src/sdspi_host.c`）**：在 `poll_busy_detail()` 与 `poll_data_token_ex()` 中保留 `2000 us` 快速自旋窗口（健康 SD 正常写响应无额外延迟），超时等待超过 `2 ms` 后调用 `vTaskDelay(1)` 让出 CPU 0，避免无 SD 卡触发连续 `1000 ms POST_CS_BUSY` 超时时饿死 `IDLE0`。修复后实板无卡冷启 45 s 全程 **`0` 次 `task_wdt` / `Backtrace` / `Panic`**，同时 `IMU_TOP / IMU_TOE max_gap_us` 从 `68025 / 67925 us` 恢复至 `14988 / 15760 us`。
- **可复现校验入口**：
  - Host C++17 回归测试：`powershell -NoProfile -ExecutionPolicy Bypass -File tools/Test-Host.ps1`
  - 独立 ESP-IDF 5.5.3 实时固件隔离编译（不覆盖 `build-v01*`）：
    `idf.py -B build-live-decoupled-check -DSDKCONFIG="build-live-decoupled-check/sdkconfig" -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;config/live-mqtt-r4-fix.defaults" build`

---

## 历史：2026-10-28 第四轮真实整合定向修复

> 以下 10 月记录中的 `docs/` 报告名与构建路径沿用当时的工作目录。当前 Git 树未收录这些报告。已公开的早期记录见[框架测试](../../docs/test_records/NODE-01/2026-09-28-framework/README.md)，后续进展见[采集说明](../../docs/NODE01_SANDBOX_CAPTURE_V1.md)。

最新真实整合运行完成约120秒采集，24725条产生、24435条通过文件验证、290条队列丢失（1.1729%），结论为 **QUALITY_LIMITED / INTEGRATION_NOT_READY**。重启前TOE初始化失败/异常边沿与重启后的稳定采集已分别分析。本轮修正IRQ过早启用和未初始化设备被通知放大读取的问题，分开启动/采集边沿；存储保持相同CSV字节语义及每256行同步，减少格式化调用，采用4KiB写缓冲、细分墙时和排除队列等待的服务预算。Queue256仅辅助吸收长尾，不构成持续吞吐证明。SD时钟保持10MHz，不提高频率。

三种新候选位于 `build-v01-fourth-board-{fix,sensors,storage}`，各自实际sdkconfig与第三轮对应模式一致，均120秒受控窗口。实际软件结果和完整BIN/ELF哈希见仓库 `docs/test_records/NODE-01/2026-10-28-fourth-board-faults/verification-summary.json`；分析及手动复测顺序见 第四轮真实整合报告（`docs/FOURTH_BOARD_INTEGRATION_REVIEW_2026-10-28.md`）。新固件均 **NEED_HARDWARE_RETEST**，未自动操作硬件或提交；不能将Host/编译通过当成零丢样或异常物理根因已经解决。必须等待文件验证终态后再停止供电。

## 历史版本（2026-10-27 第三轮隔离测试联合修复）

第三轮片段日志确认：Sensors-only无已记录I2C错误但有效约95～96Hz；Storage-only在1MHz有持续积压和1.63秒长尾。当前最小修复保ODR100，采用冻结GPIO4/5的可选DRDY+显式轮询回退，并增加受控120秒采集后排空/完整验证（含独立行数）。三种候选位于 `build-v01-third-board-{sensors,storage,fix}`，SD候选10MHz仅为待测配置，Queue仍128。最新分析、配置边界和复测步骤见 第三轮联合修复报告（`docs/THIRD_BOARD_FAULT_REVIEW_2026-10-27.md`）；证据位于 `docs/test_records/NODE-01/2026-10-27-third-board-faults/`。所有新镜像仍 **NEED_HARDWARE_RETEST / INTEGRATION_NOT_READY**，120秒到期不等于可以断电，须等文件验证终态。以下保留前轮历史说明，旧目录/调度/回读参数不能代替本轮实际sdkconfig。

第二次实板确认任务平均周期约100Hz，但有效IMU采样及持续SD吞吐仍未通过。当前修复、隔离诊断和下一次最小验证顺序见 第二次实板故障报告（`docs/SECOND_BOARD_FAULT_REVIEW_2026-10-26.md`），证据位于 `docs/test_records/NODE-01/2026-10-26-second-board-faults/`。本轮补厂商I2C接口配置、分阶段错误诊断、16KiB批量写/4KiB回读、256行同步/4000行轮换及服务预算；Queue仍128。默认离线候选目录为 `build-v01-second-board-fix`，另有明确标注TEST_ONLY的传感器隔离和SYNTHETIC存储隔离构建。所有新镜像硬件结论仍 **NEED_HARDWARE_RETEST / INTEGRATION_NOT_READY**，不能把编译/Host通过当有效100Hz或持续206条/秒已通过。下文及FIRST_BOARD_TEST为较早阶段说明，旧64/1000/512B参数和构建目录不适用于本轮候选；以本报告及其config为准。

首板故障修复已接入：用户真实日志记录为 **FIRST_BOARD_PARTIAL_PASS / INTEGRATION_NOT_READY**，不能沿用为本轮修复固件的通过结论。最新依据见 首板故障报告（`docs/FIRST_BOARD_FAULT_REVIEW_2026-10-25.md`）：I2C等待量化guard、ADS原始初始化错误保留、周期miss锁定修复、512字节交错回读及分项耗时诊断。Queue仍128、目标采样率不变。当前网络关闭构建目录 `build-v01-first-board-fix`，新证据为 `docs/test_records/NODE-01/2026-10-25-first-board-faults/`；修复版硬件结论仍 **NEED_HARDWARE_RETEST**。下方10月23/25早前说明是阶段历史，首次/再次操作以更新后的上板指南为准。

2026-10-25 Runtime 审查修复：整组快照提交、独立 ADS 等待上限、SD 恢复状态机与 pending 重试、分类失败计数、周期 miss 重建基准及启动进度观察已接入。最新结论见 代码审查报告（`docs/V01_CODE_REVIEW_2026-10-25.md`），证据写入 `docs/test_records/NODE-01/2026-10-25-v01-code-review/`，不覆盖以下 10 月 23 日记录。实板仍 NOT_RUN。首次操作请使用更新后的上板指南。

现有工程已接入双 ICM-42688-P、ADS1115 三路原始采集、FreeRTOS Sampling、SensorSnapshot 和 SDSPI 工程诊断日志；另实现可选 Wi-Fi/MQTT、v2 序列化及持久化身份分配。代码版本 `0.1.0-integration`，在既有李青原分支开发，未提交、未烧录、未打开串口。

默认配置用于首次本地采集验证：I2C 100kHz、SD 1MHz、IMU ODR/轮询目标 100Hz、Soil 每路目标 2Hz、通信关闭。400kHz/20MHz 是后续实测目标。Risk 三字段保持 null，报警输出禁用，LoRa 未实现。工程诊断 CSV 不是正式实验 CSV，也不是训练数据。

- 本轮开发报告与验收表（`docs/V01_INTEGRATION_REPORT.md`）
- 首次上板指南（`docs/FIRST_BOARD_TEST.md`）：须用户审查并自行决定烧录；不沿用历史串口号。
- 构建证据：仓库 `docs/test_records/NODE-01/2026-10-23-v01-final-local/`、`2026-10-23-v01-final-network/`；主机及静态检查：`2026-10-23-v01-verification/`。
- 新增组件 `node_drivers`、`node_storage`、`node_comm`，复用 `node_board`、`node_contracts`、`node_logic`、`node_runtime`。冻结 GPIO、协议头、Risk 算法和队友工程未改。

以下内容保留为 **2026-09-28 框架阶段历史说明**，其中“未实现”、旧二进制大小、旧分支来源和 COM7 均不代表本轮状态；本轮操作以以上报告和指南为准。

---

## 历史：NODE-01 正式 ESP-IDF 固件框架

负责人：李青原。项目位置 `ict-2026/firmware/node01`，属于现有“李青原”分支；目录名是实现约定，不是新增 FROZEN 事实。版本 `0.1.0-framework`。

当前交付是运行时和接口骨架。真实传感器、Risk 标定、SD、MQTT、E220、报警输出均未完成实板验收。没有 Mock/Synthetic 运行模式，没有随机采样数据，没有发送假正常消息。

2026-09-28 最终验证：**Build PASS**（普通 Windows PowerShell，日志/产物已核验）；主机语义测试 PASS；Flash/Serial Boot NOT_RUN（当前环境未访问到 COM7）。最终 BIN 为 181632 bytes，成功构建无 warning/error；新工程实板运行仍未验证。

## 依据、基线与队友接口

- 最高事实源：仓库的 `00_TEAM_SHARED_CONTRACT`，文档基线 1.0 / 2026-09-24。本分支初始提交 `3f45c84` 尚未包含 00 文件；已只读核查 `origin/张鹏飞:00_TEAM_SHARED_CONTRACT.pdf` 与 `origin/何宇轩:docs/00_TEAM_SHARED_CONTRACT.pdf`，两者 Git blob 均为 `340f98c4eadae673f9c99367395d134d069ac221`，SHA-256 均为 `a0a5877b2ad65cd8360e304d0d93a467f6dd8904172f6206cae769bd91769d4d`。没有创建、修改或重新解释 00。
- `docs/reference/01_硬件嵌入式与系统负责人开发文档.pdf` 提供任务基线与模块边界。没有 AGENTS.md，也没有现成 firmware 工程。
- 张鹏飞 `a8e3bdb`：已检查 `algorithm/B_revised/data_intake`、`candidate_features`、`contracts/B_FORMAL_TRAINING_CONTRACT_DRAFT.json` 和 `docs/B_NEXT_STAGE_BOUNDARIES.md`。实验 CSV 为固定 20 列；候选数学函数不代表已标定规则；reason_mask 位表仍 TBD-12。未移植旧七字段演示算法或测试蒸馏阈值。
- 何宇轩 `019a03a`：已检查 `PROJECT_STATUS_AND_READINESS.md` 和 `ai_training/contracts/README.md`；正式训练、端边接入与 Atlas 尚不能视为完成。TEST_ONLY/Synthetic 与正式固件分离。未修改或合并队友分支。
- `git pull --ff-only` 已尝试：自动账号被 Windows 拒绝写 `.git/FETCH_HEAD`，用户普通终端重试遇到连接重置。仅基于已克隆的提交开发，未宣称远程已同步。

## 工程结构与职责

```text
firmware/node01/
├── CMakeLists.txt               # ESP-IDF 5.5.x、C++17、esp32s3 检查
├── sdkconfig                   # 逐字节继承昨天已验证配置；后续由 IDF 管理
├── sdkconfig.defaults
├── main/{CMakeLists.txt,app_main.cpp}
├── components/
│   ├── node_board/
│   │   ├── board.cpp
│   │   └── include/node/board.hpp
│   ├── node_contracts/
│   │   ├── protocol.cpp
│   │   └── include/node/{protocol.hpp,sampling.hpp,ports.hpp}
│   ├── node_logic/
│   │   ├── logic.cpp
│   │   └── include/node/logic.hpp
│   └── node_runtime/
│       ├── runtime.cpp
│       └── include/node/{runtime.hpp,runtime_config.hpp}
├── tests/logic_test.cpp         # TEST_ONLY 主机端语义回归
└── tools/
    ├── Activate-ESP-IDF.ps1     # 固定本机已有 SDK，不下载、不升级
    ├── sdk-safe.gitconfig      # 仅进程内信任指定 SDK 仓库
    ├── environment.lock.json
    ├── Build.ps1               # 实际构建与结果落盘
    └── Test-Host.ps1
```

每个 component 自带 CMakeLists。四个业务组件按依赖组织，不用十二个空 component 假装十二个驱动已实现：

| 文档边界 | 实际位置 | 当前能力 |
|---|---|---|
| board | node_board / board.hpp、board.cpp | 唯一 GPIO、保留脚、总线参数、板卡身份、高阻启动 |
| protocol | node_contracts / protocol.hpp、protocol.cpp | v2 类型、三元身份、缺测、四级区间；序列化/身份分配抽象接口 |
| drivers | node_contracts / ports.hpp | ICM、ADS、MicroSD 抽象接口；无具体实例或初始化成功 |
| sampling | node_contracts / sampling.hpp + node_runtime | 双 IMU/三 Soil 原始结构、逐通道时间/validity、一致快照、ISR 通知入口 |
| features | node_logic / logic.hpp、logic.cpp | 未配置结果；等待张鹏飞公式、窗口、有效性规则 |
| risk_runtime | node_logic + RiskTask | 20 Hz 执行框架；无配置时 score/level/reason_mask 全部 null |
| alarm | node_logic + AlarmTask | 本地风险/故障消费、未校准拒绝、已锁存高危不被缺测清除；硬件禁用 |
| storage | ports.hpp / storage | append、事件类别边界；event window/offline_queue 未实现 |
| mqtt_client | ports.hpp / **app_mqtt** | app_mqtt 对应文档 mqtt_client；避免与 IDF 名称混淆；无密码/地址 |
| lora | ports.hpp / lora | LoRaFrameV2 不完整类型和 transport 接口；无宽度、字节序、CRC、flags 定义 |
| comm_supervisor | ports.hpp + node_runtime | 链路/路由类型、阻塞任务；fallback/reconnect 尚未实现 |
| diagnostics | node_runtime / runtime.cpp | uptime、实际进度计数、队列深度/溢出、I2C 错误/锁超时、Risk deadline misses、栈高水位入口；reset reason 由 app_main 输出 |

依赖：`main → node_runtime → node_logic → node_contracts`，`main/node_runtime → node_board`。驱动后续引用 board，禁止各自写 GPIO 数字。

## FreeRTOS 与数据所有权

| Task | Core | Priority | Stack bytes（PROVISIONAL） | 当前行为 |
|---|---:|---:|---:|---|
| ImuTask | 1 | 7 | 4096 | 创建后阻塞等通知；未安装 GPIO ISR，不产生样本 |
| RiskTask | 1 | 6 | 4096 | xTaskDelayUntil 50 ms；一致快照 → 未配置 Feature/Risk |
| AlarmTask | 1 | 6 | 3072 | 阻塞等有限 Risk/Fault Queue；没有云 ACK 依赖 |
| SlowSensorTask | 1 | 5 | 3072 | DISABLED；后续 ADS 每路 2/5 Hz 调度 |
| CommSupervisorTask | 0 | 5 | 3072 | 创建后阻塞等通知；未注册网络 transport |
| LoRaTask | 0 | 4 | 4096 | DISABLED；TBD-11 |
| StorageTask | 0 | 3 | 4096 | DISABLED；未接 SD |
| UiHealthTask | 0 | 2 | 4096 | 每 10 秒一组健康日志；不假装阻塞任务应持续计数 |

所有 stack、queue 长度、mutex 超时集中在 `runtime_config.hpp`，均注明 PROVISIONAL / TBD-15。尚未通过 stack high-water mark、queue pressure、PSRAM、最坏 latency 压测。栈高水位只有运行到实板日志时才有实际数值。

```text
未来真实 IMU ISR ── notification ──> ImuTask（目前无 ISR）
未来 ImuTask / SlowSensorTask ── 短事务 I2C mutex ──> drivers
        └── 按通道发布 ──> SensorSnapshot（短临界区复制）
RiskTask 20 Hz ── 一致副本 ──> features/risk ──> RiskSnapshot
        └── 仅状态改变 ──> Queue[8] ──> AlarmTask（独占 Controller）
UiHealthTask ──> 原子计数 / Queue 深度 / 栈高水位 / Risk 副本
```

- System EventGroup 预留 WIFI_UP、MQTT_UP、LORA_READY、SD_OK、TIME_SYNCED、EDGE_ONLINE、IMU_TOP_OK、IMU_TOE_OK、SOIL_OK；本版全部保持 0。内部启动 gate 不代表任何外设就绪，也不会混进对外诊断位。
- 启动 gate 在全部已启用任务创建成功后释放；任何内存/任务创建失败会清理并返回错误，不输出 started。
- I2C mutex 带优先级继承；`with_i2c_transaction` 只允许短事务。ADS 等转换必须释放锁再等，当前没有创建 I2C 总线或执行事务。
- Sensor/Risk 通过短临界区复制，不把可变指针跨任务传递；Alarm Queue 按值拷贝并做 trivially-copyable 编译期检查。逐通道时间戳保留，内存一致不等于两 IMU 同步采样。
- Queue 容量固定 8，Risk 发送不阻塞，满时计数并重试未成功投递状态。本版永远无有效危险输入；正式规则启用前还须实现并压测关键事件保留/溢出策略，不能声称任意突发状态都不会丢失。
- ISR 入口只通知/请求调度，不访问 I2C/SD/MQTT/JSON；当前没有安装 ISR，也不声称其 IRAM/延迟已验证。
- 不新增无条件喂狗定时器；完整任务健康 watchdog 策略未实现。

## 协议、校准和启动安全

`TelemetryDraft` 表达 schema、site_id、device_id+boot_id+seq、timestamp_ms/unknown、uptime_ms、time_synced、双 IMU、Soil、experiment、risk、system。字符串使用借用视图，调用者必须保证生命周期；目前不跨 Queue 传递 TelemetryDraft。它是内部待组装对象，**不是已通过校验或可以发布的正式消息**。

本版没有 durable boot allocator、原始记录 seq 分配、NVS 恢复或 JSON serializer。identity 默认不存在；启动日志明确 boot_id=UNAVAILABLE、publication=DISABLED；不以固定 0 或随机 ID 冒充跨掉电唯一性。将来 serializer 必须校验完整 identity、site、非有限数、UTC/null 关系并输出所有 v2 顶层字段。内部 uint64 类型不是新的冻结线协议；不能输出超过 JSON 安全整数范围的值。

`classify` 只落实 00 的 [0,30)、[30,60)、[60,80)、[80,100]；null、NaN、Infinity、越界均返回 null。评分数学/物理阈值没有实现；features 和 risk_runtime 保持未配置。reason_mask 永远空，未定义任何位号。

BUZZER、SIREN_OUT、LoRa M0/M1/AUX/TX/RX 配置为输入高阻、无内部上下拉，不发送 E220 模式命令。这只表示固件不主动驱动，**不证明外部电路已经安全关闭**。驱动极性、外部偏置、上电瞬态仍 TBD_HARDWARE_TEST；12V 声光负载必须经合适驱动与供电，不能接 GPIO 直驱。

## 配置来源与复现

复用先前的 ESP-IDF 环境测试目录中的 sdkconfig/defaults、环境激活方法；未修改昨天工程或日志。

初始 sdkconfig SHA-256：`15c4b8755f035ad03dfa8316a0844692d6365d496e66520f2d48043294371b6e`。8 MB Flash、Octal 80 MHz PSRAM、启动内存测试和默认分区配置来自该已验证基线，没有猜测 Kconfig、修改分区表或升级依赖。**昨天板卡 PASS 不代表新项目 PSRAM/调度已实测 PASS。**

本机固定：ESP-IDF v5.5.3，SDK commit `2c211b236707889e8400c4dc5644dd5c4ee071e0`，Python 3.12.14，CMake 3.30.2，Ninja 1.12.1，Xtensa GCC 14.2.0 / esp-14.2.0_20251107。项目接受 5.5.x，附带本机激活脚本锁定现有 5.5.3，不做自动升级。

普通 PowerShell，仓库根目录：

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\firmware\node01\tools\Build.ps1
```

或已激活的 ESP-IDF 终端：

```powershell
cd firmware\node01
idf.py --version
idf.py build
```

当前 sdkconfig target 已为 esp32s3，因此没有运行会清理配置的 `idf.py set-target esp32s3`。只在目标尚未正确设置且已核对配置时才执行它。

主机语义测试：`powershell -File .\firmware\node01\tools\Test-Host.ps1`。其 TEST_ONLY 数学输入不是 Mock 三人预联调数据，更不是真实灾害实验；测试不验证 FreeRTOS 调度或硬件。

实板可访问且 Build PASS 后，允许 `idf.py -p COM7 flash`，随后用 115200 捕获 10～20 秒启动日志。禁止 erase-flash、改分区、无限 monitor。当前未发现 COM7 时记录 FLASH_NOT_RUN / SERIAL_BOOT_NOT_RUN，不记实板 FAIL。

## 执行证据和下一步

真实结果以 [测试记录](../../docs/test_records/NODE-01/2026-09-28-framework/README.md) 和 [今日开发日志](../../docs/devlog/李青原/2026-09-28.md) 为准。自动环境的 build 已实际执行，曾在编译器路径权限检查失败；不得将 host test 或昨天的 Build PASS 冒充本工程构建结果。

下一阶段先做 **Priority 2：明确标记 Mock 的李青原 → 张鹏飞 → 何宇轩接口预联调**，复用 B 的固定 CSV 初检与 C 的 v2 接口要求；独立目录、明确来源、未知值留空，不进入实测数据集。

随后真实硬件顺序：裸板新框架启动/栈与周期记录 → 单 ICM 0x68 身份/中断/读数 → 第二枚 0x69 → ADS 已知电压/PGA 决策 → 三 Soil 逐支校准 → SD 20 MHz 读写及并发/掉电测试 → 低压报警与驱动极性 → MQTT 测试 Broker/真实 Atlas → 按具体 E220 手册与黄金帧验证备用链路。B 规则只能在版本化配置、黄金向量和标定条件满足后接入。
