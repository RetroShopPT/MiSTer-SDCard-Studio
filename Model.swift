import AppKit
import SwiftUI
import CryptoKit

@MainActor
final class StudioModel: NSObject, ObservableObject {
    @Published var source = MasterLocation.suggested()
    @Published var format: OriginKind = .mister
    // Start every session with full checks. Snapshot both choices in every approval and active lane.
    @Published private var selectedVerification: VerifyMode = .full
    @Published private var selectedEraseMode: EraseMode = .quick
    var verification: VerifyMode {
        get { mode == .backup ? .full : selectedVerification }
        set {
            guard !busy, mode != .backup, !downloading, !refreshing else { return }
            selectedVerification = newValue
        }
    }
    var eraseMode: EraseMode {
        get { selectedEraseMode }
        set {
            guard !busy, mode != .backup, !downloading, !refreshing else { return }
            selectedEraseMode = newValue
        }
    }
    @Published var downloading = false
    @Published var fusionStatus: FusionReleaseStatus?
    @Published private(set) var checkingFusion = false
    private var fusionLookup: Task<Void,Never>?
    typealias FusionQuery = @MainActor () async throws -> FusionReleaseStatus
    private var fusionQuery: FusionQuery?
    @Published var compressBackup = true
    @Published var backupURL: URL?
    @Published var savedBackup: URL?
    private var explicitTarget = false
    enum ReadAccess { case checking, confirmed, pending, failed }
    @Published private var readChecks: [String:ReadAccess] = [:]
    private var automaticJob: String?
    var readAccess: ReadAccess? {
        guard mode == .single, !singleID.isEmpty,
              cards.contains(where: { $0.id == singleID }) || lanes[singleID]?.active == true else { return nil }
        return readChecks[singleID]
    }
    func chooseDestination(_ id: String) {
        guard !busy, id.isEmpty || cards.contains(where:{ $0.id == id }) else { return }
        singleID = id
        if mode == .single { probeIfNeeded() }
    }
    // A probe has no write consent and no receipt. Its result belongs to this insertion only.
    func probeIfNeeded() {
        guard !updateAllPanelActive, preparedUpdateCard==nil, !stopping, !scanAgain, canTestAccess, let card = chosen.first,
              readChecks[card.id] == nil, lanes[card.id] == nil else { return }
        testAccess(automatic:true)
    }
    private func chooseOnlyTarget() {
        guard mode == .single, !explicitTarget, !busy, cards.count == 1,
              singleID.isEmpty || lanes[singleID]?.state == "done" else { return }
        if singleID != cards[0].id { singleID = cards[0].id }
    }
    private var lastImage: URL?
    private var lastFolder: URL?
    @Published var cards: [SDCard] = []
    @Published var lanes: [String:Lane] = [:]
    @Published var mode: StudioMode = .single
    @Published var singleID = ""
    var updateAllPanelActive=false
    @Published private(set) var advancedUsers=false
    func setAdvancedUsers(_ enabled:Bool) {
        guard !busy,!downloading,!refreshing,preparedUpdateCard==nil else{return}
        advancedUsers=enabled
    }
    @Published private(set) var preparedUpdateCard:SDCard?
    func clearPreparedUpdatePrompt() { preparedUpdateCard=nil }
    @discardableResult func resolvePreparedUpdate(_ card:SDCard,eject shouldEject:Bool)->Bool {
        guard (shouldEject || advancedUsers),mode == .single, !busy, singleID==card.id,
              cards.contains(where:{$0.id==card.id && $0.disk==card.disk}) else {
            preparedUpdateCard=nil
            error="Card changed or is busy. Select it again before updating or ejecting."
            return false
        }
        preparedUpdateCard=nil
        if shouldEject {
            guard canEject(card) else {
                error="Card remains mounted. Use Eject when the reader is ready."
                return false
            }
            eject(card)
        }
        return true
    }
    @Published var checked = Set<String>()
    @Published var log = ""
    @Published var filter = ""
    @Published var error = ""
    @Published var cached = false
    @Published var sourceReview: SourceReview?
    var reviewingSource: Bool { sourceReview?.active == true }
    var currentSourceReview: SourceReview? {
        guard mode != .backup, mode != .clone, let review=sourceReview,
              review.source == source, review.format == format else { return nil }
        return review
    }
    @Published var scanning = false
    @Published private(set) var manualScan = false
    // Single-target jobs own the reader until finish() schedules a fresh scan.
    // Multi Card must keep discovering other readers while its lanes run.
    var canScanReaders: Bool {
        !stopping && !reviewingSource && ejection == nil && (mode == .multi || !busy) && !running.contains(where: { $0.accessTest })
    }
    @Published var refreshing = false
    let history: HistoryStore
    override convenience init() { self.init(history:HistoryStore()) }
    init(history: HistoryStore, fusionQuery: FusionQuery? = nil, technicalLogURL: URL? = nil) {
        self.history = history
        self.fusionQuery = fusionQuery
        self.logURL = technicalLogURL
        super.init()
    }
    private var starting = true
    private var child: Process?
    private var pipe: FileHandle?
    private var activity: NSObjectProtocol?
    private var logURL: URL?
    private var refreshTask: Task<Void,Never>?
    private var scanTimer: Task<Void,Never>?
    private var scanAgain = false
    // A discovery request excludes the readers owned by jobs at its start.
    // That snapshot cannot describe a reader which finished during the scan.
    private var scanInvalidated = false
    private var stopping = false
    private var lastCardIDs: [String] = []
    private var firstScan = true
    @Published private(set) var cloneSources: [SDCard] = []
    @Published private var cloneCandidates: [SDCard] = []
    @Published private(set) var cloneSourceID = ""
    @Published private(set) var cloneTargetID = ""
    @Published private var cloneReview = ""

    var cloneSource: SDCard? { cloneSources.first { $0.id == cloneSourceID } }
    var cloneTargets: [SDCard] {
        guard let card = cloneSource else { return [] }
        return cloneCandidates.filter { $0.disk != card.disk && $0.id != card.id }
    }
    var cloneTarget: SDCard? { cloneTargets.first { $0.id == cloneTargetID } }
    var cloneLane: Lane? { lanes.values.first { $0.cloneSource != nil } }
    var cloneSummary: String { E(cloneReview) }

