# Windows 网关扩展接口：多上行与卫星短报文

这两个 Go 包供后续现场网关开发调用。当前安装程序及云端服务仍按现有 MQTT → bbolt → HTTPS 路径运行。提交这些包不会打开无线接口或触发卫星发送。

## 有线、Wi-Fi 和蜂窝上行

`uplink.WindowsIPv4Path` 接收 Windows 网卡名和当前 ESP32 热点的接口索引。由桌面端提供实际索引。构造器排除热点本身及环回网卡。为每个候选出口分别创建一个 Path；Wi-Fi 和 USB 蜂窝均使用 Windows 暴露的普通 IPv4 网卡。每个 Path 拥有独立的 HTTP 连接池，通过 Winsock 的 IP_UNICAST_IF 绑定新 TCP 连接，使用原始 IPv4 服务器地址和系统 TLS 信任。协议当前不提供域名解析、IPv6 或代理支持。接口索引变更时应关闭旧客户端的空闲连接并重新构造 Path。[Winsock 选项说明](https://learn.microsoft.com/en-us/windows/win32/winsock/ipproto-ip-socket-options)

以下为调用方接线片段，网卡名须来自该机器，顺序表示优先级。第一个调用者可以选择只读身份检查。接入遥测上传时须复用现有回执校验与队列事务。

```go
wired, err := uplink.WindowsIPv4Path(ethernetName, hotspotIndex)
if err != nil { return err }
usb, err := uplink.WindowsIPv4Path(usbName, hotspotIndex)
if err != nil { return err }
pool, err := uplink.NewPool(30*time.Second, wired, usb)
if err != nil { return err }

// verifyIdentity 每次用传入的 client 新建 HTTPS 请求，并检查响应。
selected, err := pool.Do(ctx, verifyIdentity)
```

- 一次操作首先尝试最高优先级的可用路径。拨号失败或网卡消失会返回 ErrPathUnavailable，Pool 在同一次操作中继续尝试下一个出口。冷却期内跳过失败出口，到期后由下一次业务调用尝试回切。
- HTTP 401/403、业务拒绝、TLS 证书错误和不匹配的回执直接交给调用方。每次尝试应有超时。退出与调用方取消不会触发向备用出口重放。所有路径冷却或不可用时，调用方保留队列记录并按现有退避策略重试。
- 只对可幂等重试的请求使用 Pool。远端可能已入库而响应丢失。后续接入点为 windows/main.go 的 uploader.next 和 windows/cloud.go 的身份与心跳请求。保持相同站点、网关、设备、boot_id、seq，只有现有云端持久化回执核对成功才移动本地记录。每条路径必须使用同一云站点的配置。动态网卡发现、主动探活、运行状态界面与真机出口验证待接入。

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
