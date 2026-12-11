# 智哨防灾 · 多设备现场网关（Windows / macOS / 国产边缘板框架）

> **多设备支持与 Atlas 定位更新（2026-12-10）**：项目不再以 Atlas 200I DK A2 作为默认现场网关，现已建立统一宿主适配框架 [multi-platform/](multi-platform/README.md)（详见 [ADR-0001](../docs/decisions/ADR-0001-multi-device-gateway-architecture.md)），支持 **Windows x64 小主机**、**macOS 主机**，以及**国产 Linux 边缘板**（RK3568/RK3588、RDK X5、龙芯 LoongArch / RISC-V 等框架就绪）；存量 Atlas 代码保留为可选算力参考节点。

Mac 客户端使用系统互联网共享、SwiftUI 和 macOS 钥匙串，与 Windows 共用 MQTT 接收器、机器码和断网队列。安装、系统热点设置和构建步骤见 [macOS 客户端手册](macos/README.md)。

Windows x64 客户端 3.1.1 支持蜂鸣器告警同步和云端消音。GitHub Releases 可直接下载，网站管理员也可登录管理页后点击右上角的 3.1.1 下载按钮。两个入口提供相同的加密 7z。[GitHub 下载](https://github.com/Mason1035/ict-2026/releases/download/windows-gateway-v3.1.1/Zhishao-FieldGateway-3.1.1-Windows-x64.7z) · [设备与网关管理](https://123.249.30.2/gateway-keys) · [SHA‑256 与安装步骤](../README.md#windows-x64-网关下载与校验)

[GitHub Packages](https://github.com/Mason1035/ict-2026/pkgs/nuget/Zhishao.FieldGateway.Windows.x64) 中的 3.0.0 NuGet 包仍可获取旧版。需要 `.nupkg` 时，可在 Windows PowerShell 运行下面的命令，把 `YOUR_GITHUB_USERNAME` 换成自己的 GitHub 用户名。在密码提示中输入自己具有 `read:packages` 权限的 GitHub 经典个人访问令牌。用 7-Zip 打开下载到当前文件夹的 `.nupkg`，取出 `tools/windows-x64.7z`，按上一步解压即可。

```powershell
curl.exe --fail --location --user "YOUR_GITHUB_USERNAME" --output "Zhishao-Windows-3.0.0.nupkg" "https://nuget.pkg.github.com/Mason1035/download/zhishao.fieldgateway.windows.x64/3.0.0/zhishao.fieldgateway.windows.x64.3.0.0.nupkg"
```

现场使用说明见 `Windows接线与使用.txt`。Windows 10/11 x64 客户端优先启动 2.4 GHz Windows 移动热点，读取系统关联终端与地址。离线 Wi-Fi Direct 的频段由驱动决定。Go broker 通过桌面程序私有的标准输入输出获取无线身份和审批，bbolt 持久化权限及断网队列。编译后 `ZhishaoField.exe` 与 `ZhishaoGateway.exe` 需在同一目录，正常入口为前者。

Windows 3.1 的身份核对、上传和心跳使用多链路切换。界面分别显示最近出口、HTTP 状态和时间。卫星通道继续预留。调用方式、帧格式和验证范围见[多上行与卫星开发说明](windows/UPLINK.md)。

支持该驱动选项的机器可在已安装的网关目录，以管理员身份运行 `allow-lan.ps1 -Prefer24GHzForWiFiDirect`，为 Wi-Fi Direct 备用热点设置 2.4 GHz 偏好。实际频段由网卡和驱动决定。

## 现场配对版 3.0

配套固件为 `0.3.0-field-pairing`。板号取 Wi-Fi STA MAC，云端遥测继续使用已配置的设备编号。Windows 授权绑定无线终端、板号和遥测编号。设备首次尝试 MQTT 登录时列为待配对。网关在协议层拒绝未配对设备的 CONNECT，输入该板的八位机器码后才允许建立会话、接收遥测。热点和 MQTT 凭据由同一份私有配置生成。安装、升级与撤销见 [现场使用说明](Windows接线与使用.txt)。

## 构建

在仓库根目录用 Python 3 生成构建输入。团队现有批次应使用同一份私有 JSON。仅为全新批次生成配置时在命令末尾添加 `--create`。把配置文件保存在仓库外，通过私密渠道交给负责构建或制签的成员。

```sh
python3 mini-pc-gateway/tools/field_profile.py /private/path/field-profile.private.json
```

每块板从串口 `FIELD_DEVICE hardware=N01-…` 或 USB 读取 Wi-Fi STA MAC 后，在管理员电脑生成标签。`--label` 可接受完整板号或带冒号的 MAC，输出板号和包括前导零的八位码。配对码不随 MQTT 或云端心跳发送。共用凭据会编译进交付的二进制，有权获取固件或安装包的人员可以提取内置材料。

```sh
python3 mini-pc-gateway/tools/field_profile.py /private/path/field-profile.private.json --label <STA_MAC>
```

- `hotspot/` 使用 .NET 10 SDK，运行 `dotnet publish FieldGateway.csproj -c Release -r win-x64 --self-contained true`。项目已设置 Windows targeting 和单文件发布。桌面 GUI 自带运行时。
- `windows/` 使用 `go.mod` 记录的工具链，执行 `GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o ZhishaoGateway.exe .`。同目录 `go test -race ./...` 验证落盘、审批和回执。`launchers/install.ps1` 安装 GUI、接收程序、桌面快捷方式及无线防火墙规则。
- 在完整 `firmware/node01/` 工程中用 ESP-IDF 5.5.3 构建现场镜像，命令见[固件文档](../firmware/node01/README.md)。历史热点补丁面向旧 Atlas 固件，现场版已经内置 DHCP 发现。

## 云端维护

管理员可打开 [计算设备机器码](https://123.249.30.2/gateway-keys#pairing)，粘贴 Windows 网关的「板号 / 标签」或 Wi-Fi STA MAC，复制八位数字用于现场配对。服务器通过现有服务的 `/etc/ict-windows-edge.env` 读取 `EDGE_FIELD_PAIRING_KEY`，其值须与所用批次私有构建配置的 `pairing` 字段一致。权限沿用 root 专用的 0600 环境文件。缺少配置时，计算接口返回 503。审计记录保留查询人、板号和时间。

`https://123.249.30.2/gateway-keys` 提供管理员登录、列出、签发和撤销。管理凭据 `EDGE_ADMIN` 与兼容旧版的 `EDGE_TOKEN` 分开，存放在服务器 `/etc/ict-windows-edge.env`。网页明文显示新密钥一次，服务端只存随机密钥的 SHA-256 摘要。网页使用 8 小时会话，令牌保存在当前标签页 sessionStorage，退出或修改账号即失效。新密钥的遥测按网关编号分区，同一网关可同时有多个有效密钥用于轮换。

| 方法与路由 | 范围与用途 |
| --- | --- |
| GET /gateway-keys | 管理页面。进入「API 密钥」后点击「新增密钥」打开签发表单 |
| GET /api/v1/edge/downloads/windows-x64/3.1.1 | 管理员下载 3.1.1 Windows x64 加密 7z。未登录返回 401，已登录但缺少管理员权限返回 403 |
| GET /api/v1/edge/downloads/windows-x64 | 管理员下载 3.0 Windows x64 ZIP，保留旧客户端入口 |
| POST /api/v1/edge/keys/{id}/delete | 管理员永久删除密钥及其授权，保留监测数据和操作日志 |
| POST /api/v1/edge/pairing-code | 仅管理员。JSON 字段 `hardware` 接受板号或 STA MAC，响应 `hardware` 和八位字符串 `code` |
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

发布网关管理页与接口前，由管理员下载并校验 GitHub 发行附件 `Zhishao-FieldGateway-3.1.1-Windows-x64.7z`，以原文件名放在服务器上的 `management.py` 同目录。源码部署和服务重启步骤见[部署到华为云](../README.md#部署到华为云)。

首次使用 `cloud/install.sh` 安装服务时，仍需为旧下载接口提供 `cloud/zhishao-field-3.0-windows-x64.zip`。后续安装可复用服务器上的旧包。

服务 `ict-windows-edge` 只在回环 18083 监听，外部走现有 HTTPS 443。新密钥与独立实测样本保存在 `/var/lib/ict-windows-edge/field_gateways.sqlite3`；旧令牌和原有两份遥测库继续按旧契约工作。数据均为 TEST_ONLY，不触发正式报警。网站导航源文件在桌面网站副本的 `apps/geohazard-demo/src/PlatformDashboard.vue`。

## 主板蜂鸣器告警与云端消音

现场告警位于「设备与网关管理 → 主板蜂鸣器告警」。管理员和现场运维可查看触发记录，并对正在发生的告警请求消音。联动需要支持告警协议的网关与主板固件，且现场网关的站点绑定密钥须勾选「蜂鸣器告警与消音」。网页每两秒查询。页面保持打开且浏览器授权通知时，可以弹出提醒。[告警 API](../README.md#现场蜂鸣器告警)

主板首次实际打开蜂鸣器输出时产生本次告警编号。网关仅接受已配对在线主板在本机专用 MQTT 主题上的状态，云端消音请求八秒到期。主板核对告警编号，关闭蜂鸣器输出并回报同一编号后，网页才显示「主板已消音」。告警判定继续运行，下一次独立触发生成新的编号。现场网关的告警状态与命令走独立主题，正式 Telemetry v2 仍走原主题与原入库接口。

## 软件测试

在 `windows` 编译 `go test -c -o /tmp/ict-gateway.test .`，在配有 ICT 平台测试依赖的 Python 环境，把本包的 `cloud`、ICT 仓库根、`platform_backend/src` 加入 `PYTHONPATH`。运行 `ICT_GATEWAY_TEST_BIN=/tmp/ict-gateway.test python -m pytest cloud`。该测试使用实际 MQTT、HTTP 和临时磁盘库，注入模拟的热点 IP 对，验证审批和断线补传。Wi-Fi 射频、Windows 驱动、安装器 UAC 和实板接入必须在小主机现场联调。