    private func invalidateClone() {
        lanes.removeAll()
        cloneReview = ""
        error = ""
    }
    func pickCloneSource(_ id: String) {
        guard mode == .clone, !busy, id != cloneSourceID,
              id.isEmpty || cloneSources.contains(where: { $0.id == id }) else { return }
        invalidateClone()
        cloneTargetID = ""
        cloneSourceID = id
    }
    func pickCloneTarget(_ id: String) {
        guard mode == .clone, !busy, id != cloneTargetID || (id.isEmpty && cloneLane != nil),
              id.isEmpty || cloneTargets.contains(where: { $0.id == id }) else { return }
        invalidateClone()
        cloneTargetID = id
    }
    func updateCloneCards(sources: [SDCard], targets: [SDCard]) {
        guard mode == .clone, !busy else { return }
        let sourceID = cloneSourceID, destID = cloneTargetID
        let order: (SDCard,SDCard)->Bool = { $0.disk.localizedStandardCompare($1.disk) == .orderedAscending }
        cloneSources = sources.sorted(by:order)
        cloneCandidates = targets.sorted(by:order)
        if cloneSource == nil { cloneSourceID = "" }
        if cloneTarget == nil { cloneTargetID = "" }
        if sourceID != cloneSourceID || destID != cloneTargetID {
            if cloneLane?.state == "verified" {
                invalidateClone()
                append(L("Os cartões mudaram. Volta a analisar."))
            }
        }
    }
    var canAnalyseClone: Bool {
        guard mode == .clone, !busy, !scanning, !refreshing, !downloading,
              child?.isRunning == true, let src = cloneSource, let dst = cloneTarget else { return false }
        return src.disk != dst.disk && src.id != dst.id
    }
    var cloneReady: Bool {
        guard canAnalyseClone, let lane = cloneLane, lane.state == "verified",
              lane.cloneSource?.id == cloneSourceID, lane.card.id == cloneTargetID else { return false }
        return lane.receipt.range(of:"^[0-9a-f]{64}$",options:.regularExpression) != nil
    }
    var cloneSelection: Approval? {
        guard cloneReady, let src = cloneSource, let dst = cloneTarget, let lane = cloneLane else { return nil }
        return Approval(cards:[dst],source:URL(fileURLWithPath:"/dev/"+src.disk),mode:.clone,
                        format:.mister,cloneSource:src,cloneReceipt:lane.receipt,eraseMode:eraseMode,verification:verification)
    }
    func analyseClone() { beginClone(approval:nil) }

    private func beginClone(approval: Approval?) {
        guard canAnalyseClone, let src = cloneSource, let dst = cloneTarget else { return }
        let key = UUID().uuidString
        let writing = approval != nil
        var packet: [String:Any] = [
            "op":writing ? "clone" : "analyseClone","job":key,"language":StudioLanguage.code,
            "reader":["cid":src.id,"disk":src.disk],"items":[["cid":dst.id,"disk":dst.disk]]
        ]
        if let approval {
            guard approval.mode == .clone, stillCurrent(approval) else { return }
            packet["approved"] = "APAGAR"
            packet["receipt"] = approval.cloneReceipt
            packet["eraseMode"] = approval.eraseMode.rawValue
            packet["verification"] = approval.verification.rawValue
        } else { cloneReview = "" }
        guard send(packet) else { return }
        var lane = Lane(card:dst,batch:key,write:writing,start:Date(),state:"working")
        lane.cloneSource = src
        lane.eraseMode = approval?.eraseMode ?? eraseMode
        lane.verification = approval?.verification ?? verification
        lane.phase = "A identificar os dois cartões"
        lane.detail = "Acesso ao cartão de origem só para leitura."
        error = ""
        lanes = [dst.id:lane]
        append(L("Clonar")+" · "+src.label+" ("+src.disk+") → "+dst.label+" ("+dst.disk+")",for:dst)
        if writing { append(lane.optionSummary,for:dst) }
        syncActivity()
    }


