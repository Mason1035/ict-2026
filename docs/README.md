# 智哨防灾工程文档

[项目首页](../README.md) · [阶段报告](../PROJECT_STATUS_AND_READINESS.md) · [项目状态数据](../project_status.json) · [两项竞赛资料](competitions/README.md)

查验某项结论时，先看对应日期的试验条件，再看归档记录。跨模块职责、接口和 GPIO 以[团队共享契约](00_TEAM_SHARED_CONTRACT.pdf)为准。变更冻结项前须经团队评审，更新契约后再同步代码、协议、接线与测试记录。

## 查找实测依据

| 问题 | 从这里查 |
| --- | --- |
| 5 次沙盘测试中哪些用于回放？ | [实验索引](experiments/README.md) · [采集固件](NODE01_SANDBOX_CAPTURE_V1.md) · [两版规则对照](NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) |
| 网关断网重启后是否补齐了记录？点击消音后多久撤灯？ | [实板与云端测试](test_records/README.md) · [实验室实物照](../hardware_images/README.md) |
| 码道执行了哪些命令？ | [两项技能的运行记录和截图](test_records/integration/2026-12-15-codearts/README.md) · [部署说明](../deploy/README.md) |
| 设备怎样接线，原型花了多少钱？ | [接线图](wiring/NODE-01/README.md) · [外壳与打印文件](../hardware/node01_enclosure/README.md) · [35 项实付清单](reference/04_实验室硬件BOM与实付成本清单.md) |
| 软件验收和模型实验验证了什么？ | [软件验收记录](SOFTWARE_ACCEPTANCE_20261123.md) · [接口与推理实验](../experiments/README.md) · [阶段 I 验收说明](research/stage1-wp4/README.md) |

## 按工程任务查阅

| 任务 | 资料 |
| --- | --- |
| 了解架构 | [决策索引](decisions/README.md) · [多设备网关](decisions/ADR-0001-multi-device-gateway-architecture.md) · [初赛实验室范围](decisions/ADR-0002-lab-preliminary-scope-and-contract-deviations.md) · [V2 野外方案提案](decisions/ADR-0003-v2-distributed-field-architecture.md) |
| 开发设备和平台 | [接线规范](wiring/README.md) · [固件](../firmware/README.md) · [遥测和研究回放协议](protocols/README.md) · [Atlas 局域网演示](BOARD_LIVE_DEMO.md) |
| 查阅专项实验 | [三路土壤探针 Air–Water 参数联调](AIR_WATER_APP_INTEGRATION_20261123.md) · [WP3 研究记录](research/stage1-wp3/) · [TinyQuake 评价](model_evaluation/TINYQUAKE_EVALUATION.md) · [ESP32 指南](model_evaluation/TINYQUAKE_ESP32_GUIDE.md) |
| 追溯历史版本 | [基线文档](reference/README.md) · [开发日志](devlog/README.md) · [工程交接日志](engineering-handover-log.md) · [阶段快照](team_handoffs/README.md) · [算法交付归档](../team_handoffs/README.md) |
| 准备展示 | [竞赛索引](competitions/README.md) · [首页截图](readme-media/) · [现场照片](../hardware_images/README.md) |

## 记录规则

- 在记录中注明日期、提交、配置和硬件版本。重要产物附文件哈希，保留失败试验与异常说明。
- 分开标记模拟输入、合成数据、沙盘观测、实板测试和野外观测。实验计划、开发日志和正式协议各自保留。
- 每项完成结论都要能追溯到测试记录。尚未验证的项目保留 `TODO` 或 `TBD`。
