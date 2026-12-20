# 华为 ICT 大赛创新赛 · 初赛实验室阶段资料索引（2026-12-15）

[竞赛资料总览](../competitions/README.md) · [初赛实验室范围](../decisions/ADR-0002-lab-preliminary-scope-and-contract-deviations.md) · [实测记录](../test_records/README.md)

团队已于 12 月 15 日提交赛题 1 初赛材料。作品信息收集表第 10 页的[码道技能运行记录](../test_records/integration/2026-12-15-codearts/README.md)包含两项技能的选择、执行命令和结果，共 6 张截图。

本索引汇总「智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统」参加**华为 ICT 大赛创新赛初赛（实验室阶段）**的核心介绍、华为全栈技术体现、演示脚本与一键复现验证命令，所有内容严格对齐仓库实测证据与诚实边界。

---

## 一、项目一页纸综述

- **解决痛点**：针对山区边坡固定摄像头覆盖受限、布线供电困难、断网易丢数与单传感器易误报问题，设计具备**端侧自主感知报警、现场断网缓存补传、多设备边缘/网关接入与云端可视化监控**的地质灾害早期预警原型。
- **当前初赛系统链路（已装盒实拍 + 公网部署）**：
  - **端侧采集（NODE-01）**：ESP32-S3-DevKitC-1 v1.1（N8R8）+ 双 `ICM-42688-P`（`0x68`/`0x69`）+ `ADS1115`（`0x48`）接 3 支 `SEN0193` 土壤探针 + `MicroSD` 离线留存 + `1.8"` ST7735S 彩屏 + `10 mm` 警示红灯 + `MH-FMG` 有源蜂鸣器，装入 v2.2 银白红字 3D 打印外壳（[实物实拍](../../hardware_images/README.md) · [模块接线与电气边界](../wiring/NODE-01/README.md) · [v2.2 外壳](../../hardware/node01_enclosure/README.md)）。
  - **可控降雨实验台（SANDBOX-01）**：独立 ESP32-WROOM-32E PWM 控制 12V 水泵（无/小/中/大雨 4 档与 120s 标准时序；**未装配流量传感器**，采用电子秤称重标定，`N0001560` 中雨 70% PWM 实测流量 `1.392 L/min`）。
  - **多设备现场网关（`mini-pc-gateway/`）**：采用 [ADR-0001](../decisions/ADR-0001-multi-device-gateway-architecture.md)「共享核心 + 可插拔宿主适配层」架构，当前主用 Windows x64 `3.1.1`（`windows-gateway-v3.1.1`，自建 2.4 GHz 热点 + 8 位机器码审批 + bbolt 持久化队列 + 多网卡切换 + 蜂鸣器告警云端按次消音），同步支持 macOS 3.0.1，并提供国产 Linux 边缘板（RK3568/RK3588、RDK X5、LoongArch/RISC-V）适配框架。
  - **视觉辅助观测范围**：**初赛阶段以多传感器端-网-云闭环 + OpenCV 算法离线/平台验证为主，现场实时视觉联动列为二期**（确保宣传口径与实机演示 100% 一致）。
  - **成本拆解（脱敏台账）**：`NODE-01` 单节点本体 **633.40 元**（16 项），`SANDBOX-01` 沙盘及通用测试耗材 **384.55 元**（19 项），全套已核对总计 **1,017.95 元**（35 项，参见 [04_实验室硬件BOM与实付成本清单.md](../reference/04_实验室硬件BOM与实付成本清单.md)）。
  - **华为云监测平台**：已部署公网 HTTPS（<https://123.249.30.2/>），提供多站 `MOCK / TEST_ONLY` 工况总览、Three.js 三维仿真沙盘、现场实测流视图、`gateway-keys` 分级密钥与在线机器码计算器。
- **核心工程指标摘要（均有仓库日志/测试支撑）**：
  - 存储与可靠性：SanDisk `SK64G` 30 分钟写入 `53.97 MB`、`96` 个 CSV 零错，双 IMU `100.00 / 99.44 Hz`、`WDT=0`；256 KiB Flash Core Dump 黑匣子与 A/B 乒乓 OTA 升级/坏包自动回滚均通过真机闭环；
  - 12 月 15 日用 PR #41 的规则复验 4 场记录。每场 8 组，共 32 组、38,402 个判定时点。无雨对照未触发，三场降雨均由土壤湿润增幅触发，双 IMU 均未触发。[回放对照](../NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)
  - 现场消音闭环：2026-12-11 已通过 NODE-01 实板、Windows 3.1.1 网关和华为云联合验收。浏览器收到主板消音回执后约 `0.8 ms` 移除红灯特效。[实板验收记录](../test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)
  - 首次配对与断网补传：2026-12-11 已通过空白库 8 位机器码首次配对（首包 `boot_id=114, seq=360` 入云）与断网缓存跨重启补传验收（断网缓存 12 条、恢复后 `seq=941–952` 逐条确认入云，待传与隔离均为 `0`）。[首次配对与断网补传验收](../test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md)
  - 工程范围与诚实边界：详见 [ADR-0002](../decisions/ADR-0002-lab-preliminary-scope-and-contract-deviations.md)（实验室直连未装配外置电容/二极管/保险丝，取消 `GPIO21` 物理按键改用云端消音，正式 `model_version` / `calibration_version` 仍为 `null`）。

---

## 二、华为技术栈体现（事实口径，不夸大、不遗漏）