    var running: [Lane] { lanes.values.filter(\.active) }
    private struct Ejection {
        let job: String
        let card: SDCard
        let fromUpdate:Bool
    }
    // Only the engine's acknowledged result sets this value.
    @Published private(set) var updateEjectionOutcome:String?
    @Published private var ejection: Ejection?
    @Published private(set) var ejectNotice = ""
    private var clearNotice: Task<Void,Never>?
    var busy: Bool { reviewingSource || ejection != nil || !running.isEmpty }
    func isEjecting(_ c:SDCard) -> Bool { ejection?.card.id == c.id }
    func canEject(_ c:SDCard,fromUpdate:Bool=false) -> Bool {
        guard !busy, !stopping, !refreshing, !downloading, !manualScan,
              child?.isRunning == true else { return false }
        if fromUpdate {
            guard mode == .single,advancedUsers,updateAllPanelActive,preparedUpdateCard==nil else{return false}
        } else {
            guard mode == .multi || (mode == .single && singleID == c.id) else{return false}
        }
        return cards.contains { $0.id == c.id && $0.disk == c.disk }
    }
    func canEjectFromUpdate(cardID:String,disk:String)->Bool {
        guard let c=cards.first(where:{$0.id==cardID && $0.disk==disk}) else{return false}
        return canEject(c,fromUpdate:true)
    }
    @discardableResult func ejectFromUpdate(cardID:String,disk:String)->Bool {
        guard let c=cards.first(where:{$0.id==cardID && $0.disk==disk}),
              canEject(c,fromUpdate:true) else{return false}
        eject(c,fromUpdate:true)
        return true
    }
    // No write receipt, access probe or history entry. The engine independently
    // resolves this exact identity and refuses an occupied or replaced reader.
    func eject(_ c:SDCard,fromUpdate:Bool=false) {
        guard canEject(c,fromUpdate:fromUpdate) else { return }
        if fromUpdate {updateEjectionOutcome=nil}
        let pending = Ejection(job:UUID().uuidString,card:c,fromUpdate:fromUpdate)
        error = ""
        ejectNotice = ""
        ejection = pending
        append(L("A ejetar o cartão")+" · "+c.displayLabel,for:c)
        syncActivity()
        if !scanning { sendEjection(pending) }
    }
    private func sendEjection(_ pending:Ejection) {
        let c = pending.card
        if !send(["op":"eject","job":pending.job,"cid":c.id,"disk":c.disk,"language":StudioLanguage.code]) {
            finishEjection(StudioEvent(kind:"rejected",job:pending.job))
        }
    }
    private func finishEjection(_ message:StudioEvent) {
        guard let pending = ejection, message.job == pending.job,
              message.kind == "rejected" || message.cid == pending.card.id else { return }
        let card = pending.card
        ejection = nil
        if message.kind == "ejected" && message.state == "done" {
            if pending.fromUpdate {updateEjectionOutcome="done:"+card.id}
            let note = L("Ejetado · pronto a retirar")
            append(note+" · "+card.displayLabel,for:card)
            cards.removeAll { $0.id == card.id }
            checked.remove(card.id)
            readChecks.removeValue(forKey:card.id)
            lanes.removeValue(forKey:card.id)
            if filter == card.id { filter = "" }
            if singleID == card.id { singleID = "" }
            // Never transfer a user's selection to another connected card.
            if mode == .single && !cards.isEmpty { explicitTarget = true }
            clearNotice?.cancel()
            ejectNotice = card.disk+" · "+note
            clearNotice = Task { [weak self] in
                do { try await Task.sleep(for:.seconds(6)) } catch { return }
                self?.ejectNotice = ""
            }
        } else {
            if pending.fromUpdate {updateEjectionOutcome="error:"+card.id}
            let note = L("Não foi possível ejetar. Mantém o cartão ligado e fecha os ficheiros abertos.")
            let reason = E(message.detail ?? "")
            error = card.disk+" · "+note+(reason.isEmpty ? "" : " "+reason)
            append(note+(reason.isEmpty ? "" : " "+reason),for:card)
        }
        syncActivity()
        refresh()
    }
    var chosen: [SDCard] {
        cards.filter { !(lanes[$0.id]?.active ?? false) && (mode == .multi ? checked.contains($0.id) : singleID == $0.id) }
    }
    var canStart: Bool {
        mode != .backup && mode != .clone && !reviewingSource && source != nil && !downloading && !refreshing && !chosen.isEmpty && chosen.count + running.count <= 8
            && ejection == nil && (mode == .multi || !busy) && (child?.isRunning ?? false)
    }
    var canVerifySource: Bool {
        mode != .backup && mode != .clone && source != nil && !busy && !scanning &&
            !stopping && !refreshing && !downloading && child?.isRunning == true
    }
    var canVerify: Bool { !scanning && (chosen.isEmpty ? canVerifySource : canStart) }
    var canBackup: Bool {
        mode == .backup && !busy && !downloading && !refreshing && !scanning &&
        chosen.count == 1 && (child?.isRunning ?? false)
    }
    var primary: Lane? {
        if let item = lanes[singleID] { return item }
        if let card = cards.first(where: {$0.id == singleID}) { return Lane(card:card,eraseMode:eraseMode,verification:verification) }
        return nil
    }
    var visible: [Lane] {
        var rows = Array(lanes.values.filter { l in
            l.active || cards.contains { $0.id == l.id } ||
            (l.write && !cards.contains { $0.disk == l.card.disk } && !running.contains { $0.card.disk == l.card.disk })
        })
        for c in cards where !rows.contains(where: { $0.id == c.id || $0.card.disk == c.disk }) {
            rows.append(Lane(card:c,eraseMode:eraseMode,verification:verification))
        }
        return rows.sorted { $0.card.disk.localizedStandardCompare($1.card.disk) == .orderedAscending }
    }
    var masterName: String {
        if format == .fusion { return "Mr. Fusion v"+FusionImage.version+" · DE10-Nano" }
        guard let url = source else { return format == .image ? L("Escolhe um ficheiro de imagem") : L("Escolhe uma cópia da MiSTer") }
        return url.lastPathComponent == "content" ? url.deletingLastPathComponent().lastPathComponent : url.lastPathComponent
    }
    var currentLog: String { lanes[filter]?.log ?? log }
    func languageChanged() {
        append(L("Idioma alterado."))
    }
    func switchMode(_ target: StudioMode) {
        guard !busy, !downloading, target != mode else { return }
        let changeRole = mode == .backup || target == .backup || mode == .clone || target == .clone
        if changeRole {
            cancelFusionCheck()
            if scanning { scanInvalidated = true }
            explicitTarget = target != .backup
            readChecks.removeAll()
            cloneSources = []
            cloneCandidates = []
            cloneReview = ""
            cloneSourceID = ""
            cloneTargetID = ""
            if child?.isRunning == true && !refreshing { release() }
            cards.removeAll()
            lanes.removeAll()
            cached = false
            backupURL = nil
            firstScan = true
            error = ""
        }
        checked.removeAll()
        singleID = ""
        filter = ""
        mode = target
        chooseOnlyTarget()
        probeIfNeeded()
        UserDefaults.standard.set(mode.rawValue,forKey:"mode")
        if changeRole && child != nil {
            if target == .backup { append(L("Acesso ao cartão só para leitura.")) }
            refresh()
        }
    }
    func start() {
        guard starting else { return }
        starting = false
        // Previews and model tests never acquire a network client.
        if fusionQuery == nil { fusionQuery = { try await FusionReleaseStatus.fetch() } }
        let dir = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/MiSTer SDCard Studio V3")
        do {
            try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
            let path = dir.appendingPathComponent("MiSTer-\(Int(Date().timeIntervalSince1970)).log")
            try Data().write(to:path,options:.withoutOverwriting)
            logURL = path
        } catch { self.error = error.localizedDescription }
        let center = NSWorkspace.shared.notificationCenter
        for name in [NSWorkspace.didMountNotification,NSWorkspace.didUnmountNotification,NSWorkspace.didRenameVolumeNotification] {
            center.addObserver(self, selector:#selector(changed), name:name,object:nil)
        }
        append(mode == .backup ? L("Acesso ao cartão só para leitura.") : L("Sessão iniciada. A gravação requer confirmação dos destinos."))
        refresh()
        scanTimer = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(for:.seconds(16)) } catch { return }
                if self?.child?.isRunning == true { self?.refresh() }
            }
        }
    }
    @objc private func changed() {
        refreshTask?.cancel()
        refreshTask = Task { [weak self] in
            do { try await Task.sleep(for:.milliseconds(900)) } catch { return }
            self?.refresh()
        }
    }
    func shutdown() {
        stopping = true
        cancelFusionCheck()
        clearNotice?.cancel()
        refreshTask?.cancel()
        scanTimer?.cancel()
        try? pipe?.close()
        pipe = nil
    }
    func switchFormat(_ next: OriginKind) {
        guard mode != .backup, mode != .clone, !busy, !refreshing, !downloading, next != format else { return }
        cancelFusionCheck()
        if format == .image { lastImage = source } else if format == .mister { lastFolder = source }
        release()
        format = next
        source = next == .fusion ? FusionImage.available : next == .image ? lastImage : lastFolder
        checked.removeAll()
        error = ""
        if next == .fusion {
            append("Mr. Fusion v"+FusionImage.version+" · "+L("A instalação termina no primeiro arranque na DE10-Nano."))
            checkFusionRelease()
            return
        }
        append(next == .image ? L("Imagem de disco · Gravação integral sem alterar as partições da imagem.") : L("Cópia MiSTer · Partições e arranque para a DE10-Nano."))
    }
    private func cancelFusionCheck() {
        fusionLookup?.cancel()
        fusionLookup = nil
        checkingFusion = false
        fusionStatus = nil
    }

    // Only source selection and the explicit retry button can start a lookup.
    // It has no link to the download, source approval or device command paths.
    func checkFusionRelease() {
        guard let query = fusionQuery, !stopping, !busy, !downloading, !checkingFusion,
              mode != .backup, mode != .clone, format == .fusion else { return }
        fusionStatus = nil
        checkingFusion = true
        fusionLookup = Task { [weak self] in
            guard !Task.isCancelled else { return }
            let report = try? await query()
            guard let self, !Task.isCancelled else { return }
            self.checkingFusion = false
            self.fusionLookup = nil
            guard self.format == .fusion, self.mode != .backup, self.mode != .clone else { return }
            self.fusionStatus = report ?? FusionReleaseStatus.compare(latest:nil,pinned:nil)
        }
    }

    func obtainFusion() {
        guard mode != .backup, mode != .clone, !busy, !refreshing, !downloading, format == .fusion else { return }
        downloading = true
        error = ""
        release()
        append(L("A descarregar o Mr. Fusion do GitHub · MiSTer-devel"))
        Task {
            defer { downloading = false; probeIfNeeded() }
            do {
                let file = try await FusionImage.download()
                if format == .fusion { source = file }
                append(L("Mr. Fusion descarregado · SHA-256 do ZIP confirmado."))
            } catch {
                self.error = L("Não foi possível obter o Mr. Fusion.")+" "+error.localizedDescription
                append(self.error)
            }
        }
    }
    func chooseSource() {
        guard mode != .backup, mode != .clone, !busy, let next = MasterLocation.choose(current:source,format:format), !busy else { return }
        release()
        source = next
        append(L("Origem")+" · "+masterName)
    }
    func release() {
        guard !busy, !refreshing else { return }
        refreshing = true
        if !send(["op":"release"]) { refreshing = false }
        cached = false
        sourceReview = nil
        filter = ""
        lanes.removeAll()
        chooseOnlyTarget()
    }
    func showLog() {
        if let url = logURL { NSWorkspace.shared.activateFileViewerSelecting([url]) }
    }
    func refresh(manual: Bool = false) {
        guard canScanReaders else { return }
        if manual { manualScan = true }
        if scanning { scanAgain = true; return }
        if child == nil { launch() }
        scanning = send(["op":mode == .clone ? "listClone" : mode == .backup ? "listBackup" : "list"])
        if !scanning && manualScan { manualScan = false }
    }
    func selectable(_ c: SDCard) -> Bool {
        cards.contains(where: { $0.id == c.id }) && lanes[c.id]?.active != true
    }
    func toggle(_ c: SDCard) {
        guard ejection == nil, selectable(c) else { return }
        if checked.contains(c.id) { checked.remove(c.id) }
        else if checked.union(running.map(\.id)).count < 8 { checked.insert(c.id) }
    }
    func dismiss(_ lane: Lane) {
        guard !lane.active, lanes[lane.id]?.active != true, lanes[lane.id]?.batch == lane.batch else { return }
        lanes.removeValue(forKey:lane.id)
        if filter == lane.id { filter = "" }
        if singleID == lane.id && !selectable(lane.card) { singleID = "" }
    }
    var selection: Approval? {
        guard canStart, let url = source else { return nil }
        return Approval(cards:chosen,source:url,mode:mode,format:format,eraseMode:eraseMode,verification:verification)
    }
    func stillCurrent(_ plan: Approval) -> Bool {
        guard verification == plan.verification, eraseMode == plan.eraseMode else { return false }
        if plan.mode == .clone {
            guard let current = cloneSelection else { return false }
            return current.cloneReceipt == plan.cloneReceipt && current.cloneSource?.id == plan.cloneSource?.id &&
                current.cloneSource?.disk == plan.cloneSource?.disk && current.cards.map(\.id) == plan.cards.map(\.id) &&
                current.cards.map(\.disk) == plan.cards.map(\.disk)
        }
        return canStart && format == plan.format && mode == plan.mode && chosen.map(\.id) == plan.cards.map(\.id) && chosen.map(\.disk) == plan.cards.map(\.disk) && source == plan.source
    }
    static func deviceAccessDenied(_ detail: String) -> Bool {
        detail.range(of:#"^\[Errno (?:1|13)\] [^\n]+: '/dev/r?disk[0-9]+'$"#,options:.regularExpression) != nil
    }
    private var singleTargetAvailable: Bool {
        mode == .single && !busy && !scanning && !refreshing && !downloading &&
            chosen.count == 1 && child?.isRunning == true
    }
    var canTestAccess: Bool { singleTargetAvailable }
    var fullFormatPlan: FullFormatPlan? {
        guard singleTargetAvailable, let target = chosen.first else { return nil }
        return FullFormatPlan(target:target,protectedSource:source,eraseMode:eraseMode,verification:verification)
    }
    func stillCurrent(_ plan: FullFormatPlan) -> Bool {
        guard singleTargetAvailable, source == plan.protectedSource, verification == plan.verification,
              eraseMode == plan.eraseMode, let current = chosen.first else { return false }
        let target = plan.target
        return current.id == target.id && current.disk == target.disk && current.reader == target.reader &&
            current.label == target.label && current.capacity == target.capacity && current.bus == target.bus
    }
    func approveFullFormat(_ plan: FullFormatPlan) {
        guard stillCurrent(plan) else { return }
        let target = plan.target
        let key = plan.id.uuidString
        var request: [String:Any] = ["op":"fullFormat","job":key,"language":StudioLanguage.code,
                                     "approved":"APAGAR","items":[["disk":target.disk,"cid":target.id]]]
        request["eraseMode"] = plan.eraseMode.rawValue
        request["verification"] = plan.verification.rawValue
        if let origin = plan.protectedSource { request["protectSource"] = origin.path }
        guard send(request) else { return }
        var lane = Lane(card:target,batch:key,write:true,start:Date(),state:"working")
        lane.fullFormat = true
        lane.eraseMode = plan.eraseMode
        lane.verification = plan.verification
        cached = false
        lane.phase = "A confirmar o destino"
        lane.detail = "A identificar o leitor e o cartão."
        explicitTarget = true
        error = ""
        filter = ""
        lanes[target.id] = lane
        cards.removeAll { $0.id == target.id }
        append(lane.optionSummary+" · "+target.label+" · "+target.capacity+" → MISTER_SD · exFAT",for:target)
        syncActivity()
    }
    func testAccess(automatic: Bool = false) {
        guard canTestAccess, let card = chosen.first else { return }
        let key = UUID().uuidString
        let request: [String:Any] = ["op":automatic ? "probeAccess" : "testAccess","language":StudioLanguage.code,"job":key,
                                     "items":[["cid":card.id,"disk":card.disk]]]
        guard send(request) else { return }
        var lane = Lane(card:card,batch:key,start:Date(),state:"working")
        automaticJob = automatic ? key : nil
        readChecks[card.id] = .checking
        lane.accessTest = true
        lane.phase = "A testar o acesso de leitura"
        lane.detail = "Acesso ao cartão só para leitura."
        if !automatic { error = "" }
        filter = ""
        lanes[card.id] = lane
        cards.removeAll { $0.id == card.id }
        append(lane.phase+" · "+card.label+" · "+card.capacity,for:card)
        syncActivity()
    }
    func verify() {
        guard canVerify else { return }
        if chosen.isEmpty { verifySource(); return }
        guard let plan = selection else { return }
        begin(plan,write:false)
    }
    func verifySource() {
        guard canVerifySource, let url=source else { return }
        let job=UUID().uuidString
        guard send(["op":"validateSource","job":job,"source":url.path,
                    "format":format.rawValue,"language":StudioLanguage.code]) else { return }
        sourceReview=SourceReview(job:job,source:url,format:format,detailKey:masterName)
        cached=false
        filter=""
        error=""
        append(L("A verificar a origem")+" · "+masterName+" · "+L("Sem cartão SD"))
        syncActivity()
    }
    func cancelSourceReview() {
        guard let review=sourceReview, review.active, !review.cancelling else { return }
        if send(["op":"cancelSource","job":review.job]) {
            sourceReview?.cancelling=true
            append(L("Cancelamento solicitado. Aguarda o fim da operação."))
        }
    }
    private func consumeSource(_ message: StudioEvent) {
        guard var review=sourceReview, review.apply(message) else { return }
        let previous=sourceReview?.phaseKey
        sourceReview=review
        let extracting = ExtractionDisplay.technicalOnly(phase:review.phaseKey,state:review.state)
        if extracting {
            let phase=L(review.phaseKey)
            append(phase+(review.detailKey.isEmpty ? "" : " · "+review.detailKey),
                   display:phase,technicalOnly:previous == review.phaseKey)
        } else if previous != review.phaseKey || !review.active {
            append(L(review.phaseKey)+" · "+E(review.detailKey))
        }
        if !review.active {
            cached=review.good
            if review.state == "error" { error=E(review.detailKey) }
            syncActivity()
            if child?.isRunning == true { changed() }
        }
    }
    func approve(_ plan: Approval) {
        guard stillCurrent(plan) else { return }
        if plan.mode == .clone { beginClone(approval:plan) } else { begin(plan,write:true) }
    }
    private func begin(_ plan: Approval,write: Bool) {
        guard plan.mode != .clone, stillCurrent(plan) else { return }
        let key = plan.id.uuidString
        let hold=advancedUsers && write && plan.mode == .single && plan.format == .mister && plan.cards.count==1
        let payload = plan.cards.map { card -> [String:Any] in
            var item:[String:Any]=["cid":card.id,"disk":card.disk,"receipt":write ? (lanes[card.id]?.receipt ?? "") : ""]
            if hold { item["holdForUpdate"]=true }
            return item
        }
        var packet: [String:Any] = ["job":key,"language":StudioLanguage.code,"format":plan.format.rawValue,"source":plan.source.path,"op":write ? "write":"validate","items":payload]
        if write {
            packet["approved"] = "APAGAR"
            packet["eraseMode"] = plan.eraseMode.rawValue
            packet["verification"] = plan.verification.rawValue
        }
        guard send(packet) else { return }
        sourceReview=nil
        error = ""
        for card in plan.cards {
            var l = Lane(card:card,batch:key,write:write,start:Date(),state:"working")
            l.raw = plan.format != .mister
            l.eraseMode = plan.eraseMode
            l.verification = plan.verification
            l.phase = write ? "A confirmar o destino" : "A verificar a origem"
            l.detail = "A identificar o leitor e o cartão."
            lanes[card.id] = l
            if write { checked.remove(card.id) }
            append(l.phase+" · "+card.label+" · "+card.capacity,for:card)
            if write { append(l.optionSummary,for:card) }
        }
        cards.removeAll { card in plan.cards.contains { $0.id == card.id } }
        filter = ""
        syncActivity()
    }
    func chooseBackup() {
        guard canBackup, let card = chosen.first else { return }
        let packed = compressBackup
        guard let url = MasterLocation.backupDestination(card:card,compressed:packed,previous:savedBackup) else { return }
        guard packed == compressBackup, chosen.first == card else {
            error = L("A origem mudou. Volta a selecionar o cartão.")
            return
        }
        beginBackup(card,to:url)
    }
    func beginBackup(_ card: SDCard, to url: URL) {
        guard canBackup, chosen.first == card, url.isFileURL,
              url.lastPathComponent.lowercased().hasSuffix(compressBackup ? ".img.gz" : ".img") else {
            error = L("Confirma o cartão e a extensão do backup.")
            return
        }
        let key = UUID().uuidString
        let packet: [String:Any] = ["op":"backup","job":key,"language":StudioLanguage.code,
                                   "items":[["disk":card.disk,"cid":card.id]],"target":url.path]
        guard send(packet) else { return }
        error = ""
        backupURL = url
        var lane = Lane(card:card,batch:key,write:false,start:Date(),state:"working")
        lane.backup = true
        lane.phase = "A confirmar o cartão de origem"
        lane.detail = "A identificar o leitor e o cartão."
        lanes[card.id] = lane
        cards.removeAll { $0.id == card.id }
        append(L("Backup")+" · "+card.label+" · "+card.capacity+" → "+url.lastPathComponent,for:card)
        syncActivity()
    }
    func showBackup() {
        if let url = savedBackup { NSWorkspace.shared.activateFileViewerSelecting([url]) }
    }
    func useBackup() {
        guard mode == .backup, !busy, !refreshing, let url = savedBackup else { return }
        var files = [url, url.appendingPathExtension("sha256")]
        if url.pathExtension.lowercased() == "gz" {
            files.append(url.deletingPathExtension().appendingPathExtension("sha256"))
        }
        guard files.allSatisfy({ (try? $0.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey])).map{
            $0.isRegularFile == true && $0.isSymbolicLink != true
        } == true }) else {
            error = L("O backup ou a soma SHA-256 já não está disponível.")
            return
        }
        if format == .mister { lastFolder = source }
        switchMode(.single)
        format = .image
        source = url
        lastImage = url
        append(L("Imagem selecionada. Escolhe e confirma um destino para restaurar."))
    }
    func setReadback(_ lane: Lane, enabled: Bool) {
        // Ignore a stale menu, another batch on the same disk, or a request
        // that would restart a readback after the copy has finished.
        guard let current = lanes[lane.id], current.batch == lane.batch,
              current.card == lane.card, current.canAdjustReadback, lane.canAdjustReadback,
              current.readbackEnabled == lane.readbackEnabled,
              current.readbackEnabled != enabled,
              current.readbackStage == lane.readbackStage,
              !enabled || current.readbackStage == "copy" else { return }
        if send(["op":"setReadback","job":current.batch,"cid":current.id,"enabled":enabled]) {
            lanes[lane.id]?.readbackPending = true
        }
    }
    func cancel(_ lane: Lane) {
        guard let current = lanes[lane.id],current.batch==lane.batch,current.active,!current.cancelling else { return }
        if send(["op":"cancel","job":current.batch,"cid":current.id]) {
            lanes[lane.id]?.cancelling = true
            append(L("Cancelamento solicitado. Aguarda o fim da operação."),for:lane.card)
        }
    }
    private func syncActivity() {
        if busy && activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options:[.userInitiated,.idleSystemSleepDisabled],reason:L("Preparar cartões MiSTer"))
        } else if !busy, let token = activity {
            ProcessInfo.processInfo.endActivity(token)
            activity = nil
        }
        NSApp.windows.filter{$0.canBecomeMain && !$0.isSheet}.forEach { $0.standardWindowButton(.closeButton)?.isEnabled = !busy }
    }
    private func append(_ message: String,for card: SDCard? = nil,display: String? = nil,technicalOnly: Bool = false) {
        let tag = card.map { "["+$0.disk+"]  " } ?? ""
        let prefix = Date.now.formatted(date:.omitted,time:.standard)+"   "+tag
        let line = prefix+message+"\n"
        if !technicalOnly {
            let shown=prefix+(display ?? message)+"\n"
            log = String((log+shown).suffix(14500))
            if let id = card?.id, let old = lanes[id]?.log { lanes[id]?.log = String((old+shown).suffix(12500)) }
        }
        guard let path = logURL, let file = try? FileHandle(forWritingTo:path) else { return }
        defer { try? file.close() }
        _ = try? file.seekToEnd()
        try? file.write(contentsOf: Data(line.utf8))
    }
    private func launch() {
        let proc = Process(), input = Pipe(), output = Pipe()
        do {
            guard let url = Bundle.main.url(forResource:"tools",withExtension:"py"),
                  FileManager.default.isExecutableFile(atPath:"/usr/bin/python3") else { throw EngineError.missing }
            let digest = SHA256.hash(data:try Data(contentsOf:url)).map{String(format:"%02x",$0)}.joined()
            guard digest == EngineSeal.sha256 else { throw CocoaError(.fileReadCorruptFile) }
            proc.executableURL = URL(fileURLWithPath:"/usr/bin/python3")
            proc.arguments = ["-I","-B","-u",url.path,"studio",digest]
            proc.standardOutput = output
            proc.standardError = output
            proc.standardInput = input
            try proc.run()
            child = proc
            pipe = input.fileHandleForWriting
            error = ""
        } catch {
            self.error = L("Não foi possível iniciar o motor.")+" "+error.localizedDescription
            append(self.error)
            return
        }
        let handle = output.fileHandleForReading
        Task.detached(priority:.userInitiated) { [weak self] in
            do {
                for try await line in handle.bytes.lines { await self?.consume(line) }
            } catch { try? handle.close() }
            proc.waitUntilExit()
            await self?.lostEngine()
        }
    }
    @discardableResult private func send(_ packet: [String:Any]) -> Bool {
        guard let input = pipe, child?.isRunning == true else { return false }
        do {
            var data = try JSONSerialization.data(withJSONObject:packet)
            data.append(10)
            try input.write(contentsOf:data)
            return true
        } catch { self.error = error.localizedDescription; return false }
    }
    private func lostEngine() {
        child = nil
        pipe = nil
        if stopping { return }
        ejection = nil
        if var review=sourceReview, review.active {
            review.state="error"; review.phaseKey="Operação interrompida"; review.detailKey="O motor parou."
            sourceReview=review
        }
        syncActivity()
        scanning = false
        scanAgain = false
        scanInvalidated = false
        manualScan = false
        refreshing = false
        cached = false
        error = L("O motor parou. Confirma os cartões antes de atualizar a lista.")
        append(error)
        for lane in running { finish(lane,result:"error",detail:error,bytes:0) }
        cards = []
        // A receipt is meaningful only in the helper session that produced it.
        discardDetachedReviews(liveIDs: [])
        automaticJob = nil
        readChecks.removeAll()
        checked = []
        updateCloneCards(sources:[],targets:[])
    }
    private func discardDetachedReviews(liveIDs: Set<String>) {
        // Keep transfer and backup results for the operator. A finished read
        // check or source review must not suppress a new insertion's probe.
        for lane in Array(lanes.values) where !lane.active && !lane.write &&
            !lane.backup && lane.cloneSource == nil && !liveIDs.contains(lane.id) {
            dismiss(lane)
        }
    }
    func updateCards(_ available: [SDCard], successfulScan: Bool = true) {
        let activeDisks = Set(running.map{$0.card.disk})
        let next = available.filter { !activeDisks.contains($0.disk) }.sorted { $0.disk.localizedStandardCompare($1.disk) == .orderedAscending }
        if !ejectNotice.isEmpty && next.contains(where:{ ejectNotice.hasPrefix($0.disk+" · ") }) {
            ejectNotice = ""
        }
        let ids = next.map(\.id)
        let review = Set(running.filter{!$0.write}.map(\.id))
        let retainedChecks=checked.intersection(Set(ids).union(review))
        if checked != retainedChecks { checked = retainedChecks }
        if firstScan || ids != lastCardIDs {
            firstScan=false
            if !busy || !Set(ids).subtracting(lastCardIDs).isEmpty {
                append(next.isEmpty ? L("Nenhum cartão livre.") : next.count == 1 ? L("1 cartão disponível.") : "\(next.count) "+L("cartões disponíveis."))
            }
            lastCardIDs = ids
        }
        if cards != next { cards = next }
        let liveIDs = Set(ids).union(running.map(\.id))
        if readChecks.keys.contains(where:{ !liveIDs.contains($0) }) {
            readChecks = readChecks.filter { liveIDs.contains($0.key) }
        }
        // A successful empty scan ends the previous insertion, including a role-change guard.
        if successfulScan && !busy && next.isEmpty && mode == .single && lanes[singleID]?.fullFormat != true {
            explicitTarget = false
        }
        let pendingFormat = mode == .single && !busy && lanes[singleID]?.fullFormat == true
        if pendingFormat { explicitTarget = true }
        // The same reader may now hold another card. Only an exact post-format
        // identity can carry the selection into a separate, newly approved job.
        if mode == .single, !busy, let completed = lanes[singleID],
           completed.fullFormat, completed.state == "done",
           let mounted = completed.mountedID, !mounted.isEmpty,
           let match = next.first(where:{ $0.id == mounted && $0.disk == completed.card.disk &&
               $0.reader == completed.card.reader && $0.bus == completed.card.bus &&
               $0.capacity == completed.card.capacity && $0.label == "MISTER_SD" }) {
            dismiss(completed)
            explicitTarget = false
            singleID = match.id
            append(L("Cartão montado e selecionado para continuar."), for:match)
            if completed.eraseMode == .full {
                append(L("Escolhe Quick Format para continuar sem repetir a escrita de zeros."), for:match)
            }
        }
        if successfulScan, advancedUsers, mode == .single, !busy, let completed=lanes[singleID],
           completed.write, !completed.fullFormat, !completed.raw, !completed.backup, completed.cloneSource==nil,
           completed.state=="done", let mounted=completed.mountedID,
           let match=next.first(where:{$0.id==mounted && $0.disk==completed.card.disk &&
               $0.reader==completed.card.reader && $0.bus==completed.card.bus && $0.capacity==completed.card.capacity &&
               $0.previewInstallation=="prepared"}) {
            dismiss(completed)
            explicitTarget=true
            singleID=match.id
            preparedUpdateCard=match
            append("Card prepared and mounted for optional Update All.",for:match)
        }
        if successfulScan, let pending=preparedUpdateCard,
           !next.contains(where:{$0.id==pending.id && $0.disk==pending.disk}) { preparedUpdateCard=nil }
        for row in next {
            for l in Array(lanes.values) where l.card.disk == row.disk && l.id != row.id && !l.active {
                dismiss(l)
            }
        }
        discardDetachedReviews(liveIDs:liveIDs)
        if !ids.contains(singleID) && lanes[singleID]?.active != true && lanes[singleID]?.write != true && lanes[singleID]?.backup != true { singleID = "" }
        if mode == .backup && !busy && next.count == 1 && (singleID.isEmpty || lanes[singleID]?.state == "done") {
            singleID = next[0].id
        }
        if successfulScan { chooseOnlyTarget() }
        if !filter.isEmpty && !visible.contains(where:{$0.id==filter}) { filter = "" }
    }
    private func consume(_ line: String) {
        guard !stopping else { return }
        guard let message = try? JSONDecoder().decode(StudioEvent.self,from:Data(line.utf8)) else {
            if !line.isEmpty { append(String(line.prefix(450))) }
            return
        }
        if message.kind.hasPrefix("source") || (message.kind == "rejected" && message.job == sourceReview?.job && reviewingSource) {
            consumeSource(message)
            return
        }
        if message.kind == "ejected" || (message.kind == "rejected" && ejection != nil && message.job == ejection?.job) {
            finishEjection(message)
            return
        }
        switch message.kind {
        case "cards", "scanError", "backupCards", "backupScanError", "cloneCards", "cloneScanError":
            guard scanning else { return }
            scanning = false
            let obsolete = scanInvalidated
            scanInvalidated = false
            defer { if !scanning && manualScan { manualScan = false } }
            // If the user clicked while an automatic scan was in flight, wait
            // for that scan and recheck the exact disk before sending anything.
            if let pending = ejection {
                scanAgain = false
                if !obsolete, message.kind == "cards", message.cards?.contains(where:{
                    $0.id == pending.card.id && $0.disk == pending.card.disk
                }) == true {
                    sendEjection(pending)
                } else {
                    finishEjection(StudioEvent(kind:"rejected",job:pending.job,
                        detail:"Cartão removido ou não elegível. Atualiza a lista."))
                }
                return
            }
            // Uma pesquisa anterior à mudança de modo nunca fornece cartões à outra função.
            if obsolete || message.kind.hasPrefix("backup") != (mode == .backup) || message.kind.hasPrefix("clone") != (mode == .clone) {
                scanAgain = false
                refresh()
                return
            }
            let failed = message.kind == "scanError" || message.kind.hasSuffix("ScanError")
            if !failed, error.hasPrefix(L("Deteção")+" · ") { error = "" }
            if mode == .clone { updateCloneCards(sources:message.sources ?? [],targets:message.cards ?? []) }
            else { updateCards(message.cards ?? [], successfulScan:!failed) }
            if failed { error = L("Deteção")+" · " + E(message.detail ?? L("Falha ao procurar os cartões.")) }
            if scanAgain { scanAgain = false; refresh() }
            else if !failed { probeIfNeeded() }
            return
        case "released":
            refreshing = false
            probeIfNeeded()
            if mode != .backup && mode != .clone { append(L("A origem foi libertada. A próxima operação volta a verificar os ficheiros.")) }
            return
        case "rejected":
            // A delayed refusal for a retired probe must not overwrite the
            // current job's error or unlock a separate pending release.
            if let job = message.job, !job.isEmpty {
                guard running.contains(where: { $0.batch == job }) else { return }
            } else {
                refreshing = false
            }
            error = E(message.detail ?? L("Pedido recusado."))
            append(error)
            for l in running where l.batch == message.job { finish(l,result:"error",detail:error,bytes:0) }
            return
        default: break
        }
        guard let cid = message.cid, var l = lanes[cid], l.active, l.batch == message.job else { return }
        if message.kind == "readback" {
            let previous = l.readbackEnabled
            guard let stage = message.readbackStage, let enabled = message.readback,
                  l.applyReadback(stage,enabled:enabled) else { return }
            lanes[cid] = l
            if previous != enabled {
                let note = l.readbackStopped ? "A releitura foi interrompida. Os dados não foram verificados." :
                    enabled ? "Verificação após a cópia ativada." : "Verificação após a cópia desativada."
                append(L(note),for:l.card)
            }
            return
        }
        if message.kind == "done" { l.completeReadback(message.readback) }
        if message.kind == "accessPending", l.accessTest, automaticJob == l.batch {
            finish(l,result:"pending",detail:"",bytes:0)
            return
        }
        if l.write && message.kind == "progress" && message.phase == "Leitura autorizada" {
            readChecks[cid] = .confirmed
        }
        let changed = message.phase != l.phaseKey
        l.phase = message.phase ?? l.phaseKey
        l.fraction = message.fraction ?? l.fraction
        l.speed = message.speed ?? 0
        l.eta = message.eta
        l.detail = message.detail ?? ""
        l.receipt = message.receipt ?? ""
        if message.kind == "done" && (l.fullFormat || (l.write && !l.raw && !l.backup && l.cloneSource==nil)) { l.mountedID = message.mountedID }
        if !l.accessTest, !l.fullFormat, l.cloneSource == nil, ["Origem verificada","Origem em memória","Imagem verificada","Imagem em memória"].contains(l.phaseKey) || message.kind == "verified" { cached = true }
        if message.kind == "progress" {
            lanes[cid] = l
            if ExtractionDisplay.technicalOnly(phase:l.phaseKey,state:l.state) {
                append(l.phase+(l.detailKey.isEmpty ? "" : " · "+l.detailKey),
                       for:l.card,display:l.phase,technicalOnly:!changed)
            } else if changed { append(l.phase+" · "+l.detail,for:l.card) }
        } else if ["verified","done","error","cancelled"].contains(message.kind) {
            finish(l,result:message.kind,detail:l.detailKey,bytes:message.bytes ?? 0)
        }
    }
    private func finish(_ lane: Lane,result: String,detail: String,bytes: Int64) {
        if scanning { scanInvalidated = true }
        var l = lane
        l.end = Date()
        l.state = result
        l.detail = detail
        l.speed = 0
        l.eta = nil
        l.cancelling = false
        l.readbackPending = false
        if l.accessTest {
            let auto = automaticJob == l.batch
            automaticJob = nil
            readChecks[l.id] = result == "verified" ? .confirmed : result == "pending" ? .pending : .failed
            if auto && (result == "verified" || result == "pending") {
                // Keep the idle panel ready to prepare. Reading 512 bytes is not a completed installation.
                lanes.removeValue(forKey:l.id)
                if !cards.contains(where: { $0.disk == l.card.disk }) { cards.append(l.card) }
                append(result == "verified" ? l.phase+" · "+l.detail : L("O acesso será confirmado antes de gravar."),for:l.card)
                syncActivity()
                if child?.isRunning == true { changed() }
                return
            }
        }
        if l.write { readChecks.removeValue(forKey:l.id) }
        if result == "error" {
            l.phase = "Operação interrompida"
            if Self.deviceAccessDenied(detail) {
                append(detail,for:l.card)
                l.detail = "O macOS bloqueou o acesso direto ao cartão."
            }
            error = l.card.disk + " · " + l.detail
        }
        if l.backup {
            if result == "done" { savedBackup = backupURL }
            backupURL = nil
        }
        if l.cloneSource != nil {
            if result == "verified" { cloneReview = detail }
            else if result != "done" { cloneReview = "" }
            if l.write { cloneTargetID = "" }
        }
        if !l.fullFormat && !l.backup && l.cloneSource == nil && result == "done" && format == .fusion {
            l.detail = L("Ejetado. Insere o cartão na DE10-Nano para terminar a instalação.")+" " + detail
        }
        if result == "done" { l.fraction = 1; NSApp.requestUserAttention(.informationalRequest) }
        lanes[l.id] = l
        append(l.phase+" · "+l.detail,for:l.card)
        if l.write && !l.fullFormat {
            let origin: String
            if let reader = l.cloneSource { origin = L("Clonar")+" · "+reader.label+" · "+reader.disk }
            else { origin = format == .fusion ? masterName : (l.raw ? L("Imagem")+" · " : "MiSTer · ")+masterName }
            let stopped = result == "done" && l.readbackStopped
            let note = stopped ? L("A releitura foi interrompida. Os dados não foram verificados.")+" · " : ""
            history.record(card:l.card,source:origin,result:result,bytes:l.verification == .off ? 0 : bytes,
                           started:l.start ?? Date(),message:note+l.detail+" · "+l.optionSummary,
                           readback:result == "done" ? l.verification != .off : nil)
        } else if !l.write && l.cloneSource == nil && !cards.contains(where:{$0.disk==l.card.disk}) && result == "verified" {
            cards.append(l.card)
            if mode == .multi { checked.insert(l.id) }
        }
        syncActivity()
        if child?.isRunning == true { changed() }
    }
}
