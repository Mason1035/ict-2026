# 接口与研究回放协议

[工程文档](../README.md) · [共享契约](../00_TEAM_SHARED_CONTRACT.pdf) · [边缘接入实现](../../edge_intake/README.md)

| 用途 | 规范与实现 |
| --- | --- |
| 核对遥测身份和接收规则 | [Telemetry v2](telemetry_v2_edge_intake.md) · [联调记录](../test_records/integration/2026-10-05_edge_intake_v0.1.0/README.md) |
| 读取与登记 SD 采集记录 | [WP2 解析与登记](sd_replay_analysis.md) |
| 对已登记会话执行研究规则 | [WP3 规则执行器](research_rules.md) · [研究记录](../research/stage1-wp3/) |
| 查看回放结果 | [WP4 只读 API 与视图](research_display.md) · [验收说明](../research/stage1-wp4/README.md) |
| 追溯三人模拟接口 | [定义 v0.1](MOCK_INTERFACE_PROTOCOL_v0.1.md) · [第一轮审查](MOCK_INTERFACE_PROTOCOL_REVIEW_v0.1.md) · [第二轮审查](MOCK_INTERFACE_PROTOCOL_REVIEW_v0.2.md) · [样例](../../experiments/mock_interface/README.md) |

新增协议时，注明字段名、类型、单位、空值规则、版本、错误处理、身份与幂等规则，并提供正反样例。开发日志和模拟用例不改变正式协议。未冻结的位号、字节布局、CRC 和量化参数标记为 `TBD`。
