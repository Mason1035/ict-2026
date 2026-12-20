# ICT 答辩稿 v3 的历史版本与复用说明

2026-12-15  /  eaccd34

原 24 页 ICT 文件保留当时的数值分析、截图和修订依据，不能作为本届挑战杯讲稿。以下更新用于下次 ICT 复用。

| 专题 | 12 月新增结果 | 后续核查 |
| --- | --- | --- |
| W1 记录 | 96 个 CSV 回读。Atlas 18,567 条。HTTPS 恢复 12/12 条 | 保留 11 月旧卡失败，另测断电 |
| W2 标定 | 两版回放各 32 组，最大 2.17° | 独立量具与土样 |
| W3 昇腾 | 可选研究算力，完成 OM 推理 | 核对逐通道误差 |
| W4 云端 | Windows 3.1.1 配对、上传及按次消音 | 码道双技能已验证，三项云端工作待完成 |
| W5 答辩 | 实物三图和 35 项 BOM 已归档 | 完成实拍并核实签章 |

PR #42 的部署模板、回退脚本和本机 PostgreSQL、Redis 联调已有记录。Flexus L 仅做隔离网站检查。12 月 15 日，团队用华为云码道 CLI 26.12.5 调用两项技能。云服务开通技能离线运行 Terraform 模拟测试，4 项通过，0 项失败。应用部署技能只读检查首页、健康接口和独立四站页，依次返回 HTTP 200、200、404。码道执行已验证。此次未创建 RDS 或 DCS，未切换现网。托管实例开通、托管服务候选版联调和独立四站页发布仍待完成。

[实验批次](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/LAB_SANDBOX_EXPERIMENTS_INDEX_2026-12-10.md)、[耐久与恢复](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md)、[网关验收](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md)、[消音实测](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)、[野外提案](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/decisions/ADR-0003-v2-distributed-field-architecture.md)、[状态快照](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/project_status.json)、[云部署说明](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/deploy/huaweicloud/README.md)

## 历史修订存档

[查阅 v3 原修订说明及公式依据](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/challengecup-2027/13_presentation/PPT_v3_%E4%BF%AE%E8%AE%A2%E8%AF%B4%E6%98%8E%E4%B8%8E%E4%B8%8B%E4%B8%80%E6%AD%A5%E5%AE%9E%E6%96%BD%E8%AE%A1%E5%88%92.md)。原文中的行动顺序只反映当时进度。

### 12 月 15 日复验与部署核查

PR #41 将土壤两档门槛由 +15 / +55 调至 +20 / +50 个百分点。至少两路分别持续达标，闪灯需 2 秒，蜂鸣需 3 秒。12 月 15 日已用相同输入对照两版。

旧版 baaf69d 与新版 5005d52 使用同一批记录。下表单位为秒，首次触发时间从采集开始计算。末列按相同相位与输入逐组配对，未用跨组极值相减。

| 场次 | 泵档 | 新版闪灯 | 旧版蜂鸣 | 新版蜂鸣 | 蜂鸣提前 |
| --- | --- | --- | --- | --- | --- |
| N0001557 | 无雨 | 未触发 | 未触发 | 未触发 | 不适用 |
| N0001559 | 50% | 61.625–61.700 | 65.600–65.675 | 65.100–65.175 | 0.5 |
| N0001560 | 70% | 38.600–38.675 | 77.100–77.175 | 70.625–70.700 | 6.4–6.5 |
| N0001561 | 100% | 40.100–40.175 | 58.600–58.675 | 44.600–44.675 | 14.0 |

50%、70%、100% 档首次蜂鸣分别提前 0.5、6.4–6.5、14.0 秒。70% 档首次闪灯推迟 0.4–0.5 秒，另两档不变。时间差只描述程序触发，缺少独立滑移真值，无法估计灾害预警提前量。

12 月 15 日，团队用华为云码道 CLI 26.12.5 调用两项技能。云服务开通技能离线运行 Terraform 模拟测试，4 项通过，0 项失败。应用部署技能只读检查首页、健康接口和独立四站页，依次返回 HTTP 200、200、404。

码道执行已验证。此次未创建 RDS 或 DCS，未切换现网。托管实例开通、托管服务候选版联调和独立四站页发布仍待完成。

依据  [回放规则](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)、[新版逐组结果](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json)、[码道双技能记录](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/README.md)、[六图校验清单](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/SHA256SUMS)、[状态快照](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/project_status.json)
