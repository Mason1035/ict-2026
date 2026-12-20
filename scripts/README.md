# 仓库脚本

在仓库根目录查阅[本机启动说明](../README.md#在本机运行)和[部署说明](../deploy/README.md)。下表按脚本用途区分本地检查、数据输入和发布操作。

| 用途 | 脚本 | 执行范围 |
| --- | --- | --- |
| 文档检查 | [check_repo_links.py](check_repo_links.py) | 暂存修改后执行 `python scripts/check_repo_links.py`。使用支持 `--no-lazy-fetch` 的 Git 从索引读取 Markdown，检查行内相对链接、图片和标题锚点。忽略外部网址和围栏代码块，兼容稀疏检出 |
| 测试报告 | [report_junit_ci.py](report_junit_ci.py) | 将 JUnit 失败项显示在 [GitHub Actions](../.github/workflows/software-acceptance.yml) 中 |
| 本机平台 | [run_platform_local.py](run_platform_local.py) · [run-platform.sh](run-platform.sh) | Windows / PyCharm 或 Shell 启动入口，依赖[后端环境](../platform_backend/README.md) |
| 本地四站演示 | [preview_cloud.py](preview_cloud.py) | 使用本机 PostgreSQL 与 Redis，详见[本地演示](../deploy/huaweicloud/README.md#local-demo) |
| MQTT 输入 | [mqtt_demo.py](mqtt_demo.py) · [replay_sd_to_mqtt.py](replay_sd_to_mqtt.py) | 前者产生本机模拟数据，后者读取真实 SD 记录并回放至 MQTT |
| 串口桥接 | [tinyquake_usb_bridge.py](tinyquake_usb_bridge.py) · [依赖](tinyquake-usb-requirements.txt) | 将设备串口 JSON 转发至本机 MQTT |
| 华为云 | [huawei_cloud.py](huawei_cloud.py) | 包含模拟、检查及可能变更云资源的操作，适用条件见[华为云说明](../deploy/huaweicloud/README.md) |
| 构建与发布 | [build-and-push-dist.sh](build-and-push-dist.sh) · [deploy-web.command](../deploy-web.command) · [deploy-web-server.sh](deploy-web-server.sh) | 涉及板端文件传输或服务器发布。仅在已确认目标环境和发布范围时使用 |

挑战杯的内容、指纹和隐私检查由[公开版校验器](../challengecup-2027/verify_public.py)单独执行，依赖见[材料说明](../challengecup-2027/README.md)。
