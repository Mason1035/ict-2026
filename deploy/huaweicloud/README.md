# 智哨防灾 · 华为云服务开通与 ECS 快速部署

源码由 Codex 辅助开发。码道与 Codex 的项目技能调用同一套脚本。使用哪一个智能体、是否创建了托管实例、是否发布到 ECS，应分别按实际结果说明。所有命令都从仓库根目录执行。

**2026-12-15 [华为云码道 CLI 运行记录](../../docs/test_records/integration/2026-12-15-codearts/README.md)**。团队通过 `/skills` 分别运行了两项项目技能。云服务开通技能完成 4 项 Terraform 模拟测试，应用部署技能只读检查了现网。未创建付费实例，未切换网站版本。

| 现在可用的环境 | 推荐操作 | 可以验证的内容 |
| --- | --- | --- |
| 仅能访问官网 | `python3 scripts/huawei_cloud.py status` | 公开首页、健康接口、独立页面和云端读回状态，无需登录 |
| 本机有开发依赖 | [启动本机演示](#local-demo) | PostgreSQL 真实写入、Redis 读回与四站交互，使用模拟遥测 |
| 有现网 ECS 的 SSH 权限 | `python3 scripts/huawei_cloud.py check --web-only` | 临时上传和启动网站候选版，不切换现网 |
| 能用 CloudShell 登录现网主机，本机缺少 SSH 配置 | [构建并上传验收包](#cloudshell-check) | 复用相同的网站验收脚本，不传数据库凭据 |
| 已配置华为云 API 身份 | `inventory` 和 `plan` | 盘点同一 VPC 的可见实例、核对在售规格、预览按需计划 |
| 已开通且保有项目状态和 SSH 权限 | `python3 scripts/huawei_cloud.py check` | 通过 ECS 候选版实测托管服务的内网读写 |

首次使用时建议独立检出功能分支。已经开通过服务时，回到保留 Terraform 状态的原工作副本。请勿用全新目录重复开通。

```bash
git clone --branch feat/codearts-huaweicloud --single-branch --depth 1 https://github.com/Mason1035/ict-2026.git ict-2026-cloud
cd ict-2026-cloud
python3 scripts/huawei_cloud.py doctor
python3 scripts/huawei_cloud.py status
```

`doctor` 只检查工具、SSH 目标名称、云身份环境变量和 Terraform 状态是否存在，不证明已获得访问权限。`status` 仅通过 HTTPS 读取当前站点。独立页面返回 404 只能说明该入口尚未发布。

## 1. 调用项目技能

用码道 IDE 打开 `ict-2026-cloud` 根目录。在「技能与规则 → 项目级 → 技能」确认两项已启用。在代码智能体对话框输入 `/` 选择技能，再附上任务。可直接从本项目云服务页复制提示词。[码道项目技能文档](https://support.huaweicloud.com/usermanual-codeartsagent/codeartsagent_ug_0024.html)

使用 Codex 时打开相同目录，通过 [Codex 项目技能](https://developers.openai.com/codex/skills/)选择 [`$zhishao-cloud-services`](../../.agents/skills/zhishao-cloud-services/SKILL.md) 或 [`$zhishao-cloud-deploy`](../../.agents/skills/zhishao-cloud-deploy/SKILL.md)。两套入口共用操作步骤。若已由一个客户端完成操作，另一个客户端只需读取结果。

| 选择技能 | 可以直接交给智能体的任务 |
| --- | --- |
| [zhishao-cloud-services](../../.codeartsdoer/skills/zhishao-cloud-services/SKILL.md) | 盘点已有 ECS 同一 VPC 的 PostgreSQL 和 Redis，检查网络和在售规格，预览按需开通计划，停在付费确认前。无云身份时仅做模拟测试。 |
| [zhishao-cloud-deploy](../../.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md) | 保留当前首页，先检查网站候选版。若已开通，再验证四站归档与 Redis 读回，不切换线上服务。 |

要在演示中串联华为云已有技能，可先从技能市场或[华为云官方技能库](https://github.com/huaweicloud/huaweicloud-skills)启用所需技能并按对应说明完成本机认证。在同次对话中选用 [ECS 管理](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/computing/ecs/huawei-cloud-ecs-manage)查询目标、[Terraform 生成](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/devtools/terraform/huawei-cloud-terraform-generator)核对模板。创建后用 [RDS PostgreSQL 运维](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/database/rds/huawei-cloud-rds-pg-ops)与 [DCS 管理](https://github.com/huaweicloud/huaweicloud-skills/tree/master/skills/storage/dds-dcs/huawei-cloud-dds-dcs-instance-management)只读核对实例。已有 CodeArts Deploy 工程还可用[部署环境技能](https://support.huaweicloud.com/usermanual-deployman/deployman_hlp_4004.html)查看主机集群。

项目技能复用仓内发布脚本和锁定版本的华为云 Terraform Provider。无须再通过其他工具创建一套实例或第二次发布。下文命令与智能体使用的入口相同，已由智能体执行的步骤无需重做。

## 2. 核对环境

- Mac 需要 Python 3.11+、Node.js 22.12+、npm、Git 和 OpenSSH。SSH 使用已有的 `zhishao-fangzai` 别名与已验证的主机密钥，需要和原发布脚本相同的非交互管理权限。若别名不同，先设置 `export ICT_SSH_TARGET=自己的别名`。
- 本流程针对现有 `https://123.249.30.2/` 部署。ECS 需具备 systemd、Python 3.11+ 和 venv、Nginx HTTPS、`ict-2026-demo.service` 及指向已有 release 的 `/opt/ict-2026/current`。候选进程临时占用回环地址的 18000 端口。首次安装依赖需要 ECS 能访问华为云 PyPI 镜像。
- 开通侧需要 Terraform 1.7 至 1.x（本地验证使用 1.12.2）。用华为云控制台确认**同一个 ECS** 的区域 ID 和实例 UUID。使用具备目标项目 ECS、VPC 和子网读取、规格查询、专属安全组及规则创建、RDS 实例/账号/数据库和 DCS 实例管理权限的身份。
- 开通侧使用 [Provider 支持的认证方式](https://github.com/huaweicloud/terraform-provider-huaweicloud/blob/master/docs/index.md)。例如操作者在本机通过安全方式将 `HW_ACCESS_KEY` 和 `HW_SECRET_KEY` 注入运行计划的终端，临时凭据另设 `HW_SECURITY_TOKEN`。SSH 与站点管理员账号不能替代华为云 API 身份。不要在对话、源码、录屏、命令历史或 CI 日志中粘贴密钥。IDE 和终端的环境可能不同。
- `deploy/huaweicloud/terraform/` 下的状态、备份和计划含明文凭据。保存在访问受限且加密的工作盘，妥善备份，禁止提交、上传、发给智能体或用 `terraform output -json` 展示。每套环境用自己的工作副本。已有开通状态时回到原目录，不要另建一份重复开通。

## 3. 预览和开通

**使用 Flexus 应用服务器 L 实例时**，从 Flexus 控制台核对目标公网 IP，用底层[云主机 ID](https://support.huaweicloud.com/api-flexusl/query_server_0001.html)作为 `--ecs-id`。L 实例套餐 ID 不能代替云主机 ID。同区域、同账号建议复用 L 实例所在的 `vpc-default-smb`，详见[华为云内网连通说明](https://support.huaweicloud.com/flexusl_faq/faq_network_0004.html)。若当前身份或 Provider 无法查询该主机及其子网，停止自动开通，先核对实例类型和查询权限。

仅有控制台登录时，可在同一区域只读查看「云数据库 RDS → 实例管理」和「分布式缓存服务 Redis 版 → 缓存管理」。核对企业项目和筛选条件。看到产品总览或访问失败时，不能判断实例数量。能登录 CloudShell 并不代表本机已有 Terraform 的云 API 身份。

先运行模拟验收。首次初始化需要下载锁定的 Provider，模拟用例不查询云账号。后两条命令需要 ECS 的真实区域和实例 UUID，以及读取目标网络、实例和规格的权限。

```bash
python3 scripts/huawei_cloud.py validate
python3 scripts/huawei_cloud.py inventory --region cn-north-4 --ecs-id "替换为实际的ECS实例UUID"
python3 scripts/huawei_cloud.py plan --region cn-north-4 --ecs-id "替换为实际的ECS实例UUID"
```

`inventory` 只读盘点并删除临时计划。统计范围限当前身份可见的同一 VPC。查询失败时不可按零实例处理。`plan` 重新盘点并检查规格，若将重复新建同名实例则停止。只保存完整创建计划，不自动接管其他项目的实例。

| 项目 | 计划内容 |
| --- | --- |
| 现有 ECS | 只读匹配网卡，复用 VPC、子网，默认同可用区。只支持 RFC 1918 内网 IPv4。 |
| RDS | 按需单机 PostgreSQL 15，默认 `rds.pg.n1.large.2`、40 GB CLOUDSSD。创建专用安全组，仅允许该 ECS 内网地址访问 TCP 5432。专用库 `zhishao_demo` 的所有者是 `zhishao_app`。 |
| DCS | 按需单机 Redis 6.0，默认 0.125 GB，按可用区筛选规格，独立口令及 ECS 单地址白名单。 |
| 发布绑定 | 不申请公网 IP。只发送应用账号和 Redis 所需配置，不发送云 API 密钥或 PostgreSQL 管理口令。 |

多网卡时设 `TF_VAR_ecs_private_ip`，缺货时用目标区域实际支持的 `TF_VAR_service_az`、`TF_VAR_pg_version`、`TF_VAR_pg_flavor`、`TF_VAR_redis_gb` 重新规划，例如 `export TF_VAR_redis_gb=0.25`。如选择其他可用区，确认网络和流量费用。项目命令会拒绝对原有托管资源进行更新、替换或删除的计划。

**下列操作可能产生持续费用。** 先在[华为云价格计算器](https://www.huaweicloud.com/pricing/index)和控制台核对按需价格、配额及目标区域。获得明确授权后，在同一目录一小时内执行已保存的计划。若计划失效或已变更，重新预览并确认。

```bash
python3 scripts/huawei_cloud.py apply --confirm-cost
```

部分开通失败时，已经创建的资源可能继续计费。先核对控制台和原目录的状态，修复后再生成计划。不要清空状态或盲目重试。

## 4. 验收候选版与发布

还未开通数据库时，只检查网站即可。脚本会先确认 SSH 和当前服务可用，再构建独立页面、复制现网前端，在临时目录启动候选版。候选版禁用 MQTT，拦截写请求。检查首页、样式、脚本和健康接口后清理，不重启正式服务或安装现场网关。

```bash
python3 scripts/huawei_cloud.py check --web-only
```

开通后回到持有 Terraform 状态的项目目录做完整检查。

```bash
python3 scripts/huawei_cloud.py check
```

完整检查会先核对 SSH 主机与开通时的 ECS 内网地址。候选进程使用 PostgreSQL 会话临时表和独立的 Redis 临时键，进程退出后临时表消失，缓存最长 30 秒过期。看到「四站 PostgreSQL 归档和 Redis 读回通过」与「候选版检查通过」即可停下。原站保持运行。

**只有获得单独发布授权后**才执行相应的一条发布命令。发布会重新运行候选验收，然后切换网站后端并重启服务，可能短暂中断访问。已有云服务配置时不允许仅网站发布。

```bash
# 已开通 RDS 和 DCS，确认绑定并发布
python3 scripts/huawei_cloud.py publish --confirm-publish

# 或尚未开通，仅发布网站，页面会显示未启用
python3 scripts/huawei_cloud.py publish --web-only --confirm-publish
```

- 发布包带上本分支后端、算法和独立云服务页面，复用现网整套 `dist` 和 `public`。切换前对比 HTTPS 首页与当前 release。若不一致，先核实 Nginx 指向和 ECS 版本。现有现场网关、配对、蜂鸣器和数据库均不迁移。若 ECS 含仓库外的后端改动，需在发布前合并确认。
- 应用配置落到 ECS 的 `/etc/ict-2026-cloud.env`（0600），由 `ict-2026-demo.service.d/90-zhishao-cloud.conf` 引入。站内 HTTPS 首页、页面资源、健康状态或四站读回失败时，脚本尝试恢复旧链接和原服务配置并检查旧版。若只有 Mac 的外网复查失败，服务器可能已发布，先复核站点，避免重复切换。
- 发布后用 `python3 scripts/huawei_cloud.py status` 复查。新入口为 `https://123.249.30.2/assets/zhishao-cloud/index.html`。为保留线上版本，此流程不往原首页插入按钮。完整构建本分支时可由首页「云服务」进入。绑定成功后应显示「华为云服务」「4 / 4 站」「已归档」「缓存命中」。选择站点查看最近 24 条摘要，切换湿润度、地表倾斜和演示指数。
- 演示结束后，若不再需要付费服务，先由管理员停用上述专用绑定并确认平台回到本地存储，再核对项目专用实例、备份和计费项，按需导出数据并在控制台释放。只关闭网页或停止后台进程不会释放资源。脚本无自动销毁步骤。

<a id="cloudshell-check"></a>

### 用 CloudShell 在 Flexus L 或 ECS 上验收网站

适用于已部署本项目的华为云主机。需要在控制台完成云账号和主机两次身份验证，具备运行临时 systemd 服务的权限。验收包只支持网站候选检查，不能通过追加选项发布或绑定数据库。

1. 在 Mac 的仓库根目录运行 `python3 scripts/huawei_cloud.py package-check`。命令从当前 Git 提交取应用文件，构建独立页面，输出 `work/cloudshell.*/zhishao-check-*.tar.gz` 的实际路径。待验收的应用改动应先提交到功能分支。
2. 在华为云控制台核对区域、实例名与公网 IP。选择「远程登录 → CloudShell 登录」，在华为云页面完成主机认证，勾选「打开远程主机文件树」。确认目标无误后，在远端执行下段命令，保留同一终端。

```bash
unset stage
test -L /opt/ict-2026/current && systemctl is-active --quiet ict-2026-demo.service &&
  stage=$(mktemp -d /var/tmp/ict-2026-web.XXXXXXXX) && echo "$stage"
```

3. 如果终端没有输出新目录，先核查服务。展开远程文件树的 `/var/tmp`，刷新后**先左键选中新目录，再右键选择「上传文件」**。只上传第一步生成的单个压缩包。[华为云文件传输说明](https://support.huaweicloud.com/usermanual-flexusl/flexusl_0011.html)
4. 上传完成后在同一终端粘贴下面这段命令。只使用自己从可信代码生成的包。

```bash
(
  set -euo pipefail
  umask 022
  [[ "$stage" =~ ^/var/tmp/ict-2026-web\.[[:alnum:]]+$ && -O "$stage" && ! -L "$stage" ]]
  files=("$stage"/zhishao-check-*.tar.gz)
  [[ ${#files[@]} == 1 && -f "${files[0]}" && ! -L "${files[0]}" ]]
  tar -xzf "${files[0]}" -C "$stage" --no-same-owner --no-same-permissions check.sh web.tar.gz SHA256SUMS
  bash "$stage/check.sh"
  test ! -e "$stage"
  systemctl is-active ict-2026-demo.service
)
```

基础依赖声明相同时，网站候选版只读复用已安装的 Python 依赖，从独立目录加载新代码。依赖不同时会在候选目录创建临时虚拟环境。看到「候选版检查通过」和 `active` 表明网站资源与后端通过验收，当前网站仍在运行。验收脚本会清理临时进程、临时发布目录及上传目录。若在脚本启动前中断，检查本次创建的目录是否有遗留文件。

## 5. 说明数据来源

SQLite 保留原始记录。后台只读取 `DEMO-OBS` 的四个内置 `MOCK / TEST_ONLY` 演示站，按记录 ID 去重写入 PostgreSQL 的 `zhishao_showcase_v1`，提交后将每站最近 24 条缓存到 Redis。默认关闭同步。华为云模式下 PostgreSQL 使用 `sslmode=require`，Redis 使用带密码的内网连接，未配置 TLS。此模板仅用于演示摘要，不上传现场记录、密钥、视频或图片。

- `GET /api/v1/health` 的 `cloud` 返回模式、状态、候选标记和最近记录时间。只有 `mode=huaweicloud`、`state=connected` 且 `preview=false` 才表示正式云端连接。
- `GET /api/v1/dashboard?include_cloud=true` 中 `cloud.via=redis` 表示取回并核对了缓存。异常时短暂展示最近一次数据库已提交的查询快照，过期后清空。现场采集不依赖该路径。
- 答辩时可以先展示码道内的技能调用与脱敏计划，再展示已创建实例的运行状态、候选验收和四站趋势。只做了模拟验证或本机联调时，按实际完成范围说明。

下图为**本机 PostgreSQL 与 Redis 联调**，未连接华为云托管实例。

![本机四站观测、缓存命中及码道提示词入口](../../docs/readme-media/cloud-showcase.png)

<a id="local-demo"></a>

## 6. 启动本机四站演示

在 Mac 或 Linux 上使用普通用户。准备 Python 3.11+、Node.js 22.12+ 和 `redis-server`。若 PATH 已有 PostgreSQL 的 `initdb` 和 `postgres`，安装依赖时可省略 `pgserver`。脚本只监听本机回环地址，不使用正式数据库配置，不需要登录华为云。

```bash
python3 -m venv work/cloud-venv
source work/cloud-venv/bin/activate
python3 -m pip install -e './platform_backend[dev,cloud]' pgserver==0.1.4
(cd apps/geohazard-demo && npm ci && npm run build)
python3 scripts/preview_cloud.py --open
```

打开终端显示的地址，选择「持续暴雨入渗」和「地表倾斜」，再切换「华为云码道」或「Codex」复制任务提示词。按 Ctrl+C 结束服务并清理本次数据。只做自动验收可将 `--open` 换成 `--check`。

运行 `python3 -m pytest deploy/huaweicloud/tests -q` 检查开通和发布逻辑。独立的数据库集成用例需按 [CI 设置](../../.github/workflows/software-acceptance.yml)提供回环测试服务，缺少服务时会跳过。浏览器验收可用 `python3 scripts/preview_cloud.py --port 18286` 启动，再在另一终端从 `apps/geohazard-demo` 执行 `node tests/cloud-preview.mjs`。需要 Playwright Chromium 或通过 `CHROME_BIN` 指定本机 Chrome。
