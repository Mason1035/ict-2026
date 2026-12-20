# 交付进度与收件时间

四川师范大学计算机科学学院 2027 年“挑战杯”大学生课外学术科技作品竞赛

智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统（GEO-SENTRY）

2026-12-15  /  eaccd34。科技发明制作A类，B 信息技术，集体，本科作品，实验室阶段。

院赛电子初稿原通知节点为 2026-12-13 12:00，学院报校预通知节点为 2027-01-22 17:00（北京时间）。收件情况请向学院核实，以学院最终正式通知为准。

V1 已完成实验室原型验证。三支土壤探针、两枚 IMU 和板载 SD 支持对照沙盘过程。12 月 11 日实板通过 Windows 3.1.1 网关完成首次入云、12 条跨重启补传与网页按次消音。V2 仍为二期方案。

| 时间 | 已完成事项 | 证据 |
| --- | --- | --- |
| 12-02 | SD 离线耐久。SK64G 在 1 MHz SPI 下离线运行 30 分钟，写入 53.97 MB，回读校验 96 个 CSV，写入错误为 0。双 IMU 采样率为 100.00 Hz / 99.44 Hz，WDT=0。 | [耐久与恢复](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md) |
| 12-02 至 03 | Atlas 联网。实板累计入库 18,567 条，quarantine=0。仅限该库。 | [耐久与恢复](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md) |
| 12-02 至 03 | 崩溃与升级。Core Dump 定位 ota.cpp:151。A/B OTA 升级与坏包回滚通过。 | [耐久与恢复](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md) |
| 12 月 | 水路称重。N0001560 中雨档为 70% PWM。30 秒内水箱称量从 5,262 g 降至 4,566 g，按水的密度约 1 g/mL 折算为 1.392 L/min。实验台未装流量传感器，供水流量不能直接换算为坡面雨强。 | [实验批次](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/LAB_SANDBOX_EXPERIMENTS_INDEX_2026-12-10.md) |
| 12 月 | 沙盘审计。12 月完成 5 次沙盘测试。12 月 15 日对其中 4 场分别回放新旧两版规则。每版 4 场 × 4 个轮询相位 × 2 种加速度输入，共 32 组、38,402 个判定时点。无雨对照未触发，三场降雨均由土壤湿润增幅触发。最大相对倾角 2.17°，两枚 IMU 均未触发。N0001561 回放将接触可疑的 AIN0 按缺测隔离，原始数据保留。 | [回放规则](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) |
| 12-11 | 首次配对。12 月 11 日，LAB-MINI-01 空白库发现待配对的 NODE-01。输入 8 位机器码后 MQTT 已连接并获批准。首包 boot_id=114、seq=360 获 HTTP 200，按 SHA-256 核对并恢复原库后继续上传。 | [网关验收](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md) |
| 12-11 | 上行恢复。只阻断网关到云端的 HTTPS，热点与 MQTT 保持在线。网关将 12 条记录写入 bbolt，重启后逐条匹配 boot_id=114、seq=941–952，确认数 10,368→10,380，pending=0、rejected=0。 | [补传明细](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/verification.json) |
| 12-11 | 按次消音。串口 ALARM TEST 触发测试告警。点击“立即消音”后，主板回报 ACKED、buzzer=0、GPIO6=0。点击至网页撤灯约 3.82 s，其中蜂鸣器关闭至撤灯约 1.7 s。回执到达浏览器至撤灯约 0.8 ms。消音后遥测正常。 | [消音实测](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md) |

## 12 月 15 日新增证据

对同一批 4 场记录复验 PR #41，每版 32 组、38,402 个判定时点。50%、70%、100% 档首次蜂鸣分别提前 0.5、6.4–6.5、14.0 秒。70% 档首次闪灯推迟 0.4–0.5 秒，另两档不变。时间差只描述程序触发，缺少独立滑移真值，无法估计灾害预警提前量。

两版均为无雨未触发、三场降雨由土壤触发，双 IMU 未触发。N0001561 的 AIN0 在两版回放中均按缺测处理。

12 月 15 日，团队用华为云码道 CLI 26.12.5 调用两项技能。云服务开通技能离线运行 Terraform 模拟测试，4 项通过，0 项失败。应用部署技能只读检查首页、健康接口和独立四站页，依次返回 HTTP 200、200、404。

码道执行已验证。此次未创建 RDS 或 DCS，未切换现网。托管实例开通、托管服务候选版联调和独立四站页发布仍待完成。

依据  [回放规则](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)、[新版逐组结果](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json)、[码道双技能记录](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/README.md)、[六图校验清单](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/SHA256SUMS)、[状态快照](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/project_status.json)

## 学院正式提交压缩包结构

| 本地交稿包位置 | 取用材料 | 提交前处理 |
| --- | --- | --- |
| 1.作品申报书 | 01 申报书 Word | 本地填写 A2，导师本人填写 D，按学院要求签章及合编 E |
| 2.产品说明书 | 03 说明书 Word + PDF | 核对两个版本相同，修改后重新导出 |
| 3.产品展示视频 | 1–2 分钟实拍成片 | 14 仅供拍摄，成片待补，检查画面与声音隐私 |
| 4.其他支撑材料 | 04 研究报告、05 台账、10 验收记录、11 成本表等 | 按通知选用，去除个人信息及未授权原件 |
| 学院汇总表一行 | 02 仅填本作品，保留原合并行 | 在本地补 G–W，Y/Z 由学院填写 |

请复制到 Git 仓库以外的本地目录再填写。含学号、电话、签名、导师意见或未脱敏影像的交稿包只交学院，不得提交到公开仓库。

[跟进 G01–G18](16_submission/16_缺失事项跟进表.csv)。G11 已有实拍、接线和 BOM，补场次身份。G13 已增补 12 月 15 日的同场回放与云端记录，保留扩展故障复验。G15 待实拍。G01 的正式空白附件、资格和签章流程请按学院最终通知核准。

仍需补采带独立量具的 ≥3° 与 ≥6° 双 IMU 倾转正样本，完成跨土样标定、独立真实测试集评价和野外多节点验证。现有资料不能估计滑坡检出率、误报率或预警提前量。

华为 ICT 初赛材料据团队记录已于 12 月 15 日提交。挑战杯届次、复用资格和实际收件状态请分别核实。参见[状态快照](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/project_status.json)、[实物与平台](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/ict-2026-preliminary/README.md)。
