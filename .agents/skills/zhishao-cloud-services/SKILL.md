---
name: zhishao-cloud-services
description: 为智哨防灾在现有华为云 ECS 所在网络预检 RDS PostgreSQL 和 DCS Redis，生成开通计划，在明确同意费用后创建。也可只做离线验收。
---

# 智哨防灾云服务开通

使用仓库根目录的[开通技能](../../../.codeartsdoer/skills/zhishao-cloud-services/SKILL.md)作为唯一操作流程。两个客户端使用相同脚本和同一份 Terraform 状态。先区分离线模拟、只读预览和付费开通。不得把网站账号或 SSH 登录当成云 API 身份，不读取或展示凭据文件。

用户只要求验证时停在预检或预览。缺少云端身份时仍可运行模拟验收。需要实际展示四站联调时改用 `$zhishao-cloud-deploy` 的本机模式。说明实际运行环境，不把 Codex 操作记作码道使用记录。
