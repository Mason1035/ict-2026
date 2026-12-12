---
name: zhishao-cloud-services
description: 为智哨防灾已有华为云 ECS 盘点同 VPC 的 PostgreSQL 和 Redis，检查可售规格，预览 RDS、DCS 按需计划，按授权开通。支持无账号模拟验证。
---

# 智哨防灾云服务开通

从项目根目录操作。所用命令、规格和费用说明见[开通与部署指南](../../../deploy/huaweicloud/README.md)。沿用原开通目录的 Terraform 状态。只使用操作者本机已配置的云身份，不读取、索取或展示密钥、环境文件、状态、计划原文和私网地址。

1. 运行 `python3 scripts/huawei_cloud.py doctor`。若用户只要求演练，运行 `python3 scripts/huawei_cloud.py validate` 后停止。说明模拟测试没有访问账户。
2. 真实预览需知道 ECS 区域 ID 与实例 UUID。Flexus L 使用云主机 ID，核对该主机所在 VPC。已启用官方 `huawei-cloud-ecs-manage` 时可只读核对，不从公网 IP 猜测。将实际参数代入 `python3 scripts/huawei_cloud.py inventory --region REGION --ecs-id ECS_UUID`。仅有控制台权限时，按指南查看同区域 RDS 实例管理和 DCS 缓存管理，注明范围，不宣称已生成计划。区分查询失败与可见实例数为零。若存在同名资源，核对原开通目录，禁止另建同名实例。
3. 要求开通或预览时，复用项目模板和 Provider 锁文件。可用官方 `huawei-cloud-terraform-generator` 复核规格。运行 `python3 scripts/huawei_cloud.py plan --region REGION --ecs-id ECS_UUID`。说明区域、可用区、规格、按需计费、访问范围与新增数量。缺货、网络匹配不唯一、涉及替换或权限不足时停止，修正后重新预览。
4. **默认停在计划。** 用户核对本次计划、目标及费用并明确同意付费后，才可运行 `python3 scripts/huawei_cloud.py apply --confirm-cost`。过期或变更要重新确认。失败时先核查可能已创建并计费的资源，不清状态或自动重试。
5. 若官方 `huawei-cloud-rds-pg-ops` 与 `huawei-cloud-dds-dcs-instance-management` 可用，只读核对新实例运行状态。报告实际执行过的步骤。由 `zhishao-cloud-deploy` 另行检查应用内网读写，本技能不切换网站。
