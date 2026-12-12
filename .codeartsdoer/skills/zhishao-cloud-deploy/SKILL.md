---
name: zhishao-cloud-deploy
description: 在已有华为云 ECS 上快速构建、检查和部署智哨防灾。保留现网首页与现场网关，验证四站 PostgreSQL 归档及 Redis 读回。默认只验证隔离候选版，正式发布需要单独确认。
---

# 智哨防灾 ECS 部署

在已有 SSH 配置的 Mac 上打开本项目根目录。先读 [开通与部署指南](../../../deploy/huaweicloud/README.md)，确认目标为本项目站点和已授权的主机。若启用了华为云官方 `huawei-cloud-ecs-manage`，只读核对实例与区域。已有 CodeArts Deploy 环境时，可用 `codearts-deploy-env-management` 查询该项目的主机集群。沿用本仓库的部署脚本，不新建 ECS，不执行第二套发布流程。

1. 运行 `python3 scripts/huawei_cloud.py doctor`。缺少 SSH 配置时提示切换到有权限的开发机。禁止索取或打印私钥、数据库口令、环境文件和 Terraform 输出。不要双击或裸执行 `deploy-web.command`，它的旧入口会发布整个站点并安装网关。
2. 未开通或仅要求网站验证时，运行 `python3 scripts/huawei_cloud.py check --web-only`。检查候选首页、独立页面和健康接口。明确告知未验证 RDS 和 DCS。需要开通时转到 `zhishao-cloud-services`，不能代替用户确认付费。
3. 已有本项目的开通状态且用户需要联调时，在同一工作副本执行 `python3 scripts/huawei_cloud.py check`。脚本用临时表和独立缓存键验证候选版。只有四站读回且 Redis 命中才算通过。首页与现网不符、SSH 失败或联调失败均停止，报告具体失败阶段。
4. **候选检查至此结束。** 只有当前版本已通过完整检查且用户另行明确批准切换线上服务，才运行 `python3 scripts/huawei_cloud.py publish --confirm-publish`。该命令会再次验证候选版、绑定服务和切换应用。禁止自行改用旧部署入口或跳过验收。
5. 根据实际输出区分候选通过、正式发布、回退和发布后外部网络复查失败。正式发布成功后提供 `https://123.249.30.2/assets/zhishao-cloud/index.html`，验证页面显示华为云、4/4 站和缓存命中。仅通过候选检查时不能声称页面已上线。
