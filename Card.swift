import Foundation

struct SDCard: Codable, Hashable, Identifiable {
    let id, disk, label, capacity, bus, reader, used, detail: String
    var bytes: Int64? = nil
    var previewInstallation: String? = nil
    // Keep the raw engine values unchanged when checking a card's identity.
    var displayCapacity: String { capacity.replacingOccurrences(of:",", with:StudioLanguage.decimalSeparator) }
    var displayUsed: String { used.replacingOccurrences(of:",", with:StudioLanguage.decimalSeparator) }
    var displayLabel: String { label == "Sem nome" ? L("Sem nome") : label }
}

struct StudioEvent: Decodable {
    let kind: String
    var job: String?
    var state: String?
    var cid: String?
    var phase: String?
    var detail: String?
    var fraction: Double?
    var speed: Double?
    var eta: Double?
    var mountedID: String?
    var receipt: String?
    var bytes: Int64?
    var cards: [SDCard]?
    var sources: [SDCard]?
    var readbackStage: String?
    var readback: Bool?
}

enum EngineError: LocalizedError {
    case missing
    var errorDescription: String? {
        L("Falta o motor de instalação ou o Python 3 das ferramentas de desenvolvimento do Xcode.")
    }
}

enum StudioMode: String, CaseIterable, Identifiable {
    case single = "Single Card", multi = "Multi Card", backup = "Backup", clone = "Clone"
    var name: String {
        switch self {
        case .single: return L("Um cartão")
        case .multi: return L("Vários cartões")
        case .backup: return L("Backup")
        case .clone: return L("Clonar e expandir")
        }
    }
    var id: Self { self }
}

enum OriginKind: String, CaseIterable, Identifiable {
    case mister, fusion, image
    var id: Self { self }
    var name: String { self == .fusion ? "Mr. Fusion" : self == .image ? L("Imagem de disco") : L("Cópia MiSTer") }
}

enum VerifyMode: String, CaseIterable, Hashable {
    case full, data, off
}
enum EraseMode: String, CaseIterable, Hashable {
    case quick, full
}

struct Approval: Identifiable {
    let id = UUID()
    let cards: [SDCard]
    let source: URL
    let mode: StudioMode
    let format: OriginKind
    var cloneSource: SDCard? = nil
    var cloneReceipt = ""
    var eraseMode: EraseMode = .quick
    var verification: VerifyMode = .full
}

struct FullFormatPlan: Identifiable {
    let id = UUID()
    let target: SDCard
    let protectedSource: URL?
    var eraseMode: EraseMode = .quick
    var verification: VerifyMode = .full
}

// Hide routine archive-entry names in the operator UI, while retaining the
// raw engine detail in the technical log. Errors must never be suppressed.
enum ExtractionDisplay {
    static func technicalOnly(phase:String,state:String) -> Bool {
        state == "working" && phase == "A extrair a cópia"
    }
    static func detail(phase:String,state:String,raw:String) -> String {
        technicalOnly(phase:phase,state:state) ? "" : E(raw)
    }
}

// Source-only jobs are never represented as a disk or a production receipt.
struct SourceReview {
    let job: String
    let source: URL
    let format: OriginKind
    var phaseKey = "A verificar a origem"
    var detailKey = ""
    var fraction = 0.0
    var state = "working"
    var cancelling = false
    var active: Bool { state == "working" }
    var good: Bool { state == "verified" }
    var displayDetail:String { ExtractionDisplay.detail(phase:phaseKey,state:state,raw:detailKey) }
    var pct: Int { good ? 100 : Int(min(99,max(0,fraction.isFinite ? fraction*100 : 0))) }
    var decrunching: Bool {
        active && !cancelling && (phaseKey == "A extrair a cópia" || phaseKey == "A descomprimir a imagem")
    }
    mutating func apply(_ event: StudioEvent) -> Bool {
        guard active, event.job == job, event.cid == nil else { return false }
        switch event.kind {
        case "sourceProgress":
            let previousPhase = phaseKey
            phaseKey = event.phase ?? phaseKey
            if let value=event.fraction, value.isFinite { fraction=min(1,max(0,value)) }
            detailKey=event.detail ?? (previousPhase == phaseKey ? detailKey : "")
        case "sourceVerified":
            state="verified"; fraction=1; phaseKey=event.phase ?? "Origem verificada"; detailKey=event.detail ?? ""
        case "sourceCancelled":
            state="cancelled"; phaseKey="Operação cancelada"; detailKey=event.detail ?? ""
        case "sourceError", "rejected":
            state="error"; phaseKey="Operação interrompida"; detailKey=event.detail ?? ""
        default: return false
        }
        return true
    }
}

