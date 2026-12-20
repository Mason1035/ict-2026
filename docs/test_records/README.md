# 设备、网关与云端验证记录

[工程文档](../README.md) · [沙盘实验](../experiments/README.md) · [项目进度](../../PROJECT_STATUS_AND_READINESS.md)

| 日期 | 复核内容 | 记录与数据 |
| --- | --- | --- |
| 2026-12-15 | 码道两项技能。Terraform 模拟 4 项通过。公网只读检查返回 200、200、404，未发布独立四站页 | [命令与六张截图](integration/2026-12-15-codearts/README.md) · [截图指纹](integration/2026-12-15-codearts/SHA256SUMS) |
| 2026-12-15 | 同一批记录对照 PR #41 调整前后的土壤门槛 | [报告](../NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) · [新版逐组结果](../experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json) |
| 2026-12-11 | Windows 3.1.1 首次配对，阻断 HTTPS 后跨重启补传 12 条 | [过程](NODE-01/2026-12-11-field-pairing-offline-replay/README.md) · [逐条核对数据](NODE-01/2026-12-11-field-pairing-offline-replay/verification.json) |
| 2026-12-11 | 串口 `ALARM TEST` 触发告警。网页点击消音至主板关蜂鸣器约 2.13 秒，至网页撤灯约 3.82 秒 | [串口和浏览器时间表](NODE-01/2026-12-11-field-cloud-mute/README.md) |
| 2026-12-02 至 03 | SD 耐久、复位定位、OTA 回滚与 Atlas 接收 | [日志和实板证据](../devlog/李青原/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md) |
| 2026-10-05 | 边缘接入模拟用例 | [执行记录](integration/2026-10-05_edge_intake_v0.1.0/README.md) · [验证数据](integration/2026-10-05_edge_intake_v0.1.0/verification.json) |
| 2026-09-28 | NODE-01 早期框架 | [历史记录](NODE-01/2026-09-28-framework/README.md) |

## 新增记录

每份测试至少记录：
- 测试对象
- 版本
- 前置条件
- 操作步骤
- 期望结果
- 实际结果
- PASS / FAIL / NOT TESTED
- 日志、数据、截图或 Hash
- 失败复现步骤

推荐子目录：
- `NODE-01/`
- `GW-01/`
- `CAM-01/`
- `SANDBOX-01/`
- `integration/`

建议覆盖：
硬件 Smoke Test、I2C/SPI/UART、传感器有效性、SD、MQTT、LoRa、掉电恢复、断网、重启、重复/乱序/丢包、Watchdog、A-B-C 接口联调、Atlas/Cloud 集成。

未经测试的项目不能标记 PASS。
