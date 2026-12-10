import AppKit
import SwiftUI
import UniformTypeIdentifiers

private struct ProductionEntry: Identifiable, Codable {
    let id: UUID
    let start, end: Date
    let disk, label, reader, capacity, source, result, message: String
    let bytes: Int64
    // Missing on older production logs. Never infer an interrupted check from a byte count.
    var readback: Bool?
    var unverified: Bool { result == "done" && readback == false }

    var duration: TimeInterval { max(0, end.timeIntervalSince(start)) }
    @MainActor var status: String {
        switch result {
        case "done": return L(unverified ? "Dados não verificados" : "Preparado")
        case "cancelled": return L("Cancelado")
        default: return L("Erro")
        }
    }

    // Quote every field, protect Excel/Numbers from formulas in volume names and messages.
    private static func field(_ input: String) -> String {
        let value = input.components(separatedBy: .controlCharacters.union(.newlines)).joined(separator: " ")
        let leading = value.trimmingCharacters(in: .whitespacesAndNewlines.union(.controlCharacters))
        let prefix = leading.first.map { "=+-@＝＋－＠".contains($0) } == true ? "'" : ""
        return "\"" + prefix + value.replacingOccurrences(of: "\"", with: "\"\"") + "\""
    }

    @MainActor static func csv(_ records: [ProductionEntry]) -> Data {
        let timestamp = ISO8601DateFormatter()
        timestamp.timeZone = .current
        var lines = [L("Início;Fim;Duração (s);Dispositivo;Volume inicial;Capacidade;Leitor;Origem;Resultado;Bytes verificados;Detalhe")]
        for entry in records {
            let fields = [timestamp.string(from: entry.start), timestamp.string(from: entry.end),
                          String(Int(entry.duration.rounded())), entry.disk, entry.label, entry.capacity,
                          L(entry.reader), entry.source, entry.status, String(entry.bytes), L(entry.message)]
            lines.append(fields.map(field).joined(separator: ";"))
        }
        return Data(("\u{FEFF}" + lines.joined(separator: "\r\n") + "\r\n").utf8)
    }
}

private enum ProductionScope: String, CaseIterable {
    case today = "Hoje", all = "Tudo", errors = "Erros"
}

@MainActor
final class HistoryStore: NSObject, ObservableObject {
    @Published private var entries: [ProductionEntry] = []
    @Published private var issue: (key: String, suffix: String)?
    var warning: String? {
        guard let issue else { return nil }
        return L(issue.key) + issue.suffix
    }
    @Published private(set) var todayDone = 0
    @Published private(set) var todayErrors = 0
    @Published private(set) var todayBytes: Int64 = 0
    @Published private(set) var todayAverage: TimeInterval?
    private let file: URL
    private let now: () -> Date

    override convenience init() {
        let folder = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support")
        self.init(file: folder.appendingPathComponent("MiSTer SDCard Studio Production/production.jsonl"))
    }

