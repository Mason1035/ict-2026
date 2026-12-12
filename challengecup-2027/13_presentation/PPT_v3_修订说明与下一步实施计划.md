# ICT 答辩稿 v3 的历史版本与复用说明

2026-12-12  /  1183c6e

原 24 页 ICT 文件保留当时的数值分析、截图和修订依据，不能作为本届挑战杯讲稿。以下更新用于下次 ICT 复用。

| 专题 | 12 月新增结果 | 后续核查 |
| --- | --- | --- |
| W1 记录 | 96 个 CSV 回读。Atlas 18,567 条。HTTPS 恢复 12/12 条 | 保留 11 月旧卡失败，另测断电 |
| W2 标定 | 5 次测试中 4 场回放，最大 2.17° | 独立量具与土样 |
| W3 昇腾 | 可选研究算力，完成 OM 推理 | 核对逐通道误差 |
| W4 云端 | Windows 3.1.1 配对、上传及按次消音 | PR #42 托管部分仍 pending |
| W5 答辩 | 实物三图和 35 项 BOM 已归档 | 完成实拍并核实签章 |

PR #42 提供码道和 Codex 双入口、Terraform 模板、ECS 候选发布与回退脚本、CloudShell 验收包。本机 PostgreSQL 与 Redis 已联调。Flexus L 仅完成隔离网站检查，未切换现网。托管 RDS/DCS 尚未开通验收。

[实验批次](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/docs/experiments/LAB_SANDBOX_EXPERIMENTS_INDEX_2026-12-10.md)、[耐久与恢复](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md)、[网关验收](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md)、[消音实测](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)、[野外提案](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/docs/decisions/ADR-0003-v2-distributed-field-architecture.md)、[状态快照](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/project_status.json)、[云部署说明](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/deploy/huaweicloud/README.md)

## 历史修订存档

[查阅 v3 原修订说明及公式依据](https://github.com/Mason1035/ict-2026/blob/1183c6e9b4e981aef8f2861d85716f3ae55028de/challengecup-2027/13_presentation/PPT_v3_%E4%BF%AE%E8%AE%A2%E8%AF%B4%E6%98%8E%E4%B8%8E%E4%B8%8B%E4%B8%80%E6%AD%A5%E5%AE%9E%E6%96%BD%E8%AE%A1%E5%88%92.md)。原文中的行动顺序只反映当时进度。