| 华为技术组件 | 仓内实际落地与证据 |
| --- | --- |
| **码道技能与云服务开通、部署** | 在华为云码道 CLI 中调用两项[项目技能](../../deploy/huaweicloud/README.md)。资源配置模拟测试 4 项全部通过。现网首页与健康接口正常，独立四站页尚未发布。[四站演示截图](../readme-media/cloud-showcase.png)来自本机 PostgreSQL 和 Redis 联调。 |
| **华为云基础设施与公网平台** | 公网演示平台（<https://123.249.30.2/>）运行于华为云主机，配置 Let's Encrypt HTTPS（`308` 强制跳转与自动续期）、Nginx 反向代理、FastAPI 监测后端及 `/api/v1/edge/*` 分级网关接入服务（[部署记录](../engineering-handover-log.md#2026-12-04--公网演示部署与-https)）。 |
| **昇腾 Ascend / CANN（保留边缘算力节点）** | 已在 **Huawei Atlas 200I DK A2**（Ascend 310B4 / CANN 7.0.RC1）真机跑通公开数据集土壤与运动预测研究模型的 `ONNX → ATC → OM → pyACL` 离线推理与平台集成（土壤 `atol=5e-5` 通过，运动相关性 `0.99999996`），同时完成 `18,567` 条实板遥测本地入库与慢查询优化；按 `ADR-0001` 保留为可选昇腾边缘算力节点（[2026-12-03 验证记录](../team_handoffs/PROJECT_STATUS_2026-12-03.md)）。 |
| **智能体使用说明** | Codex 辅助开发。华为云码道执行了环境自检、离线模拟和现网只读检查。本次未创建 RDS、DCS 实例，未发布新版本。[核对运行命令与结果](../test_records/integration/2026-12-15-codearts/README.md) |

---

## 三、初赛演示录屏 / 答辩分镜脚本（建议 3–5 分钟）

演示时先展示实际使用的智能体和技能，再展示已完成的验证。可用约 30 秒切换四站指标，说明 PostgreSQL 归档、Redis 命中与故障回退。隐藏密钥、私网地址和账号。若尚未开通托管实例，明确标注模拟验证或本机联调。

1. **第 1 幕 · 实物与沙盘开场（约 40s）**：展示装入 v2.2 银白红字外壳的 NODE-01 实机（`1.8"` ST7735S 彩屏亮起显示 `WIFI:OK / MQTT:OK / SD:OK`）与 `SANDBOX-01` 边坡沙盘全景（三路 `SEN0193` 土壤探针 + 坡顶/坡脚双 IMU 盒 + 水泵水路），交代实验室阶段硬件直连定位。
2. **第 2 幕 · 可控降雨与端侧自治告警（约 50s）**：串口启动 `SANDBOX-01` 中雨档（70% PWM，实测参考流量 `1.392 L/min`）或演示土壤湿润/倾转变化；展示彩屏实时数值刷新、`10 mm` 警示红灯闪烁/常亮与蜂鸣器本地触发（即使断网也能独立报警并写 MicroSD）。
3. **第 3 幕 · 现场网关配对与多上行缓存（约 40s）**：展示 Windows 现场网关 3.1 界面：2.4 GHz 热点自动发现节点、8 位机器码审批、多网卡上行状态与 bbolt 本地持久化队列（断网保留、联网补传不丢 `boot_id + seq`）。
4. **第 4 幕 · 华为云公网平台与三维沙盘（约 50s）**：切到 <https://123.249.30.2/> 展示四阶段边坡监测总览与 `?mode=local` Three.js 三维仿真沙盘（切换「持续暴雨」与「风险热力」），明确说明**初赛阶段以多传感器端-网-云闭环 + OpenCV 算法离线/平台验证为主，现场实时视觉联动列为二期**。
5. **第 5 幕 · 云端按次消音实板演示（约 30s）**：在 `?mode=field` 选择现场节点，通过 USB 串口发送 `ALARM TEST`。等网页红灯亮起后点击「立即消音」，展示网关下发命令、主板关闭蜂鸣器并返回确认，以及网页红灯熄灭并显示「主板已消音」。[2026-12-11 实板验收记录](../test_records/NODE-01/2026-12-11-field-cloud-mute/README.md)
6. **第 6 幕 · 昇腾 NPU 与多设备网关演进收尾（约 30s）**：展示 `ADR-0001` 多设备网关框架（`gateway_framework.cli list` 支持 Windows / macOS / RK3588 / RDK X5 / LoongArch）与 Atlas 昇腾 `pyACL` 算力保留成果，并诚实说明二期定制 PCB 防护与真实山区标定路线。

---

## 四、软件与回归测试一键复现命令

```bash
# 1. 多设备网关框架单元测试（8 项）
PYTHONPATH=mini-pc-gateway/multi-platform python -m unittest discover -s mini-pc-gateway/multi-platform/tests -v

# 2. 平台后端全量测试（含设备接入、研究回放、多站演示）
pytest platform_backend/tests -v

# 3. 网关云端 API 单元测试
PYTHONPATH=mini-pc-gateway/cloud:platform_backend/src:. pytest mini-pc-gateway/cloud/test_gateway_api.py -v

# 4. 算法与数据接入测试（在 algorithm/B_revised 目录）
python -m unittest discover -s algorithm/B_revised/data_intake -t algorithm/B_revised -p "test_*.py"

# 5. 前端类型检查、单测与生产构建（在 apps/geohazard-demo 目录）
npm ci && npm test && npm run build

# 6. NODE-01 C++17 主机语义与沙盘回放测试（在 firmware/node01 目录）
powershell -NoProfile -ExecutionPolicy Bypass -File tools/Test-Host.ps1
```
