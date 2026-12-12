---
name: zhishao-cloud-deploy
description: 在已有华为云 ECS 上快速部署智哨防灾，保留现网首页与现场网关。支持仅网站验收和 RDS PostgreSQL、DCS Redis 四站联调。默认只验收隔离候选版。
---

# 智哨防灾 ECS 部署

从项目根目录阅读[部署指南](../../../deploy/huaweicloud/README.md)。确认用户授权的主机和范围。若已启用官方 `huawei-cloud-ecs-manage` 或 CodeArts Deploy 的 `codearts-deploy-env-management`，可只读核对实例和主机集群。不要另建 ECS、修改访问权限、查看私钥或打印环境文件。

1. 运行 `python3 scripts/huawei_cloud.py doctor`。只需核对现网，运行 `python3 scripts/huawei_cloud.py status` 即可。无 SSH 时可在已准备的环境运行 `python3 scripts/preview_cloud.py --check`，明确标注本机联调。
2. 已获候选验证授权时，按范围执行一项。仅网站用 `python3 scripts/huawei_cloud.py check --web-only`。若主机通过 CloudShell 登录且本机没有 SSH 配置，运行 `python3 scripts/huawei_cloud.py package-check`，按[CloudShell 验收步骤](../../../deploy/huaweicloud/README.md#cloudshell-check)将生成的验收包上传到刚创建的独立目录并运行。核实检查结果和清理状态。已有本项目开通状态且需验证数据库时，在原工作副本运行 `python3 scripts/huawei_cloud.py check`，需四站归档和 Redis 命中。若绑定校验失败，不能用网站检查掩盖失败。
3. **默认到候选检查为止。** 首页不一致、SSH 失败、数据库异常均停止。若用户要求开通，转至 `zhishao-cloud-services`，部署授权不含付费开通。
4. 仅当当前候选版通过且用户另行明确批准本次切换线上版本，才运行同范围发布。带绑定使用 `python3 scripts/huawei_cloud.py publish --confirm-publish`。尚无绑定且只发布网站使用 `python3 scripts/huawei_cloud.py publish --web-only --confirm-publish`。不执行完整网关发布。
5. 实际发布后再运行 `python3 scripts/huawei_cloud.py status`。区分候选、已发布、已回退、外部复查失败。仅在云服务页可访问时提供线上链接，仅在正式模式四站读回并命中缓存后报告云服务联调通过。