struct Lane: Identifiable {
    let card: SDCard
    var id: String { card.id }
    var batch = ""
    var write = false
    var start: Date?
    var end: Date?
    var state = "idle"
    var phaseKey = "Disponível"
    var detailKey = ""
    var phase: String {
        get { L(phaseKey) }
        set { phaseKey = newValue }
    }
    var detail: String {
        get { E(detailKey) }
        set { detailKey = newValue }
    }
    var displayDetail:String { ExtractionDisplay.detail(phase:phaseKey,state:state,raw:detailKey) }
    // The engine estimates the current phase, not the entire job.
    var phaseTimeLeft:Double? {
        guard active,!cancelling,speed.isFinite,speed>0,
              let eta,eta.isFinite,eta>=0,eta<=31536000 else{return nil}
        return eta
    }
    func elapsedTime(at now:Date)->Double? {
        guard let start,let finish=end ?? (active ? now:nil) else{return nil}
        let seconds=finish.timeIntervalSince(start)
        guard seconds.isFinite,seconds<=31536000 else{return nil}
        return max(0,seconds)
    }
    var timingDetail:String {
        guard phaseTimeLeft != nil else{return displayDetail}
        // Remove the duplicated ETA only from presentation, not the log.
        let raw=detailKey.replacingOccurrences(
            of:#" · faltam cerca de (?:[0-9]+ min )?[0-9]+ s$"#,
            with:"",options:.regularExpression)
        return ExtractionDisplay.detail(phase:phaseKey,state:state,raw:raw)
    }
    var fraction = 0.0
    var speed = 0.0
    var eta: Double?
    var receipt = ""
    var log = ""
    var cancelling = false
    var raw = false
    var backup = false
    var accessTest = false
    var fullFormat = false
    var mountedID: String?
    var eraseMode: EraseMode = .quick
    var verification: VerifyMode = .full
    // The erase policy and the initial approval stay frozen. Only the engine
    // can open or close this card's post-copy data verification window.
    var readbackStage = ""
    var readbackPending = false
    var readbackStopped = false
    private(set) var readbackChoice: Bool?
    var readbackEnabled: Bool {
        get { readbackChoice ?? (verification != .off) }
        set { readbackChoice = newValue }
    }
    var supportsReadback: Bool { write && !backup && !fullFormat && !accessTest }
    var canAdjustReadback: Bool {
        active && supportsReadback && !cancelling && !readbackPending &&
            (readbackStage == "copy" || (readbackStage == "verify" && readbackEnabled))
    }
    mutating func applyReadback(_ stage: String, enabled: Bool) -> Bool {
        guard active, supportsReadback, readbackStage != "closed",
              ["copy","verify","closed"].contains(stage),
              !(readbackStage == "verify" && stage == "copy"),
              !(stage == "verify" && !enabled) else { return false }
        if readbackStage == "verify" && stage == "closed" && !enabled { readbackStopped = true }
        readbackStage = stage
        readbackEnabled = enabled
        readbackPending = false
        return true
    }
    mutating func completeReadback(_ verified: Bool?) {
        guard supportsReadback else { return }
        // Only an explicit completion receipt can count live verification bytes.
        let passed = verified == true
        if readbackStage == "verify" && !passed { readbackStopped = true }
        readbackStage = "closed"
        readbackEnabled = passed
        readbackPending = false
        if !passed { verification = .off }
        else if verification == .off { verification = .data }
    }
    var optionSummary: String {
        eraseMode.name+" · "+L("Verificação")+" · "+verification.name
    }
    var cloneSource: SDCard? = nil
    var active: Bool { state == "working" }
    // Real archive extraction events only. Never infer activity from elapsed time.
    var decrunching: Bool {
        active && !cancelling && !backup && !fullFormat && !accessTest && cloneSource == nil &&
            (phaseKey == "A extrair a cópia" || phaseKey == "A descomprimir a imagem")
    }
    var copyMotionActive: Bool {
        active && write && !cancelling && !backup && !fullFormat && !accessTest &&
            fraction.isFinite && fraction >= 0 &&
            ["A copiar a MiSTer","A gravar a imagem"].contains(phaseKey)
    }
    func stageRainbowActive(index:Int,displayedStep:Int)->Bool {
        active && !cancelling && index==displayedStep
    }
    var good: Bool { state == "done" || state == "verified" }
    var pct: Int { good ? 100 : min(99,max(0,Int(fraction * 100))) }
    var step: Int {
        if fullFormat {
            if phaseKey == "A confirmar a montagem" || fraction >= 0.995 { return 5 }
            if phaseKey == "A verificar o volume exFAT" || fraction >= 0.96 { return 4 }
            if phaseKey == "A criar o volume exFAT" || fraction >= 0.93 { return 3 }
            if phaseKey == "A conferir a formatação" { return 2 }
            if phaseKey == "A formatar o cartão completo" { return 1 }
            return fraction >= 0.63 ? 2 : fraction >= 0.12 ? 1 : 0
        }
        if active && supportsReadback {
            if readbackStage == "copy" { return raw ? 3 : 4 }
            if readbackStage == "verify" { return 5 }
            if readbackStage == "closed" { return 6 }
        }
        if phaseKey == "Autorização confirmada" { return 0 }
        if phaseKey == "Arranque verificado" { return 3 }
        return fraction >= 0.98 ? 6 : fraction >= 0.79 ? 5 : fraction >= 0.51 ? 4 :
            fraction >= 0.49 ? 3 : fraction >= 0.11 ? 2 : fraction >= 0.01 ? 1 : 0
    }
}

