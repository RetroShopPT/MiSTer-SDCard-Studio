import Foundation

// Shared policy for isolated application-update channels. No SD content is handled here.
enum StudioSparklePolicy {
    static func expectedFeed(_ channel: String) -> String? {
        guard ["stable", "beta"].contains(channel) else { return nil }
        return "https://ultimatemister.com/updates/sdcard-studio/\(channel)/appcast.xml"
    }
    static func configured(channel: String, feed: String?, key: String?, enabled: Bool) -> Bool {
        guard enabled, let expected = expectedFeed(channel), feed == expected,
              let key, let data = Data(base64Encoded: key), data.count == 32,
              data.contains(where: { $0 != 0 }), data.base64EncodedString() == key else { return false }
        return true
    }
    static func idle(connected: Bool, card: Bool, downloads: Bool, refresh: Bool,
                     maintenance: Bool, handoff: Bool) -> Bool {
        connected && !card && !downloads && !refresh && !maintenance && !handoff
    }
    static func accepts(channel: String, itemChannel: String?, kind: String, file: URL?,
                        display: String, version: String, installed: Int) -> Bool {
        guard let expected = expectedFeed(channel), itemChannel == channel, kind == "application",
              let file, let parts = URLComponents(url: file, resolvingAgainstBaseURL: false),
              parts.scheme == "https", parts.host == "ultimatemister.com",
              parts.port == nil, parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil,
              let dir = URL(string: expected)?.deletingLastPathComponent().path,
              file.deletingLastPathComponent().path == dir, file.pathExtension == "zip",
              file.lastPathComponent.range(of: #"^[A-Za-z0-9._-]+\.zip$"#, options: .regularExpression) != nil,
              let build = Int(version), String(build) == version, build > installed else { return false }
        let pattern = channel == "stable" ? #"^3\.2\.[0-9]+$"# : #"^3\.3\.[0-9]+$"#
        return display.range(of: pattern, options: .regularExpression) != nil
    }
}

