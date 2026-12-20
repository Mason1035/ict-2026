# 固件工程

| 设备 | 工程 | 验证依据 |
| --- | --- | --- |
| NODE-01 采集与告警主板 | [ESP32-S3 / ESP-IDF](node01/README.md) | [接线与电气边界](../docs/wiring/NODE-01/README.md) · [土壤与双 IMU 回放](../docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) · [实板配对和消音](../docs/test_records/README.md) |
| SANDBOX-01 降雨实验台 | [独立水泵控制器 / Arduino](SANDBOX01_Rain_Controller/README.md) | [水箱称重与实验批次](../docs/experiments/README.md) |
| TinyQuake 独立实验 | [ESP32-S3 推理实验](tinyquake_esp32s3/README.md) | [评估记录](../docs/model_evaluation/TINYQUAKE_EVALUATION.md) · [上板说明](../docs/model_evaluation/TINYQUAKE_ESP32_GUIDE.md) |

三个工程分别维护。现场配对配置见[网关构建说明](../mini-pc-gateway/README.md#构建)。私有配置、设备凭据和 Flash 备份只保留在本地。