    // Injectable for the standalone checks. Reading a new history does not create any files.
    init(file: URL, now: @escaping () -> Date = { Date() }) {
        self.file = file
        self.now = now
        super.init()
        if FileManager.default.fileExists(atPath: file.path) {
            do {
                let data = try Data(contentsOf: file)
                let decoder = JSONDecoder()
                var recovered: [ProductionEntry] = []
                var lost = 0
                for line in String(decoding: data, as: UTF8.self).split(separator: "\n") {
                    guard let entry = try? decoder.decode(ProductionEntry.self, from: Data(line.utf8)) else {
                        lost += 1
                        continue
                    }
                    recovered.append(entry)
                }
                entries = recovered.sorted { $0.end > $1.end }
                if lost > 0 { issue = ("Registos ilegíveis ignorados", " · \(lost)") }
            } catch {
                issue = ("Não foi possível ler o histórico.", " " + error.localizedDescription)
            }
        }
        refreshTotals()
        for name in [Notification.Name.NSCalendarDayChanged, .NSSystemTimeZoneDidChange] {
            NotificationCenter.default.addObserver(self, selector: #selector(dayChanged), name: name, object: nil)
        }
    }

    @objc private func dayChanged(_ notification: Notification) {
        if Thread.isMainThread { refreshTotals() }
        else { DispatchQueue.main.async { [weak self] in self?.refreshTotals() } }
    }

    fileprivate func rows(_ scope: ProductionScope) -> [ProductionEntry] {
        switch scope {
        case .all: return entries
        case .errors: return entries.filter { $0.result == "error" }
        case .today:
            let today = now()
            let calendar = Calendar.current
            return entries.filter { calendar.isDate($0.end, inSameDayAs: today) }
        }
    }

    private func refreshTotals() {
        let day = rows(.today)
        let successes = day.filter { $0.result == "done" }
        todayDone = successes.count
        todayErrors = day.filter { $0.result == "error" }.count
        todayBytes = successes.reduce(Int64(0)) { $0 + $1.bytes }
        todayAverage = successes.isEmpty ? nil : successes.reduce(0.0) { $0 + $1.duration } / Double(successes.count)
    }

    func record(card: SDCard, source: String, result: String, bytes: Int64, started: Date, message: String, readback: Bool? = nil) {
        let entry = ProductionEntry(id: UUID(), start: started, end: now(), disk: card.disk,
                                    label: card.label, reader: card.reader, capacity: card.capacity,
                                    source: source, result: result, message: message,
                                    bytes: result == "done" && readback != false ? max(0, bytes) : 0, readback:readback)
        entries.insert(entry, at: 0)
        refreshTotals()
        do {
            try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            var line = try JSONEncoder().encode(entry)
            line.append(0x0A)
            if !FileManager.default.fileExists(atPath: file.path) {
                try line.write(to: file, options: .withoutOverwriting)
            } else {
                // Keep previous records intact, even after an interrupted write.
                let handle = try FileHandle(forUpdating: file)
                defer { try? handle.close() }
                let end = try handle.seekToEnd()
                if end > 0 {
                    try handle.seek(toOffset: end - 1)
                    if try handle.read(upToCount: 1) != Data([0x0A]) { line.insert(0x0A, at: 0) }
                }
                try handle.seekToEnd()
                try handle.write(contentsOf: line)
                try handle.synchronize()
            }
        } catch {
            issue = ("Há registos por guardar. Exporta o histórico antes de sair.", " " + error.localizedDescription)
        }
    }

    func exportData(todayOnly: Bool = false, errorsOnly: Bool = false) -> Data {
        ProductionEntry.csv(rows(errorsOnly ? .errors : todayOnly ? .today : .all))
    }
}

@MainActor
struct HistoryView: View {
    @ObservedObject var store: HistoryStore
    @Environment(\.dismiss) private var dismiss
    @Environment(\.colorScheme) private var scheme
    @State private var scope: ProductionScope = .today
    @State private var expanded: UUID?
    @State private var exportError: String?

    private var historyLocale: Locale {
        let codes = ["pt": "pt_PT", "en": "en_GB", "es": "es_ES", "fr": "fr_FR"]
        return Locale(identifier: codes[StudioLanguage.code] ?? "pt_PT")
    }

    private var pink: Color { scheme == .dark ? Color(red: 1, green: 0.45, blue: 0.69) : Color(red: 0.74, green: 0.06, blue: 0.34) }
    private var teal: Color { scheme == .dark ? Color(red: 0.33, green: 0.88, blue: 0.76) : Color(red: 0.01, green: 0.43, blue: 0.36) }
    private func duration(_ value: TimeInterval) -> String {
        let seconds = Int(value.rounded())
        return String(format: "%02d:%02d:%02d", seconds / 3600, seconds / 60 % 60, seconds % 60)
    }

