import Foundation
import Security

struct CloudConfig: Codable {
  var Server = "https://123.249.30.2", Gateway = "", Site = "", Token = ""
  func validate() throws {
    guard let u = URLComponents(string: Server), u.scheme == "https", u.host?.isEmpty == false,
      u.user == nil, u.password == nil, u.query == nil, u.fragment == nil,
      ["", "/"].contains(u.path),
      Token.hasPrefix("zfg_"),
      [Gateway, Site].allSatisfy({
        $0.range(of: "^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$", options: .regularExpression) != nil
      })
    else {
      throw GatewayError("请从管理页复制绑定站点的完整配置，包含 HTTPS 服务器、网关、站点和密钥。")
    }
  }
}
struct VerifiedIdentity: Decodable {
  let gateway_id: String
  let site: String
  let permissions: [String]

  func boundConfig(_ candidate: CloudConfig) throws -> CloudConfig {
    let config = CloudConfig(Server: candidate.Server, Gateway: gateway_id, Site: site, Token: candidate.Token)
    try config.validate()
    return config
  }
}

struct GatewayError: LocalizedError {
  let message: String
  init(_ text: String) { message = text }
  var errorDescription: String? { message }
}
enum Vault {
  private static var query: [String: Any] {
    [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: "org.zhishao.fieldgateway", kSecAttrAccount as String: "cloud-v1",
    ]
  }
  static func read() throws -> CloudConfig? {
    var request = query
    request[kSecReturnData as String] = true
    var result: CFTypeRef?
    let rc = SecItemCopyMatching(request as CFDictionary, &result)
    if rc == errSecItemNotFound { return nil }
    guard rc == errSecSuccess, let data = result as? Data else {
      throw GatewayError("钥匙串读取失败（\(rc)）")
    }
    let config = try JSONDecoder().decode(CloudConfig.self, from: data)
    try config.validate()
    return config
  }
  static func save(_ config: CloudConfig) throws {
    try config.validate()
    let data = try JSONEncoder().encode(config)
    let attrs: [String: Any] = [
      kSecValueData as String: data,
      kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
    ]
    var rc = SecItemUpdate(query as CFDictionary, attrs as CFDictionary)
    if rc == errSecItemNotFound {
      rc = SecItemAdd(query.merging(attrs) { _, b in b } as CFDictionary, nil)
    }
    if rc != errSecSuccess { throw GatewayError("钥匙串保存失败（\(rc)）") }
  }
}
