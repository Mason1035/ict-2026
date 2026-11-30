# 科学实验设计与评价指标方案

本目录为“智哨防灾”挑战杯后续研究准备材料。当前版本是 **拟开展方案**，不代表已完成新增物理实验或已验证预警效果。

- [可编辑 Word 方案](09_智哨防灾_科学实验设计与评价指标方案.docx)：14 页，含 EXP01—EXP09、每场操作流程、评价定义、统计示例和现场空白记录表。
- [Markdown 正文](source/experiment_plan.md)：便于版本审阅、检索与 AI 按新证据更新。
- [记录模板](templates/)：CSV 为 UTF-8 编码，含表头和一行空白记录，可复制后真实填写。

## 使用顺序

1. **G0 身份与测量**：核对实际探针与 IMU，登记安装、土样、参考测量、实测雨量及同步误差。
2. **G1 完整数据链**：取得 SD 原始三件套和完整回读，以唯一身份核对接收端持久记录。
3. 进行 EXP05 六场开发性 pilot，发现流程问题、估计场间差异。
4. **G2 方法与评价冻结**：冻结物理场次分组、独立真值、方法、事件匹配规则、指标及停止条件，再开展新增确认批次。
5. AI 对只读副本做校验、分组检查、因果计算和结果制表；团队完成装置操作、独立视频标注与结论复核。

六场 pilot 是工作量建议，不是功效保证。方案中的 6/6、29 个事件、12 小时与 29.96 小时均为注明假设的统计规划示例，不是本项目成绩。实验室结果不直接换算为山区阈值或现场提前量。

## 模板字段与单位

| 文件 | 一行表示什么 | 填写重点 |
| --- | --- | --- |
| [run_manifest_template.csv](templates/run_manifest_template.csv) | 一个独立物理 run | `run_id` 唯一；`physical_group_id` 保留更高层土样/日期关联；`dataset_role` 为开发、验证或确认；`pump_setting` 与实测 `measured_rain_mm_h` 分开 |
| [ground_truth_template.csv](templates/ground_truth_template.csv) | 一个独立真值事件 | 两名标注者保留各自视频边界；最终采集时间轴的上下界含同步不确定性；`censoring_status` 区分完整、右删失和不可判定 |
| [event_result_template.csv](templates/event_result_template.csv) | 一个 run × 方法 × 真值事件 | 无检出也保留该行；`match_status` 为匹配、未匹配或匹配不确定；`timing_status` 为明确提前、迟报、时序未定或不适用 |
| [negative_exposure_template.csv](templates/negative_exposure_template.csv) | 一个 run × 方法 × 负例工况 | 全观察期、该方法可评价期、共同有效期分别记录小时；对应告警段数分开计数 |
| [freeze_record_template.csv](templates/freeze_record_template.csv) | 一次方案冻结 | 固定主要比较、样本量理由、分组、排程摘要、配置摘要、匹配窗、停止规则和复核角色 |

`*_s` 为秒，`*_hours` 为小时，`*_mm` 为毫米，`*_deg` 为度，`*_kg` 为千克，`*_m3` 为立方米。`reference_water_content` 必须在 `reference_method` 中同时声明量的类型、单位、参考方法与适用土样；未具备体积含水率标定时保留原码，不填伪造 VWC。`quality_coverage` 是 0—1 比例；`truth_negative_hours` 和 `method_evaluable_negative_hours` 对应正文的 T_truth 和 T_eval。

空白表示尚未填写或尚未取得，不表示数值 0。数值字段保持纯数值；缺失原因、单位或不适用理由写在相关文字字段或配套记录中。时间先声明共同原点与同步映射；文件摘要使用 SHA-256。模板不自带公式或样例成绩。

模板是交接索引，不能替代原件：每场仍须附土体尺寸/层厚/密实过程/排水边界、探针型号及逐路安装照片、逐测点雨量体积/面积/时间、参考仪器与不确定度、录像、人工记录和完整原始文件清单。具体要求见正文第 2—5、10—11 节。

## 版本和来源

正文按仓库提交 `8a650eb7bea84fc7965f6a5083fcb006d6967ac3` 的公开资料编制，外部方法资料核查日期为 2026-11-30。每次新实验另记实际固件、配置、代码、原件及标注版本；版本变化不能自动沿用当前研究结论。
