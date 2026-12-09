import AppKit
import SwiftUI

private final class PairingDialog: ObservableObject {
  @Published var node: Node?
  @Published var digits = ""
  @Published var warning = ""
}
struct ConsoleView: View {
  @StateObject private var gateway = Gateway()
  @StateObject private var dialog = PairingDialog()
  private var wifi: [String: String] {
    guard let url = Bundle.main.url(forResource: "Hotspot", withExtension: "plist"),
      let data = try? Data(contentsOf: url),
      let p = try? PropertyListDecoder().decode([String: String].self, from: data)
    else { return [:] }
    return p
  }
  private func open(_ address: String) {
    if let url = URL(string: address) { NSWorkspace.shared.open(url) }
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      HStack {
        Text("智哨现场网关").font(.largeTitle.bold())
        Spacer()
        Button("设备与网关管理") { open("https://123.249.30.2/gateway-keys") }
      }
      GroupBox("现场热点与接收器") {
        VStack(alignment: .leading, spacing: 9) {
          Text(
            "在系统设置的「通用 → 共享 → 互联网共享」中，从以太网等上行共享给 Wi-Fi。Wi-Fi 选项使用以下名称、固定密码、WPA2 兼容模式与 2.4 GHz 信道。"
          )
          .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
          HStack {
            Text(wifi["ssid"] ?? "热点配置缺失").font(.system(.body, design: .monospaced))
            Button("复制热点密码") {
              if let value = wifi["wifi"] {
                let pb = NSPasteboard.general
                pb.clearContents()
                pb.setString(value, forType: .string)
                let count = pb.changeCount
                DispatchQueue.main.asyncAfter(deadline: .now() + 60) {
                  if pb.changeCount == count { pb.clearContents() }
                }
              }
            }
            Button("打开共享设置") {
              open("x-apple.systempreferences:com.apple.Sharing-Settings.extension")
            }
          }
          HStack {
            Picker("共享网桥", selection: $gateway.selected) {
              Text("请选择").tag(nil as Bridge?)
              ForEach(gateway.bridges, id: \.self) { b in Text(b.title).tag(b as Bridge?) }
            }.disabled(gateway.running)
            Button(gateway.running ? "停止接收" : "启动接收") {
              if gateway.running { gateway.stop() } else { gateway.start() }
            }.disabled(
              gateway.stopping
                || (!gateway.running && (gateway.selected == nil || !gateway.configLoaded || gateway.testing)))
          }
          if gateway.bridges.isEmpty { Text("尚未检测到 IPv4 共享网桥。请先在系统设置开启共享。").font(.caption) }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
      }
      GroupBox("云端连接") {
        VStack(alignment: .leading, spacing: 7) {
          Text(
            gateway.cloud.Token.isEmpty
              ? "离线采集 · 尚未连接云端"
              : "\(gateway.cloud.Server)　\(gateway.cloud.Site) / \(gateway.cloud.Gateway)"
          ).textSelection(.enabled)
          HStack {
            SecureField("网关 Token（zfg_…）", text: $gateway.tokenInput)
              .onSubmit { gateway.connectToken() }
            Button("验证并连接") { gateway.connectToken() }
              .disabled(gateway.tokenInput.isEmpty)
          }.disabled(gateway.running || gateway.testing)
          HStack {
            Button("从剪贴板导入配置") { gateway.importConfig() }.disabled(
              gateway.running || gateway.testing)
            Button("测试云端连接") { gateway.testCloud() }.disabled(
              gateway.testing || gateway.cloud.Token.isEmpty)
            if !gateway.configLoaded { Button("重试读取钥匙串") { gateway.reloadConfig() } }
          }
          if !gateway.cloudFeedback.isEmpty {
            Text(gateway.cloudFeedback).font(.callout).textSelection(.enabled)
          }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
      }
      HStack {
        Text("ESP32 设备").font(.headline)
        Spacer()
        Text(
          "网络邻居 \(gateway.peers.count)　待传 \(gateway.pending)　已确认 \(gateway.uploaded)　隔离 \(gateway.rejected)"
        ).font(.callout).monospacedDigit()
      }
      List {
        if gateway.nodes.isEmpty {
          Text(gateway.running ? "等待现场固件通过 MQTT 接入。" : "启动接收后，在这里查看设备并配对。").foregroundStyle(
            .secondary)
        }
        ForEach(gateway.nodes) { n in
          HStack {
            VStack(alignment: .leading) {
              Text(n.Hardware).font(.system(.body, design: .monospaced))
              Text("\(n.Client) · \(n.IP)").font(.caption)
            }
            Spacer()
            Text(n.state)
            Button(n.Decision == "approved" ? "撤销" : "配对") {
              dialog.node = n
              dialog.digits = ""
              dialog.warning = ""
            }.disabled(!gateway.running || gateway.stopping)
          }.padding(.vertical, 3)
        }
      }.frame(minHeight: 100)
      if !gateway.peers.isEmpty {
        DisclosureGroup("查看共享网桥邻居") {
          ScrollView(.horizontal) {
            Text(gateway.peers.map { "\($0.Remote) · \($0.ID)" }.joined(separator: "    "))
              .textSelection(.enabled)
          }
        }
      }
      Text(gateway.message.isEmpty ? "接收器已停止" : gateway.message).font(.callout).foregroundStyle(
        .secondary
      ).textSelection(.enabled)
    }.padding(20).frame(minWidth: 620, minHeight: 600).sheet(item: $dialog.node) { n in
      VStack(alignment: .leading, spacing: 14) {
        Text(n.Decision == "approved" ? "撤销设备授权" : "输入八位机器码").font(.title2.bold())
        Text(n.Hardware).textSelection(.enabled)
        if n.Decision != "approved" {
          TextField("八位数字，保留开头的 0", text: $dialog.digits)
          Button("打开机器码计算窗口") { open("https://123.249.30.2/gateway-keys#pairing") }
        } else {
          Text("已连接会话将关闭，待传数据继续保留。")
        }
        if !dialog.warning.isEmpty { Text(dialog.warning).foregroundStyle(.red) }
        HStack {
          Button("取消") { dialog.node = nil }.keyboardShortcut(.cancelAction)
          Spacer()
          Button(n.Decision == "approved" ? "确认撤销" : "确认配对") {
            if n.Decision != "approved"
              && dialog.digits.range(of: "^[0-9]{8}$", options: .regularExpression) == nil
            {
              dialog.warning = "请输入八位数字。"
              return
            }
            gateway.decide(n, code: n.Decision == "approved" ? nil : dialog.digits)
            dialog.node = nil
          }.keyboardShortcut(.defaultAction)
        }
      }.padding(20).frame(width: 350)
    }
  }
}
class AppDelegate: NSObject, NSApplicationDelegate {
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}
@main struct FieldApp: App {
  @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
  var body: some Scene {
    Window("智哨现场网关", id: "field") { ConsoleView() }.defaultSize(width: 780, height: 710)
  }
}
