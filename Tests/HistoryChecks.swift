import Foundation

// Compile separately from the app with Card.swift, History.swift, HistoryText.swift and the shared language helpers.
@main
struct HistoryChecks {
    @MainActor static func main() throws {
        StudioLanguage.overrideForTests = "pt"
        defer { StudioLanguage.overrideForTests = nil }
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let file = folder.appendingPathComponent("record.jsonl")
        defer { try? FileManager.default.removeItem(at: folder) }

        let day = Calendar.current.startOfDay(for: Date()).addingTimeInterval(10 * 3600)
        let yesterday = day.addingTimeInterval(-24 * 3600)
        let card = SDCard(id: "1", disk: "disk8", label: "\t =1+5", capacity: "128 GB",
                          bus: "USB", reader: "Leitor \"SD\"; 2", used: "0", detail: "USB")
        let prior = HistoryStore(file: file, now: { yesterday })
        precondition(!FileManager.default.fileExists(atPath: folder.path))
        precondition(prior.todayAverage == nil && prior.todayDone == 0)
        prior.record(card: card, source: "ONTEM", result: "done", bytes: 100,
                     started: yesterday.addingTimeInterval(-15), message: "Completo")
        let store = HistoryStore(file: file, now: { day })
        precondition(store.todayDone == 0 && store.warning == nil)
        func save(_ status: String, _ amount: Int64, _ seconds: Double, _ message: String) {
            store.record(card: card, source: "@ativo", result: status, bytes: amount,
                         started: day.addingTimeInterval(-seconds), message: message)
        }
        save("done", 10, 100, "Verificado")
        save("done", 30, 20, "Verificado")
        save("cancelled", 45, 200, "Parou")
        save("error", 80, 200, "-falha\ncomeço")
        let saved = HistoryStore(file: file, now: { day })
        precondition(saved.todayDone == 2 && saved.todayErrors == 1)
        precondition(saved.todayBytes == 40 && saved.todayAverage == 60)
        let data = saved.exportData(todayOnly: true)
        precondition(data.starts(with: [0xEF, 0xBB, 0xBF]))
        let csv = String(decoding: data, as: UTF8.self)
        precondition(csv.components(separatedBy: "\r\n").count == 6)
        precondition(!csv.contains("ONTEM") && csv.contains("Cancelado"))
        precondition(csv.contains("\"'  =1+5\"") && csv.contains("\"'@ativo\""))
        precondition(csv.contains("\"Leitor \"\"SD\"\"; 2\"") && csv.contains("\"'-falha começo\""))
        let failures = String(decoding: saved.exportData(errorsOnly: true), as: UTF8.self)
        precondition(!failures.contains("Cancelado") && failures.contains("Erro"))
        precondition(String(decoding: saved.exportData(), as: UTF8.self).contains("ONTEM"))

        for (language, header) in [("en", "Start;End;Duration (s)"), ("es", "Inicio;Fin;Duración (s)"),
                                   ("fr", "Début;Fin;Durée (s)")] {
            StudioLanguage.overrideForTests = language
            let localized = String(decoding: saved.exportData(todayOnly: true), as: UTF8.self)
            precondition(localized.contains(header))
            precondition(localized.contains(L("Cancelado")))
            precondition(localized.contains(L("Preparado")) && localized.contains(L("Erro")))
            precondition(localized.contains("\"'@ativo\"") && localized.contains("\"'-falha começo\""))
        }
        for code in StudioLanguage.supported {
            StudioLanguage.overrideForTests = code
            let csv = String(decoding: saved.exportData(todayOnly: true), as: UTF8.self)
            let header = csv.components(separatedBy: "\r\n")[0]
            precondition(header.components(separatedBy: ";").count == 11, code)
            precondition(csv.contains(L("Cancelado")) && csv.contains(L("Erro")), code)
            precondition(csv.contains(L("Preparado")), code)
        }
        StudioLanguage.overrideForTests = "pt"
        var log = try Data(contentsOf: file)
        log.append(Data("{broken".utf8))
        try log.write(to: file)
        save("done", 1024, 60, "Preparado")
        let recovered = HistoryStore(file: file, now: { day })
        precondition(recovered.todayDone == 3 && recovered.warning != nil)
        let ptWarning = recovered.warning
        StudioLanguage.overrideForTests = "fr"
        precondition(recovered.warning != ptWarning && recovered.warning?.contains("ignorés") == true)
        print("History checks passed: 14 languages, persistence, daily totals, CSV, formula protection, partial record recovery.")
    }
}
