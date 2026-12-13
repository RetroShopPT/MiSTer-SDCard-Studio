import Foundation

// Compile as a separate executable. Never include this file in the app target.
// swiftc -parse-as-library Card.swift Master.swift History.swift Seal.swift Model.swift Fusion.swift Tests/ModelChecks.swift -o /tmp/model-checks
//
// The model uses unqualified UserDefaults. Give this test module its own in-memory
// implementation, so that exercising a mode change cannot alter the user's settings.
final class UserDefaults {
    static let standard = UserDefaults()
    private var strings: [String: String] = [:]
    func string(forKey key: String) -> String? { strings[key] }
    func set(_ value: String, forKey key: String) { strings[key] = value }
}

@main
@MainActor
struct ModelChecks {
    private static var count = 0
    private static func check(_ passed: Bool, _ detail: String) {
        precondition(passed, detail)
        count += 1
    }

    private static func card(_ number: Int, replacement: Bool = false) -> SDCard {
        // Deliberately identical human-readable labels, readers and capacities.
        SDCard(id: (replacement ? "replacement-" : "original-") + String(number),
               disk: "disk" + String(number), label: "SDXC", capacity: "128 GB",
               bus: "USB", reader: "USB Card Reader", used: "0 MB", detail: "exFAT")
    }

    private static func checkFusionReleases() throws {
        typealias Status = FusionReleaseStatus
        typealias Release = Status.Release
        let raw = """
        {"tag_name":"v2.10","draft":false,"prerelease":false,"assets":[{
        "name":"mr-fusion-v2.10.img.zip","id":254490209,"digest":null,"state":"uploaded",
        "browser_download_url":"https://github.com/MiSTer-devel/mr-fusion/releases/download/v2.10/mr-fusion-v2.10.img.zip",
        "size":105940094,"updated_at":"2025-05-14T06:10:35Z"}]}
        """
        func decode(_ text:String) throws -> Release {
            try JSONDecoder().decode(Release.self, from:Data(text.utf8))
        }
        let original = try decode(raw)
        func report(_ before:String, _ after:String) throws -> Status {
            let release = try decode(raw.replacingOccurrences(of:before,with:after))
            return Status.compare(latest:release,pinned:original)
        }
        func archive(_ before:String, _ after:String) throws -> Status.Archive {
            let pinned = try decode(raw.replacingOccurrences(of:before,with:after))
            return Status.compare(latest:original,pinned:pinned).archive
        }
        let initial = Status.compare(latest:original,pinned:original)
        check(initial.latestKnown && initial.newerTag == nil && initial.archive == .unchanged, "Original asset with null digest")
        check(initial.isLatest, "Show latest badge for confirmed release")
        check(try !report("v2.10","v2.11").isLatest, "Hide badge for upgrade")
        check(!Status.compare(latest:nil,pinned:original).isLatest, "No badge without latest release")
        check(!Status.compare(latest:original,pinned:nil).isLatest, "No badge without asset information")
        let replacement = try decode(raw.replacingOccurrences(of:"254490209",with:"254490210"))
        check(!Status.compare(latest:original,pinned:replacement).isLatest, "No badge after republishing")
        check(try archive("null", "\"sha256:\(FusionImage.archiveSHA)\"") == .unchanged,"Matching digest")
        check(try archive("null", "\"sha256:bad\"") == .republished, "Digest changed")
        check(try archive("254490209","254490210") == .republished, "Same name and size, different asset ID")
        check(try archive("105940094","105940090") == .republished, "Resized asset")
        check(try archive("06:10:35","06:10:36") == .republished, "Timestamp changed")
        check(try archive("uploaded","starter") == .missing, "Upload incomplete")
        check(try archive("github.com","example.com") == .missing, "Unexpected download host")
        check(try archive("mr-fusion-v2.10.img.zip","other.img.zip") == .missing, "Missing approved ZIP")
        check(try report("v2.10","v2.11").newerTag == "v2.11", "Version increase")
        check(try report("v2.10","v2.10.1").newerTag == "v2.10.1", "Patch release")
        check(try report("v2.10","v3.0").newerTag == "v3.0","Major release")
        check(try report("v2.10","v2.9").newerTag == nil, "Numeric comparison")
        check(try !report("v2.10","v2.10.0-rc.1").latestKnown,"Unexpected tag")
        let beta = try decode(raw.replacingOccurrences(of:"v2.10",with:"v3.0").replacingOccurrences(of:"false",with:"true"))
        check(Status.compare(latest:beta,pinned:original).newerTag == nil,"Draft or prerelease")
        check((try? decode("{}")) == nil, "Invalid API response")
        check(Status.compare(latest:nil,pinned:nil).archive == .unknown, "Offline cannot report current")
        check(Status.compare(latest:original,pinned:nil,removed:true).archive == .missing, "404 status")
        let fresh = try decode(raw.replacingOccurrences(of:"v2.10",with:"v2.11"))
        let replaced = try decode(raw.replacingOccurrences(of:"254490209",with:"254490211"))
        let both = Status.compare(latest:fresh,pinned:replaced)
        check(both.newerTag == "v2.11" && both.archive == .republished,"Upgrade and replacement can coexist")
        check(Status.compare(latest:fresh,pinned:nil).newerTag == "v2.11","Keep news if second lookup fails")
        check(FusionImage.origin.absoluteString == original.assets[0].browser_download_url,"Pin unchanged")
    }

