import Foundation
import CryptoKit

/// A versão é explícita. Uma atualização do instalador requer rever o ZIP, o conteúdo e as assinaturas do projeto.
enum FusionImage {
    static let version = "2.10"
    static let name = "mr-fusion-v\(version).img.zip"
    static let origin = URL(string:"https://github.com/MiSTer-devel/mr-fusion/releases/download/v\(version)/\(name)")!
    static let archiveBytes = 105940094
    static let archiveSHA = "0c18c67b84b506f8a5414052eadfdf3b38c0d87631234f4be8af56d576a927f8"
    static var file: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/MiSTer SDCard Studio V3/MrFusion",isDirectory:true)
            .appendingPathComponent(name)
    }
    static var available: URL? {
        FileManager.default.fileExists(atPath:file.path) ? file : nil
    }
    static func verified(_ url: URL) throws -> Bool {
        let values = try url.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey,.isSymbolicLinkKey])
        guard values.isRegularFile == true,values.isSymbolicLink != true,values.fileSize == archiveBytes else { return false }
        let stream=try FileHandle(forReadingFrom:url)
        defer { try? stream.close() }
        var hash = SHA256()
        while let bytes = try stream.read(upToCount:1048576), !bytes.isEmpty { hash.update(data:bytes) }
        return hash.finalize().map{String(format:"%02x",$0)}.joined()==archiveSHA
    }
    static func download() async throws -> URL {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest=60
        config.timeoutIntervalForResource=600
        let session=URLSession(configuration:config)
        defer { session.invalidateAndCancel() }
        let (url,response)=try await session.download(from:origin)
        defer { try? FileManager.default.removeItem(at:url) }
        guard let http = response as? HTTPURLResponse,http.statusCode==200,http.url?.scheme=="https",
              try verified(url) else { throw CocoaError(.fileReadCorruptFile) }
        let fm=FileManager.default
        try fm.createDirectory(at:file.deletingLastPathComponent(),withIntermediateDirectories:true)
        if fm.fileExists(atPath:file.path) {
            if try verified(file) { return file }
            let q=file.deletingLastPathComponent().appendingPathComponent("quarentena-\(UUID().uuidString).zip")
            try fm.moveItem(at:file,to:q)
        }
        try fm.moveItem(at:url,to:file)
        return file
    }
}

/// Advisory metadata only. A release or replacement can never grant write approval.
struct FusionReleaseStatus: Equatable {
    enum Archive: Equatable { case unchanged, republished, missing, unknown }
    let newerTag: String?
    let archive: Archive
    let latestKnown: Bool
    var isLatest: Bool { latestKnown && newerTag == nil && archive == .unchanged }
    static let releases = URL(string:"https://github.com/MiSTer-devel/mr-fusion/releases")!
    static let approvedTag = "v" + FusionImage.version

    struct Release: Decodable {
        struct Asset: Decodable {
            let id: Int64
            let name, state, updated_at, browser_download_url: String
            let size: Int64
            let digest: String?
        }
        let tag_name: String
        let prerelease, draft: Bool
        let assets: [Asset]
    }
    private static func version(_ tag: String) -> [Int]? {
        guard tag.range(of:#"^v[0-9]{1,8}\.[0-9]{1,8}(\.[0-9]{1,8})?\z"#,options:.regularExpression) != nil else { return nil }
        var parts = tag.dropFirst().split(separator:".").compactMap { Int($0) }
        if parts.count == 2 { parts.append(0) }
        return parts.count == 3 ? parts : nil
    }

    static func compare(latest: Release?, pinned: Release?, removed: Bool = false) -> Self {
        var newer: String?
        var known = false
        if let latest, !latest.draft, !latest.prerelease,
           let found = version(latest.tag_name), let approved = version(approvedTag) {
            if approved.lexicographicallyPrecedes(found) { newer = latest.tag_name }
            known = newer != nil || latest.tag_name == approvedTag
        }
        func report(_ state: Archive) -> Self {
            Self(newerTag:newer,archive:state,latestKnown:known)
        }
        guard let pinned else { return report(removed ? .missing : .unknown) }
        guard pinned.tag_name == approvedTag, !pinned.draft, !pinned.prerelease else { return report(.unknown) }
        let matches = pinned.assets.filter { $0.name == FusionImage.name }
        guard matches.count == 1, let asset = matches.first, asset.state == "uploaded",
              asset.browser_download_url == FusionImage.origin.absoluteString else { return report(.missing) }
        // GitHub supplied no digest for the original v2.10 ZIP. Never infer a hash from an asset ID.
        guard asset.id == 254490209, asset.size == FusionImage.archiveBytes,
              asset.updated_at == "2025-05-14T06:10:35Z" else { return report(.republished) }
        if let digest = asset.digest, digest.lowercased() != "sha256:" + FusionImage.archiveSHA {
            return report(.republished)
        }
        return report(.unchanged)
    }

    /// Only the public GitHub API is queried. No card identity, local path or user data is sent.
    static func fetch() async throws -> Self {
        let config = URLSessionConfiguration.ephemeral
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.timeoutIntervalForRequest = 6
        config.timeoutIntervalForResource = 10
        let session = URLSession(configuration:config)
        defer { session.invalidateAndCancel() }
        func read(_ path: String) async throws -> Release? {
            try Task.checkCancellation()
            let url = URL(string:"https://api.github.com/repos/MiSTer-devel/mr-fusion/releases/"+path)!
            var request = URLRequest(url:url)
            request.setValue("MiSTer-SDCard-Studio",forHTTPHeaderField:"User-Agent")
            request.setValue("application/vnd.github+json",forHTTPHeaderField:"Accept")
            let (bytes,response) = try await session.bytes(for:request)
            guard let http = response as? HTTPURLResponse, http.url == url else { throw URLError(.badServerResponse) }
            if http.statusCode == 404 { return nil }
            let limit = 512 * 1024
            guard http.statusCode == 200, http.expectedContentLength <= limit else { throw URLError(.badServerResponse) }
            var data = Data()
            for try await byte in bytes {
                guard data.count < limit else { throw URLError(.dataLengthExceedsMaximum) }
                data.append(byte)
            }
            return try JSONDecoder().decode(Release.self,from:data)
        }
        let latest = try await read("latest")
        if latest?.tag_name == approvedTag {
            return compare(latest:latest,pinned:latest)
        }
        // Keep checking the approved asset even after the upstream project moves on.
        do {
            let pinned = try await read("tags/"+approvedTag)
            return compare(latest:latest,pinned:pinned,removed:pinned == nil)
        } catch {
            try Task.checkCancellation()
            return compare(latest:latest,pinned:nil)
        }
    }
}
