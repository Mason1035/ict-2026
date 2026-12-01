# devlog/A（李青原）

负责人 A（硬件嵌入式与系统负责人）的开发日志与实板可复核证据索引。

## 日志与证据导航

- [2026-12-01.md](./2026-12-01.md)：闪迪 `SK64G` 长时读写与热复位根因闭环（`0.2.5` -> `0.2.6-sandisk-1mhz-writefix`）、`9/9` 冷热复位通过、**28 分 15 秒（`348,256` 行 / 88 CSV / `30/30` CRC32 一致）** 实测、晚间写响应/热复位 5 项深层修复（`cmd24=3054/0`）、外壳接线图档与主仓同步
  - 对应证据目录：[evidence/2026-12-01-sandisk-s1c2-verified/](./evidence/2026-12-01-sandisk-s1c2-verified/README.md) · [evidence/2026-12-01-sandisk-s1c3-writefix/](./evidence/2026-12-01-sandisk-s1c3-writefix/README.md)
- [2026-11-27.md](./2026-11-27.md)：WDT 修复版插卡复测、PR #31 边界收紧、新 64 GB `SK64G` 卡 `55s` 干净有卡回归通过
  - 对应证据目录：[evidence/2026-11-27-new-sd-sk64g/](./evidence/2026-11-27-new-sd-sk64g/README.md)
- [2026-11-26.md](./2026-11-26.md)：`0.2.2-live-sd-decoupled` 实时 SD/MQTT 启动解耦、`node_logic` 骨架与无卡防 `IDLE0 WDT` 修复
  - 对应证据目录：[evidence/2026-11-26-live-sd-decoupled/](./evidence/2026-11-26-live-sd-decoupled/README.md)
- [2026-09-28.md](./2026-09-28.md)：`NODE-01` ESP-IDF v5.5.3 初始工程框架搭建与主机端语义回归基线

## 主要职责覆盖

- ESP32-S3（`NODE-01`）/ ESP32-WROOM-32
- GPIO、I2C、SPI、UART、Wi-Fi、MQTT、LoRa（预留）
- FreeRTOS、Queue、Mutex、Watchdog 与确定性采样调度
- 双 ICM-42688-P + ADS1115 + 三路 SEN0193 传感器驱动与采样
- MicroSD 分段循环落盘、CRC32 回读校验、恢复状态机与掉电边界核验
- 物理装盒、接线规范、采购兼容性验证与端边 HIL 联调
