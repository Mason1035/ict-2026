# 实验室首轮沙盘与工程采集实验总索引（截至 2026-12-11）

> **口径声明**：本索引汇总结算截至 **2026-12-11** 在实验室台架与沙盘上完成、并已通过仓库校验脚本或实机日志留证的实验批次。所有沙盘降雨、标定探索及离线回放均属于**实验室原型阶段验证（`TEST_ONLY / PROVISIONAL`）**，不表述为真实山区灾害预警标定；**本实验室版本未装配流量传感器**，降雨供水流量统一采用电子秤称重法标定。原始大体积 CSV 依据仓库 `.gitignore` 规则保存在团队本机离线归档，仓内保留校验脚本、摘要报告与哈希记录。

![SANDBOX-01 边坡降雨沙盘实验台全景实拍](../../hardware_images/sandbox01_full_test_rig.jpg)

---

## 一、实验批次与可核对证据总表

| 日期 / 批次 | 实验目标与工况 | 核心实测结果与指标 | 仓内证据与复现入口 |
| --- | --- | --- | --- |
| **2026-11-03** 首轮四场工程采集 | 双 IMU + 三路 SEN0193 在沙盘下的四场真实工程采集与结构化审核 | 校验表头、Boot/Seq 单调性、有效样本率与通道特征，形成首轮工程质量评审记录 | [ENGINEERING_EXPLORATION_2026-11-03.md](../../algorithm/B_revised/docs/ENGINEERING_EXPLORATION_2026-11-03.md) · [REAL_DATA_REVIEW_2026-11-03.md](../../algorithm/B_revised/docs/REAL_DATA_REVIEW_2026-11-03.md) · [NODE01_SANDBOX_CAPTURE_V1.md](../NODE01_SANDBOX_CAPTURE_V1.md) |
| **2026-11-12 ~ 12-02** 传感器标定探索 | ① 六面 IMU 偏移与比例复核<br>② `air_water_20261122` 空气-水相对标定<br>③ `vwc_trial_20261124` 试标<br>④ `dry_water_20261202` 2.0 cm 原样干土 / 19.8℃ 自来水展示标定 | 六面候选在独立 `+Z` 留出上未改善偏差故暂未上板；`dry_water_20261202` 已合入 `platform_backend` 作为展示与暂定风险标定（`calibration_version` 仍为 `null`） | [CALIBRATION_REVIEW_2026-11-12.md](../../algorithm/B_revised/docs/CALIBRATION_REVIEW_2026-11-12.md) · [AIR_WATER_20261122_HANDOFF.md](../../algorithm/B_revised/docs/AIR_WATER_20261122_HANDOFF.md) · [VWC_TRIAL_20261124_HANDOFF.md](../../algorithm/B_revised/docs/VWC_TRIAL_20261124_HANDOFF.md) · `algorithm/B_revised/data_intake/dry_water_20261202.py` |
| **2026-12-01 ~ 12-03** NODE-01 30 分钟耐久与 Atlas 闭环 | SanDisk `SK64G` 1 MHz 离线耐久压测 + 联网直连 Atlas 实时入库 + Flash 黑匣子 + A/B OTA 演练 | 30 min 写入 `53.97 MB`、`96` 个 CSV 零错、双 IMU `100.00 / 99.44 Hz` 全 `0` 错误；联网累计入库 **`18,567` 条**（`quarantine=0`）；Core Dump 精准定位 `ota.cpp:151`；A/B OTA 升级与坏包自动回滚均通过 | [2026-12-02-node01-reliability-atlas-e2e](../devlog/李青原/evidence/2026-12-02-node01-reliability-atlas-e2e/README.md) · [PROJECT_STATUS_2026-12-03.md](../team_handoffs/PROJECT_STATUS_2026-12-03.md) |
| **2026-12 月（截至 12-11）** 水路称重标定与 5 次沙盘降雨测试数据 | `SANDBOX-01` 水路 70% PWM 称重测流（无流量传感器）+ **12 月完成并上传 5 次沙盘降雨测试数据**（其中 4 场已纳入仓库离线审计回放：`N0001557` 无雨、`N0001559` 50%、`N0001560` 70%、`N0001561` 100%，× 4 相位 × 2 加速度源 = 32 组 / 38,402 判定时点） | ① `N0001560` 30 秒喷水由 5,262 g 减至 4,566 g，折算平均供水流量 **`1.392 L/min`**；<br>② 四场实测最大相对倾角 `2.17°`（双 IMU `3°/6°` 未触发，三场降雨报警均来自土壤湿润增幅，无雨对照无误报）；<br>③ `N0001561` 场接触可疑的 `AIN0` 在回放中按缺测隔离；<br>④ **PR #41 后续调优**：土壤两档门槛调为每路独立保持 `20 / 50` 个百分点 | [SANDBOX01_Rain_Controller/README.md](../../firmware/SANDBOX01_Rain_Controller/README.md) · [NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md](../NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) · `algorithm/B_revised/data_intake/replay_sandbox_tilt_20261209.py` |
| **2026-12-11** NODE-01、Windows 3.1.1 网关与华为云联调 | 烧录包含 PR #39 和 #41 的固件，沿用 `LAB-MINI-01` 原配对，使用 USB 串口发起测试告警 | 自动采集与新遥测入库通过。网页消音后，主板 GPIO 6 电平为 0，浏览器收到回执后约 `0.8 ms` 移除红灯特效 | [实板验收记录](../test_records/NODE-01/2026-12-11-field-cloud-mute/README.md) |
| **2026-12-11** 实板首次配对与断网补传 | 正式网关 3.1.1 空白库验证首次配对，恢复原库后短时阻断网关 HTTPS | 八位机器码审批后首条入云，原配对恢复上传。断网期间 MQTT 在线并持久化 12 条，恢复后 12 条逐条确认，待传与隔离均为 0 | [首次配对与补传验收](../test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md) |

---

## 二、仍待补充的后续实验项

1. **已知角度可控倾转正样本实验**：在沙盘上补采带量具对照的 `≥ 3°` 与 `≥ 6°` 双 IMU 倾转实测样本，验证相对倾角触发与 `2° / 2s` 恢复回差。
2. **跨土样正式科学标定与独立真实测试集评估**：用于未来解除 `calibration_version=null` 与 `model_version=null` 边界。
