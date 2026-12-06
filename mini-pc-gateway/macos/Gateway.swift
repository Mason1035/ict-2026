import AppKit
import SwiftUI

struct Node: Decodable, Identifiable {
  let Key, Client, Hardware, Peer, IP, Decision, Seen: String
  let Online: Bool
  var id: String { Key }
  var state: String {
    switch Decision {
    case "approved": return Online ? "已批准 · 在线" : "已批准 · 离线"
    case "blocked": return "已拒绝"
    default: return "待配对"
    }
  }
}
struct Snapshot: Decodable {
  let Devices: [Node]
  let Pending, Uploaded, Rejected: UInt64
}

@MainActor final class Gateway: ObservableObject {
  @Published var bridges: [Bridge] = []
  @Published var selected: Bridge?
  @Published var running = false
  @Published var stopping = false
  @Published var testing = false
  @Published var cloud = CloudConfig()
  @Published var nodes: [Node] = []
  @Published var peers: [Peer] = []
  @Published var pending: UInt64 = 0
  @Published var uploaded: UInt64 = 0
  @Published var rejected: UInt64 = 0
  @Published var message = ""
  @Published var cloudFeedback = ""
  @Published var configLoaded = false
  private var worker: Process?, command: FileHandle?, timer: Timer?, polling = false
  private var bridgeInUse: Bridge?
  private let helper = Bundle.main.bundleURL.appendingPathComponent(
    "Contents/Helpers/ZhishaoReceiver")
  init() {
    reloadConfig()
    refreshBridges()
    timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
      Task { @MainActor in self?.tick() }
    }
  }
  func reloadConfig() {
    do {
      cloud = try Vault.read() ?? CloudConfig()
      configLoaded = true
      cloudFeedback = ""
    } catch {
      configLoaded = false
      cloudFeedback = error.localizedDescription
    }
  }
  func importConfig() {
    guard !running && !testing else { return }
    guard let text = NSPasteboard.general.string(forType: .string),
      let data = text.data(using: .utf8),
      let parsed = try? JSONDecoder().decode(CloudConfig.self, from: data)
    else {
      cloudFeedback = "请先在设备管理页复制完整配置。"
      return
    }
    do {
      try Vault.save(parsed)
      cloud = parsed
      configLoaded = true
      cloudFeedback = "配置已保存到本机钥匙串。"
    } catch { cloudFeedback = error.localizedDescription }
  }
  func refreshBridges() {
    bridges = Bridge.available()
    if let selected, bridges.contains(selected) { return }
    selected =
      bridges.first(where: { $0.name == "bridge100" }) ?? (bridges.count == 1 ? bridges.first : nil)
  }
  func start() {
    guard !running, configLoaded, let bridge = selected, Bridge.available().contains(bridge) else {
      message = "请开启互联网共享并选择对应网桥。"
      return
    }
    let task = Process()
    let input = Pipe()
    let output = Pipe()
    task.executableURL = helper
    task.arguments = ["mac-field"]
    task.standardInput = input
    task.standardOutput = output
    task.standardError = output
    do {
      let setup = try setupData(bridge)
      try task.run()
      worker = task
      command = input.fileHandleForWriting
      bridgeInUse = bridge
      running = true
      stopping = false
      message = "正在启动接收器…"
      nodes = []
      peers = []
      pending = 0
      uploaded = 0
      rejected = 0
      do { try input.fileHandleForWriting.write(contentsOf: setup) } catch {
        stop()
        message = error.localizedDescription
      }
      // One reader owns the pipe and delivers frames in order, including the last error before exit.
      Task { [weak self] in
        do {
          for try await line in output.fileHandleForReading.bytes.lines {
            guard let self, self.worker === task else { continue }
            self.receive(line)
          }
        } catch { self?.message = error.localizedDescription }
        guard let self, self.worker === task else { return }
        if self.message == "接收器正在停止…" {
          self.message = "接收器已停止。"
        } else if !self.stopping && !self.message.contains("启动失败") {
          self.message = "接收器已退出，请检查共享网桥后重新启动。"
        }
        self.command = nil
        self.worker = nil
        self.bridgeInUse = nil
        self.running = false
        self.stopping = false
        self.nodes = []
        self.peers = []
      }
      tick()
    } catch { message = "启动失败：\(error.localizedDescription)" }
  }
  private func setupData(_ bridge: Bridge?) throws -> Data {
    struct Setup: Encodable {
      let Config: CloudConfig
      let Interface, Address: String
    }
    return try JSONEncoder().encode(
      Setup(Config: cloud, Interface: bridge?.name ?? "", Address: bridge?.address ?? ""))
      + Data([10])
  }
  func testCloud() {
    guard !testing, !cloud.Token.isEmpty else { return }
    testing = true
    cloudFeedback = "正在核对云端身份…"
    let task = Process()
    let input = Pipe()
    let output = Pipe()
    task.executableURL = helper
    task.arguments = ["mac-identify"]
    task.standardInput = input
    task.standardOutput = output
    task.standardError = output
    do {
      let data = try setupData(nil)
      try task.run()
      try input.fileHandleForWriting.write(contentsOf: data)
      try input.fileHandleForWriting.close()
      Task {
        var lines = [String]()
        do {
          for try await line in output.fileHandleForReading.bytes.lines { lines.append(line) }
        } catch { lines.append(error.localizedDescription) }
        cloudFeedback = lines.joined(separator: "\n")
        testing = false
      }
    } catch {
      try? input.fileHandleForWriting.close()
      cloudFeedback = error.localizedDescription
      testing = false
    }
  }
  func stop() {
    guard running, !stopping else { return }
    stopping = true
    try? command?.close()
    command = nil
    message = "接收器正在停止…"
  }
  func decide(_ node: Node, code: String?) {
    send(["Action": code == nil ? "blocked" : "approved", "Key": node.Key, "Code": code ?? ""])
  }
  private func send(_ object: [String: Any]) {
    guard let command, !stopping else { return }
    do {
      try command.write(contentsOf: JSONSerialization.data(withJSONObject: object) + Data([10]))
    } catch {
      stop()
      message = "控制通道已关闭。"
    }
  }
  private func tick() {
    refreshBridges()
    guard let bridge = bridgeInUse, let current = worker, !stopping else { return }
    guard bridges.contains(bridge) else {
      stop()
      message = "共享网桥已断开，恢复共享后请重新启动。"
      return
    }
    guard !polling else { return }
    polling = true
    Task {
      let found = await Task.detached(priority: .utility) { neighbors(on: bridge) }.value
      polling = false
      guard worker === current, !stopping else { return }
      peers = found
      send([
        "Action": "peers",
        "Peers": found.map { ["ID": $0.ID, "Local": $0.Local, "Remote": $0.Remote] },
      ])
    }
  }
  private func receive(_ line: String) {
    if line.hasPrefix("@field ") {
      guard let s = try? JSONDecoder().decode(Snapshot.self, from: Data(line.dropFirst(7).utf8))
      else { return }
      nodes = s.Devices
      pending = s.Pending
      uploaded = s.Uploaded
      rejected = s.Rejected
      if message == "正在启动接收器…" { message = "接收器已就绪。" }
    } else if line.hasPrefix("@error ") {
      message = String(line.dropFirst(7))
    } else if line.contains("启动失败") || line.contains("上云等待") || line.contains("已隔离")
      || line.contains("MQTT 已监听")
    {
      message = line
    }
  }
}
