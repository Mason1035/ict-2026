# 项目统一事实索引

初始化日期：2026-11-30

## 基线

- 项目：智哨防灾（GEO-SENTRY），延续 ICT 项目技术积累。
- 仓库：[Mason1035/ict-2026](https://github.com/Mason1035/ict-2026)。
- 初始化前读取的 main 提交：`ed22a1712ec2593b36308e5d41b1e850f71c6c5f`。
- 技术资料入口：[项目状态报告](../PROJECT_STATUS_AND_READINESS.md)、[团队共同契约](../00_TEAM_SHARED_CONTRACT.pdf)、[技术文档](../docs/)。
- 本文件仅为初始事实索引，不替代团队契约与实际实验记录。

## 申报讨论方案

集体作品、科技发明制作 A 类、B 信息技术；实验室阶段。以上均为待确认方案，不代表学院已批准。

## 研究定位

以降雨诱发浅层土质边坡失稳为研究场景，探索多源监测、可信采集、边缘计算及弱网条件下的数据可靠性。实验室原型与未来工程化方案应分开表述。

## 历史证据线索

来源：[PROJECT_STATUS_AND_READINESS.md（初始化基线）](https://github.com/Mason1035/ict-2026/blob/ed22a1712ec2593b36308e5d41b1e850f71c6c5f/PROJECT_STATUS_AND_READINESS.md)。

| 事项 | 状态 | 表述边界 |
| --- | --- | --- |
| 2026-11-16 MQTT 测试遥测 10/10 入库 | UNVERIFIED_HISTORY | 项目报告记载为 MOCK/TEST_ONLY，IMU/soil 为 null；原始结果包待核对 |
| 2026-11-19 NODE-01 MQTT 握手 | BLOCKED（历史记录） | 当时未完成 CONNECT；后续状态待核对 |
| TinyQuake 实验 | UNVERIFIED_HISTORY | P/S/Noise 实验与参考窗评估不等于滑坡预警效果 |
| 本地 FastAPI、SQLite、MQTT 与视觉处理 | IMPLEMENTED_UNVERIFIED（待审计） | 代码实现与真实设备、灾害效果验证分开 |
| 多节点、LoRa、低功耗及工程化扩展 | PLANNED（待复核） | 未有充分证据前，不列为已完成成果 |

## 状态口径

- VERIFIED：证据及验证条件充分。
- IMPLEMENTED_UNVERIFIED：已实现但尚未充分验证。
- UNVERIFIED_HISTORY：历史记录待复核。
- DOCUMENT_ONLY：仅有设计或文档。
- PLANNED：未来计划。
- BLOCKED：缺少前置条件。

新增技术主张须附文件路径、版本、测试或实验依据、适用范围和限制。原始数据未核验前，不发布正式实验结果。
