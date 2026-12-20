# 智哨防灾  GEO-SENTRY

四川师范大学计算机科学学院 2027 年“挑战杯”大学生课外学术科技作品竞赛

智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统（GEO-SENTRY）

2026-12-15  /  eaccd34。科技发明制作A类，B 信息技术，集体，本科作品，实验室阶段。

V1 已完成实验室原型验证。三支土壤探针、两枚 IMU 和板载 SD 支持对照沙盘过程。12 月 11 日实板通过 Windows 3.1.1 网关完成首次入云、12 条跨重启补传与网页按次消音。V2 仍为二期方案。

院赛电子初稿原通知节点为 2026-12-13 12:00，学院报校预通知节点为 2027-01-22 17:00（北京时间）。收件情况请向学院核实，以学院最终正式通知为准。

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

## 交付目录

- [00_official](00_official/README.md)
- [01_application](01_application/README.md)
- [02_summary](02_summary/README.md)
- [03_specification](03_specification/README.md)
- [04_research](04_research/README.md)
- [05_evidence](05_evidence/README.md)
- [06_references](06_references/README.md)
- [07_technology_survey](07_technology_survey/README.md)
- [08_innovation](08_innovation/README.md)
- [09_experiment_design](09_experiment_design/README.md)
- [10_testing](10_testing/README.md)
- [11_cost_analysis](11_cost_analysis/README.md)
- [12_patents](12_patents/README.md)
- [13_presentation](13_presentation/README.md)
- [14_video](14_video/README.md)
- [15_mock_defense](15_mock_defense/README.md)
- [16_submission](16_submission/README.md)

## 版本核查

V1 实付共 35 项，合计 1,017.95 元。NODE-01 本体 16 项为 633.40 元。沙盘与工具共 384.55 元，其中实验台 10 项为 233.71 元，通用工具和耗材 9 项为 150.84 元。

仍需补采带独立量具的 ≥3° 与 ≥6° 双 IMU 倾转正样本，完成跨土样标定、独立真实测试集评价和野外多节点验证。现有资料不能估计滑坡检出率、误报率或预警提前量。

[项目事实](PROJECT_FACTS.md)  [交付进度](PROGRESS.md)  [缺失信息](16_submission/)  [SHA-256 清单](SHA256SUMS.txt)

在本目录执行 `python verify_public.py`，离线核查 SHA-256、格式、核心数值、Excel 缓存、图像与敏感信息模式。脚本使用 Python 3.10 及以上版本，依赖 python-docx、python-pptx、openpyxl、Pillow、pypdf。保有新旧提交对象的仓库还可执行 `python verify_public.py --git`，逐条核对 84 项来源、实付明细、配对和补传序号，并从新版逐组数据复算四场倾角及首次闪灯和蜂鸣时间。旧版触发时间与同组差值依据对照报告核对。码道部分核对两项技能的执行状态、HTTP 返回码和六张截图的 SHA-256。校验脚本不改动文件，SHA256SUMS.txt 覆盖除清单自身以外的交付文件。

文件名沿用原有“初稿”以保留链接。ICT 历史稿单独归档。拍摄和私下补填后必须重新核对收件要求、签章、人员与隐私。
