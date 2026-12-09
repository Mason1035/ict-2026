# 智哨现场网关 · macOS

Mac 可以作为 ESP32-S3 与云端之间的现场网关。应用与 Windows 3.0 使用同一套 MQTT 接收、八位机器码审批、持久队列和 HTTPS 上传实现。安装包支持 macOS 14 及以上的 Apple Silicon 与 Intel Mac。[下载 macOS 3.0.1 安装包](https://github.com/Mason1035/ict-2026/releases/download/macos-gateway-v3.0.1/Zhishao-FieldGateway-3.0.1-macOS-Universal.7z)。该版本配套实验室固件 `0.3.0-field-pairing`。

## 在 Mac mini 上接入第一块板

1. 用支持 7z 的解压工具和项目负责人提供的 Mac 包密码打开下载文件，再双击里面的 `zhishao-field-3.0.1-macos-universal.zip`，将「智哨现场网关.app」放入自己的「应用程序」文件夹并打开。团队构建采用本地签名，尚未经过 Apple 公证。
2. 用以太网等独立接口作为上行。在应用中点击「打开共享设置」，在「通用 → 共享 → 互联网共享」中选择上行接口，共享给 Wi-Fi。在 Wi-Fi 选项中填写客户端显示的热点名，用「复制热点密码」填入批次密码，选择兼容 WPA2 的安全模式和 2.4 GHz 信道（例如 1、6 或 11），随后开启共享。Mac 会弹出确认或本地网络权限提示时，按系统提示授权。若旁边的 Windows 网关也开着同名热点，首次联调只开启要测试的那台。
3. 回到客户端，选中共享网桥及其 IPv4 地址，点击「启动接收」。没有可用网桥时按钮会禁用。热点名称、热点密码与 MQTT 凭据在客户端内固定。应用只在所选网桥地址监听 TCP 1883，退出应用后系统热点仍可在共享设置中单独关闭。
4. ESP32 上电后会主动寻找热点。「共享网桥邻居」列出 Mac 近期从 ARP 看到的设备。收到配套固件的 MQTT 登录请求后，设备列表才会出现板号。选择「配对」，输入机身标签上的八位机器码，保留开头的零。管理员也可用板号或 Wi-Fi STA MAC 打开[机器码计算页](https://123.249.30.2/gateway-keys#pairing)。
5. 在[设备与网关管理](https://123.249.30.2/gateway-keys)给 Mac 签发绑定站点的网关密钥。在「云端连接」输入以 `zfg_` 开头的 Token，点「验证并连接」。如已启动接收，先点「停止接收」。客户端通过项目服务器自动读取站点、网关编号和权限，验证成功后将配置保存到本机钥匙串。随后点「启动接收」开始采集。旧版完整 JSON 仍可通过「从剪贴板导入配置」使用。并行使用 Windows 和 Mac 时，给两台机器分配不同的网关编号，方便核对心跳和样本。
6. 在网页选中对应站点、网关与设备，核对首条样本的 `device_id`、`boot_id` 和 `seq`。断开上行时观察「待传」是否增长，恢复网络后观察「已确认」及网页记录。需要撤销设备时在客户端选择「撤销」。

云端配置保存在当前用户的 macOS 钥匙串。授权和待传数据保存在 `~/Library/Application Support/ZhishaoEdge/telemetry.db`。更换站点或网关编号前，请先将待传队列上传完毕。Mac 热点由系统管理，客户端会检测网桥消失并停止接收，恢复共享后可重新启动。

## 从源码构建

在 Mac 安装 Xcode Command Line Tools、Python 3 和 `../windows/go.mod` 指定的 Go 工具链。从仓库根目录运行以下命令，两个路径分别指向实验室已有的私有批次文件和仓库外的交付目录。

```sh
bash mini-pc-gateway/macos/build.sh /private/path/field-profile.private.json /private/path/output
```

脚本为两种架构构建 Swift 界面和 Go 接收器，合并为通用二进制，完成本地签名与校验后输出 ZIP。交付包包含运行时所需的固定批次材料，请通过团队私有渠道分发。

以下检查使用模拟 ARP 记录和测试配置。共享核心的 MQTT 到 API 集成测试见[现场网关文档](../README.md#软件测试)。

```sh
xcrun swiftc mini-pc-gateway/macos/{Network,Vault}.swift mini-pc-gateway/macos/tests/NetworkChecks.swift -o /tmp/zhishao-mac-check
/tmp/zhishao-mac-check
```
