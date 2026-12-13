import AppKit
import SwiftUI
import Foundation

// Application releases only — independent of MiSTer content updates.
struct StudioReleaseVersion: Comparable, Sendable {
    enum Stage: Int { case preview=0, alpha=1, beta=2, rc=3, stable=4 }
    let major:Int, minor:Int, patch:Int, stage:Stage, ordinal:Int
    let isBuild:Bool
    init?(_ tag:String) {
        let pattern = #"^v?(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(?:-(alpha|beta|rc|build|preview)\.?([0-9]{1,9}))?$"#
        guard let re=try? NSRegularExpression(pattern:pattern),let m=re.firstMatch(in:tag,range:NSRange(tag.startIndex...,in:tag)) else{return nil}
        func part(_ i:Int)->String {Range(m.range(at:i),in:tag).map{String(tag[$0])} ?? ""}
        guard let a=Int(part(1)),let b=Int(part(2)),let c=Int(part(3)) else{return nil}
        major=a;minor=b;patch=c;ordinal=Int(part(5)) ?? 0;isBuild=part(4)=="build"
        switch part(4){case "alpha":stage = .alpha;case "beta":stage = .beta;case "rc":stage = .rc;case "build","preview":stage = .preview;default:stage = .stable}
    }
    static func <(a:Self,b:Self)->Bool {
        let x=[a.major,a.minor,a.patch,a.stage.rawValue,a.ordinal]
        let y=[b.major,b.minor,b.patch,b.stage.rawValue,b.ordinal]
        return x.lexicographicallyPrecedes(y)
    }
    static func ==(a:Self,b:Self)->Bool {
        a.major==b.major && a.minor==b.minor && a.patch==b.patch && a.stage==b.stage && a.ordinal==b.ordinal
    }
    func newer(than installed:Self,build:Int)->Bool {
        if (major,minor,patch) == (installed.major,installed.minor,installed.patch), isBuild {
            return ordinal > build
        }
        return self > installed
    }
}
struct StudioPublicRelease: Decodable,Sendable {
    let tag_name:String
    let draft:Bool
    let prerelease:Bool
    let published_at:String?
    var version:StudioReleaseVersion?{ StudioReleaseVersion(tag_name) }
    var page:URL? {
        guard version != nil else{return nil}
        return URL(string:"https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases/tag/"+tag_name)
    }
}
enum StudioReleaseLookup {
    static let releasesPage=URL(string:"https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases")!
    static func choose(_ releases:[StudioPublicRelease],installed:StudioReleaseVersion,build:Int,includePreviews:Bool,seriesOnly:Bool=false)->StudioPublicRelease? {
        releases.filter{!$0.draft && $0.published_at != nil && (includePreviews || !$0.prerelease) && (!seriesOnly || $0.version?.major==installed.major) && $0.version?.newer(than:installed,build:build)==true}
            .max{a,b in a.version! < b.version!}
    }
    static func fetch() async throws -> [StudioPublicRelease] {
        let cfg=URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest=15
        cfg.timeoutIntervalForResource=35
        cfg.httpShouldSetCookies=false
        let session=URLSession(configuration:cfg)
        defer {session.finishTasksAndInvalidate()}
        var all:[StudioPublicRelease]=[]
        for page in 1...4 {
            let url=URL(string:"https://api.github.com/repos/RetroShopPT/MiSTer-SDCard-Studio/releases?per_page=100&page=\(page)")!
            var req=URLRequest(url:url)
            req.setValue("application/vnd.github+json",forHTTPHeaderField:"Accept")
            req.setValue("MiSTer-SDCard-Studio",forHTTPHeaderField:"User-Agent")
            let (data,response)=try await session.data(for:req)
            guard let http=response as? HTTPURLResponse,http.statusCode==200,http.url==url,data.count<=8*1024*1024 else {throw URLError(.badServerResponse)}
            let batch=try JSONDecoder().decode([StudioPublicRelease].self,from:data)
            all += batch
            if batch.count<100 {
                guard all.contains(where:{!$0.draft && $0.published_at != nil && $0.version != nil}) else {throw URLError(.cannotParseResponse)}
                return all
            }
        }
        // Do not announce "up to date" on an incomplete release listing.
        throw URLError(.dataLengthExceedsMaximum)
    }
}

