# 部署与验收入口

| 环境 | 入口 | 用途 |
| --- | --- | --- |
| 本地开发 | [本机运行](../README.md#在本机运行) · [脚本用途](../scripts/README.md) | 开发前端和 API，使用本机服务 |
| Atlas 板端 | [局域网演示](../docs/BOARD_LIVE_DEMO.md) · [服务配置](board/) | 查阅 Mosquitto、SQLite 与浏览器的板端演示配置。当前现场网关方案见 [ADR-0001](../docs/decisions/ADR-0001-multi-device-gateway-architecture.md) |
| 华为云 | [部署与回退说明](huaweicloud/README.md) · [Terraform 模板](huaweicloud/terraform/) | 核对资源、候选验收、发布及回退条件 |
| 现场网关 | [网关说明](../mini-pc-gateway/README.md) · [云端服务](../mini-pc-gateway/cloud/) | 查阅设备配对、上报与按次消音 |

## 码道双技能

| 任务 | 华为云码道 | Codex |
| --- | --- | --- |
| 云服务开通 | [服务技能](../.codeartsdoer/skills/zhishao-cloud-services/SKILL.md) | [服务技能](../.agents/skills/zhishao-cloud-services/SKILL.md) |
| 应用部署 | [部署技能](../.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md) | [部署技能](../.agents/skills/zhishao-cloud-deploy/SKILL.md) |

两套入口共用 [huawei_cloud.py](../scripts/huawei_cloud.py)。[2026 年 12 月 15 日实测](../docs/test_records/integration/2026-12-15-codearts/README.md)只执行了环境自检、离线模拟和公网只读检查。托管实例开通、候选联调与独立四站页发布仍待验证。凭据、绑定文件和 Terraform 状态保存在本地。