// Visual-only cyclic phase; independent of the actual transfer fraction.
enum StageRainbowMotion {
    static let period:Double=1.6
    static func phase(at seconds:Double)->Double {
        guard seconds.isFinite else{return 0}
        let remainder=seconds.truncatingRemainder(dividingBy:period)
        return (remainder<0 ? remainder+period : remainder)/period
    }
}

enum LaneTimingText {
    // Match the application's existing language order. Keep V2 translations
    // and its fixed localization inventory untouched.
    static let elapsed=["Decorrido","Elapsed","Transcurrido","Écoulé","Vergangen","Trascorso","経過時間","Proteklo","Verstreken","Kulunut","Παρήλθε","경과 시간","Forløpt","Förfluten"]
    static let phaseLeft=["Restante da fase","Phase left","Resta de fase","Phase restante","Phasenrestzeit","Fase rimanente","残り時間（工程）","Preostalo u fazi","Fase resterend","Vaihetta jäljellä","Υπόλοιπο φάσης","단계 남은 시간","Fase gjenstår","Fas kvar"]
    static func label(_ values:[String])->String {
        let i=StudioLanguage.supported.firstIndex(of:StudioLanguage.code) ?? 1
        return values.indices.contains(i) ? values[i]:values[1]
    }
}

func studioTime(_ seconds: TimeInterval) -> String {
    let n = max(0,Int(seconds))
    return String(format: "%02d:%02d:%02d", n/3600, (n/60)%60, n%60)
}
func studioRate(_ speed: Double) -> String {
    String(format:"%.1f MB/s",speed / 1e6).replacingOccurrences(of:".",with:StudioLanguage.decimalSeparator)
}
