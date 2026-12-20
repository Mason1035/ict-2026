# 项目事实与证据边界

四川师范大学计算机科学学院 2027 年“挑战杯”大学生课外学术科技作品竞赛

智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统（GEO-SENTRY）

2026-12-15  /  eaccd34。科技发明制作A类，B 信息技术，集体，本科作品，实验室阶段。

## 实物、接线与成本

受控 USB 5V 供电。3.3V 轨接双 ICM-42688-P、ADS1115、三支 SEN0193 和 1.8 寸 ST7735S 彩屏。5V 轨仅接带 LDO 的 MicroSD 模块（3.3V 逻辑）、10 mm 红灯和高电平触发的有源蜂鸣器。

实机取消 GPIO21 消音键，未外加滤波电容、防反接二极管、TVS 或自恢复保险丝。v2.2 银白红字外壳用于室内装调，防护 PCB 与户外密封列入二期。

V1 实付共 35 项，合计 1,017.95 元。NODE-01 本体 16 项为 633.40 元。沙盘与工具共 384.55 元，其中实验台 10 项为 233.71 元，通用工具和耗材 9 项为 150.84 元。

[35 项实付明细](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/reference/04_%E5%AE%9E%E9%AA%8C%E5%AE%A4%E7%A1%AC%E4%BB%B6BOM%E4%B8%8E%E5%AE%9E%E4%BB%98%E6%88%90%E6%9C%AC%E6%B8%85%E5%8D%95.md)、[上电实拍](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/hardware_images/node01_enclosure_powered_front.jpg)、[开盖实拍](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/hardware_images/node01_internal_wiring_open_box.jpg)、[沙盘全景](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/hardware_images/sandbox01_full_test_rig.jpg)、[接线框图](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/wiring/NODE-01/figures/node01_module_interconnect.png)、[外壳渲染](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/hardware/node01_enclosure/renders/node01_3d_preview.png)

## 实板与沙盘验收

SK64G 在 1 MHz SPI 下离线运行 30 分钟，写入 53.97 MB，回读校验 96 个 CSV，写入错误为 0。双 IMU 采样率为 100.00 Hz / 99.44 Hz，WDT=0。

另一次联网试验中，Atlas 本地库累计接收实板遥测 18,567 条，quarantine=0。Core Dump 定位到 ota.cpp:151，A/B OTA 升级和坏包自动回滚均通过实板验证。

N0001560 中雨档为 70% PWM。30 秒内水箱称量从 5,262 g 降至 4,566 g，按水的密度约 1 g/mL 折算为 1.392 L/min。实验台未装流量传感器，供水流量不能直接换算为坡面雨强。

12 月完成 5 次沙盘测试。12 月 15 日对其中 4 场分别回放新旧两版规则。每版 4 场 × 4 个轮询相位 × 2 种加速度输入，共 32 组、38,402 个判定时点。

无雨对照未触发，三场降雨均由土壤湿润增幅触发。最大相对倾角 2.17°，两枚 IMU 均未触发。N0001561 回放将接触可疑的 AIN0 按缺测隔离，原始数据保留。

PR #41 将土壤两档门槛由 +15 / +55 调至 +20 / +50 个百分点。至少两路分别持续达标，闪灯需 2 秒，蜂鸣需 3 秒。12 月 15 日已用相同输入对照两版。

旧版 baaf69d 与新版 5005d52 使用同一批记录。下表单位为秒，首次触发时间从采集开始计算。末列按相同相位与输入逐组配对，未用跨组极值相减。

| 场次 | 泵档 | 新版闪灯 | 旧版蜂鸣 | 新版蜂鸣 | 蜂鸣提前 |
| --- | --- | --- | --- | --- | --- |
| N0001557 | 无雨 | 未触发 | 未触发 | 未触发 | 不适用 |
| N0001559 | 50% | 61.625–61.700 | 65.600–65.675 | 65.100–65.175 | 0.5 |
| N0001560 | 70% | 38.600–38.675 | 77.100–77.175 | 70.625–70.700 | 6.4–6.5 |
| N0001561 | 100% | 40.100–40.175 | 58.600–58.675 | 44.600–44.675 | 14.0 |

