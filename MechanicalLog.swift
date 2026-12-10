import AppKit
import SwiftUI

/// A animação vive apenas na vista. Copiar e guardar usam sempre o texto completo.
struct MechanicalLog: View {
    let text: String
    let height: CGFloat
    @AppStorage("mechanicalTyping") private var typing = true
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver
    @State private var shown = ""
    @State private var cursor = true
    @State private var first = true
    @State private var following = true
    @State private var fullHeight: CGFloat = 0
    private var animated: Bool { typing && !reduceMotion && !voiceOver }
    private var render: String { animated ? shown : text }
    private var aqua: Color { Color(red: 0.38, green: 0.96, blue: 0.79) }
    private var logInk: Text {
        let lines = render.split(separator: "\n", omittingEmptySubsequences: false)
        var t = AttributedString()
        func add(_ value: String, _ color: Color) {
            var a = AttributedString(value)
            a.foregroundColor = color
            t.append(a)
        }
        for (i,part) in lines.enumerated() {
            if i > 0 { t.append(AttributedString("\n")) }
            let clock = String(part.prefix(8))
            let rest = String(part.dropFirst(8))
            let error = rest.contains(L("Operação interrompida")) || rest.contains("Falha")
            let ok = ["Clonagem analisada", "Backup verificado", "Origem verificada", "Imagem verificada", "Arranque verificado", "Limpeza concluída", "Cartão preparado e ejetado", "Imagem verificada e ejetada"].contains { rest.contains(L($0)) }
            add(clock, Color(red:0.42,green:0.8,blue:1))
            add(rest,error ? Color(red:1,green:0.52,blue:0.53) : ok ? aqua : Color(red:0.84,green:0.94,blue:0.98))
        }
        if animated { add("▊",cursor ? aqua : .clear) }
        return Text(t)
    }
    var body: some View {
        ScrollViewReader { reader in
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    logInk.font(.system(size: 12.5, weight: .medium, design: .monospaced))
                        .textSelection(.enabled).lineSpacing(4)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal,16).padding(.vertical,4)
                        .accessibilityLabel(Text(verbatim:text))
                    Color.clear.frame(height: 1).id("end-log")
                }
                .background(GeometryReader { g in
                    let rect = g.frame(in:.named("log-scroller"))
                    Color.clear.onChange(of:rect) { old,new in
                        if old.height == new.height { following = new.maxY < height + 34 }
                        fullHeight = new.height
                    }
                })
            }
            .contentMargins(.vertical, 9, for: .scrollContent)
            .coordinateSpace(name:"log-scroller")
            .frame(height:height)
            .background(LinearGradient(colors:[Color(red:0.065,green:0.094,blue:0.151),
                                              Color(red:0.036,green:0.056,blue:0.095)],
                                       startPoint:.topLeading,endPoint:.bottomTrailing))
            .overlay {
                Canvas { ctx, size in
                    for y in stride(from:0, to:size.height, by:3) {
                        ctx.fill(Path(CGRect(x:0,y:y,width:size.width,height:1)), with:.color(.white.opacity(0.023)))
                    }
                }.allowsHitTesting(false).accessibilityHidden(true)
            }
            .clipShape(RoundedRectangle(cornerRadius:11))
            .overlay(RoundedRectangle(cornerRadius:11).stroke(.cyan.opacity(0.17),lineWidth:1))
            .onChange(of:fullHeight) { _,_ in
                if following { reader.scrollTo("end-log",anchor:.bottom) }
            }
            .task(id: text) {
                if first || !animated || !text.hasPrefix(shown) || text.count - shown.count > 620 {
                    first = false
                    shown = text
                    return
                }
                let target = Array(text.dropFirst(shown.count))
                var n = 0
                while n < target.count && !Task.isCancelled && animated {
                    let end = min(n + max(1, (target.count - n) / 28), target.count)
                    shown.append(contentsOf:target[n..<end])
                    n=end
                    do { try await Task.sleep(for:.milliseconds(19)) } catch { return }
                }
            }
            .task(id:animated) {
                if !animated { shown = text; cursor = false; return }
                shown = text
                cursor = true
                while !Task.isCancelled {
                    do { try await Task.sleep(for:.milliseconds(510)) } catch { return }
                    cursor.toggle()
                }
            }
        }
    }
}
