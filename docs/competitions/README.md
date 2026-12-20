# 竞赛资料

[项目首页](../../README.md) · [工程文档](../README.md) · [阶段报告](../../PROJECT_STATUS_AND_READINESS.md)

截至 2026 年 12 月 15 日，仓库包含以下两项竞赛的材料。两项竞赛使用同一套实验室原型，报送状态和答辩文件分别管理。

| 竞赛 | 当前进度 | 资料入口 |
| --- | --- | --- |
| 华为 ICT 大赛创新赛 · 赛题 1 | 团队确认已于 12 月 15 日提交初赛作品信息收集表、团队分工和演示视频 | [项目介绍、演示与复现](../ict-2026-preliminary/README.md) · [作品信息表第 10 页对应的码道实测](../test_records/integration/2026-12-15-codearts/README.md) |
| 2027 年挑战杯 · 科技发明制作 A 类 | 公开脱敏版已更新至 12 月 15 日。学院收件情况待核实 | [00–16 全部材料](../../challengecup-2027/README.md) · [交付进度](../../challengecup-2027/PROGRESS.md) · [待补信息](../../challengecup-2027/16_submission/README.md) |

## 选用答辩稿

- **挑战杯**使用 [17 页答辩稿](../../challengecup-2027/13_presentation/13_智哨防灾_答辩PPT初稿.pptx)，配套[讲稿与证据索引](../../challengecup-2027/13_presentation/讲稿与证据索引.md)、[模拟答辩问题库](../../challengecup-2027/15_mock_defense/README.md)和[视频脚本与分镜](../../challengecup-2027/14_video/README.md)。视频脚本规划 120 秒，实拍成片需单独准备。
- **华为 ICT** 的 [24 页历史演示稿](../../challengecup-2027/13_presentation/智哨防灾_ICT答辩PPT_v3_公式与证据增强版.pptx)保留在原路径。初赛实际提交项目以[团队记录](../../project_status.json)为准。

## 挑战杯报送前核对

| 核对项 | 文件 |
| --- | --- |
| 学院要求、作品名称和类别 | [通知说明](../../challengecup-2027/00_official/README.md) · [申报书](../../challengecup-2027/01_application/) · [汇总表](../../challengecup-2027/02_summary/) |
| 原型、研究过程和结论 | [说明书与 PDF](../../challengecup-2027/03_specification/) · [研究报告](../../challengecup-2027/04_research/) · [项目事实](../../challengecup-2027/PROJECT_FACTS.md) |
| 可复核的证据 | [证据台账](../../challengecup-2027/05_evidence/ledger_public/) · [实验设计](../../challengecup-2027/09_experiment_design/) · [测试验收](../../challengecup-2027/10_testing/) · [BOM 与成本](../../challengecup-2027/11_cost_analysis/) |
| 研究背景和公开披露 | [文献](../../challengecup-2027/06_references/) · [同类技术](../../challengecup-2027/07_technology_survey/) · [创新点](../../challengecup-2027/08_innovation/) · [知识产权](../../challengecup-2027/12_patents/) |

在仓库根目录执行 `python challengecup-2027/verify_public.py` 可检查[公开版校验清单](../../challengecup-2027/SHA256SUMS.txt)。依赖和 Git 来源核对方式见[公开版说明](../../challengecup-2027/README.md)。

正式填报请复制到仓库外。队员学号和电话、导师 D 表意见与签章、实拍视频及正式交稿包只在本地整理，按学院要求私下报送。公开版的文件名保留「初稿」字样以兼容既有引用。

## 两项竞赛共用的依据

- [12 月 15 日土壤门槛对照](../NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)使用相同的 4 场沙盘记录。回放组合数和程序触发时间差不能用来推算真实滑坡检出率或预警提前量。
- [12 月 15 日码道实测](../test_records/integration/2026-12-15-codearts/README.md)记录了 4 项 Terraform 模拟测试及现网只读检查。首页、健康接口和独立四站页分别返回 200、200、404。本次未创建托管资源，未发布独立四站页。
- [12 月 11 日网关联调](../test_records/README.md)涵盖首次配对、跨重启补传和按次消音。测试告警与沙盘降雨回放分开记录。
