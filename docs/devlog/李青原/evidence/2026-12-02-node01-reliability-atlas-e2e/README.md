# 2026-12-02 / 2026-12-03 NODE-01 耐久、Atlas 闭环、黑匣子与乒乓 OTA 实机验证记录

- **负责人**：李青原（A 硬件与嵌入式固件）
- **仓库基线**：`main`（`8c6bff0` / `af2405b` / `f5493ce` / `b69c3a4`）
- **目标设备**：`NODE-01`（ESP32-S3-DevKitC-1 v1.1 / WROOM-1 N8R8，SanDisk `SK64G` MicroSD，双 ICM-42688-P + ADS1115 三路土壤）
- **安全与脱敏声明**：所有烧录均严格跳过 `0x9000..0x10000`（`nvs` + `phy_init`），未执行 `erase_flash`，未保存或打印任何 Wi-Fi/MQTT/API-Token 明文凭据；原始大容量串口二进制日志与 Core Dump 二进制由本地离线归档，本目录仅保存脱敏后的结构化结论与哈希索引。

---

## 1. `0.2.7-sandisk-1mhz-auditfix` 离线 30 分钟耐久验证（2026-12-02）

- **配置**：SanDisk `SK64G`，`SD_KHZ=1000`，`I2C_HZ=100000`，离线压测。
- **冷上电注意事项**：从 ROM 下载模式退出后执行一次 5 秒冷断电重插 USB，`SK64G` 一次挂载成功。
- **30 分钟连续采存实测指标**（采样窗口 `1800.3 s` / 运行至 `~1903 s`）：
  - 存储：`append_accepted=388,720`，`flush_accepted=388,512`，总写入 `53,973,306 B`（`~53.97 MB`），完成回读校验 **`96` 个 CSV 文件**，`errors=0`，`uncertain=0`，`replay=0`，`SD_FAILURE` 各项全 `0`。
  - SPI 诊断：`SD_SPI_DIAG cmd24=113230/0 cmd18=13090/0 cmd17=18631/0 cmd13=113232/0 cmd12=13090/0 post_cs=0/0 last_fail=NONE`。
  - 传感器与系统：`IMU_TOP=189,303`（`100.00 Hz`，`error=0`），`IMU_TOE=188,285`（`99.44 Hz`，`error=0`），三路 `SOIL=3,786/3,786/3,786`（`error=0/0/0`），`FLOW queue_drop=0`，`WDT=0`，`heap_free` 稳定在 `6,652,004 B`。

---

## 2. `NODE-01 → Atlas` 实时联网闭环与平台端优化（2026-12-02）

- **实测链路**：`NODE-01`（`site=NODE01-STAGE23-TEST`，`device=NODE-01-REAL-TEST`）→ Wi-Fi → 转发机 `1883` → 华为 Atlas 200I DK A2（`mosquitto` + `geohazard-platform.service`）→ 独立实测库 `real_test.sqlite3`。
- **增量标定上线（`8c6bff0`）**：新增 `dry_water_20261202`（2.0 cm 原样干土 `0` / 19.8℃ 自来水 `100`，`PROVISIONAL_DEMO-live-v3-dry-water-display`），完整保留 `air_water_20261122.*` 历史基线与 CI 回归。
- **Atlas 慢查询根因修复（`f5493ce`）**：针对 `platform.sqlite3`（`1.8 GB`）历史 `MOCK` 数据触发前端 `8s` 超时的问题，新增 `telemetry_real_replay` 部分索引、拆分 `device_listing` 查询并将 `provisional_risk.history` 固定为 `CROSS JOIN` 驱动。实测重启后响应耗时：
  - `/api/v1/health`：`7.16s → 0.045s`
  - `/api/v1/devices`：`5.81s → 0.007s`
  - `/api/v1/dashboard`：`13.44s（超时） → 2.700s`
  - `/api/v1/real-test/status`：`0.577s`
- **Atlas 局域网直连**：通过独立 `0600` 权限 systemd drop-in 启用 `GEOHAZARD_HOST=0.0.0.0` + 随机 `GEOHAZARD_API_TOKEN` 鉴权，前端页面与 `atlas_acl: connected` 在线可用。
- **实测入库复核（截至 2026-12-03）**：`real_test.sqlite3` 累计 **`18,567` 条**，`quarantine=0`，`boot_id` 单调递增至 `43`。

---

## 3. 黑匣子（256 KiB Flash Core Dump）实机闭环（2026-12-02）

- **分区迁移与 NVS 保护校验**：迁移至 `partitions_ota_coredump.csv`（`ota_0@0x10000/2M`、`ota_1@0x210000/2M`、`otadata@0x410000/8K`、`coredump@0x420000/256K`），`nvs@0x9000/24K` 与 `phy_init@0xf000/4K` 偏移大小完全不变。
  - 阶段 A 烧录前后 `0x9000..0x10000` 回读 SHA-256 一致：`f1af342d6be9f6d8cc88f229a3013f8444ffd80a3f54da3ca15f8091181565cf`。
