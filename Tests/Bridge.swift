import AppKit
import Foundation

// The simulated app always starts with clean preferences and never changes Studio's defaults.
final class UserDefaults {
    static let standard = UserDefaults()
    private var values: [String: String] = [:]
    func string(forKey key: String) -> String? { values[key] }
    func set(_ value: String, forKey key: String) { values[key] = value }
}

@main @MainActor struct BridgeChecks {
    static func wait(_ value: () -> Bool) async throws {
        for _ in 0..<200 {
            if value() { return }
            try await Task.sleep(for:.milliseconds(30))
        }
        fatalError("Sem resposta do simulador")
    }
    static func checkFrozen(_ model: StudioModel, _ erase: EraseMode, _ verify: VerifyMode) {
        precondition(model.busy && model.eraseMode == erase && model.verification == verify)
        model.eraseMode = erase == .full ? .quick : .full
        model.verification = verify == .full ? .off : .full
        precondition(model.eraseMode == erase && model.verification == verify)
        precondition(model.running.allSatisfy { $0.write && $0.eraseMode == erase && $0.verification == verify })
    }

    static func main() async throws {
        NSApplication.shared.setActivationPolicy(.accessory)
        let bundle = Bundle.main
        guard bundle.bundleURL.lastPathComponent == "Sim.app", let url=bundle.url(forResource:"tools",withExtension:"py"),
              try String(contentsOf:url,encoding:.utf8).hasPrefix("# Respostas sintéticas") else { fatalError("Recurso de testes em falta") }
        let file=FileManager.default.temporaryDirectory.appendingPathComponent("Sim-\(UUID().uuidString).jsonl")
        defer { try? FileManager.default.removeItem(at:file) }
        StudioLanguage.overrideForTests="en"
        let technicalLog=FileManager.default.temporaryDirectory.appendingPathComponent("Sim-log-\(UUID().uuidString).log")
        try Data().write(to:technicalLog,options:.withoutOverwriting)
        defer { try? FileManager.default.removeItem(at:technicalLog) }
        let model=StudioModel(history:HistoryStore(file:file),technicalLogURL:technicalLog)
        precondition(model.eraseMode == .quick && model.verification == .full)
        model.mode = .multi
        model.source = URL(fileURLWithPath:"/dummy",isDirectory:true)
        model.refresh()
        defer { model.shutdown() }
        try await wait{ !model.scanning && model.cards.count==4 }
        for card in model.cards { model.toggle(card) }
        guard model.canStart,model.cards.allSatisfy({$0.disk.hasPrefix("fake")}) else { fatalError("Sem destinos de teste") }
        precondition(model.fullFormatPlan == nil)
        let defaultBatch = model.selection!
        precondition(defaultBatch.eraseMode == .quick && defaultBatch.verification == .full)
        model.eraseMode = .full
        precondition(!model.stillCurrent(defaultBatch))
        model.approve(defaultBatch)
        precondition(!model.busy)
        let beforeData = model.selection!
        precondition(beforeData.eraseMode == .full && beforeData.verification == .full)
        model.verification = .data
        precondition(!model.stillCurrent(beforeData))
        model.approve(beforeData)
        precondition(!model.busy)
        model.eraseMode = .quick
        model.verification = .full
        model.verify()
        precondition(model.running.count==4)
        try await wait{ !model.busy }
        precondition(model.chosen.count==4 && model.lanes.values.allSatisfy{$0.state=="verified"})
        let staleBatch = model.selection!
        model.toggle(staleBatch.cards[0])
        precondition(model.canStart && !model.stillCurrent(staleBatch))
        model.approve(staleBatch)
        precondition(!model.busy)
        model.toggle(staleBatch.cards[0])
        let plan = model.selection!
        model.approve(plan)
        precondition(model.running.count==4)
        checkFrozen(model, .quick, .full)
        try await wait{ !model.busy }
        precondition(model.history.todayDone == 3 && model.history.todayErrors == 1)
        precondition(model.history.todayBytes == 3*8807035218 && model.checked.isEmpty)
        precondition(model.lanes["falso1"]?.state=="error" && model.lanes["falso2"]?.state=="done")
        print("Bridge OK · four simulated cards · four receipts · three successes · one isolated failure")
        let tmp=FileManager.default.temporaryDirectory.appendingPathComponent("Sim-"+UUID().uuidString)
        try FileManager.default.createDirectory(at:tmp,withIntermediateDirectories:true)
        defer { try? FileManager.default.removeItem(at:tmp) }
        let path = tmp.appendingPathComponent("MiSTer.img.gz")
        model.format = .fusion
        model.verification = .off
        model.refresh()
        model.switchMode(.backup)
        try await wait { !model.scanning && !model.refreshing && model.canBackup }
        precondition(model.selection == nil && !model.canStart && model.chosen.count == 1)
        precondition(model.verification == .full)
        model.verification = .off
        model.eraseMode = .full
        precondition(model.verification == .full && model.eraseMode == .quick)
        precondition(model.chosen.first?.id == "read-only-test" && model.fullFormatPlan == nil)
        model.approve(plan)
        model.verify()
        precondition(!model.busy)
        model.beginBackup(model.chosen[0],to:path)
        precondition(model.primary?.backup == true && model.primary?.write == false && model.busy)
        model.switchMode(.single)
        precondition(model.mode == .backup)
        try await wait { !model.busy }
        precondition(model.primary?.state=="done" && model.savedBackup == path)
        precondition(model.history.todayDone == 3 && model.history.todayErrors == 1)
        precondition(model.history.todayBytes == 3*8807035218)
        precondition(model.primary?.phase == "Backup verified" && model.primary?.detail == "Card ejected.")
        model.useBackup()
        precondition(!model.error.isEmpty && model.mode == .backup)
        for suffix in ["",".sha256"] { try Data().write(to:URL(fileURLWithPath:path.path+suffix)) }
        model.useBackup()
        precondition(!model.error.isEmpty && model.mode == .backup)
        try Data().write(to:path.deletingPathExtension().appendingPathExtension("sha256"))
        model.useBackup()
        try await wait { !model.scanning && !model.refreshing && model.mode == .single }
        precondition(model.format == .image && model.source == path)
        precondition(!model.busy && model.selection == nil && model.checked.isEmpty && model.singleID.isEmpty)
        model.singleID = model.cards[0].id
        let before = model.cached
        precondition(model.canTestAccess)
        model.testAccess()
        precondition(model.busy && model.primary?.accessTest == true && !model.canStart)
        try await wait { !model.busy }
        precondition(model.primary?.state == "verified" && model.primary?.phase == "Read access confirmed")
        precondition(model.primary?.receipt == "" && model.cached == before && model.history.todayDone == 3)
        print("Access OK · one device · read test · no write receipt · production counts unchanged")
        let restore = model.selection!
        model.singleID = model.cards[1].id
        precondition(model.canStart && !model.stillCurrent(restore))
        model.approve(restore)
        precondition(!model.busy)
        model.updateCards([model.cards[0]])
        precondition(model.selection == nil)
        print("Backup OK · no erase request · production counters intact · both hashes required · restore requires explicit target")
        model.refresh()
        try await wait { !model.scanning && model.cards.count == 4 }
        model.format = .fusion
        model.source = nil
        model.singleID = "falso0"
        model.cached = true
        precondition(!model.canStart && model.fullFormatPlan != nil)
        let oldFormat = model.fullFormatPlan!
        model.singleID = "falso1"
        model.approveFullFormat(oldFormat)
        precondition(!model.busy && !model.stillCurrent(oldFormat) && model.cached)
        model.singleID = "falso0"
        model.source = URL(fileURLWithPath:"/dummy/disc.img")
        precondition(!model.stillCurrent(oldFormat))
        model.eraseMode = .quick
        model.verification = .full
        let beforeFullFormat = model.fullFormatPlan!
        model.eraseMode = .full
        model.approveFullFormat(beforeFullFormat)
        precondition(!model.busy && !model.stillCurrent(beforeFullFormat))
        let beforeDataFormat = model.fullFormatPlan!
        model.verification = .data
        model.approveFullFormat(beforeDataFormat)
        precondition(!model.busy && !model.stillCurrent(beforeDataFormat))
        let format = model.fullFormatPlan!
        precondition(format.eraseMode == .full && format.verification == .data)
        precondition(format.protectedSource == model.source)
        model.approveFullFormat(format)
        precondition(model.busy && model.primary?.write == true && model.primary?.fullFormat == true)
        checkFrozen(model, .full, .data)
        precondition(model.fullFormatPlan == nil && !model.canTestAccess && !model.cached)
        model.approveFullFormat(format)
        model.switchMode(.multi)
        precondition(model.running.count == 1 && model.mode == .single)
        try await wait { !model.busy }
        precondition(model.primary?.state == "done" && model.primary?.pct == 100)
        precondition(model.primary?.detailKey == "MISTER_SD · exFAT · Sem instalação MiSTer. · Usa Ejetar ou o Finder antes de retirar o cartão.")
        precondition(model.history.todayDone == 3 && model.history.todayErrors == 1 && model.history.todayBytes == 3*8807035218)
        precondition(model.primary?.phase == "Card formatted and mounted")
        let formattedLane = model.primary!
        model.refresh()
        try await wait { !model.scanning && model.singleID == "mounted-same-reader" }
        precondition(model.chosen.count == 1 && model.chosen[0].label == "MISTER_SD")
        try await wait { !model.busy }
        precondition(model.source == format.protectedSource && model.canStart && !model.busy)
        precondition(!model.stillCurrent(format) && model.primary?.receipt == "")
        let mounted = model.chosen[0]
        try await wait { !model.busy && model.readAccess == .pending }
        model.updateCards([])
        precondition(model.readAccess == nil && model.chosen.isEmpty)
        model.updateCards([mounted])
        precondition(model.chosen == [mounted])
        let replacement = SDCard(id:"swapped", disk:"fake0",label:"MISTER_SD",capacity:"128 GB",
                                 bus:"virtual",reader:"Simulador",used:"1 MB",detail:"Apenas simulação")
        model.lanes[formattedLane.id] = formattedLane
        model.singleID = formattedLane.id
        model.updateCards([replacement])
        precondition(model.chosen.isEmpty && !model.canStart)
        print("Full format OK · mounted target confirmed · source preserved · swapped card rejected · no new write")
        model.refresh()
        model.switchMode(.clone)
        try await wait { !model.scanning && !model.refreshing && model.cloneSources.count == 1 }
        precondition(model.cloneSource == nil && model.cloneTargets.isEmpty)
        model.pickCloneSource("read-clone")
        precondition(model.cloneTargets.count == 3)
        model.pickCloneTarget("falso0")
        precondition(model.cloneTarget == nil && !model.canAnalyseClone)
        model.pickCloneTarget("falso1")
        precondition(model.canAnalyseClone && model.cloneSelection == nil && !model.canStart && !model.canBackup && model.fullFormatPlan == nil)
        model.eraseMode = .full
        model.verification = .full
        model.analyseClone()
        try await wait { model.cloneReady }
        let beforeQuickClone = model.cloneSelection!
        model.eraseMode = .quick
        model.approve(beforeQuickClone)
        precondition(!model.busy && !model.stillCurrent(beforeQuickClone))
        if !model.cloneReady { model.analyseClone() }
        try await wait { model.cloneReady }
        let beforeDataClone = model.cloneSelection!
        model.verification = .data
        model.approve(beforeDataClone)
        precondition(!model.busy && !model.stillCurrent(beforeDataClone))
        if !model.cloneReady { model.analyseClone() }
        try await wait { model.cloneReady }
        precondition(!model.cloneSummary.isEmpty && model.history.todayDone == 3)
        let stale = model.cloneSelection!
        model.pickCloneTarget("falso2")
        model.approve(stale)
        precondition(!model.busy && !model.cloneReady && model.cloneSummary.isEmpty)
        model.pickCloneTarget("falso1")
        model.analyseClone()
        try await wait { model.cloneReady }
        let clone = model.cloneSelection!
        precondition(clone.eraseMode == .quick && clone.verification == .data)
        var badReceipt = clone
        badReceipt.cloneReceipt = String(repeating:"0",count:64)
        model.approve(badReceipt)
        precondition(!model.busy && model.stillCurrent(clone))
        model.approve(clone)
        precondition(model.busy && model.cloneLane?.write == true)
        checkFrozen(model, .quick, .data)
        try await wait { !model.busy }
        precondition(model.cloneLane?.state == "done" && model.cloneTargetID.isEmpty && !model.cloneReady)
        precondition(model.history.todayDone == 4 && model.history.todayErrors == 1)
        precondition(model.history.todayBytes == 4*8807035218)
        print("Clone OK · distinct devices · explicit review · stale approval rejected · one verified destination")

        // Skipping readback must not add the written bytes to production verification totals.
        model.switchMode(.single)
        try await wait { !model.scanning && !model.refreshing && model.cards.count == 4 }
        model.source = path
        model.format = .image
        model.singleID = "falso3"
        model.eraseMode = .quick
        model.verification = .off
        model.verify()
        try await wait { !model.busy && model.primary?.state == "verified" }
        let unverified = model.selection!
        precondition(unverified.eraseMode == .quick && unverified.verification == .off)
        model.approve(unverified)
        checkFrozen(model, .quick, .off)
        try await wait { !model.busy }
        precondition(model.primary?.state == "done" && model.primary?.verification == .off)
        precondition(model.history.todayDone == 5 && model.history.todayErrors == 1)
        precondition(model.history.todayBytes == 4*8807035218)
        model.eraseMode = .full
        model.verification = .full
        let last = try String(contentsOf:file,encoding:.utf8).split(separator:"\n").last!
        let entry = try JSONSerialization.jsonObject(with:Data(last.utf8)) as! [String:Any]
        let suffix = " · " + EraseMode.quick.name + " · " + L("Verificação") + " · " + VerifyMode.off.name
        precondition(entry["disk"] as? String == "fake3" && entry["bytes"] as? Int == 0)
        precondition((entry["message"] as? String)?.hasSuffix(suffix) == true)
        print("Write options OK · frozen lanes · stale approvals rejected · skipped readback recorded with zero verified bytes")
        model.updateCards([])
        model.release()
        try await wait { !model.refreshing }
        model.updateCards([])
        let autoCard = SDCard(id:"falso0", disk:"fake0",label:"SD",capacity:"128 GB",bus:"virtual",reader:"Sim",used:"0 MB",detail:"test")
        let needsRights = SDCard(id:"falso1", disk:"fake1",label:"SD",capacity:"128 GB",bus:"virtual",reader:"Sim",used:"0 MB",detail:"test")
        model.updateCards([autoCard])
        model.probeIfNeeded()
        precondition(model.readAccess == .checking && model.busy && !model.canStart)
        try await wait { !model.busy }
        precondition(model.readAccess == .confirmed && model.primary?.state == "idle" && model.primary?.receipt == "")
        precondition(model.chosen == [autoCard] && !model.cached)
        model.updateCards([autoCard])
        model.probeIfNeeded()
        precondition(!model.busy && model.readAccess == .confirmed)
        model.updateCards([])
        precondition(model.readAccess == nil && model.chosen.isEmpty)
        model.updateCards([needsRights])
        model.probeIfNeeded()
        try await wait { !model.busy }
        precondition(model.readAccess == .pending && model.canStart && model.chosen == [needsRights])
        model.probeIfNeeded()
        precondition(!model.busy && model.readAccess == .pending)
        model.updateCards([])
        model.updateCards([autoCard,needsRights])
        model.probeIfNeeded()
        precondition(!model.busy && model.chosen.isEmpty)
        model.chooseDestination(autoCard.id)
        try await wait { !model.busy }
        precondition(model.readAccess == .confirmed && model.primary?.receipt == "")
        precondition(model.history.todayDone == 5 && model.history.todayErrors == 1)
        model.switchMode(.multi)
        model.format = .mister
        model.source = URL(fileURLWithPath:"/live-test",isDirectory:true)
        model.eraseMode = .quick
        model.verification = .full
        model.updateCards([autoCard,needsRights])
        model.toggle(autoCard)
        model.toggle(needsRights)
        let oldBytes = model.history.todayBytes
        model.approve(model.selection!)
        try await wait { model.running.count == 2 && model.running.allSatisfy { $0.canAdjustReadback } }
        let selected = model.lanes[autoCard.id]!
        var priorAction = selected
        priorAction.batch = "priorAction"
        model.setReadback(priorAction,enabled:false)
        precondition(!model.lanes[autoCard.id]!.readbackPending)
        model.setReadback(selected,enabled:false)
        model.setReadback(selected,enabled:false)
        precondition(model.lanes[autoCard.id]!.readbackPending)
        try await wait { model.lanes[autoCard.id]?.readbackEnabled == false }
        precondition(model.lanes[needsRights.id]!.readbackEnabled && model.lanes[needsRights.id]!.canAdjustReadback)
        precondition(model.verification == .full && model.lanes[autoCard.id]!.verification == .full)
        model.setReadback(model.lanes[autoCard.id]!,enabled:true)
        try await wait { model.running.count == 2 && model.running.allSatisfy { $0.readbackStage == "verify" } }
        model.setReadback(selected,enabled:false)
        precondition(!model.lanes[autoCard.id]!.readbackPending)
        model.setReadback(model.lanes[autoCard.id]!,enabled:false)
        try await wait { !model.busy }
        precondition(model.lanes[autoCard.id]?.verification == .off && model.lanes[autoCard.id]?.readbackStopped == true)
        precondition(model.lanes[needsRights.id]?.verification == .full && model.lanes[needsRights.id]?.readbackStopped == false)
        precondition(model.history.todayBytes == oldBytes+12345 && model.history.todayErrors == 1)
        let reloaded = HistoryStore(file:file)
        let export = String(decoding:reloaded.exportData(),as:UTF8.self)
        precondition(export.contains("Data not verified") && export.contains("Readback stopped.") && export.contains("12345"))
        precondition(reloaded.todayBytes == oldBytes+12345)
        print("Live readback OK · two concurrent cards · skip, re-enable and stop · stale action rejected · CSV and verified bytes checked")
        let beforeEject = model.history.todayBytes
        model.refresh()
        try await wait { !model.busy && !model.scanning && model.cards.count == 4 }
        let retained = model.cards.first { $0.disk == "fake1" }!
        let refused = model.cards.first { $0.disk == "fake3" }!
        let removable = model.cards.first { $0.disk == "fake2" }!
        model.checked = [retained.id,refused.id,removable.id]
        model.eject(retained)
        model.eject(removable)
        precondition(model.busy && !model.canStart && model.isEjecting(retained) && !model.canScanReaders)
        try await wait { !model.busy && !model.scanning }
        precondition(model.error.contains("busy") && model.ejectNotice.isEmpty && model.cards.count == 4)
        model.eject(refused)
        try await wait { !model.busy && !model.scanning }
        precondition(model.error.contains("fake3") && model.checked.contains(refused.id))
        model.switchMode(.single)
        try await wait { !model.busy && !model.scanning && !model.refreshing }
        model.chooseDestination(removable.id)
        try await wait { !model.busy && !model.scanning && model.readAccess == .confirmed }
        precondition(!model.canEject(retained) && model.canEject(removable))
        let priorCache = model.cached
        model.refresh()
        precondition(model.scanning)
        model.eject(removable)
        precondition(model.busy && !model.canStart && model.fullFormatPlan == nil && !model.canTestAccess)
        try await wait { !model.busy && !model.scanning && model.cards.count == 3 }
        precondition(model.singleID.isEmpty && !model.canEject(removable) && model.readAccess == nil)
        precondition(model.ejectNotice.contains("fake2") && model.history.todayBytes == beforeEject)
        precondition(model.history.todayDone == 7 && model.history.todayErrors == 1 && model.cached == priorCache)
        print("Eject OK · single and multi · stale replies, double click, refusal, success, history and source")
        print("Auto access OK · read-only · one check per insertion · deferred permission · no automatic writes")
        model.switchMode(.multi)
        model.source = URL(fileURLWithPath:"/scan-race")
        model.toggle(retained)
        model.verify()
        precondition(model.busy)
        model.refresh()
        precondition(model.scanning)
        try await wait { !model.busy && !model.scanning }
        precondition(model.error.isEmpty && model.chosen == [retained])
        precondition(model.lanes[retained.id]?.receipt == "fake")
        model.updateCards([])
        precondition(model.lanes[retained.id] == nil && model.checked.isEmpty)
        model.updateCards([retained])
        model.switchMode(.single)
        model.chooseDestination(retained.id)
        try await wait { !model.busy && model.readAccess == .pending }
        precondition(model.primary?.state == "idle" && model.primary?.receipt == "")
        print("Discovery OK · stale scan and refusal ignored · fresh probe after removal")
        model.source = URL(fileURLWithPath:"/missing-readback")
        model.approve(model.selection!)
        try await wait { !model.busy }
        precondition(model.primary?.state == "done" && model.primary?.verification == .off)
        precondition(model.history.todayBytes == beforeEject)
        print("Completion OK · missing readback receipt cannot add verified bytes")
        model.switchMode(.multi)
        try await wait { !model.busy && !model.scanning && !model.refreshing }
        model.updateCards([])
        model.source=URL(fileURLWithPath:"/no-card.tar.gz")
        let sourceHistory=model.history.todayBytes
        precondition(model.canVerify && model.canVerifySource && !model.canStart)
        model.verify()
        precondition(model.reviewingSource && model.running.isEmpty && !model.canStart)
        try await wait { !model.reviewingSource }
        precondition(model.sourceReview?.good == true && model.sourceReview?.pct == 100 && model.cached)
        precondition(model.history.todayBytes == sourceHistory)
        precondition(!model.log.contains("partition-layout.txt") && model.log.contains(L("A extrair a cópia")))
        let rawLog=try String(contentsOf:technicalLog,encoding:.utf8)
        precondition(rawLog.contains("partition-layout.txt"))
        precondition(!rawLog.contains("Stale extraction filename"))
        print("Technical log OK · filename retained on disk · visible journal hides routine extraction names")
        print("Source-only OK · no card selected · decrunch phases · no device receipt or production count")
    }
}
