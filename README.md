# 智哨防灾

**基于昇腾与边缘计算的地质灾害多模态早期预警系统 · GEO-SENTRY**

[项目进度](PROJECT_STATUS_AND_READINESS.md) · [仓库导航](#仓库导航) · [工程文档](docs/README.md) · [实验与测试](docs/test_records/README.md) · [竞赛资料](docs/competitions/README.md) · [本机运行](#在本机运行)

降雨入渗时，坡顶、坡腰和坡脚的土壤读数怎样变化？地表开始倾斜时，两枚惯性传感器记录到的运动是否一致？智哨防灾把这些观测按设备和时间保存下来，让实验人员可以对照原始遥测、地形示意、图像和历史记录，追查一次异常从哪里开始。项目目前用于边坡沙盘实验、设备联调和算法研究，页面中的演示分数尚未经过现场灾害预警标定。

V1 已完成实验室原型验证。[华为 ICT 创新赛初赛材料](docs/ict-2026-preliminary/README.md)已于 2026 年 12 月 15 日提交。[2027 年挑战杯](challengecup-2027/README.md)提供公开脱敏版，报送要求见[交付清单](challengecup-2027/PROGRESS.md)。[V2 野外组网](docs/decisions/ADR-0003-v2-distributed-field-architecture.md)处于方案阶段。

**[打开在线监测平台](https://123.249.30.2/)　·　[体验三维仿真沙盘](https://123.249.30.2/?mode=local)　·　[进入设备与网关管理](https://123.249.30.2/gateway-keys)**

**[直接下载 Windows x64 现场网关 3.1.1](https://github.com/Mason1035/ict-2026/releases/download/windows-gateway-v3.1.1/Zhishao-FieldGateway-3.1.1-Windows-x64.7z)**　支持蜂鸣器告警和云端消音。[下载、校验与安装说明](#windows-x64-网关下载与校验) · [下载 macOS 3.0.1](https://github.com/Mason1035/ict-2026/releases/download/macos-gateway-v3.0.1/Zhishao-FieldGateway-3.0.1-macOS-Universal.7z) · [Mac 安装与配对说明](mini-pc-gateway/macos/README.md)

![公网监测总览，四种模拟边坡工况、顶部和坡脚的传感器布点、右侧遥测读数同屏展示](docs/readme-media/monitor-overview.png)

## 公网演示

第一次体验可以先打开监测总览，依次选择「稳定基线站」「持续暴雨入渗」「位移加速预警」「极端滑坡演练」，对照各工况的湿润度、倾角和振动读数。然后进入独立沙盘，切换「持续暴雨」和「风险热力」，暂停仿真查看同一时刻的读数与趋势。两种体验均可直接在浏览器中打开。

| 入口 | 能看到什么 | 数据来源与访问条件 |
| --- | --- | --- |
| [监测总览](https://123.249.30.2/) | 多站工况、地形、遥测时间轴、事件和历史记录 | 公网演示站提供 `MOCK / TEST_ONLY` 样本 |
| [三维仿真沙盘](https://123.249.30.2/?mode=local) | 切换场景、调整参数和倍速，模拟断网、缓存与恢复补传 | `DEMO`，模拟状态保存在当前浏览器内存 |
| [现场监测](https://123.249.30.2/?mode=field) | 按站点、网关、节点查看实验记录和所选主板的警灯状态，页首可进入「设备与网关管理」 | `REAL / TEST_ONLY`。访客只看公开站点。警灯需要管理员或现场运维会话 |
| [设备与网关管理](https://123.249.30.2/gateway-keys) | 登记站点、查看网关心跳和主板蜂鸣器告警、管理 API 密钥、下载 Windows x64 网关 3.1.1 | 管理员和现场运维可查看告警并请求消音。密钥管理和安装包下载需要管理员权限 |
| [研究回放](https://123.249.30.2/?mode=research) | 按已登记的 SD 采集会话复核历史样本与研究规则输出 | 需部署研究接口并提供会话。2026-12-06 核对时，公网回放页可打开，数据请求返回 404。[回放格式与工具](docs/protocols/sd_replay_analysis.md) |

![独立三维沙盘中的持续暴雨场景，热力图与模拟湿润度、地表倾斜、振动及演示评分同步变化](docs/readme-media/rain-simulation.png)

上图截自浏览器仿真。可以在同一场景重做实验，观察输入变化怎样影响评分。这里的降雨和裂缝是模拟输入，三维地形是布点示意图。

## 从山坡上的传感器到网页

实验室当前使用 **ESP32-S3 加 Windows 小主机**搭建现场链路。小主机自己提供 2.4 GHz Wi-Fi 热点，ESP32 主动加入；即使现场没有路由器，两者也可以在本地配对和采集。小主机具备上行网络后，再把已收到的记录补传到华为云。如果中断的是板子到小主机的无线连接，漏收时段需要查板载 SD 原始记录。

```mermaid
flowchart LR
    S[三路土壤探针与两枚 IMU] --> N[ESP32-S3 采集节点]
    N --> SD[MicroSD 原始记录]
    N -->|热点内 MQTT| W[Windows 现场网关]
    W --> Q[本地持久化队列]
    Q -->|HTTPS 与网关密钥| C[华为云接入 API]
    C --> D[(SQLite 实验记录)]
    D --> V[网页监测与历史核查]
```

| 层级 | 实现与职责 |
| --- | --- |
| **采集节点** | ESP-IDF / FreeRTOS 固件通过 ADS1115 读取三路土壤探针，通过两枚 ICM-42688-P 采集运动数据。原始采集可写入 MicroSD，联网时按 `zhifang.telemetry.v2` 发布遥测。[NODE-01 固件](firmware/node01/README.md) |
| **现场网关** | Windows 客户端提供热点、发现设备并管理首次配对。Go 接收程序处理 MQTT，用 bbolt 保存授权和待传队列；上传重试时保留设备编号、启动编号 `boot_id` 和采样序号 `seq`，供云端识别重复样本。[网关实现与接口](mini-pc-gateway/README.md) |
| **云端与网页** | FastAPI 接收入库、鉴权并提供查询，SQLite 保存实验记录。Vue 3、TypeScript 和 Three.js 负责监测视图与交互沙盘。现场人员可以从页面上的一条记录追溯到对应站点、网关与设备。[平台后端](platform_backend/README.md) · [网页前端](apps/geohazard-demo/README.md) |
| **视觉与模型研究** | OpenCV 基线用于对照参考帧和指定区域的变化；土壤、运动两条研究分支分别预测下一次观测变化。公开序列拟合、实验规则和昇腾部署验证各自记录，模型研究结果不作为现场报警依据。[多模态研究](ai_training/MULTIMODAL.md) · [项目验证记录](PROJECT_STATUS_AND_READINESS.md) |

## Windows x64 网关下载与校验

3.1.1 支持 Windows 10（2004 或以上）和 Windows 11 x64。可以从 GitHub Releases 直接下载，也可以用管理员账号登录网站，点击右上角「下载 Windows x64 现场网关 3.1.1」。两个入口提供同一个加密包。[GitHub 下载](https://github.com/Mason1035/ict-2026/releases/download/windows-gateway-v3.1.1/Zhishao-FieldGateway-3.1.1-Windows-x64.7z) · [网站管理员入口](https://123.249.30.2/gateway-keys)

下载文件 `Zhishao-FieldGateway-3.1.1-Windows-x64.7z` 的大小为 **55,808,675 字节**，SHA‑256 为 `4deac28cead641ed471f491586e89edb6f57158b66900e1d1a3bac0eb6b9004f`。

在文件所在目录打开 PowerShell 核对哈希。

```powershell
Get-FileHash -Algorithm SHA256 .\Zhishao-FieldGateway-3.1.1-Windows-x64.7z
```

安装前退出旧版网关。用 7-Zip 打开加密包，输入项目负责人单独提供的解压密码。取出 ZIP 并完整解压，再双击 `安装现场网关.cmd`。

## 接入一台现场网关

使用 Mac mini 时，按 [macOS 现场网关手册](mini-pc-gateway/macos/README.md)配置 2.4 GHz 互联网共享、填写网关 Token 并配对。Windows 用户可以通过下列网页步骤安装，也可以从项目的 [GitHub Packages](https://github.com/users/Mason1035/packages/nuget/package/Zhishao.FieldGateway.Windows.x64) 获取团队分发的加密版完整安装包。

1. **在网页登记站点。** 管理员进入「设备与网关管理」，登记与板端配置一致的监测站。在「API 密钥 → 新增密钥」中填写网关编号、负责人和有效期，选择上传、心跳或读取权限，保存生成的完整配置。
2. **让小主机接通云端。** 按[下载说明](#windows-x64-网关下载与校验)安装 Windows 现场网关 3.1.1。导入网页生成的配置，运行客户端的云端连接测试。
3. **把实板与小主机配对。** 配套的 ESP32-S3 固件 `0.3.0-field-pairing` 会搜索热点。板子出现在客户端的「待配对」列表后，用板号或 Wi-Fi STA MAC 在管理员页面计算八位机器码，再到 Windows 客户端输入。网关保存配对，板子重连后可继续发送遥测。[计算机器码](https://123.249.30.2/gateway-keys#pairing) · [现场安装与配对手册](mini-pc-gateway/Windows接线与使用.txt)
4. **核对第一条样本。** 先在管理页看网关心跳，再到现场监测页选择对应站点、网关和节点，核对设备编号、`boot_id` 和 `seq`。心跳可验证小主机在线；收到对应设备的首条样本，才能确认采集链路已走通。

![网关管理的 API 密钥列表，可查看网关权限和有效期，新增、停用、轮换或删除密钥；图中为隔离环境的虚构站点](docs/readme-media/gateway-management.png)

**两种凭据解决不同的问题。** 八位机器码用于批准一块板接入小主机；网关 API 密钥决定这台小主机能向哪个云端站点发送或读取数据。管理员删除某把 API 密钥后，使用它的后续请求会被拒绝，既有监测记录与审计日志可继续核查。上图使用与主分支一致的管理页，在本地临时数据库中创建了两个演示网关。

## 现场蜂鸣器告警

从现场监测大屏页首打开「设备与网关管理」，使用管理员或现场运维账号登录。管理页的「主板蜂鸣器告警」显示当前状态和最近触发记录。点击页首「现场监测」回到同一浏览器标签页，再选择站点、网关和节点，大屏会显示该主板的警灯和消音操作。[现场监测大屏](https://123.249.30.2/?mode=field) · [告警管理页](https://123.249.30.2/gateway-keys#buzzerAlerts)

| 大屏状态 | 含义 |
| --- | --- |
| 主板蜂鸣器正在响 | 大屏显示闪烁警灯。授权人员可点击「立即消音」 |
| 等待主板确认 | 消音请求已发出，警灯继续闪烁。请求在 8 秒后过期 |
| 主板已消音 | 云端收到本次告警的主板回执，警灯熄灭，页面保留「告警仍有效」提示 |
| 消音未获主板确认 | 等待超时，可重新请求消音 |
| 主板或网关离线、暂无法确认蜂鸣器状态 | 等待连接恢复后刷新状态 |

网关使用绑定站点且包含「蜂鸣器告警与消音」权限的 API 密钥同步警灯状态。每次独立告警有自己的编号，消音请求只针对当次告警。[联动与配套版本说明](mini-pc-gateway/README.md#主板蜂鸣器告警与云端消音)

| 方法和路径 | 用途 |
| --- | --- |
| `GET /api/v1/edge/field-alarms` | 管理员或现场运维查询告警状态和触发记录。未登录返回 `401` |
| `POST /api/v1/edge/field-alarms/{gateway}/{device}/mute` | 管理员或现场运维提交当前告警的 `episode`。返回 `202` 表示请求已受理 |
| `POST /api/v1/edge/field-alarms/sync` | 现场网关使用具备 `alarm` 权限的密钥上报状态并领取待执行的消音命令 |

## 华为技术栈与多设备演进

- **华为云**：公网演示平台（<https://123.249.30.2/>）运行于华为云主机，配置 HTTPS、Nginx、FastAPI 与分级网关 API（`/api/v1/edge/*`）。
- **昇腾 Ascend / CANN（保留边缘算力节点）**：在 Atlas 200I DK A2（Ascend 310B4 / CANN 7.0.RC1）已完成土壤与运动预测研究模型的 `ONNX → ATC → OM → pyACL` 实机推理与误差对齐验证，现按 [ADR-0001](docs/decisions/ADR-0001-multi-device-gateway-architecture.md) 保留为可选边缘算力参考节点，不再作为默认现场网关。
- **智能体与项目技能**。团队使用 Codex 辅助开发，在华为云码道 CLI 中调用云服务开通和应用部署两项技能，分别验证资源配置和现网状态。[查看两项技能的运行截图与结果](docs/test_records/integration/2026-12-15-codearts/README.md)
- **多设备现场网关**：当前主用 Windows x64 3.1.1（含蜂鸣器告警联动与多上行），支持 macOS 3.0.1，并在 [multi-platform](mini-pc-gateway/multi-platform/README.md) 建有国产 Linux 边缘板（RK3568/RK3588、RDK X5、LoongArch/RISC-V）适配框架（初赛阶段标为 `TODO_HARDWARE_TEST`）。

## 当前验证进度

| 环节 | 已有依据 | 仍需现场验证 |
| --- | --- | --- |
| 华为云码道 | 2026-12-15，Terraform 模拟测试 4 项通过、0 项失败。公网首页和健康接口正常，独立四站页尚未发布。[码道运行记录](docs/test_records/integration/2026-12-15-codearts/README.md) | RDS 和 DCS 托管实例开通、内网联调和四站页发布。 |
| Windows 小主机 ↔ 华为云 | 2026-12-11，`LAB-MINI-01`（Windows 3.1.1）完成心跳和连续上传测试。仅阻断网关 HTTPS，热点与 MQTT 保持在线。重启后 12 条缓存全部补传，确认数从 10,368 增至 10,380，待传和隔离均为 0。一次测试中，从网页点击消音到主板关闭蜂鸣器约 2.13 秒，到网页撤灯约 3.82 秒。[配对与补传](docs/test_records/NODE-01/2026-12-11-field-pairing-offline-replay/README.md) · [消音时间表](docs/test_records/NODE-01/2026-12-11-field-cloud-mute/README.md) | 多网卡 4G/5G 户外长测与二期国产 Linux 边缘板真机验收 |
| ESP32-S3 ↔ Windows 小主机 | 2026-12-11 实板运行 PR #39/#41 联合固件及 MQTT 状态上报修复（`34a66c1`），完成空白库 8 位机器码首次配对（首包 `boot_id=114, seq=360` 入云 `HTTP 200`）、重连自动授权、离线缓存补传与 `GPIO6=0` 消音确认闭环 | 已知角度可控倾转正样本（`≥ 3° / ≥ 6°`）及二期野外长期耐久 |
| NODE-01 实验室原型硬件与封装 | 已归档实验室直连模块框图（3.3V TFT / 5V 仅 SD、红灯、蜂鸣器 / 无物理按键、无外置保护器件）、v2.2 银白红字 3D 外壳、3 张实拍图、脱敏拆表成本清单（35 项 / `1,017.95` 元，单节点 `633.40` 元）与实板 `GPIO6=0` 消音验证 | 二期定制 PCB 电源防反接/TVS/保险丝与户外防水长期耐候 |
| 沙盘土壤门槛 | 12 月共测试 5 场，12 月 15 日用其中 4 场对照新旧规则。每版 32 组、38,402 个判定时点。无雨对照未触发，三场降雨均由土壤触发，双 IMU 未触发。50%、70%、100% 档首次蜂鸣分别提前 0.5、6.4–6.5、14.0 秒。[对照报告](docs/NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md) · [逐组数据](docs/experiments/NODE01_SANDBOX_REPLAY_2026-12-15.json) | 差值只反映程序触发时间。还需跨土样标定和独立滑移真值，才能评价预警提前量。 |
| 算法与边缘推理 | 已完成 [Atlas 200I DK A2 公开数据土壤与运动模型离线推理](experiments/atlas_public_sensor_v1/README.md)及 OpenCV 图像变化分析 | 独立真实测试集评价、现场实时视觉联动 |

公开现场页在 2026-12-06 截图核对时显示「暂无可见现场数据」。这反映的是访客可查看的样本范围；实验室的接入进度以设备日志、云端回执和实验记录为准。[工程交接日志](docs/engineering-handover-log.md) · [TinyQuake 实验记录](docs/team_handoffs/TINYQUAKE_PROGRESS_2026-10-20.md)

## 在本机运行

在 macOS 或 Linux 上准备 Git、Python 3.11+、Node.js 22.12+（或 Node.js 20.19+ 的 20.x 版本）和 npm。以下命令从全新检出启动网页和平台后端，首次运行需要联网安装依赖。

```bash
git clone https://github.com/Mason1035/ict-2026.git
cd ict-2026
./scripts/run-platform.sh
```

打开 <http://127.0.0.1:8000> 查看平台，打开 <http://127.0.0.1:8000/docs> 浏览 API。脚本会创建 Python 虚拟环境并构建前端，`Ctrl+C` 可停止服务。设备管理页 `/gateway-keys` 由单独的网关服务提供，部署说明见[网关云端维护](mini-pc-gateway/README.md#云端维护)。

## 部署到华为云

### 用项目技能开通 RDS 与 DCS，保留现网首页

在华为云码道或 Codex 打开仓库根目录。选择 [zhishao-cloud-services](.codeartsdoer/skills/zhishao-cloud-services/SKILL.md) 盘点已有 ECS 同一 VPC 的 PostgreSQL 和 Redis 并生成按需开通计划，再用 [zhishao-cloud-deploy](.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md) 验证应用候选版。付费开通和切换线上版本分别确认。

查看现网只需第一条命令。第二条命令需要已配置 SSH 的 Mac，仅验证隔离的网站候选版，无需购买云服务。

```bash
python3 scripts/huawei_cloud.py status
python3 scripts/huawei_cloud.py check --web-only
```

如果能用华为云 CloudShell 登录主机，可在 Mac 运行 `python3 scripts/huawei_cloud.py package-check`，按[CloudShell 验收步骤](deploy/huaweicloud/README.md#cloudshell-check)上传到已登录的目标主机。服务器无需安装 Node.js。

[开通、快速部署与本机演示](deploy/huaweicloud/README.md) · [四站云服务页本机联调截图](docs/readme-media/cloud-showcase.png)

云服务页只归档四个内置演示站的摘要，原始遥测和现场数据仍由现有平台保存。2026-12-12 已完成本机 PostgreSQL、Redis 联调，在华为云 Flexus L 实例通过隔离网站候选验收。此次验收未开通托管实例，未切换正式版本。

### 原有完整发布流程

本分支无参数运行 `deploy-web.command` 时只做网站候选检查。原有完整发布需显式添加 `--publish`，会切换整个站点并安装网关。云服务部署请使用上面的项目技能。

已有 `zhishao-fangzai` SSH 配置的项目管理员，可从仓库根目录检查候选版并发布网站。

```bash
./deploy-web.command --check
./deploy-web.command --publish
```

已有项目部署授权的开发者，在本地从仓库根目录构建前端并打包。平台包沿用服务器现有的 Python 依赖，依赖发生变化时需要管理员准备新环境。

```bash
(
  cd apps/geohazard-demo
  npm ci
  npm run build
)
export COPYFILE_DISABLE=1
tar --exclude=__pycache__ --exclude='*.pyc' -czf web.tar.gz \
  apps/geohazard-demo/dist apps/geohazard-demo/public \
  algorithm/B_revised edge_intake platform_backend/config \
  platform_backend/pyproject.toml platform_backend/src

tar -cf buzzer-cloud.tar mini-pc-gateway/cloud/{field_keys.py,gateway_api.py,keys.html,management.py}
```

把需要发布的归档通过 SCP 上传到已授权开发者的服务器家目录，SSH 登录后按需执行。管理页与告警 API 一起发布时使用 `edge` 命令。SSH 私钥、口令和服务器环境配置由项目负责人单独管理。

```bash
sudo -n /usr/local/sbin/ict-project-deploy web < ~/web.tar.gz
sudo -n /usr/local/sbin/ict-project-deploy edge < ~/buzzer-cloud.tar

# 只重启服务时，执行对应的一条
sudo -n /usr/bin/systemctl restart ict-2026-demo.service
sudo -n /usr/bin/systemctl restart ict-windows-edge.service
```

发布后检查网站健康接口和管理页，并用未登录请求确认告警查询返回 `401`。[网站健康检查](https://123.249.30.2/api/v1/health) · [设备与网关管理](https://123.249.30.2/gateway-keys)

## 验证

从仓库根目录进入前端目录后可运行下面两项检查。`npm test` 验证仿真引擎，`npm run build` 执行类型检查和生产构建。

```bash
cd apps/geohazard-demo
npm ci
npm test
npm run build
```

后端、算法与浏览器测试的环境和命令分别见[软件验收说明](docs/SOFTWARE_ACCEPTANCE_20261123.md)和[GitHub Actions 工作流](.github/workflows/software-acceptance.yml)。复查早期实验时，可以查阅[原版 README 中的回归命令与结果](https://github.com/Mason1035/ict-2026/blob/5fb0a4a269394e8c51eef622d4e15848ce171439/README.md#验证)。

暂存文档后，在仓库根目录执行 `python scripts/check_repo_links.py`，检查 Git 暂存区中的 Markdown 相对链接和标题锚点。挑战杯另有[公开版校验说明](challengecup-2027/README.md)，包括文件指纹、报送字段和数据核对。

## 仓库导航

| 用途 | 入口 |
| --- | --- |
| 核对当前进度与约定 | [阶段报告](PROJECT_STATUS_AND_READINESS.md) · [机器可读状态](project_status.json) · [共享契约](00_TEAM_SHARED_CONTRACT.pdf) · [工程决策](docs/decisions/README.md) |
| 准备参赛材料 | [两项竞赛对照](docs/competitions/README.md) · [华为 ICT 创新赛](docs/ict-2026-preliminary/README.md) · [挑战杯公开材料](challengecup-2027/README.md) |
| 装配与采购 | [硬件总览](hardware/README.md) · [主板接线](docs/wiring/NODE-01/README.md) · [外壳和打印文件](hardware/node01_enclosure/README.md) · [实物照片](hardware_images/README.md) · [实付清单](docs/reference/04_实验室硬件BOM与实付成本清单.md) |
| 开发设备固件 | [三个固件工程](firmware/README.md) · [NODE-01](firmware/node01/README.md) · [联网组件](firmware/node01/components/node_comm/) · [降雨控制器](firmware/SANDBOX01_Rain_Controller/README.md) |
| 接入与管理设备 | [现场网关](mini-pc-gateway/README.md) · [宿主适配](mini-pc-gateway/multi-platform/README.md) · [网关服务](mini-pc-gateway/cloud/) · [遥测协议](docs/protocols/telemetry_v2_edge_intake.md) · [边缘接入](edge_intake/README.md) |
| 修改监测平台 | [前端项目](apps/README.md) · [主界面](apps/geohazard-demo/README.md) · [独立演示候选](apps/geohazard-demo-dark/README.md) · [后端 API](platform_backend/README.md) |
| 运行与部署 | [脚本用途](scripts/README.md) · [板端与华为云部署](deploy/README.md) · [软件验收工作流](.github/workflows/software-acceptance.yml) |
| 研究模型与数据 | [算法和实验设计](algorithm/README.md) · [当前算法实现](algorithm/B_revised/README.md) · [物理仿真](physics_sim/README.md) · [训练框架](ai_training/README.md) · [软件实验](experiments/README.md) |
| 复核实测结论 | [沙盘实验](docs/experiments/README.md) · [实板与云端测试](docs/test_records/README.md) · [协议与回放](docs/protocols/README.md) |
| 追溯版本和分工 | [文档索引](docs/README.md) · [团队交接](team_handoffs/README.md) · [工程交接日志](docs/engineering-handover-log.md) · [基线与参考资料](docs/reference/README.md) |

硬件、固件、网关、前端与模型分别管理版本。跨模块接口和职责以团队共享契约为准，具体实验结论以对应日期的测试记录为准。

## 开源许可证与第三方声明

- 本项目主体源码（固件、多设备现场网关、前端界面、平台后端、仿真与硬件外壳工程）采用 **[MIT License](LICENSE)** 开源发布。
- 第三方开源组件、桌面客户端依赖及研究参考模型的许可声明，分别见 [mini-pc-gateway/THIRD-PARTY-NOTICES.txt](mini-pc-gateway/THIRD-PARTY-NOTICES.txt)、[firmware/tinyquake_esp32s3/THIRD_PARTY_NOTICES.md](firmware/tinyquake_esp32s3/THIRD_PARTY_NOTICES.md) 与 [docs/model_evaluation/tinyquake/THIRD_PARTY_NOTICES.md](docs/model_evaluation/tinyquake/THIRD_PARTY_NOTICES.md)。
