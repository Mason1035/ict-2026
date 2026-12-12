# 用码道为智哨防灾开通云服务、部署到已有 ECS

先在**能登录现有 ECS 的 Mac mini** 做一次网站候选检查。通过后再考虑按需购买 RDS 和 DCS。所有命令从同一个仓库根目录执行。单独开一个目录，保留 Mac mini 上还没推送的页面和本地配置。

```bash
git clone --branch feat/codearts-huaweicloud --single-branch --depth 1 https://github.com/Mason1035/ict-2026.git ict-2026-cloud
cd ict-2026-cloud
python3 scripts/huawei_cloud.py doctor
python3 scripts/huawei_cloud.py check --web-only
```

`doctor` 只查本机工具、SSH 目标名称和开通状态是否存在。`check --web-only` 无需 Terraform 或华为云 API 密钥。它在 Mac 上构建独立页面，上传到 ECS 的临时目录，复制现网前端，用独立数据目录启动候选后端，检查首页、脚本、样式和健康接口后清理。**不会切换线上服务，也不验证数据库。** 请勿双击旧的 `deploy-web.command`，它默认完整发布网站和网关。

## 1. 在华为云码道中调用

用码道 IDE 打开 `ict-2026-cloud` 根目录。在「技能与规则 → 项目级 → 技能」确认两项已启用。在代码智能体对话框输入 `/` 选择技能，再附上任务。可直接从本项目云服务页复制提示词。[码道项目技能文档](https://support.huaweicloud.com/usermanual-codeartsagent/codeartsagent_ug_0024.html)

| 选择技能 | 可以直接交给智能体的任务 |
| --- | --- |
| [zhishao-cloud-services](../../.codeartsdoer/skills/zhishao-cloud-services/SKILL.md) | 检查已有 ECS 的网络和在售规格，预览 PostgreSQL 和 Redis 按需开通计划，停在付费确认前。 |
| [zhishao-cloud-deploy](../../.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md) | 保留当前首页，先检查网站候选版。若已开通，再验证四站归档与 Redis 读回，不切换线上服务。 |

要在演示中串联华为云已有技能，可先从技能市场或[华为云官方技能库](https://github.com/huaweicloud/huaweicloud-skills)启用所需技能并按对应说明完成本机认证。在同次对话中选用 [ECS 管理](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/computing/ecs/huawei-cloud-ecs-manage)查询目标、[Terraform 生成](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/devtools/terraform/huawei-cloud-terraform-generator)核对模板。创建后用 [RDS PostgreSQL 运维](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/database/rds/huawei-cloud-rds-pg-ops)与 [DCS 管理](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/storage/dds-dcs/huawei-cloud-dds-dcs-instance-management)只读核对实例。已有 CodeArts Deploy 工程还可用[部署环境技能](https://support.huaweicloud.com/usermanual-deployman/deployman_hlp_4004.html)查看主机集群。

项目技能复用仓内发布脚本和锁定版本的华为云 Terraform Provider。无须再通过其他工具创建一套实例或第二次发布。下文命令与智能体使用的入口相同，已由智能体执行的步骤无需重做。

## 2. 核对环境

- Mac 需要 Python 3.11+、Node.js 22.12+、npm、Git 和 OpenSSH。SSH 使用已有的 `zhishao-fangzai` 别名与已验证的主机密钥，需要和原发布脚本相同的非交互管理权限。若别名不同，先设置 `export ICT_SSH_TARGET=自己的别名`。
- 本流程针对现有 `https://123.249.30.2/` 部署。ECS 需具备 systemd、Python 3.11+ 和 venv、Nginx HTTPS、`ict-2026-demo.service` 及指向已有 release 的 `/opt/ict-2026/current`。候选进程临时占用回环地址的 18000 端口。首次安装依赖需要 ECS 能访问华为云 PyPI 镜像。
- 开通侧需要 Terraform 1.7 至 1.x（本地验证使用 1.12.2）。用华为云控制台确认**同一个 ECS** 的区域 ID 和实例 UUID。使用具备目标项目 ECS、VPC 和子网读取、规格查询、专属安全组及规则创建、RDS 实例/账号/数据库和 DCS 实例管理权限的身份。
- 在本机通过安全方式将 `HW_ACCESS_KEY` 和 `HW_SECRET_KEY` 注入运行计划的终端，临时凭据另设 `HW_SECURITY_TOKEN`。[Provider 认证说明](https://github.com/huaweicloud/terraform-provider-huaweicloud/blob/master/docs/index.md)。不要在对话、源码、录屏、命令历史或 CI 日志中粘贴密钥。IDE 和终端的环境可能不同。
- `deploy/huaweicloud/terraform/` 下的状态、备份和计划含明文凭据。保存在访问受限且加密的工作盘，妥善备份，禁止提交、上传、发给智能体或用 `terraform output -json` 展示。每套环境用自己的工作副本。已有开通状态时回到原目录，不要另建一份重复开通。

## 3. 预览和开通

先跑不调用华为云 API 的模拟验证，再把示例区域和 UUID 替换为控制台实际值。第二条命令读取真实 ECS 和在售规格，生成本地计划，尚未创建实例。

```bash
python3 scripts/huawei_cloud.py validate
python3 scripts/huawei_cloud.py plan --region cn-north-4 --ecs-id "替换为实际的ECS实例UUID"
```

| 项目 | 计划内容 |
| --- | --- |
| 现有 ECS | 只读匹配网卡，复用 VPC、子网，默认同可用区。只支持 RFC 1918 内网 IPv4。 |
| RDS | 按需单机 PostgreSQL 15，默认 `rds.pg.n1.large.2`、40 GB CLOUDSSD。创建专用安全组，仅允许该 ECS 内网地址访问 TCP 5432。专用库 `zhishao_demo` 的所有者是 `zhishao_app`。 |
| DCS | 按需单机 Redis 6.0，默认 0.125 GB，按可用区筛选规格，独立口令及 ECS 单地址白名单。 |
| 发布绑定 | 不申请公网 IP。只发送应用账号和 Redis 所需配置，不发送云 API 密钥或 PostgreSQL 管理口令。 |

多网卡时设 `TF_VAR_ecs_private_ip`，缺货时用目标区域实际支持的 `TF_VAR_service_az`、`TF_VAR_pg_version`、`TF_VAR_pg_flavor`、`TF_VAR_redis_gb` 重新规划，例如 `export TF_VAR_redis_gb=0.25`。如选择其他可用区，确认网络和流量费用。项目命令会拒绝对原有托管资源进行更新、替换或删除的计划。

**下列操作开始计费。** 在控制台核对规格、按需单价、配额、账户余额和目标区域，明确同意后，在同一目录一小时内执行已保存的计划。若计划失效，重新预览并确认。

```bash
python3 scripts/huawei_cloud.py apply --confirm-cost
```

部分开通失败时，已经创建的资源可能继续计费。先核对控制台和原目录的状态，修复后再生成计划。不要清空状态或盲目重试。

## 4. 验收候选版与发布

```bash
python3 scripts/huawei_cloud.py check
```

完整检查会先核对 SSH 主机与开通时的 ECS 内网地址。候选进程使用 PostgreSQL 会话临时表和独立的 Redis 临时键，进程退出后临时表消失，缓存最长 30 秒过期。看到「四站 PostgreSQL 归档和 Redis 读回通过」与「候选版检查通过」即可停下。原站保持运行。

**只有获得单独发布授权后**才执行下面一条。发布会重新运行候选验收，然后切换网站后端并重启服务，可能短暂中断访问。

```bash
python3 scripts/huawei_cloud.py publish --confirm-publish
```

- 发布包带上本分支后端、算法和独立云服务页面，复用现网整套 `dist` 和 `public`。切换前对比 HTTPS 首页与当前 release。若不一致，先核实 Nginx 指向和 ECS 版本。现有现场网关、配对、蜂鸣器和数据库均不迁移。若 ECS 含仓库外的后端改动，需在发布前合并确认。
- 应用配置落到 ECS 的 `/etc/ict-2026-cloud.env`（0600），由 `ict-2026-demo.service.d/90-zhishao-cloud.conf` 引入。站内 HTTPS 首页、页面资源、健康状态或四站读回失败时，脚本尝试恢复旧链接和原服务配置并检查旧版。若只有 Mac 的外网复查失败，服务器可能已发布，先复核站点，避免重复切换。
- 正式发布成功后直接打开 `https://123.249.30.2/assets/zhishao-cloud/index.html`。为保留线上版本，此流程不往原首页插入按钮。完整构建本分支时可由首页「云服务」进入。已发布页面应显示「华为云服务」「4 / 4 站」「已归档」「缓存命中」。选择站点查看最近 24 条摘要，切换湿润度、地表倾斜和演示指数。
- 演示结束后，若不再需要付费服务，先由管理员停用上述专用绑定并确认平台回到本地存储，再核对项目专用实例、备份和计费项，按需导出数据并在控制台释放。只关闭网页或停止后台进程不会释放资源。脚本无自动销毁步骤。

## 5. 说明数据来源

SQLite 保留原始记录。后台只读取 `DEMO-OBS` 的四个内置 `MOCK / TEST_ONLY` 演示站，按记录 ID 去重写入 PostgreSQL 的 `zhishao_showcase_v1`，提交后将每站最近 24 条缓存到 Redis。默认关闭同步。华为云模式下 PostgreSQL 使用 `sslmode=require`，Redis 使用带密码的内网连接，未配置 TLS。此模板仅用于演示摘要，不上传现场记录、密钥、视频或图片。

- `GET /api/v1/health` 的 `cloud` 返回模式、状态、候选标记和最近记录时间。只有 `mode=huaweicloud`、`state=connected` 且 `preview=false` 才表示正式云端连接。
- `GET /api/v1/dashboard?include_cloud=true` 中 `cloud.via=redis` 表示取回并核对了缓存。异常时短暂展示最近一次数据库已提交的查询快照，过期后清空。现场采集不依赖该路径。
- 答辩时可以先展示码道内的技能调用与脱敏计划，再展示已创建实例的运行状态、候选验收和四站趋势。只做了模拟验证或本机联调时，按实际完成范围说明。

下图为**本机 PostgreSQL 与 Redis 联调**，未连接华为云托管实例。

![本机四站观测、缓存命中及码道提示词入口](../../docs/readme-media/cloud-showcase.png)

如需本机复现，准备仅供测试的本地 PostgreSQL、Redis 和 Python 虚拟环境，按 [CI 中的本地服务设置](../../.github/workflows/software-acceptance.yml)注入 `GEOHAZARD_RDS_HOST`、`GEOHAZARD_RDS_DATABASE`、`GEOHAZARD_RDS_USER`、`GEOHAZARD_RDS_PASSWORD`、`GEOHAZARD_DCS_HOST`、`GEOHAZARD_DCS_PASSWORD`。两个主机都用 `127.0.0.1`，非默认端口另设 `GEOHAZARD_RDS_PORT` 与 `GEOHAZARD_DCS_PORT`。

```bash
python3 -m pip install -e './platform_backend[dev,cloud]'
python3 -m pytest deploy/huaweicloud/tests -q
(cd apps/geohazard-demo && npm ci && npm run build)
GEOHAZARD_DATA_DIR="$(mktemp -d)" GEOHAZARD_CLOUD_MODE=local GEOHAZARD_CLOUD_PREVIEW=1 python3 -m uvicorn geohazard_platform.main:app --host 127.0.0.1 --port 8000
```

打开 [本机云服务页](http://127.0.0.1:8000/assets/zhishao-cloud/index.html)。标有「本机联调」时只代表本地读写通过。