@MainActor final class StudioAppUpdates: ObservableObject {
    @Published private(set) var checking=false
    static var menuTitle:String {
        let names=["pt":"Procurar atualizações…","en":"Check for Updates…","es":"Buscar actualizaciones…","fr":"Rechercher des mises à jour…","de":"Nach Updates suchen…","it":"Cerca aggiornamenti…","ja":"アップデートを確認…","hr":"Provjeri ažuriranja…","nl":"Zoek naar updates…","fi":"Tarkista päivitykset…","el":"Έλεγχος για ενημερώσεις…","ko":"업데이트 확인…","nb":"Se etter oppdateringer…","sv":"Sök efter uppdateringar…"]
        return names[StudioLanguage.code] ?? names["en"]!
    }
    private func tr(_ pt:String,_ en:String)->String {StudioLanguage.code=="pt" ? pt : en}
    func check() {
        guard !checking else{return}
        checking=true
        Task {
            defer { checking=false }
            let v=Bundle.main.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? "3.0.0"
            let b=Int(Bundle.main.object(forInfoDictionaryKey:"CFBundleVersion") as? String ?? "") ?? 0
            let preview=(Bundle.main.bundleIdentifier ?? "").contains("Preview")
            let tag=Bundle.main.object(forInfoDictionaryKey:"StudioReleaseTag") as? String ?? (preview ? v+"-preview."+String(b) : v)
            let alert=NSAlert()
            alert.alertStyle = .informational
            do {
                guard let installed=StudioReleaseVersion(tag) else {throw URLError(.cannotParseResponse)}
                let releases=try await StudioReleaseLookup.fetch()
                if let release=StudioReleaseLookup.choose(releases,installed:installed,build:b,includePreviews:installed.stage != .stable,seriesOnly:installed.major == 2),let url=release.page {
                    alert.messageText=tr("Nova versão disponível","New version available")
                    alert.informativeText=tr("Instalada: \(v) (build \(b))\nDisponível: \(release.tag_name)\n\nConsulta as notas de lançamento. A aplicação não instala atualizações automaticamente.","Installed: \(v) (build \(b))\nAvailable: \(release.tag_name)\n\nView the release notes. The application does not install updates automatically.")
                    alert.addButton(withTitle:tr("Ver lançamento","View release"))
                    alert.addButton(withTitle:tr("Mais tarde","Later"))
                    if alert.runModal() == .alertFirstButtonReturn {NSWorkspace.shared.open(url)}
                } else {
                    alert.messageText=tr("Sem atualizações disponíveis","No newer release available")
                    alert.informativeText=tr("Não foi encontrada uma versão pública mais recente do MiSTer SDCard Studio.\nVersão instalada: \(v) (build \(b)).","No newer public version of MiSTer SDCard Studio was found.\nInstalled version: \(v) (build \(b)).")
                    alert.addButton(withTitle:"OK")
                    alert.addButton(withTitle:tr("Ver lançamentos","View releases"))
                    if alert.runModal() == .alertSecondButtonReturn {NSWorkspace.shared.open(StudioReleaseLookup.releasesPage)}
                }
            } catch {
                alert.alertStyle = .warning
                alert.messageText=tr("Não foi possível procurar atualizações","Could not check for updates")
                alert.informativeText=tr("Verifica a ligação à Internet ou consulta os lançamentos no GitHub.","Check your Internet connection or view the releases on GitHub.")
                alert.addButton(withTitle:"OK")
                alert.addButton(withTitle:tr("Ver lançamentos","View releases"))
                if alert.runModal() == .alertSecondButtonReturn {NSWorkspace.shared.open(StudioReleaseLookup.releasesPage)}
            }
        }
    }
}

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


