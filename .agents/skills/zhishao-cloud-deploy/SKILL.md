---
name: zhishao-cloud-deploy
description: 在本机演示智哨防灾四站 PostgreSQL 归档和 Redis 缓存，或在已有华为云 ECS 验收候选版本并按授权发布，保留现网首页和网关。
---

# 智哨防灾应用验收

从仓库根目录执行，按目标选择环境。

- 本机演示时，按[操作指南](../../../deploy/huaweicloud/README.md)准备依赖，运行 `python3 scripts/preview_cloud.py --check`。需要交互时去掉 `--check`，提供脚本实际打印的回环地址。明确这是本机 PostgreSQL 与 Redis 联调。
- 若可通过华为云 CloudShell 登录目标主机，本机缺少 SSH 配置，运行 `python3 scripts/huawei_cloud.py package-check`，按 [CloudShell 验收步骤](../../../deploy/huaweicloud/README.md#cloudshell-check)在已授权的主机验证网站。成功生成包后仍需实际上传、运行和核查结果。
- 华为云 ECS 使用[部署技能](../../../.codeartsdoer/skills/zhishao-cloud-deploy/SKILL.md)中的同一流程。先确认有权验证目标主机。仅网站验收与绑定数据库的候选验收要分别报告。切换线上版本需要用户对本次发布的单独授权。

区分本机、候选版和现网的结果。不要把 Codex 操作记作码道使用记录。
