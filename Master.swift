import Foundation
import AppKit
import UniformTypeIdentifiers

enum MasterLocation {
    static var home: URL { FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("MiSTer-SD-Masters") }
    static func suggested() -> URL? {
        let fm = FileManager.default
        let children = (try? fm.contentsOfDirectory(at: home, includingPropertiesForKeys: nil,
                                                     options: [.skipsHiddenFiles])) ?? []
        let known = children.filter { $0.lastPathComponent.hasPrefix("MiSTer-") }
        return known.filter { fm.fileExists(atPath: $0.appendingPathComponent("content/linux/uboot.img").path) ||
            fm.fileExists(atPath: $0.appendingPathComponent("linux/uboot.img").path) }
            .sorted { $0.lastPathComponent > $1.lastPathComponent }.first ??
            known.filter { $0.pathExtension == "zip" || $0.lastPathComponent.hasSuffix(".tar.gz") }
                .sorted { $0.lastPathComponent > $1.lastPathComponent }.first
    }

    @MainActor static func choose(current: URL?, format: OriginKind = .mister) -> URL? {
        if format == .image {
            let p = NSOpenPanel()
            p.title = L("Escolher imagem de disco")
            p.message = L("IMG, RAW ou ISO, também em XZ, GZ ou num ZIP com uma imagem.")
            p.prompt = L("Usar imagem")
            p.canChooseFiles = true
            p.canChooseDirectories = false
            p.allowsMultipleSelection = false
            p.allowedContentTypes = ["img","raw","iso","xz","gz","zip"].compactMap { UTType(filenameExtension:$0) }
            p.directoryURL = current?.deletingLastPathComponent()
            return p.runModal() == .OK ? p.url : nil
        }
        let panel = NSOpenPanel()
        panel.title = L("Escolher a cópia MiSTer")
        panel.message = L("Seleciona uma pasta com o sistema MiSTer ou um arquivo ZIP ou TAR.GZ.")
        panel.prompt = L("Usar cópia")
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowedContentTypes = [.folder, .zip, .gzip]
        panel.allowsMultipleSelection = false
        panel.directoryURL = current?.deletingLastPathComponent() ?? home
        return panel.runModal() == .OK ? panel.url : nil
    }
}

extension MasterLocation {
    @MainActor static func backupDestination(card: SDCard, compressed: Bool, previous: URL?) -> URL? {
        let panel = NSSavePanel()
        panel.title = L("Guardar backup do cartão")
        panel.prompt = L("Criar backup")
        panel.message = card.label+" · "+card.disk+" · "+card.capacity+"\n" +
            L("Inclui todas as partições e o espaço livre. Escolhe um nome novo e uma pasta fora do cartão.")
        let stamp = DateFormatter()
        stamp.locale = Locale(identifier:"en_US_POSIX")
        stamp.dateFormat = "yyyy-MM-dd-HHmmss"
        let suffix = compressed ? ".img.gz" : ".img"
        panel.nameFieldStringValue = "MiSTer-"+stamp.string(from:Date())+suffix
        panel.isExtensionHidden = false
        panel.canCreateDirectories = true
        panel.directoryURL = previous?.deletingLastPathComponent() ?? FileManager.default.homeDirectoryForCurrentUser
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        if url.pathExtension.isEmpty { return URL(fileURLWithPath:url.path+suffix) }
        if compressed && url.pathExtension.lowercased() == "img" { return url.appendingPathExtension("gz") }
        return url
    }
}
