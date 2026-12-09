import Foundation

@main struct NetworkChecks {
  static func main() throws {
    let bridge = Bridge(name: "bridge100", address: "192.168.2.1")
    let entries = """
      ? (192.168.2.2) at 2:a:b:c:d:e on bridge100 ifscope [bridge]
      ? (192.168.2.2) at 02:0a:0b:0c:0d:0e on bridge100 ifscope [bridge]
      ? (192.168.2.3) at (incomplete) on bridge100 ifscope [bridge]
      ? (192.168.2.4) at 02:00:00:00:00:04 on en0 ifscope [ethernet]
      ? (192.168.2.5) at ff:ff:ff:ff:ff:ff on bridge100 ifscope [bridge]
      ? (192.168.2.1) at 02:00:00:00:00:01 on bridge100 ifscope [bridge]
      ? (192.168.2.6) at 02:00:00:00:00:02 on bridge100 ifscope [bridge]
      ? (192.168.2.6) at 02:00:00:00:00:03 on bridge100 ifscope [bridge]
      """
    precondition(peersFromARP(entries, bridge: bridge) == [
      Peer(ID: "02:0a:0b:0c:0d:0e", Local: bridge.address, Remote: "192.168.2.2")
    ])
    let text = #"{"Server":"https://example.test","Gateway":"lab-mini","Site":"node01","Token":"zfg_test"}"#
    var config = try JSONDecoder().decode(CloudConfig.self, from: Data(text.utf8))
    try config.validate()
    let verified = try JSONDecoder().decode(VerifiedIdentity.self, from:
      Data(#"{"gateway_id":"lab-mini","site":"node01","permissions":["upload"]}"#.utf8))
    let candidate = CloudConfig(Token: "zfg_fixture")
    let bound = try verified.boundConfig(candidate)
    precondition(bound.Site == "node01" && bound.Gateway == "lab-mini" && bound.Token == candidate.Token)
    let missingSite = VerifiedIdentity(gateway_id: "lab-mini", site: "", permissions: ["upload"])
    precondition((try? missingSite.boundConfig(candidate)) == nil)
    for server in ["http://example.test", "https://user@example.test", "https://example.test/path"] {
      config.Server = server
      precondition((try? config.validate()) == nil)
    }
    print("Mac network discovery and cloud configuration checks passed.")
  }
}
