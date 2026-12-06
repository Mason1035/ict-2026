# 智哨防灾：开发仓库

## 公网演示

- [监测面板](https://123.249.30.2/)
- [三维仿真沙盘](https://123.249.30.2/?mode=local)
- [现场监测大屏](https://123.249.30.2/?mode=field)
- [设备与网关管理、API 密钥签发](https://123.249.30.2/gateway-keys)
- [在线计算 ESP32 机器码（管理员）](https://123.249.30.2/gateway-keys#pairing)
- [Windows x64 热点客户端](https://123.249.30.2/downloads/zhishao-windows-x64.zip)

2026-12-06 新增 Windows 小主机网关。ESP32 接入热点并获准后，通过 MQTT 上传到本地队列，再由小主机通过 HTTPS 补传到华为云。管理员登记站点、签发密钥并复制配置，现场人员在 Windows 客户端导入。首页可切换演示、现场和研究回放。现场数据标记为 `REAL / TEST_ONLY`，管理员按站点控制公开范围。详见[部署、接口与权限](mini-pc-gateway/README.md)和[现场使用说明](mini-pc-gateway/Windows接线与使用.txt)。

**现场配对版（开发分支）**　ESP32-S3 `0.3.0-field-pairing` 与 Windows 网关 3.0 使用固定热点和 MQTT 凭据，首次接入需输入设备的八位机器码。配套固件和客户端由同一批次私有配置构建。上方公网下载入口为此前部署的版本。[构建与制签说明](mini-pc-gateway/README.md#构建) · [现场配对步骤](mini-pc-gateway/Windows接线与使用.txt)

**实验室联调进度（2026-12-06）**　现场串口确认 NODE-01 正在 `ota_1` 运行 `0.3.0-field-pairing`，OTA 状态为 `VALID`。Windows 网关已发现实板，界面显示“待配对”，上次 MQTT 接入时间为 19:50:58。此前现场人员已验证公网 API 密钥；本次截图仍有心跳连接失败提示。首次配对成功、重连后自动授权和首条实板遥测入云待现场确认。[现场操作说明](mini-pc-gateway/Windows接线与使用.txt) · [当日较早的联调记录](docs/engineering-handover-log.md#2026-12-06--实验室网关与-node-01-联调)

2026-12-04，已将 `f231343` 的 Vue 前端和 FastAPI 后端部署到华为云。两个入口可直接打开，旧 HTTP 地址会跳转到 HTTPS，证书已配置自动续期。监测面板展示 `MOCK / TEST_ONLY` 演示遥测，三维沙盘在浏览器中独立运行。详见[当日部署与验证记录](docs/engineering-handover-log.md#2026-12-04--公网演示部署与-https)。

当前已有本地多模态监测平台、MQTT 遥测接入、图像/OpenCV 基线、合成模拟与训练基础设施骨架。平台支持配置、遥测、告警和视觉证据持久化；正式模型训练及真实设备、Atlas、云端的完整联调仍待完成。
2026-10-19 新增[土壤模型＋运动模型＋规则融合研究入口](ai_training/MULTIMODAL.md)：
已用公开实测序列拟合两个辅助预测模型；尚无自采CSV，未训练本地滑移分类或标定告警阈值。
项目名称：**智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统**。

2026-10-20 新增 [TinyQuake / ESP32 进度交接](docs/team_handoffs/TINYQUAKE_PROGRESS_2026-10-20.md)：官方 CNN 桌面评估、独立参考固件及平台实验通道已交付；实板与双 IMU 验证待完成。[模型与烧录接入步骤](docs/model_evaluation/TINYQUAKE_ESP32_GUIDE.md)。

2026-11-21 新增[项目状态与证据边界](docs/team_handoffs/PROJECT_STATUS_2026-11-21.md)：分开说明仓库静态实现（main 0e6e552）、2026-11-16 板端 10 条 MOCK/TEST_ONLY 测试遥测闭环人工验收、2026-11-19 正式 NODE-01 握手未执行，以及 11-21 尚未复核的在线状态；未校准，不是正式预警。

最高依据：[00_TEAM_SHARED_CONTRACT.pdf](docs/00_TEAM_SHARED_CONTRACT.pdf)。
个人文档、交付契约、README 或代码发生冲突时，以 00 为准；正式资料只读。

本地多模态平台：[FastAPI 后端与运行说明](platform_backend/README.md)，从仓库根目录执行 `./scripts/run-platform.sh`，打开 `http://127.0.0.1:8000`。脚本自动准备依赖并在页面源码更新后重新构建。[Vue 指挥中心](apps/geohazard-demo/README.md) 默认读取后端，独立本地演示可从页脚进入。ESP32 的 MQTT 接收端已实现，独立 TinyQuake 参考固件已通过构建，真板联调尚未执行，详见 [ESP32 接入状态](platform_backend/README.md#esp32-接入状态)。

| 路径 | Owner | 当前用途和状态 |
|---|---|---|
| `docs/` | A/B/C | 00 共享契约、01/02/03 个人文档、04 资产表，文档基线 1.0 |
| [physics_sim/](physics_sim/README.md) | C 何宇轩 | 0.1.1 合成观测生成器；第一阶段软件已验证，PRE_B / TODO_CALIBRATION |
| [team_handoffs/B_revised/](team_handoffs/B_revised/README.md) | B 张鹏飞 | B-adaptation-0.1；DEMO_ONLY Risk、TEST_ONLY fixture、DRAFT 正式训练契约 |
| `team_handoffs/B_original/` | B | 原始交付归档，保留，不作为新正式契约入口 |
| [ai_training/](ai_training/README.md) | C 何宇轩 | 0.1.1 正式骨架；另增 multimodal 0.1.0 公开实测双分支研究模型与规则融合，待本地适配 |
| [edge_intake/](edge_intake/README.md) | C 何宇轩 | 0.1.0；已验证 v2 对象的内存接收边界，Mock 四例通过；生产下游未实现 |
| [platform_backend/](platform_backend/README.md) | C 何宇轩 | 0.3.0 本地软件平台；FastAPI、SQLite、MQTT 接收、图像/OpenCV、历史与告警 API；真实 Atlas/云与正式融合未接入 |
| [apps/geohazard-demo/](apps/geohazard-demo/README.md) | C 何宇轩 | 1.2.0 后端平台页面与独立本地演示；来源与未知值明确区分 |
| `outputs/`、模块内 `outputs/` | 验证记录 | 历史/新软件验证产物；合成数据与测试 checkpoint 不等于真实数据/正式模型 |
| `work/` | 本地环境 | 开发虚拟环境，不作为项目交付或真实实验数据 |

详细事实、证据、职责、阻塞项与依赖路线见：

- [PROJECT_STATUS_AND_READINESS.md](PROJECT_STATUS_AND_READINESS.md)
- [project_status.json](project_status.json)

各模块独立版本化；没有用单一版本号代表整个项目。model_version、正式 dataset_version、
calibration_version 当前均为 null。A 的真实数据与 B 的正式科学契约仍未完成交接。

正式主线：A Real Data + B Formal Contract + 经约束/校准的 C Synthetic → C Adapter → Dataset →
Training/Evaluation → Model Artifact → ONNX/Parity → ATC/OM/ACL → Atlas。
目前只能运行其中的软件骨架与模拟段。

独立旁路：B Demo Rules → Rule-distillation Fixture → C TEST_ONLY Reader。
其四特征、代理标签、demo split 不能约束 physics_sim 或成为正式训练默认值。

2026-10-05 新增接入支线：Validated raw Telemetry 同时分给 B Feature/Risk 与 C Edge Intake。
C 的新入口保留 payload、三元身份、MOCK sidecar 与 null；仅表示内存接收，不是可靠持久化确认。
A 当前 he_adapter.py 仍指向 RealAdapter，需由李青原切换至新入口后重跑三人 Mock。
接口说明见 [telemetry_v2_edge_intake.md](docs/protocols/telemetry_v2_edge_intake.md)。

## 验证

以下从根目录运行，使用现有 Python 环境。完整回归不包含历史 outputs 中的源码副本。

```bash
PYTHONPATH='team_handoffs/B_revised/队员B_算法开发交付:team_handoffs/B_revised:ai_training/src' \
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/zhifang_mpl \
work/.venv/bin/python -m pytest -c ai_training/pyproject.toml \
  'team_handoffs/B_revised/队员B_算法开发交付/tests' \
  team_handoffs/B_revised/tests ai_training/tests physics_sim/tests -q

PYTHONPATH=ai_training/src PYTHONDONTWRITEBYTECODE=1 work/.venv/bin/python \
  ai_training/scripts/validate_b_handoff.py \
  --handoff-root team_handoffs/B_revised \
  --artifact team_handoffs/B_revised/artifacts/rule_distillation_demo

PYTHONPATH=ai_training/src PYTHONDONTWRITEBYTECODE=1 work/.venv/bin/python \
  ai_training/scripts/validate_framework.py --self-test
```

2026-09-25 实际回归：210 passed / 0 failed / 0 skipped，另有 20 subtests passed。
软件测试通过不是灾害预警性能验证。正式模型、独立真实 Test、ONNX 导出和 Atlas 部署未执行。
未来 meaningful change 更新对应模块 README/CHANGELOG，并同步总状态；不改写历史测试记录。

2026-10-05 本轮相关验证（stdlib，无新增依赖）：

```bash
PYTHONDONTWRITEBYTECODE=1 work/.venv/bin/python -m pytest edge_intake/tests -q
PYTHONDONTWRITEBYTECODE=1 work/.venv/bin/python -m edge_intake.scripts.verify_mock_intake
```

实际 37 passed / 0 failed；M01/M02/M07 各接收 1 次，M08 四拒绝后入口 0 调用。
[测试记录](docs/test_records/integration/2026-10-05_edge_intake_v0.1.0/README.md)含固定 A 源码、输入与 C 代码 hash。
三人 Mock `NOT_RUN`，生产 Validator、持久化、Atlas/MQTT/Cloud `NOT_IMPLEMENTED`。