- **实机崩溃、落盘与反解**：
  - 向测试专用 `build_inject`（BIN `890,912 B`，SHA-256 `f16bf20da30d196de9704467040a65613d1d02abb225c0361c2e25c593135d43`）通过 USB Serial/JTAG（`RELIABILITY_CONSOLE primary_uart0=1 secondary_usb=1`）发送 `INJECT NULL_DEREF`。
  - 捕获 `Guru Meditation Error: Core 0 panic'ed (StoreProhibited)` → `Core dump used 1472 bytes on stack. 672 bytes left free.` → `Core dump has been saved to flash.`。
  - 自动重启后输出：`COREDUMP_SUMMARY present=1 check=ESP_OK get=ESP_OK summary=ESP_OK addr=4325376 bytes=38816 reset=4 crash_elf_sha256=28b53baef6c24d40 device=NODE-01-REAL-TEST boot_read=ESP_OK boot=37`。
  - 从 `0x420000` 完整读出 `262,144 B` 后经 `tools/check_dump_identity.py` 校验通过（`dump_bytes=38816`，`16/16` 位 ELF SHA-256 精确匹配 `28b53baef6c24d40`），经 `espcoredump` 脱敏反解出 GDB 调用栈，主崩溃线程 `#0` 精确命中 `components/node_reliability/ota.cpp:151`。

---

## 4. 乒乓 A/B 分区 OTA 实机闭环（正向升级转正 + 坏包崩溃自动回滚）

### 4.1 阶段 B：正向局域网 OTA 升级与 30 秒健康门禁转正（2026-12-02）
- 刷入正式生产版 `build_full`（BIN `931,600 B`，SHA-256 `f2a3fb2ab8e9afcbcc32dbacdd91f37d05873ce425260788bdf0dbc237944eaa`，ELF SHA-256 `16a9e9f7ba9bbe95cb4581703a658b8f6793dfb6713ccc31a8b7c6633be443fb`，不含故障注入命令）至 `ota_0`，刷写前后 `0x9000..0x10000` SHA-256 一致：`64d3327b84ea1ecaa4090fc9c3b4f90b14ebb67fef298634b3d09228f8322ea7`。
- 通过 `OTA START` 下发局域网 HTTP 镜像与 64 位 SHA-256：
  - `MAINTENANCE_OTA closing capture` → `OTA_REQUEST rc=ESP_OK` → HTTP `200` 完整传输 `931,600 B` → `OTA_WORKER result=ESP_OK`。
  - 重启进入 `OTA_BOOT partition=ota_1 state=PENDING_VERIFY rc=ESP_OK`。
  - `t = 35.99s` 连续通过传感器、通信、堆栈与任务心跳门禁，输出 **`reliability: OTA_VALID`**，固化 `ota_1` 并持续保持 `IMU_TOP 100.02 Hz (error=0)`、`IMU_TOE 99.45 Hz (error=0)`、`SD active=1 errors=0`、`COMM wifi=1 mqtt=1 rejected=0`。

### 4.2 阶段 C：坏包崩溃自动回滚与跨槽黑匣子留证（2026-12-03）
- 从 `ota_1 (VALID)` 在 `SD_OPTIONAL_FOR_LIVE` 无卡/降级联网状态下发起 `OTA START`（同时实机验证 `storage_closed()` 无卡降级停采不触发 120s 假死），向 `ota_0` 写入测试候选镜像 `build_inject`（`890,912 B`，不调用 `esp_ota_mark_app_valid_cancel_rollback()`）。
- `MAINTENANCE_OTA closing capture` → `OTA_REQUEST rc=ESP_OK` → HTTP `200` 传输 `890,912 B` → `OTA_WORKER result=ESP_OK` → Bootloader 加载 `0x10000`（`ota_0`，`PENDING_VERIFY`，`elf_sha256=28b53baef6c24d40...`）。
- 在 `ota_0` 未转正阶段注入 `INJECT NULL_DEREF` 模拟坏包启动崩溃 → `StoreProhibited` → `Core dump has been saved to flash.` → 自动重启。
- Bootloader 检测到 `ota_0` 处于未确认态即重启，自动将其标记中止并回滚加载 `0x210000`（`ota_1`）：
  - `I (279) boot: Loaded app from partition at offset 0x210000`
  - `I (996) reliability: COREDUMP_SUMMARY present=1 check=ESP_OK get=ESP_OK summary=ESP_OK addr=4325376 bytes=29184 reset=4 current_elf_sha256=16a9e9f7ba9bbe95... crash_elf_sha256=28b53baef6c24d40 device=NODE-01-REAL-TEST boot_read=ESP_OK boot=42`
  - `I (1026) reliability: OTA_BOOT partition=ota_1 state=VALID rc=ESP_OK elf_sha256=16a9e9f7ba9bbe95...`
  - 回滚后 `ota_1` 立即恢复向 Atlas 实时上传（`COMM wifi=1 mqtt=1 rejected=0`）。
- **备注**：本次回滚演练后，`0x420000` 黑匣子分区保留了该次 `29,184 B` 演练崩溃镜像（因开启 `CONFIG_ESP_COREDUMP_FLASH_NO_OVERWRITE=y`，后续正式部署前可按需擦除 `0x420000`）。

---

## 5. 诚实边界（本轮未声称完成的部分）

- `model_version`、正式 `calibration_version`、`formal_dataset_version` 仍为 `null`；`dry_water_20261202` 与平台暂定风险输出继续属于 `PROVISIONAL / TEST_ONLY`，不作为正式灾害告警依据。
- LoRa 通信链路、外部摄像头与标定视觉算法、太阳能/电池电源管理、外壳防水装配及土槽/户外实景试验均待后续外设到齐后开展。
