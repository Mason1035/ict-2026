---
name: zhishao-cloud-services
description: 为智哨防灾已有华为云 ECS 规划并按确认开通 RDS PostgreSQL 和 DCS Redis。用于查网络与规格、演练 Terraform、生成按需计划和确认后创建专用数据库。默认只预览。
---

# 智哨防灾云服务开通

在仓库根目录执行。先读 [开通与部署指南](../../../deploy/huaweicloud/README.md)。面向既有 ECS，禁止改动该 ECS、现有安全组或网关。开通和发布是两次独立授权。

1. 运行 `python3 scripts/huawei_cloud.py doctor`。缺 Terraform 时说明所需版本。运行 `python3 scripts/huawei_cloud.py validate` 做模拟验收。模拟不查询账户，也不能证明资源已创建。
2. 如已启用华为云官方 `huawei-cloud-terraform-generator`，用它核对本项目 `deploy/huaweicloud/terraform` 的网络、规格和计划。沿用本项目模板和锁文件，不让其他工具再执行一份创建操作。未启用时标明本次仅使用项目技能。
3. 只收集区域 ID 和 ECS 实例 UUID，不能从公网 IP 推断。凭据由操作者在本机安全配置，不要索取、回显或读取密钥、环境文件、TF 状态或计划二进制。若要先验证网站，可配合 `zhishao-cloud-deploy` 执行不绑定数据库的候选检查。
4. 用实际参数替换占位符后运行 `python3 scripts/huawei_cloud.py plan --region REGION --ecs-id ECS_UUID`。仅摘要报告区域、可用区、RDS 和 DCS 规格、按需计费、专用库与账号、仅 ECS 可达的规则及新增数量。遇到缺货、多网卡或现有资源变更时停止，按指南调整后重新生成计划。禁止放宽到公网。
5. **默认到计划为止。** 仅当用户已核对当前计划、费用和目标，并明确同意本次付费创建时，运行 `python3 scripts/huawei_cloud.py apply --confirm-cost`。计划变更或过期要重新确认。部分失败先核对已创建资源，保留同一工作副本与状态，禁止自动删除或换目录重建。
6. 创建成功后，如已启用官方 `huawei-cloud-rds-pg-ops` 和 `huawei-cloud-dds-dcs-instance-management`，分别只读查询新 PostgreSQL 和 Redis 的运行状态。报告实际完成的步骤，提示使用 `zhishao-cloud-deploy` 检查内网读写。不运行发布命令，不能把资源创建成功当成应用可用。