    // Hold responses until after a mode change to exercise cancellation without a network.
    private static func checkFusionLifecycle() async throws {
        typealias Status = FusionReleaseStatus
        let latest = Status(newerTag:nil,archive:.unchanged,latestKnown:true)
        var pending: [CheckedContinuation<Status, Error>] = []
        var calls = 0
        let model = StudioModel(history:HistoryStore(), fusionQuery:{
            calls += 1
            return try await withCheckedThrowingContinuation { pending.append($0) }
        })
        func wait(_ ready: () -> Bool) async throws {
            for _ in 0..<200 {
                if ready() { return }
                try await Task.sleep(for:.milliseconds(5))
            }
            fatalError("Timed out waiting for the simulated release query")
        }
        model.checkFusionRelease()
        check(!model.checkingFusion && calls == 0, "No unrelated lookup")
        model.switchFormat(.fusion)
        let source = model.source
        model.checkFusionRelease()
        try await wait { pending.count == 1 }
        check(calls == 1 && model.checkingFusion, "One request per selection")
        pending.removeFirst().resume(returning:latest)
        try await wait { !model.checkingFusion }
        check(model.fusionStatus == latest && model.source == source, "Advisory result only")
        model.switchMode(.backup)
        model.checkFusionRelease()
        check(!model.checkingFusion && model.fusionStatus == nil, "Backup clears the badge")
        model.switchMode(.single)
        check(model.fusionStatus == nil && !model.checkingFusion && calls == 1, "No stale result on return")
        model.checkFusionRelease()
        try await wait { pending.count == 1 }
        pending.removeFirst().resume(returning:latest)
        try await wait { !model.checkingFusion }
        model.checkFusionRelease()
        check(model.fusionStatus == nil && model.checkingFusion, "Retry clears the previous result immediately")
        try await wait { pending.count == 1 }
        model.switchMode(.clone)
        model.checkFusionRelease()
        check(model.fusionStatus == nil && !model.checkingFusion, "Clone cancels lookup")
        model.switchMode(.single)
        model.checkFusionRelease()
        try await wait { pending.count == 2 }
        pending.removeFirst().resume(returning:latest)
        try await Task.sleep(for:.milliseconds(20))
        check(model.checkingFusion && model.fusionStatus == nil, "Ignore a late reply during a fresh lookup")
        pending.removeFirst().resume(throwing:URLError(.notConnectedToInternet))
        try await wait { !model.checkingFusion }
        check(model.fusionStatus?.archive == .unknown && model.fusionStatus?.isLatest == false, "Offline hides green badge")
        check(model.source == source && calls == 4 && !model.busy, "No implicit download or write")
        model.checkFusionRelease()
        try await wait { pending.count == 1 }
        model.switchFormat(.image)
        pending.removeFirst().resume(returning:latest)
        try await Task.sleep(for:.milliseconds(20))
        check(!model.checkingFusion && model.fusionStatus == nil && model.format == .image, "Ignore late status on another source")
        model.shutdown()
    }

