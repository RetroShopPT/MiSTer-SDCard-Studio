import Foundation
import CryptoKit

/// A versão é explícita. Uma atualização do instalador requer rever o ZIP, o conteúdo e as assinaturas do projeto.
enum FusionImage {
    static let version = "2.10"
    static let name = "mr-fusion-v\(version).img.zip"
    static let origin = URL(string:"https://github.com/MiSTer-devel/mr-fusion/releases/download/v\(version)/\(name)")!
    static let archiveSHA = "0c18c67b84b506f8a5414052eadfdf3b38c0d87631234f4be8af56d576a927f8"
    static var file: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/MiSTer SDCard Studio Production/MrFusion",isDirectory:true)
            .appendingPathComponent(name)
    }
    static var available: URL? {
        FileManager.default.fileExists(atPath:file.path) ? file : nil
    }
    static func verified(_ url: URL) throws -> Bool {
        let values = try url.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey,.isSymbolicLinkKey])
        guard values.isRegularFile == true,values.isSymbolicLink != true,values.fileSize == 105940094 else { return false }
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
