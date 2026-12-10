import Foundation

struct SDCard: Codable, Hashable, Identifiable {
    let id, disk, label, capacity, bus, reader, used, detail: String
    var bytes: Int64? = nil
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
        case .clone: return L("Clonar")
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
        guard supportsReadback, verified != nil || !readbackStage.isEmpty else { return }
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

func studioTime(_ seconds: TimeInterval) -> String {
    let n = max(0,Int(seconds))
    return String(format: "%02d:%02d:%02d", n/3600, (n/60)%60, n%60)
}
func studioRate(_ speed: Double) -> String {
    String(format:"%.1f MB/s",speed / 1e6).replacingOccurrences(of:".",with:StudioLanguage.code=="en" ? "." : ",")
}
