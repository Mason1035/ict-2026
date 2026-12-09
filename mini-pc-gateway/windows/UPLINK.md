# Windows 网关扩展接口：多上行与卫星短报文

Windows 网关 3.1 的上传、身份核对和心跳共用上行选择器。卫星短报文仍供独立开发使用。

## 有线、Wi-Fi 和蜂窝上行

对项目默认的 IPv4 HTTPS 服务器，网关使用 GetAdaptersAddresses 获取接口名称、类型、索引、度量和 IPv4 网关，按请求刷新，至少间隔 3 秒。候选需有上行网关并处于活动状态，环回和 Wi-Fi Direct 虚拟网卡被排除。默认优先级为以太网、Wi-Fi、蜂窝或已识别的 RNDIS 网络共享、其他有网关的接口。同级按接口度量与索引排序。USB 网卡类型取决于驱动上报，无法识别的 USB 以太网设备可能显示为普通以太网。

每个出口有独立连接池，通过 IP_UNICAST_IF 将新套接字绑定到指定网卡。连接失败时在本次请求内切换到下一个可用出口；失败出口冷却 30 秒，到期后随下一次请求尝试恢复。HTTP 401、403、5xx 和证书错误不会触发同一请求改走其他网卡。云端回执校验和本地队列仍由 uploader.next 处理。界面从接收程序的快照读取每类请求的出口、HTTP 状态和时间。自定义域名或 IPv6 地址沿用系统选择，界面显示“系统路由（自定义服务器）”。

[Winsock 出口设置](https://learn.microsoft.com/en-us/windows/win32/winsock/ipproto-ip-socket-options) · [Windows 接口枚举](https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-getadaptersaddresses)

## 卫星短报文

`satellite.Codec` 定义本项目的 v1 测试健康摘要。终端驱动只需实现 `Submit(context.Context, []byte) error`。选择硬件时再对接厂商协议、发射频率、通信窗口与中继。现有 `LoopbackTerminal` 是有界内存通道，可在本机完成编码、提交、接收、认证解码。队列满时提交等待空间或上下文取消。可执行示例见 [卫星示例](satellite/frame_test.go) 和 [多链路示例](uplink/pool_test.go)。

| 字节偏移 | 定义 |
| --- | --- |
| 0、1 | 版本 1，消息类型 1（TEST_ONLY 健康摘要） |
| 2、3 | 站点和设备编号的 ASCII 字节长度，各 1–64 |
| 4–11、12–19 | 原始样本 boot_id、seq，各 8 字节无符号整数 |
| 20–21、22–23 | 相对倾角，有符号毫度；电池电压，无符号毫伏 |
| 24 起 | 站点编号，随后为设备编号 |
| 末尾 16 字节 | HMAC-SHA256 的前 16 字节，覆盖域分隔符与此前全部字节 |

多字节数值使用大端序。帧长为 40 加两段编号字节数，发送端和接收端强制执行传入的最大帧长。倾角有效范围为 −32.768° 至 32.767°；本消息要求两个测量值均有效，调用方在转换前检查缺测和溢出。该帧认证内容，载荷为明文。部署方以独立渠道配置 32 字节认证密钥，使用测试环境专用密钥。此草案只用于实验数据。

地面路径可发送完整遥测，同时卫星通道可发送同一身份的独立摘要。保留两者的队列与送达状态。Terminal.Submit 成功只说明终端接收了帧。未来中继须独立实现发送方授权、重放保护、持久化幂等入库和匹配的云端回执，卫星摘要的任何回执都不能清除原始遥测。当前没有厂商驱动、真实卫星收发或生产云端短报文接口。

## 本地验证

在 mini-pc-gateway/windows 运行以下命令。测试使用注入的链路状态与内存终端。

```sh
go test -race ./uplink ./satellite
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build ./...
```

Windows 实机的出口绑定、ESP32 热点连续性和真实卫星终端收发均待硬件验证。