    static func main() async throws {
        try checkFusionReleases()
        try await checkFusionLifecycle()
        // No start(), refresh(), approve() or verify(). All events are simulated in memory.
        check(StudioModel.deviceAccessDenied("[Errno 1] Operation not permitted: '/dev/rdisk8'"),"Raw SD access denied")
        check(StudioModel.deviceAccessDenied("[Errno 13] Permission denied: '/dev/disk17'"),"SD access denied")
        check(!StudioModel.deviceAccessDenied("[Errno 1] Operation not permitted: '/tmp/backup'"),"Unrelated file")
        check(!StudioModel.deviceAccessDenied("[Errno 5] Input/output error: '/dev/rdisk8'"),"I/O failure")
        let model = StudioModel()
        let a = card(2), b = card(10), next = card(2, replacement: true)
        var sourceCheck = SourceReview(job:"source-job",source:URL(fileURLWithPath:"/demo/source.tar.gz"),format:.mister)
        check(!sourceCheck.apply(StudioEvent(kind:"sourceProgress",job:"stale",phase:"A extrair a cópia")),"Ignore stale source progress")
        check(!sourceCheck.apply(StudioEvent(kind:"sourceProgress",job:"source-job",cid:a.id,phase:"A extrair a cópia")),"Reject device events on source-only job")
        check(sourceCheck.apply(StudioEvent(kind:"sourceProgress",job:"source-job",phase:"A extrair a cópia",fraction:0.31)) && sourceCheck.decrunching && sourceCheck.pct==31,"Source-only TAR.GZ decrunch uses real progress")
        sourceCheck.detailKey="partition-layout.txt"
        check(sourceCheck.displayDetail.isEmpty && sourceCheck.detailKey=="partition-layout.txt","Keep extraction filename only in raw detail")
        sourceCheck.phaseKey="A verificar os ficheiros"
        check(sourceCheck.displayDetail=="partition-layout.txt","Do not suppress other phases")
        sourceCheck.phaseKey="A extrair a cópia"
        check(sourceCheck.apply(StudioEvent(kind:"sourceProgress",job:"source-job",phase:"A verificar os ficheiros",fraction:0.65)) && sourceCheck.detailKey.isEmpty,"No stale filename when extraction ends")
        sourceCheck.phaseKey="A extrair a cópia"
        model.sourceReview=sourceCheck
        check(model.busy && !model.canScanReaders && !model.canStart && !model.canVerifySource,"Source-only verification blocks device activity")
        sourceCheck.cancelling=true
        check(!sourceCheck.decrunching,"Source-only cancel stops animation")
        check(sourceCheck.apply(StudioEvent(kind:"sourceCancelled",job:"source-job")) && !sourceCheck.active && !sourceCheck.good,"Source-only cancel never creates a verified state")
        check(!sourceCheck.apply(StudioEvent(kind:"sourceVerified",job:"source-job")),"Ignore success after source cancellation")
        model.sourceReview=nil
        var crunch = Lane(card:a,write:true,state:"working")
        crunch.phase = "A extrair a cópia"
        check(crunch.decrunching,"TAR.GZ/ZIP extraction activates decrunch")
        crunch.detailKey="partition-layout.txt"
        check(crunch.displayDetail.isEmpty && crunch.detailKey=="partition-layout.txt","Hide routine file name in card progress")
        crunch.state="error"
        check(crunch.displayDetail=="partition-layout.txt","Keep error details visible")
        crunch.state="working"
        crunch.phase = "A descomprimir a imagem"
        check(crunch.decrunching,"Compressed image activates decrunch")
        crunch.cancelling = true
        check(!crunch.decrunching,"Cancel stops decrunch")
        crunch.cancelling = false
        for phase in ["A validar o arquivo","A analisar a origem","Origem verificada","Origem em memória","Imagem verificada","A gravar a imagem","A copiar a MiSTer","A verificar o cartão"] {
            crunch.phase=phase
            check(!crunch.decrunching,"No decrunch during "+phase)
        }
        crunch.phase = "A extrair a cópia"
        for state in ["idle","done","error","cancelled","verified"] {
            crunch.state=state
            check(!crunch.decrunching,"No decrunch in "+state)
        }
        crunch.state="working"
        crunch.backup=true
        check(!crunch.decrunching,"No decrunch in backup")
        crunch.backup=false
        crunch.fullFormat=true
        check(!crunch.decrunching,"No decrunch in format")
        crunch.fullFormat=false
        crunch.accessTest=true
        check(!crunch.decrunching,"No decrunch during access test")
        crunch.accessTest=false
        crunch.cloneSource=b
        check(!crunch.decrunching,"No decrunch in clone")
        model.source = URL(fileURLWithPath: "/demo/MiSTer-Production/content", isDirectory: true)
        check(model.masterName == "MiSTer-Production", "Use the parent name for content")
        check(model.mode == .single && !model.busy, "Default to a single card")
        check(model.canScanReaders,"Find an inserted card while idle")
        model.lanes[a.id] = Lane(card:a,batch:"stable-header",write:true,state:"working")
        check(!model.canScanReaders,"Do not poll during a single-card transfer")
        model.lanes.removeValue(forKey:a.id)
        check(model.canScanReaders,"Resume discovery after a single-card transfer")
        model.updateCards([a])
        check(model.primary?.id == a.id && model.chosen == [a], "Offer the only available card")
        check(!model.canStart && model.selection == nil, "No preparation without a live engine")
        model.updateCards([b, a])
        check(model.cards == [a, b] && model.chosen == [a], "Sort numeric disk identifiers and preserve the choice")
        var previousRead = Lane(card:a,batch:"manual-read",state:"verified")
        previousRead.accessTest = true
        model.lanes[a.id] = previousRead
        model.chooseDestination(b.id)
        model.updateCards([b])
        check(model.chosen == [b] && model.lanes[a.id] == nil, "Clear detached read checks even if a second card was selected")
        model.updateCards([a,b])
        model.chooseDestination(a.id)
        check(model.primary?.state == "idle" && model.readAccess == nil, "A reinserted card needs a fresh probe")
        var reviewOld = Lane(card:a,batch:"old-review",state:"verified")
        reviewOld.receipt = "old-engine-receipt"
        model.lanes[a.id] = reviewOld
        model.filter = a.id
        model.updateCards([a,b])
        check(model.primary?.receipt == reviewOld.receipt, "Keep an uninterrupted review")
        model.updateCards([b])
        check(model.lanes[a.id] == nil && model.filter.isEmpty, "Remove a detached card's review and filter")
        model.updateCards([a,b])
        model.chooseDestination(a.id)
        check(model.primary?.state == "idle" && model.primary?.receipt == "", "Same-ID reinsertion does not reuse a source receipt")
        model.filter = a.id
        model.switchMode(.multi)
        check(model.mode == .multi && model.filter.isEmpty, "Reset log filtering on mode change")
        check(model.singleID.isEmpty && model.checked.isEmpty && model.chosen.isEmpty, "Never infer multi-card consent")
        check(StudioModel().mode == .single, "V3 always starts in Single Card")
        model.toggle(b)
        model.toggle(a)
        check(model.chosen == [a, b], "Return checked destinations in display order")
        model.updateCards([b, next])
        check(model.chosen == [b] && !model.checked.contains(a.id), "Replacement media must not inherit selection")
        model.toggle(a)
        check(model.chosen == [b], "Ignore toggles for detached cards")
        model.switchMode(.single)
        check(model.primary == nil && model.checked.isEmpty, "Multiple devices require explicit single selection")
        model.updateCards([a])
        check(model.chosen == [a], "Select the single available destination after a refresh")
        model.switchMode(.multi)

        let all = (2...10).map { card($0) }
        model.updateCards(Array(all.reversed()))
        for device in all { model.toggle(device) }
        check(model.chosen == Array(all.prefix(8)), "Maximum of eight selected cards")
        model.toggle(a)
        model.toggle(b)
        check(model.chosen.count == 8 && !model.checked.contains(a.id) && model.checked.contains(b.id), "Reuse a free slot")

        // Read-only verification keeps its checkbox. That card must count only once.
        model.checked = [a.id]
        let review = Lane(card: a, batch: "review", write: false, state: "working")
        model.lanes[a.id] = review
        check(model.canScanReaders,"Keep discovering other readers during a multi-card job")
        model.updateCards(all)
        check(model.checked.contains(a.id) && !model.selectable(a), "A verifying card is not an available target")
        for device in all.dropFirst() { model.toggle(device) }
        check(model.running.count == 1 && model.chosen.count == 7, "Do not count a checked review twice")
        check(!model.checked.contains(b.id), "Enforce the shared eight-card limit while checking")

        // A scan may contain the old BSD identifier with a new media identity.
        var active = Lane(card: a, batch: "first", write: true, state: "working")
        active.log = "active"
        model.lanes[a.id] = active
        model.checked = [b.id]
        model.filter = a.id
        model.log = "session"
        model.updateCards([next, b])
        check(model.cards == [b] && model.chosen == [b], "Exclude busy disks even when their media identity changes")
        check(model.visible.map(\.id) == [a.id, b.id], "Keep one panel per disk in numeric order")
        check(model.currentLog == "active", "Preserve the active log during scans")
        model.switchMode(.single)
        check(model.mode == .multi && model.checked == [b.id], "Mode changes are blocked during preparation")
        model.toggle(next)
        check(!model.checked.contains(next.id), "The new medium is unavailable until the old job ends")
        model.dismiss(active)
        let obsolete = Lane(card: a, batch: "previous", write: true, state: "done")
        model.dismiss(obsolete)
        check(model.running.first?.batch == "first", "Stale panel actions cannot dismiss a current job")

        let other = Lane(card: b, batch: "second", write: true, state: "working")
        model.lanes[b.id] = other
        model.checked.removeAll()
        model.lanes[a.id]?.state = "done"
        model.updateCards([])
        check(model.visible.map(\.id) == [a.id, b.id], "Keep the completed result until the reader is reused")
        model.updateCards([next, b])
        check(model.lanes[a.id] == nil && model.visible.map(\.id) == [next.id, b.id], "Reuse only the completed panel")
        check(model.filter.isEmpty && model.currentLog == model.log && model.currentLog.contains("session"), "Clear stale log filters")
        check(model.chosen.isEmpty && model.running.first?.batch == "second", "Hot swap cannot start another job")
        model.toggle(next)
        check(model.chosen == [next] && model.running.count == 1, "Allow an explicit new choice while another card runs")
        model.updateCards([])
        check(model.chosen.isEmpty && model.checked.isEmpty, "Clear choices on removal")

        var lane = Lane(card: a, state: "working")
        for (progress, step) in [(-1.0, 0), (0.01, 1), (0.11, 2), (0.49, 3), (0.51, 4), (0.79, 5), (0.98, 6)] {
            lane.fraction = progress
            check(lane.step == step && (0...99).contains(lane.pct), "Progress stage \(step)")
        }
        var live = Lane(card:a,batch:"write#1",write:true,state:"working")
        live.verification = .off
        live.fraction = 0.92
        check(!live.canAdjustReadback && !live.readbackEnabled, "No control before the engine starts copying")
        check(!live.applyReadback("format",enabled:true),"Reject a formatting-stage toggle")
        check(live.applyReadback("copy",enabled:false) && live.canAdjustReadback && live.step == 4,"Enable even after starting with Off")
        live.readbackPending = true
        check(!live.canAdjustReadback, "Wait for acknowledgement before another command")
        check(live.applyReadback("copy",enabled:true) && live.verification == .off && live.readbackEnabled,"Live settings leave initial approval intact")
        var enabledLater = live
        enabledLater.completeReadback(true)
        check(enabledLater.verification == .data && !enabledLater.canAdjustReadback,"Opt-in verifies written data only")
        var missingReceipt = live
        missingReceipt.completeReadback(nil)
        check(missingReceipt.verification == .off && !missingReceipt.readbackEnabled,"Never count an incomplete receipt")
        var noReceipt = Lane(card:a,write:true,state:"working")
        noReceipt.completeReadback(nil)
        check(noReceipt.verification == .off && !noReceipt.readbackEnabled,"No live events and no final receipt cannot verify a transfer")
        check(live.applyReadback("verify",enabled:true) && live.canAdjustReadback && live.step == 5,"Allow stopping only the post-copy pass")
        check(!live.applyReadback("copy",enabled:false),"No return to copy from verification")
        check(live.applyReadback("closed",enabled:false) && live.readbackStopped && !live.canAdjustReadback,"Interrupted verification is terminal")
        check(!live.applyReadback("verify",enabled:true),"Late events cannot reopen readback")
        live.completeReadback(false)
        check(live.verification == .off && live.step == 6,"Only cleanup remains after skip")
        for flag in [0,1,2,3,4] {
            var blocked = Lane(card:a,write:true,state:"working")
            if flag == 0 { blocked.backup = true }
            if flag == 1 { blocked.fullFormat = true }
            if flag == 2 { blocked.write = false }
            if flag == 3 { blocked.accessTest = true }
            if flag == 4 { blocked.cancelling = true }
            blocked.readbackStage = "copy"
            check(!blocked.canAdjustReadback,"Never offer readback controls on protected phases")
        }
        var formatLane = Lane(card:a,write:true,state:"working")
        formatLane.fullFormat = true
        for (progress, stage) in [(0.11,0),(0.12,1),(0.63,2),(0.93,3),(0.96,4),(0.995,5)] {
            formatLane.fraction = progress
            check(formatLane.step == stage, "Standalone format stage at "+String(progress))
        }
        check(model.fullFormatPlan == nil, "No format without an active engine")
        lane.fraction = 1
        check(lane.pct == 99, "Reserve 100% for confirmed completion")
        lane.state = "done"
        check(lane.pct == 100 && lane.good && !lane.active, "Only a confirmed result is complete")
        let data = Data(#"{"kind":"done","job":"X","cid":"C","bytes":8807035218,"fraction":1}"#.utf8)
        let event = try JSONDecoder().decode(StudioEvent.self, from: data)
        check(event.job == "X" && event.cid == "C" && event.bytes == 8_807_035_218, "Decode 64-bit completion totals")
        check(StudioLanguage.resolve("auto",["zz-ZZ","fr-FR"]) == "fr","macOS fallback order")
        check(StudioLanguage.resolve("auto",["pt-PT"]) == "pt","Portuguese macOS")
        check(StudioLanguage.resolve("auto",["zh-CN"]) == "en","Unsupported system language")
        check(StudioLanguage.supported.count == 14 && Set(StudioLanguage.supported).count == 14, "Unique languages")
        check(StudioLanguage.names.count == StudioLanguage.supported.count, "Menu labels")
        check(StudioLanguage.resolve("auto",["it-IT","fr-FR"]) == "it", "Prefer Italian")
        check(StudioLanguage.resolve("auto",["no-NO"]) == "nb", "Bokmål (website)")
        check(StudioLanguage.resolve("auto",["nb_NO"]) == "nb", "Bokmål (macOS)")
        check(StudioLanguage.resolve("auto",["de-CH"]) == "de", "Regional German")
        check(StudioLanguage.resolve("fr",["de-CH"]) == "fr", "Manual overrides system")
        check(StudioLanguage.resolve("auto",["fil-PH","es-AR"]) == "es", "Filipino is not Finnish")
        check(StudioLanguage.resolve("auto",["ko-KR"]) == "ko", "Korean")
        check(StudioLanguage.resolve("auto",["ja-JP"]) == "ja", "Japanese")
        for language in StudioLanguage.supported {
            StudioLanguage.overrideForTests = language
            check(StudioLanguage.resolve(language, ["en"]) == language, "Preference "+language)
            check(StudioLanguage.resolve("auto", [language]) == language, "System "+language)
            check(StudioMode.clone.name == L("Clonar e expandir"), "Clone & Expand mode "+language)
            if language == "en" { check(StudioMode.clone.name == "Clone & Expand", "English title") }
            let actions = ["Apagar e instalar","Apagar e clonar","Apagar e formatar"].map { L($0) }
            check(Set(actions).count == 3 && actions.allSatisfy { !$0.isEmpty }, "Distinct warnings "+language)
            check(Set(StudioMode.allCases.map { $0.name }).count == 4, "Distinct modes "+language)
            check(E("12 de 22 ficheiros · 8,8 GB de 12 GB").contains("8" + StudioLanguage.decimalSeparator + "8 GB"), "Units "+language)
            if language != "pt" {
                check(!E("12 de 22 ficheiros · faltam cerca de 5 s").contains("ficheiros"),"Progress "+language)
                check(L("Apagar e clonar") != "Apagar e clonar", "Erase warning "+language)
            }
        }
        for code in ["pt","en","es","fr"] {
            StudioLanguage.overrideForTests=code
            check(L("Um cartão") == ["pt":"Um cartão","en":"Single Card","es":"Una tarjeta","fr":"Une carte"][code],"Single card mode "+code)
            check(L("Vários cartões") == ["pt":"Vários cartões","en":"Multi Card","es":"Varias tarjetas","fr":"Plusieurs cartes"][code],"Multi card mode "+code)
            check(L("Apagar e instalar") == ["pt":"Apagar e instalar","en":"Erase and install","es":"Borrar e instalar","fr":"Effacer et installer"][code],"Preparation button in "+code)
            check(L("Apagar e clonar") == ["pt":"Apagar e clonar","en":"Erase and clone","es":"Borrar y clonar","fr":"Effacer et cloner"][code],"Clone button in "+code)
            check(L("Apagar e formatar") == ["pt":"Apagar e formatar","en":"Erase and format","es":"Borrar y formatear","fr":"Effacer et formater"][code],"Full format button in "+code)
            let output=E("23 de 40 ficheiros · 6,9 GB de 12 GB · faltam cerca de 12 s")
            if code=="en" { check(output.contains("23 of 40 files") && output.contains("6.9 GB of 12 GB"),output) }
            if code != "pt" {
                check(!output.contains("ficheiros") && !output.contains("faltam"),output)
                check(L("A verificar a imagem") != "A verificar a imagem","Image stage "+code)
                check(L("A formatar o cartão completo") != "A formatar o cartão completo","Formatting stage "+code)
            }
            var row=Lane(card:a)
            row.phase="Arranque verificado"
            row.fraction=0.51
            check(row.step==3,"Stage remains stable in "+code)
        }
        for code in ["pt","en","es","fr"] {
            StudioLanguage.overrideForTests = code
            check(StudioMode.backup.name == ["pt":"Backup","en":"Backup","fr":"Sauvegarde","es":"Copia"][code],"Localized backup mode")
            check(L("A ler o cartão") != "A ler o cartão" || code=="pt","Read stage "+code)
            check(L("A verificar o backup") != "A verificar o backup" || code=="pt","Verify backup "+code)
            check(!E("Cartão ejetado. · SHA-256 aabb").contains("ejetado") || code=="pt","Result "+code)
        }
        StudioLanguage.overrideForTests = nil
        let isolated=StudioModel()
        isolated.switchMode(.single)
        check(isolated.eraseMode == .quick && isolated.verification == .full,"Quick Format and full verification on launch")
        check(EraseMode.quick.name == "Quick Format" && EraseMode.quick.button == "Quick Format…","Quick Format in the menu and button")
        isolated.verification = .off
        isolated.updateCards([a])
        isolated.switchMode(.backup)
        check(isolated.verification == .full,"Always verify backups")
        check(isolated.cards.isEmpty && isolated.selection == nil && !isolated.canStart,"A target cannot become a backup source implicitly")
        isolated.updateCards([b])
        check(isolated.chosen == [b] && !isolated.canBackup,"No backup without engine")
        isolated.switchMode(.single)
        isolated.updateCards([b])
        check(isolated.chosen.isEmpty,"Leaving backup asks for explicit destination")
        isolated.updateCards([],successfulScan:false)
        isolated.updateCards([b])
        check(isolated.chosen.isEmpty, "Scan errors must not lift the source guard")
        isolated.updateCards([])
        isolated.updateCards([a])
        check(isolated.chosen == [a], "New insertion after an empty reader is selected")
        isolated.updateCards([])
        isolated.updateCards([b,a])
        check(isolated.chosen.isEmpty, "Do not guess between two targets")
        isolated.chooseDestination(b.id)
        isolated.updateCards([a,b])
        check(isolated.chosen == [b], "Keep a valid explicit choice")
        isolated.updateCards([a])
        check(isolated.chosen == [a], "Select the sole remaining target")
        isolated.switchMode(.multi)
        check(isolated.chosen.isEmpty, "Multi mode never adopts the single selection")
        isolated.switchMode(.single)
        check(isolated.chosen == [a], "Returning to Single Card restores the only target")
        check(StudioLanguage.all.values.allSatisfy{$0.count == StudioLanguage.supported.count - 1 && !$0.contains("")},"Every key covers all languages")
        for (key,translations) in StudioLanguage.all {
            let placeholders=key.components(separatedBy:"%@").count
            precondition(translations.allSatisfy{$0.components(separatedBy:"%@").count==placeholders},key)
        }
        print("Localizations checked",StudioLanguage.all.count)
        print("Model checks passed: \(count). No child process, device access or write request.")
    }
}
