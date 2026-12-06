import Darwin
import Foundation

struct Bridge: Hashable {
  let name: String
  let address: String
  var title: String { "\(name) · \(address)" }
  static func available() -> [Bridge] {
    var pointer: UnsafeMutablePointer<ifaddrs>?
    guard getifaddrs(&pointer) == 0, let start = pointer else { return [] }
    defer { freeifaddrs(start) }
    var result = [Bridge]()
    for item in sequence(first: start, next: { $0.pointee.ifa_next }) {
      let entry = item.pointee
      let name = String(cString: entry.ifa_name)
      guard name.hasPrefix("bridge"), (entry.ifa_flags & UInt32(IFF_UP)) != 0,
        let addr = entry.ifa_addr, addr.pointee.sa_family == AF_INET
      else { continue }
      var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
      if getnameinfo(
        addr, socklen_t(addr.pointee.sa_len), &host, socklen_t(host.count), nil, 0, NI_NUMERICHOST)
        == 0
      {
        result.append(Bridge(name: name, address: String(cString: host)))
      }
    }
    return result.sorted { $0.title < $1.title }
  }
}
struct Peer: Codable, Equatable {
  let ID, Local, Remote: String
}
func peersFromARP(_ text: String, bridge: Bridge) -> [Peer] {
  var byAddress = [String: Peer]()
  var ambiguous = Set<String>()
  // arp -n output: ? (IPv4) at <MAC> on bridge100 ifscope [bridge]
  for line in text.split(separator: "\n") {
    let f = line.split(whereSeparator: { $0.isWhitespace }).map(String.init)
    guard f.count >= 6, f[2] == "at", f[4] == "on", f[5] == bridge.name,
      f[1].hasPrefix("("), f[1].hasSuffix(")")
    else { continue }
    let ip = String(f[1].dropFirst().dropLast())
    let parts = f[3].split(separator: ":", omittingEmptySubsequences: false)
    var addr = in_addr()
    guard ip != bridge.address, inet_pton(AF_INET, ip, &addr) == 1, parts.count == 6 else {
      continue
    }
    let bytes = parts.compactMap { (s: Substring) -> UInt8? in
      guard (1...2).contains(s.count), s.allSatisfy({ $0.isHexDigit }) else { return nil }
      return UInt8(s, radix: 16)
    }
    guard bytes.count == 6, bytes[0] & 1 == 0, bytes.contains(where: { $0 != 0 }) else { continue }
    let mac = bytes.map { String(format: "%02x", $0) }.joined(separator: ":")
    if let previous = byAddress[ip], previous.ID != mac { ambiguous.insert(ip) }
    byAddress[ip] = Peer(ID: mac, Local: bridge.address, Remote: ip)
  }
  return byAddress.values.filter { !ambiguous.contains($0.Remote) }.sorted { $0.Remote < $1.Remote }
}
func neighbors(on bridge: Bridge) -> [Peer] {
  let task = Process()
  let pipe = Pipe()
  task.executableURL = URL(fileURLWithPath: "/usr/sbin/arp")
  task.arguments = ["-n", "-i", bridge.name, "-a"]
  task.standardOutput = pipe
  task.standardError = FileHandle.nullDevice
  do { try task.run() } catch { return [] }
  let data = pipe.fileHandleForReading.readDataToEndOfFile()
  task.waitUntilExit()
  guard task.terminationStatus == 0 else { return [] }
  return peersFromARP(String(decoding: data, as: UTF8.self), bridge: bridge)
}
