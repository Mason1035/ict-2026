# 智哨防灾 · Windows 现场网关

现场使用说明见 `Windows接线与使用.txt`。Windows 10/11 x64 客户端使用 WinForms 和 WinRT WiFiDirectAdvertisementPublisher 建立自主热点，WiFiDirectConnectionListener 维护终端和 IP 对。Go broker 通过桌面程序私有的标准输入输出获取无线身份和审批，bbolt 持久化权限及断网队列。编译后 `ZhishaoField.exe` 与 `ZhishaoGateway.exe` 需在同一目录，正常入口为前者。

## 构建

- `hotspot/` 使用 .NET 10 SDK，运行 `dotnet publish FieldGateway.csproj -c Release -r win-x64 --self-contained true`。项目已设置 Windows targeting 和单文件发布。桌面 GUI 自带运行时。
- `windows/` 使用 `go.mod` 记录的工具链，执行 `GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o ZhishaoGateway.exe .`。同目录 `go test -race ./...` 验证落盘、审批和回执。`launchers/install.ps1` 安装 GUI、接收程序、桌面快捷方式及无线防火墙规则。
- `firmware/hotspot-dhcp.patch` 针对项目 live Wi-Fi/MQTT 路径，预设可选 DHCP 网关别名；旧版固定 URI 仍受支持。板端基线为 Mason1035/ict-2026@f23134349511cbbaf44a11b79f7980e481175185。

## 云端维护

`https://123.249.30.2/gateway-keys` 提供管理员登录、列出、签发和撤销。管理凭据 `EDGE_ADMIN` 与兼容旧版的 `EDGE_TOKEN` 分开，存放在服务器 `/etc/ict-windows-edge.env`。网页明文显示新密钥一次，服务端只存随机密钥的 SHA-256 摘要。网页使用 8 小时会话，令牌保存在当前标签页 sessionStorage，退出或修改账号即失效。新密钥的遥测按网关编号分区，同一网关可同时有多个有效密钥用于轮换。

| 方法与路由 | 范围与用途 |
| --- | --- |
| GET /gateway-keys | 管理页面 |
| GET、POST /api/v1/edge/keys | 管理员列出或签发，POST JSON 含 gateway、site、name、owner、permissions、expires |
| DELETE /api/v1/edge/keys/{id} | 管理员撤销 |
| POST /api/v1/edge/telemetry | 网关 Bearer 密钥；topic、edge_received_at、payload；payload 遵循 zhifang.telemetry.v2，主题必须与站点和设备匹配 |
| POST /api/v1/edge/telemetry?probe=true | 隔离软件自检 |
| GET /api/v1/edge/status | 当前网关的去重条数及最后上传的设备样本 |
| POST /api/v1/edge/login、logout | 账号登录和退出 |
| GET /api/v1/edge/console | 按角色返回网关、心跳、设备、站点、账号和操作日志 |
| POST /api/v1/edge/sites、users | 保存站点、维护账号 |
| POST /api/v1/edge/keys/{id}/{action} | enable、disable、rotate、revoke。轮换继承原有效期并立即撤销旧密钥 |
| GET /api/v1/edge/identity | 核对网关、站点和权限 |
| POST /api/v1/edge/heartbeat | 约每 20 秒发送队列和 MQTT 审批快照，90 秒超时 |
| GET /api/v1/edge/streams | 用 site、gateway、device 查询最近 60 条现场实验记录 |

管理员管理全部站点、账号、公开范围和密钥。项目成员可登记和改名，现场运维可查看全部内部监测站和设备。访客只看公开内容。站点默认内部可见，公开后展示通过本站绑定密钥上传的记录，包括设置公开前已绑定的记录。旧版无站点密钥兼容原接口，建议在网页重新签发绑定密钥。软件自检进入隔离库，带 REAL_REPLAY 标记的回放排除在现场视图之外。旧 EDGE_TOKEN 独立实验库仍通过原 status 查询。

在 Mac 使用仓库根目录 `./deploy-web.command --check` 验证候选版本，`./deploy-web.command` 发布网站和网关 API。脚本使用已有 SSH 别名 zhishao-fangzai。更新安装包时，将下述文件打成 `cloud/zhishao-windows-x64.zip`，文件放在压缩包根目录。首次部署需要此包，后续缺省沿用服务器版本。

- 两个编译后的 exe、`windows/launchers/` 中的安装 cmd 与两个 ps1。
- `Windows接线与使用.txt` 和 `THIRD-PARTY-NOTICES.txt`。

服务 `ict-windows-edge` 只在回环 18083 监听，外部走现有 HTTPS 443。新密钥与独立实测样本保存在 `/var/lib/ict-windows-edge/field_gateways.sqlite3`；旧令牌和原有两份遥测库继续按旧契约工作。数据均为 TEST_ONLY，不触发正式报警。网站导航源文件在桌面网站副本的 `apps/geohazard-demo/src/PlatformDashboard.vue`。

## 软件测试

在 `windows` 编译 `go test -c -o /tmp/ict-gateway.test .`，在配有 ICT 平台测试依赖的 Python 环境，把本包的 `cloud`、ICT 仓库根、`platform_backend/src` 加入 `PYTHONPATH`。运行 `ICT_GATEWAY_TEST_BIN=/tmp/ict-gateway.test python -m pytest cloud`。该测试使用实际 MQTT、HTTP 和临时磁盘库，注入模拟的热点 IP 对，验证审批和断线补传。Wi-Fi 射频、Windows 驱动、安装器 UAC 和实板接入必须在小主机现场联调。
