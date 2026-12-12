# ADR-0002：华为 ICT 创新赛初赛实验室阶段范围与基线 1.0 偏离说明

- **状态**：已生效（适用于 2026-12-11 华为 ICT 创新赛初赛实验室原型阶段，不篡改 `00_TEAM_SHARED_CONTRACT.pdf` 原始归档文件）
- **日期**：2026-12-11
- **最高事实源**：[00_TEAM_SHARED_CONTRACT.pdf](../../00_TEAM_SHARED_CONTRACT.pdf)（文档基线 1.0，2026-09-24）
- **关联文档**：[ADR-0001 多设备现场网关架构](./ADR-0001-multi-device-gateway-architecture.md) · [ADR-0003 V2 野外分布式演进架构](./ADR-0003-v2-distributed-field-architecture.md) · [NODE-01 模块接线与电气边界](../wiring/NODE-01/README.md) · [初赛资料索引](../ict-2026-preliminary/README.md)

---

## 一、背景

`00_TEAM_SHARED_CONTRACT.pdf`（文档基线 1.0）制定于 2026-09-24，部分章节带有 `FROZEN` 标记。随着 2026-10 至 2026-12 的实验室装调、沙盘试验与公网部署推进，团队在**不破坏主架构职责分工、不虚报未完成项**的前提下，对初赛实验室原型作出了 4 项合理工程演进。

本 ADR 集中登记这些演进与原基线 1.0 的对照关系，避免文档与当前源码/实物“各自表述”，供赛前审阅及后续正式修订 `00` 文档 v1.1 时作为依据。

---

## 二、基线 1.0 → 实验室初赛版工程偏离对照

| 编号 | 涉事章节（`00` 基线 1.0） | 原基线约定 | 初赛实验室阶段实际实现 | 工程原因与兼容边界 |
| --- | --- | --- | --- | --- |
| **DEV-01** | 第 2 / 12 节：端—空—边—云必经链路 | 正式上行必须先到 **Atlas 200I DK A2**，再由 Atlas 上送华为云 | 通过 [ADR-0001](./ADR-0001-multi-device-gateway-architecture.md) 解耦为**多设备现场网关架构**：当前实验室主用 **Windows 3.1 小主机网关**（另含 macOS 3.0.1 与国产 Linux 边缘板适配框架），直连华为云 `/api/v1/edge/*`；**Atlas 完整保留为可选昇腾 NPU 算力与历史验证节点** | 降低现场采集对单块算力板的绑定；Atlas 侧 `ONNX→ATC→OM→pyACL` 与本地平台实测记录完整保留不删除 |
| **DEV-02** | 第 4 节：NODE-01 GPIO 分配 | `GPIO1/2` 标为 `SPARE`，`GPIO39–42` 标为 `DEBUG/JTAG RESERVED` | 在 [board.hpp](../../firmware/node01/components/node_board/include/node/board.hpp) 中为 **1.8 寸 ST7735S TFT（SPI3）** 分配 `SCLK=1`、`MOSI=2`、`CS=40`、`DC=41`、`RST=42`（`GPIO39` 仍保留未占） | 满足端侧装壳现场可视化（实时显示 Wi-Fi/MQTT/SD 状态、双 IMU 倾角与三路土壤读数）；`static_assert(tft_pins_valid())` 编译期检查零引脚冲突 |
| **DEV-03** | 第 4 节（及 `01` 文档）：本地按键 | `GPIO21` 分配 `USER_BUTTON`，支持本地短按消音 / 长按清除 | 实验室原型**已取消物理按键硬件接线**（外壳亦未开按键孔），蜂鸣器消音改为**云端网页按钮触发 → 网关 3.1 下发（8s TTL） → 主板关闭 `GPIO6` 并回报同号确认 → 网页显示「主板已消音」** | 减少装壳走线复杂度与现场误触风险；`board.hpp` 暂保留 `user_button = 21` 常量兼容旧编译检查，硬件悬空未接入 |
| **DEV-04** | 第 2 / 12 节：云端业务栈 | `IoTDA → Redis/DCS → RDS → FastAPI → Vue 3` | 当前公网演示站（`https://123.249.30.2/`）实跑 **华为云 ECS + Nginx HTTPS + FastAPI + SQLite WAL** 双后端服务（`platform_backend` 监测平台 + `ict-windows-edge` 网关接入/密钥/现场流服务） | 实验室与初赛阶段采用轻量可靠单机持久化（SQLite WAL）快速闭环上线，待多站并发放大时再平滑迁移至 IoTDA/Redis/RDS |

---

## 三、实验室初赛阶段范围 vs 二期/外场演进边界（对应 `00` 第 15 节 TBD）

| 能力域 | 初赛实验室阶段（当前已完成/归档） | 二期/户外演进规划（诚实标为 `TODO / FUTURE_EXTENSION`） |
| --- | --- | --- |
| **节点硬件与防护** | 成品功能模块直连 + 盒内按压式分线器；实验室受控 USB 5V 供电；v2.2 银白红字 3D 打印外壳；**无外置电容、二极管、保险丝**；`SANDBOX-01` **未装配流量传感器**（电子秤称重标定流量） | 定制 PCB 整合电源防反接、自恢复保险丝、TVS 浪涌/ESD 保护、去耦电容与户外防水密封壳体；太阳能/BMS 续航标定（`TBD-02/03/04`） |
| **视觉辅助观测（多模态口径）** | **初赛阶段以多传感器（双 IMU + 三路土壤）端-网-云闭环 + OpenCV 算法离线/平台验证为主**（`vision_score=null`、`calibrated=false`），确保宣传口径与实机演示 100% 一致 | **现场实时视觉联动列为二期**（`CAM-01` / USB UVC 实机边坡视频采集、光流/泥石流分割标定与真机多模态融合告警） |
| **现场网关** | Windows x64 3.1.0（多网卡/2.4GHz 热点/bbolt 队列/云端消音源码）、macOS 3.0.1、国产 Linux 边缘板软件框架与单测 | 国产 Linux 边缘板（RK3588 / RDK X5 / LoongArch）射频与多上行实板验收、Go `linux-field` 入口编译联调、真实卫星终端驱动 |
| **备用链路与巡检** | E220 LoRa 脚位（`GPIO7/15/16/17/18`）固件高阻预留；`CAM-01` 独立保存 | `GW-01` + `E220` 远距离满载 HIL、黄金字节向量互通（`TBD-11`）、无人机实飞数据摆渡（`TBD-01`） |
| **算法、模型与标定** | 物理启发仿真、`B_revised` 特征/规则/回放框架、公开数据土壤/运动双分支模型、TinyQuake 独立评估、`dry_water_20261202` 展示标定 | 真实山区/大型土槽多工况标定、独立真实测试集预警性能指标、正式生产级 `model_version` / `calibration_version` 发布（`TBD-10`） |