50%、70%、100% 档首次蜂鸣分别提前 0.5、6.4–6.5、14.0 秒。70% 档首次闪灯推迟 0.4–0.5 秒，另两档不变。时间差只描述程序触发，缺少独立滑移真值，无法估计灾害预警提前量。

依据  [回放规则](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)、[新版逐组结果](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json)

dry_water_20261202 采用 2.0 cm 原样干土与 19.8℃ 自来水端点，供平台展示和暂定风险分析。正式 calibration_version 仍为 null。

[实验批次](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/experiments/LAB_SANDBOX_EXPERIMENTS_INDEX_2026-12-10.md)、[耐久与恢复](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/devlog/%E6%9D%8E%E9%9D%92%E5%8E%9F/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md)、[回放规则](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)、[湿润判据](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/firmware/node01/components/node_runtime/include/node/sandbox_wetting.hpp)

12 月 11 日，LAB-MINI-01 空白库发现待配对的 NODE-01。输入 8 位机器码后 MQTT 已连接并获批准。首包 boot_id=114、seq=360 获 HTTP 200，按 SHA-256 核对并恢复原库后继续上传。

只阻断网关到云端的 HTTPS，热点与 MQTT 保持在线。网关将 12 条记录写入 bbolt，重启后逐条匹配 boot_id=114、seq=941–952，确认数 10,368→10,380，pending=0、rejected=0。

串口 ALARM TEST 触发测试告警。点击“立即消音”后，主板回报 ACKED、buzzer=0、GPIO6=0。点击至网页撤灯约 3.82 s，其中蜂鸣器关闭至撤灯约 1.7 s。回执到达浏览器至撤灯约 0.8 ms。消音后遥测正常。

[网关验收](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md)、[补传明细](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/verification.json)、[消音实测](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)

## 在用、已验证与候选服务

实测主链路采用 Windows x64 3.1.1 小主机。macOS 3.0.1 已发布。RK3568/3588、RDK X5、龙芯及 RISC-V 目前仅有适配框架，状态为 TODO_HARDWARE_TEST。Atlas 200I DK A2 是可选的昇腾算力节点。

现网 https://123.249.30.2/ 采用华为云 ECS、Nginx、FastAPI 与 SQLite WAL。四站演示仅使用 MOCK / TEST_ONLY 摘要，现场实板数据标为 REAL / TEST_ONLY。

PR #42 的部署模板、回退脚本和本机 PostgreSQL、Redis 联调已有记录。Flexus L 仅做隔离网站检查。12 月 15 日，团队用华为云码道 CLI 26.12.5 调用两项技能。云服务开通技能离线运行 Terraform 模拟测试，4 项通过，0 项失败。应用部署技能只读检查首页、健康接口和独立四站页，依次返回 HTTP 200、200、404。码道执行已验证。此次未创建 RDS 或 DCS，未切换现网。托管实例开通、托管服务候选版联调和独立四站页发布仍待完成。

codearts_agent_run = verified。rds_dcs_provisioning、ecs_candidate、cloud_showcase_release 仍为 pending。

依据  [码道双技能记录](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/README.md)、[六图校验清单](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/test_records/integration/2026-12-15-codearts/SHA256SUMS)、[云服务技能](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/.codeartsdoer/skills/zhishao-cloud-services/SKILL.md)、[部署技能](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md)、[共用脚本](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/scripts/huawei_cloud.py)

OpenCV 只做离线或平台图像变化分析，vision_score=null、calibrated=false。现场实时视觉联动列入二期。公开数据模型预测下次土壤或运动观测增量，不能给出滑坡概率。

model_version = null，formal_dataset_version = null，calibration_version = null，formal_training_ready = false，real_world_validated = false，vision_score = null，calibrated = false。

仍需补采带独立量具的 ≥3° 与 ≥6° 双 IMU 倾转正样本，完成跨土样标定、独立真实测试集评价和野外多节点验证。现有资料不能估计滑坡检出率、误报率或预警提前量。

[网关决策](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/decisions/ADR-0001-multi-device-gateway-architecture.md)、[实验室范围](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/decisions/ADR-0002-lab-preliminary-scope-and-contract-deviations.md)、[项目说明](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/README.md)、[状态快照](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/project_status.json)、[云部署说明](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/deploy/huaweicloud/README.md)、[昇腾推理](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/experiments/atlas_public_sensor_v1/deployment_results_2026-10-20.md)