    private func metric(_ label: String, _ value: String, _ icon: String, _ color: Color) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Label(label, systemImage: icon).font(.callout).foregroundStyle(.secondary)
            Text(value).font(.system(size: 21, weight: .semibold, design: .rounded))
                .monospacedDigit().foregroundStyle(color).lineLimit(1).minimumScaleFactor(0.7)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private var summary: some View {
        HStack(spacing: 16) {
            metric(L("Preparados"), String(store.todayDone), "checkmark.circle", teal)
            Divider()
            metric(L("Com erro"), String(store.todayErrors), "exclamationmark.triangle", store.todayErrors == 0 ? .primary : pink)
            Divider()
            metric(L("Dados verificados"), store.todayBytes.formatted(ByteCountFormatStyle(style: .decimal, spellsOutZero: false).locale(historyLocale)), "externaldrive", .primary)
            Divider()
            metric(L("Tempo médio"), store.todayAverage.map(duration) ?? "—", "stopwatch", .primary)
        }
        .fixedSize(horizontal: false, vertical: true)
        .padding(16)
        .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 13))
        .overlay(RoundedRectangle(cornerRadius: 13).strokeBorder(Color.primary.opacity(0.08)))
        .help(L("Os dados e o tempo médio referem-se aos cartões preparados com sucesso hoje."))
    }

    private func row(_ item: ProductionEntry) -> some View {
        let icon = item.unverified ? "exclamationmark.circle.fill" : item.result == "done" ? "checkmark.circle.fill" : item.result == "cancelled" ? "minus.circle.fill" : "exclamationmark.triangle.fill"
        let color: Color = item.unverified ? .orange : item.result == "done" ? teal : item.result == "cancelled" ? .secondary : pink
        return VStack(alignment: .leading, spacing: 8) {
            Button {
                expanded = expanded == item.id ? nil : item.id
            } label: {
                HStack(spacing: 12) {
                    Image(systemName: icon).font(.title3).foregroundStyle(color).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(item.disk + "  ·  " + item.capacity).fontWeight(.semibold)
                        Text(item.label).font(.callout).foregroundStyle(.secondary)
                    }.frame(width: 130, alignment: .leading)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(item.source).truncationMode(.middle)
                        Text(L(item.reader)).font(.callout).foregroundStyle(.secondary)
                    }.frame(maxWidth: .infinity, alignment: .leading)
                    Text(item.status).fontWeight(.medium).foregroundStyle(color).lineLimit(2).minimumScaleFactor(0.86).frame(width: 114, alignment: .leading)
                    VStack(alignment: .trailing, spacing: 3) {
                        Text(item.end.formatted(Date.FormatStyle(date: .numeric, time: .shortened).locale(historyLocale)))
                        Text(duration(item.duration)).font(.callout).foregroundStyle(.secondary)
                    }.monospacedDigit()
                    Image(systemName: expanded == item.id ? "chevron.down" : "chevron.right")
                        .font(.caption.weight(.bold)).foregroundStyle(.secondary).frame(width: 12)
                }
                .lineLimit(1).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            if expanded == item.id {
                Text(L(item.message)).textSelection(.enabled).font(.callout)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(10)
                    .background(color.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
            }
        }.padding(.vertical, 7)
    }

    private func export() {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.commaSeparatedText]
        panel.nameFieldStringValue = "MiSTer-" + L("Produção") + "-" + L(scope.rawValue) + ".csv"
        panel.prompt = L("Exportar")
        panel.title = L("Exportar os registos apresentados")
        let data = store.exportData(todayOnly: scope == .today, errorsOnly: scope == .errors)
        guard panel.runModal() == .OK, let destination = panel.url else { return }
        do {
            try data.write(to: destination, options: .atomic)
            exportError = nil
        } catch { exportError = L("Não foi possível exportar o CSV.") + " " + error.localizedDescription }
    }

    var body: some View {
        let rows = store.rows(scope)
        return VStack(alignment: .leading, spacing: 15) {
            HStack {
                Label(L("Histórico de produção"), systemImage: "clock.arrow.circlepath")
                    .font(.system(size: 21, weight: .bold, design: .rounded))
                Spacer()
                Text(L("Resumo de hoje")).foregroundStyle(.secondary)
            }
            summary
            HStack {
                Picker(L("Registos"), selection: $scope) {
                    ForEach(ProductionScope.allCases, id: \.rawValue) { filter in Text(L(filter.rawValue)).tag(filter) }
                }
                .labelsHidden().pickerStyle(.segmented).frame(width: 288)
                Spacer()
                Text(rows.count == 1 ? L("1 registo") : L("%@ registos").replacingOccurrences(of: "%@", with: String(rows.count)))
                    .foregroundStyle(.secondary).monospacedDigit()
            }
            if rows.isEmpty {
                ContentUnavailableView(scope == .errors ? L("Sem erros registados") : L("Sem preparações registadas"),
                                       systemImage: scope == .errors ? "checkmark.seal" : "sdcard",
                                       description: Text(L("O histórico é atualizado quando termina a preparação de cada cartão.")))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                List(rows) { entry in row(entry) }
                    .listStyle(.inset)
                    .clipShape(RoundedRectangle(cornerRadius: 10))
            }
            if let message = exportError ?? store.warning {
                Label(message, systemImage: "exclamationmark.triangle").foregroundStyle(pink).textSelection(.enabled)
            }
            HStack {
                Button { export() } label: { Label(L("Exportar CSV…"), systemImage: "square.and.arrow.up") }
                    .disabled(rows.isEmpty).help(L("Exportar os registos do filtro selecionado"))
                Spacer()
                Button(L("Fechar")) { dismiss() }.keyboardShortcut(.cancelAction)
            }.controlSize(.large)
        }
        .padding(24)
        .frame(width: 780, height: 548)
    }
}
