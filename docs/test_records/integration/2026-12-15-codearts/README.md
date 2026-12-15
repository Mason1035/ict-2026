# 华为云码道两项项目技能运行记录

2026 年 12 月 15 日，团队在 Windows 上使用华为云码道 CLI 26.12.5，分别调用了云服务开通技能和应用部署技能。**Terraform 模拟测试通过 4 项，失败 0 项。公网首页和健康接口正常，独立四站页尚未发布。**

| 技能 | 运行范围 | 结果 |
| --- | --- | --- |
| [zhishao-cloud-services](../../../../.codeartsdoer/skills/zhishao-cloud-services/SKILL.md) | 环境自检、离线验证资源配置 | PASS，4 项测试通过 |
| [zhishao-cloud-deploy](../../../../.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md) | 环境自检、只读检查现网 | PASS，已核实三个公开入口的状态 |

本次没有开通 RDS 或 DCS，没有登录服务器、切换版本或写入现网数据。**托管实例创建、云端内网读写与四站页发布均为 NOT TESTED。** 12 月 12 日的 Flexus L 网站隔离验收和本机 PostgreSQL、Redis 四站联调另见[项目进度](../../../../PROJECT_STATUS_AND_READINESS.md)。

## 云服务开通技能

码道先执行 `doctor`，再运行 `validate`。Terraform 从本地镜像加载锁定版本的插件，使用模拟的华为云资源进行测试。以下四项都符合预期。

| 测试用例 | 预期行为 | 实测 |
| --- | --- | --- |
| `inventory_only` | 按 ECS 所在 VPC 和数据库引擎筛选实例，识别同名冲突 | 通过 |
| `bind_existing_ecs` | 复用 ECS 子网，仅允许指定主机内网 IP 访问数据库和缓存 | 通过 |
| `reject_unavailable_zone` | 指定可用区没有匹配的服务规格时停止 | 按预期拒绝 |
| `reject_ambiguous_network` | 有多个候选网络且无法唯一匹配时停止 | 按预期拒绝 |

[实例盘点用例](../../../../deploy/huaweicloud/terraform/inventory.tftest.hcl) · [子网复用和异常用例](../../../../deploy/huaweicloud/terraform/services.tftest.hcl)

![码道中选择 zhishao-cloud-services](services-select.png)

![码道依次执行 doctor 和 validate](services-commands.png)

![云服务开通技能运行结果，4 项通过，0 项失败](services-result.png)

## 应用部署技能

码道执行 `doctor` 和 `status`，通过 HTTPS 读取现网。首页和健康接口应正常响应，独立四站页按实际发布状态记录。

| 入口 | 实测 | 结论 |
| --- | --- | --- |
| `/` | HTTP 200 | 监测首页可访问 |
| `/api/v1/health` | HTTP 200，`status=ok` | 监测服务正常 |
| `/assets/zhishao-cloud/index.html` | HTTP 404 | 独立四站页尚未发布 |

四站页返回 404 只能说明该入口当时不可用。公开接口无法确认云账户内是否已有托管实例。

![码道中选择 zhishao-cloud-deploy](deploy-select.png)

![码道依次执行 doctor 和 status](deploy-commands.png)

![应用部署技能返回首页、健康接口和独立四站页的检查结果](deploy-result.png)

## 复核步骤

本次使用的[代码版本 e5f5b27](https://github.com/Mason1035/ict-2026/tree/e5f5b270dfd436821722245761b74a2bf979c6ce)包含两项项目技能及[共用脚本](../../../../scripts/huawei_cloud.py)。运行环境为 Python 3.13.14 和 Terraform 1.12.2。环境自检提示未找到 npm、云身份环境变量和本地 Terraform 状态，本次两项检查均不依赖这些条件。

1. 在仓库根目录启动已登录的码道 CLI，输入 `/skills`，选择 `zhishao-cloud-services`。指定只做离线模拟，执行 `doctor` 和 `validate` 后停止。
2. 再次输入 `/skills`，选择 `zhishao-cloud-deploy`。指定只读检查现网，执行 `doctor` 和 `status` 后停止。
3. 对照上表检查输出。首次运行时，终端的网络访问策略拦截了 Terraform 插件的本机通信和现网 HTTPS 请求。分别允许当次访问后，两项检查完成。若再次遇到拦截，应先核实目标与请求范围。

也可直接运行以下命令复核脚本。复核时的站点状态可能随发布而改变。

```sh
python3 scripts/huawei_cloud.py doctor
python3 scripts/huawei_cloud.py validate
python3 scripts/huawei_cloud.py status
```

六张图来自当天的码道 CLI 会话。通过终端回放截取了技能选择、命令和结果区域。两项技能的最终结果均来自同一会话。图片与初赛作品信息收集表第 10 页的原图一致，可用 [SHA256SUMS](SHA256SUMS) 逐张核对。