## V2 野外架构提案

V2-Lite 单探针不能直接复用 V1 两路门控。单点唤醒、多点时间窗、时钟误差与告警等级映射均待验证。Windows 现行上行顺序为有线、Wi-Fi、蜂窝。 见[野外提案](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/decisions/ADR-0003-v2-distributed-field-architecture.md)、[网关上行顺序](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/mini-pc-gateway/windows/UPLINK.md)。

ADR-0003 处于 PROPOSED / PHASE_2_PLAN。V2-Lite 目标为 300–600 元/节点，拟采用 ESP32-S3、单 IMU、单土壤探针、MicroSD、E220 LoRa 和防护 PCB。深睡电流 <0.1 mA、INT1 或土壤越限毫秒唤醒均为设计目标。

每台坡脚网关拟汇集 5–10 个节点，可接宏观相机。50–100 m 近距可视区不重复装相机。仅远距高危盲区采用 V2-Cam，以 P-MOS 平时切断相机与通信模块供电，触发后通电 5–10 s，拍摄 1–3 m 近景原图。4G Cat.1 直传云端，无信号时留存 SD。

### 三层断网处置计划

| 层次 | 拟验证行为 |
| --- | --- |
| 现场联动 | 拟用 433 MHz LoRa 在局地传送数值与状态，由坡脚网关联动大功率声光提示。网关损毁时，节点仍独立判断和留存。 |
| 记录与恢复 | 节点写 MicroSD，网关用 bbolt 持久化。拟按有线、4G/5G、外网 Wi-Fi 顺序冷却切换，恢复后按设备及 boot_id+seq 幂等补传。 |
| 极危外发 | 地面链路全断且达 DANGER 时，拟用卫星短报文发极简告警帧。现有 satellite/frame.go 仅预留编解码，终端待测。 |

### 四步判定计划

| 环节 | 拟验证行为 |
| --- | --- |
| 单点持续性 | 土壤湿润增幅反映入渗，IMU 倾转或振动反映响应。用 0.8–1.2 g 有效性窗和持续时间 dwell 过滤短尖峰。 |
| 空间协同 | 拟比较坡顶、坡腰和坡脚。孤立扰动先标 WARN 待核，多点时序联动或单点极端倾转可升 DANGER。 |
| 近景复核 | 用高清近景辅助排查动物或落石碰撞。传感器优先，低照度、浓雾或遮挡时视觉不得否决高危报警。 |
| 故障隔离 | 对掉线、超时、异常跳变标 FAULT，隔离坏通道并记录原因。缺测不能按正常计票。 |

[野外提案](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/docs/decisions/ADR-0003-v2-distributed-field-architecture.md)、[卫星帧预留](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/mini-pc-gateway/windows/satellite/frame.go)

## 公开披露

2026-12-12 根目录增加 MIT LICENSE。第三方许可另核，项目未提供专利或软著权利凭证。[MIT 许可](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/LICENSE)、[项目说明](https://github.com/Mason1035/ict-2026/blob/eaccd34ec2d691c38dc8f37382621a18185a546c/README.md)

## 本地交件

| 本地交稿包位置 | 取用材料 | 提交前处理 |
| --- | --- | --- |
| 1.作品申报书 | 01 申报书 Word | 本地填写 A2，导师本人填写 D，按学院要求签章及合编 E |
| 2.产品说明书 | 03 说明书 Word + PDF | 核对两个版本相同，修改后重新导出 |
| 3.产品展示视频 | 1–2 分钟实拍成片 | 14 仅供拍摄，成片待补，检查画面与声音隐私 |
| 4.其他支撑材料 | 04 研究报告、05 台账、10 验收记录、11 成本表等 | 按通知选用，去除个人信息及未授权原件 |
| 学院汇总表一行 | 02 仅填本作品，保留原合并行 | 在本地补 G–W，Y/Z 由学院填写 |

院赛电子初稿原通知节点为 2026-12-13 12:00，学院报校预通知节点为 2027-01-22 17:00（北京时间）。收件情况请向学院核实，以学院最终正式通知为准。

请复制到 Git 仓库以外的本地目录再填写。含学号、电话、签名、导师意见或未脱敏影像的交稿包只交学院，不得提交到公开仓库。