import Sparkle

@MainActor final class StudioSparkleUpdates: NSObject, ObservableObject, SPUUpdaterDelegate {
    @Published private(set) var checking = false
    private weak var model: StudioModel?
    private var controller: SPUStandardUpdaterController?
    private var observation: NSKeyValueObservation?
    private var channel: String { Bundle.main.object(forInfoDictionaryKey: "StudioSparkleChannel") as? String ?? "" }
    private var feed: String? { Bundle.main.object(forInfoDictionaryKey: "SUFeedURL") as? String }
    private var isConfigured: Bool {
        StudioSparklePolicy.configured(channel: channel, feed: feed,
            key: Bundle.main.object(forInfoDictionaryKey: "SUPublicEDKey") as? String,
            enabled: Bundle.main.object(forInfoDictionaryKey: "StudioSparkleEnabled") as? Bool == true)
    }
    private var idle: Bool {
        guard let model else { return false }
        return StudioSparklePolicy.idle(connected: true, card: model.busy,
            downloads: model.downloading || model.checkingFusion,
            refresh: model.refreshing, maintenance: false,
            handoff: model.preparedUpdateCard != nil)
    }
    static var menuTitle: String { StudioAppUpdates.menuTitle }
    func connect(model: StudioModel) {
        self.model = model
        guard isConfigured, controller == nil else { return }
        let updater = SPUStandardUpdaterController(startingUpdater: false, updaterDelegate: self, userDriverDelegate: nil)
        controller = updater
        observation = updater.updater.observe(\.sessionInProgress, options: [.initial, .new]) { [weak self] _, _ in
            Task { @MainActor in
                guard let self else { return }
                self.checking = self.controller?.updater.sessionInProgress == true
            }
        }
        updater.startUpdater()
    }
    func check() {
        guard idle, !checking else { return }
        guard isConfigured, let controller else {
            let alert = NSAlert()
            alert.messageText = StudioLanguage.code == "pt" ? "Atualizações da aplicação ainda indisponíveis" : "Application updates not yet available"
            alert.informativeText = StudioLanguage.code == "pt" ?
                "O Sparkle 2.10.1 está integrado. O canal assinado ainda não foi configurado." :
                "Sparkle 2.10.1 is integrated. The signed release channel is not configured yet."
            alert.addButton(withTitle: "OK")
            alert.runModal()
            return
        }
        guard controller.updater.canCheckForUpdates else { return }
        controller.checkForUpdates(nil)
    }
    private func refused() -> NSError {
        NSError(domain: "pt.ultimatemister.StudioSparkle", code: 1,
            userInfo: [NSLocalizedDescriptionKey: StudioLanguage.code == "pt" ?
                       "Atualização bloqueada: operação em curso ou canal não autorizado." :
                       "Update blocked: operation in progress or unauthorized channel."])
    }
    func feedURLString(for updater: SPUUpdater) -> String? { isConfigured ? feed : nil }
    func allowedChannels(for updater: SPUUpdater) -> Set<String> { isConfigured ? [channel] : [] }
    func updater(_ updater: SPUUpdater, mayPerform updateCheck: SPUUpdateCheck) throws {
        guard isConfigured, idle else { throw refused() }
        checking = true
    }
    func updater(_ updater: SPUUpdater, shouldProceedWithUpdate item: SUAppcastItem,
                 updateCheck: SPUUpdateCheck) throws {
        let installed = Int(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? Int.max
        guard isConfigured, idle, StudioSparklePolicy.accepts(channel: channel,
            itemChannel: item.channel, kind: item.installationType, file: item.fileURL,
            display: item.displayVersionString, version: item.versionString, installed: installed)
        else { throw refused() }
    }
    func updater(_ updater: SPUUpdater, didFinishUpdateCycleFor updateCheck: SPUUpdateCheck, error: Error?) {
        checking = false
    }
}

