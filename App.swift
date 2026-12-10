import SwiftUI
import AppKit

@main
struct StudioApplication: App {
    @NSApplicationDelegateAdaptor(StudioDelegate.self) private var delegate
    @AppStorage(StudioLanguage.key) private var language="auto"
    @StateObject private var model = StudioModel()
    @AppStorage("mechanicalTyping") private var typing = true
    var body: some Scene {
        Window("MiSTer SDCard Studio", id: "production") {
            StudioView(model: model)
                .environment(\.locale,StudioLanguage.locale)
                .id(language)
                .onChange(of:language) { _,_ in model.languageChanged() }
                .onAppear {
                    delegate.model = model
                    model.start()
                    NSApp.activate(ignoringOtherApps: true)
                }
        }
        .defaultSize(width: 1070, height: 804)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandGroup(after: .toolbar) {
                Toggle(L("Escrita mecânica"),isOn:$typing)
            }
            CommandGroup(replacing: .appInfo) {
                Button(L("Acerca do MiSTer SDCard Studio")) {
                    let credits = NSAttributedString(string: "Production Edition · by RickDangerous (UltimateMiSTer)\nultimatemister.com",
                        attributes: [.foregroundColor: NSColor.labelColor, .font: NSFont.systemFont(ofSize: 12)])
                    NSApp.orderFrontStandardAboutPanel(options: [.credits: credits])
                }
            }
        }
    }
}

@MainActor final class StudioDelegate: NSObject, NSApplicationDelegate {
    weak var model: StudioModel?
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if model?.busy == true {
            let alert = NSAlert()
            alert.messageText = L("Há cartões em preparação")
            alert.informativeText = L("Aguarda o fim das operações ou cancela cada uma no respetivo painel antes de sair.")
            alert.runModal()
            return .terminateCancel
        }
        model?.shutdown()
        return .terminateNow
    }
}
