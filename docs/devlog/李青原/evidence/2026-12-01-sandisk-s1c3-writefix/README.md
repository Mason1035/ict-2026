# NODE-01 `0.2.6-sandisk-1mhz-writefix`（S1C3）闪迪写响应/热复位修复实板回归证据（2026-12-01）

本目录归档 `0.2.6-sandisk-1mhz-writefix` 在 `NODE-01`（`COM7` + 闪迪 `SK64G`）上的 App-only 烧录回读凭证与 65 秒热启采存回读原始串口日志（全目录 LF 换行、零密钥、`SHA256SUMS.txt` 校验锁定）。

- **固件身份**：`0.2.6-sandisk-1mhz-writefix`（ESP-IDF `v5.5.3`，BIN `374,176 B` SHA-256 `993732621d778a5e70284c5ad709ac099bdc46a9ac247348cc4dbe63edc8203a`，ELF SHA-256 `48666a6a6fd76be533b7db7345b5640acae68aaef946df861b0ca16fe8e26742`）
- **5 项修复摘要**：
  1. `sdspi_host.c`：写块后 Data Response Token 允许最多 `8` 字节前导 `0xFF` 轮询，消除闪迪偶发 `< 5 ms` `WR_DATA_RSP_BAD` 误报；
  2. `sdspi_host.c`：`CMD0 (R1)` 首次失败时执行 `spi_drain_interrupted_transfer()`（`CS=LOW` 刷 `576 B 0xFF` + `CMD12` + 忙等待 + `160` 时钟 `CS=HIGH`）；
  3. `sdspi_host.c`：`CMD52` 初始化忙等待上限截断为 `100 ms`；
  4. `sdmmc_cmd.c`：SPI 模式下 `CMD13` 与 `CMD17/CMD18` 超时与写路径对齐为 `5000 ms`；
  5. `runtime.cpp`：健康日志新增 `SD_SPI_DIAG` 持久化取证行。
- **65 秒实板核心指标（[uart-boot-verify.log](./uart-boot-verify.log)）**：
  - `SD_MOUNT` 一次挂载成功（`278.6 ms`，`CMD52` 在 `105.8 ms` 干净截断）；
  - `SD_SPI_DIAG` 至 `t=55.8 s`：`cmd24=3054/0`、`cmd13=3056/0`、`cmd18=259/0`、`cmd17=400/0`、`cmd12=259/0`、`wr_busy_max_us=38856`；
  - 完成 `N0000500.CSV`（`4000` 行 `eace4e3f`）与 `N0000501.CSV`（`4000` 行 `ae175b08`）全量回读校验（第 3 段 `N0000502.CSV` 已于 `t=61.3 s` 启动校验）；
  - `FLOW queue_drop=0`（`peak=201`）、`IMU_TOP 100.00 Hz / IMU_TOE 99.45 Hz (err=0)`、`SOIL 106/106/106 (err=0)`、`I2C errors=0`、`SD_FAILURE` 全 `0`。
- **边界**：离线诊断配置（`network=0`），线上 `RiskTask / AlarmTask` 维持 `UNARMED`。
