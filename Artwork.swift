import SwiftUI
import AppKit

extension Color {
    static let studioPink = Color(red:0.85,green:0.065,blue:0.36)
    static let studioMint = Color(red:0.02,green:0.68,blue:0.48)
    static let studioInk = Color(red:0.034,green:0.046,blue:0.094)
}

enum StudioBrand {
    static let credit = "Production Studio by UltimateMiSTer.com"

    static func title(version: String?) -> String {
        let name = "MiSTer SDCard Studio"
        guard let version, !version.isEmpty else { return name }
        // Omit only a zero patch, retaining versions such as 2.7.1 and 2.10.
        let parts = version.split(separator: ".")
        let display = parts.count == 3 && parts.last == "0" ? String(version.dropLast(2)) : version
        return name + " v" + display + " RC1"
    }

    static let windowTitle = title(version:
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
        ?? ProcessInfo.processInfo.environment["MISTER_PREVIEW_VERSION"])
}

struct BrandStrip: View {
    @Environment(\.accessibilityReduceMotion) private var reduce
    @Environment(\.scenePhase) private var phase
    var body: some View {
        ZStack {
            LinearGradient(colors:[Color.studioInk,Color(red:0.09,green:0.091,blue:0.20),Color.studioInk],startPoint:.leading,endPoint:.trailing)
            TimelineView(.animation(minimumInterval:0.12,paused:reduce || phase != .active)) { ctx in
                Landscape(time:reduce ? 0 : ctx.date.timeIntervalSinceReferenceDate)
            }.accessibilityHidden(true).allowsHitTesting(false)
            HStack(spacing:13) {
                Image(systemName:"sdcard.fill")
                    .font(.system(size:26,weight:.medium)).foregroundStyle(.white)
                    .frame(width:47,height:47)
                    .background(LinearGradient(colors:[Color(red:1,green:0.22,blue:0.51),.studioPink],
                                               startPoint:.topLeading,endPoint:.bottomTrailing),in:RoundedRectangle(cornerRadius:13))
                    .overlay(RoundedRectangle(cornerRadius:13).stroke(.white.opacity(0.22),lineWidth:0.8))
                    .accessibilityHidden(true)
                VStack(alignment:.leading,spacing:3) {
                    Text(verbatim: StudioBrand.windowTitle).font(.system(size:24,weight:.bold,design:.rounded))
                    Text(verbatim: StudioBrand.credit).font(.system(size:12,weight:.medium))
                        .foregroundStyle(Color(red:0.78,green:0.82,blue:0.96))
                }.fixedSize()
                Spacer(minLength:20)
                StudioMark(image:StudioMark.mister,title:"MiSTer FPGA").frame(width:110,height:39)
                Rectangle().fill(.white.opacity(0.24)).frame(width:1,height:27)
                StudioMark(image:StudioMark.xtreme,title:"XTREME").frame(width:124,height:32)
            }.environment(\.colorScheme,.dark).foregroundStyle(.white).padding(.horizontal,25)
        }.frame(height:86).clipped()
    }
}

private struct Landscape: View {
    let time: Double
    var body: some View {
        Canvas { c,s in
            let w = s.width, h = s.height, mid = w*0.565
            let sky = CGRect(x:mid-178,y:-64,width:356,height:270)
            c.fill(Path(ellipseIn:sky),with:.radialGradient(Gradient(colors:[.purple.opacity(0.61),.purple.opacity(0)]),
                center:CGPoint(x:mid,y:h),startRadius:2,endRadius:132))
            for i in 0..<100 {
                let x = (Double(i*719) + time * Double(i%3+1) * 2).truncatingRemainder(dividingBy:w)
                let y = Double(i*139 % 79)
                let dot: CGFloat = i%9 == 0 ? 1.7 : 1
                let alpha: Double = x < 402 || x > w-300 ? 0.14 : 0.62
                c.fill(Path(CGRect(x:x,y:y,width:dot,height:dot)),with:.color(.white.opacity(alpha)))
            }
            let r = min(22.0,(w-710)/8.0)
            if r > 5 {
                for j in 0..<13 {
                    let dx = sqrt(1-pow((Double(j)-6.0)/6.5,2))*r
                    let color = Color(hue:0.10-Double(j)*0.014,saturation:0.8,brightness:1)
                    c.fill(Path(CGRect(x:mid-dx,y:h-16-2*r+Double(j)*r/6.5,width:dx*2,height:r/7.9)),with:.color(color))
                }
            }
            // Relevo vetorial inspirado nos gráficos de linhas das demos de 16 bits.
            for d in 0..<9 {
                var line = Path()
                for i in 0...90 {
                    let x = Double(i)/90*364-182
                    let a = (0.5+0.5*cos(x/182 * .pi))
                    let b = exp(-pow((abs(x)-64)/36,2))
                    let z = Double(d)*0.19
                    let dy = a*(9+3*sin(x/20+z)) + b*(25 + 5*sin(x/9-z) + 2*cos(x/3))
                    let p = CGPoint(x:mid+x,y:h - dy*(1-Double(d)/11.0) + Double(d)*0.4)
                    if i==0 { line.move(to:p) } else { line.addLine(to:p) }
                }
                if d == 0 {
                    var fill = line
                    fill.addLine(to:CGPoint(x:mid+182,y:h)); fill.addLine(to:CGPoint(x:mid-182,y:h))
                    fill.closeSubpath()
                    c.fill(fill,with:.color(.studioInk))
                }
                let a = Color(hue:0.52+Double(d)*0.045,saturation:0.74,brightness:1)
                c.stroke(line,with:.color(a.opacity(0.8-Double(d)*0.055)),lineWidth:0.8)
            }
            for (i,col) in [Color.pink,.orange,.yellow,.mint,.cyan].enumerated() {
                let x = Double(i)*27.0 + 25
                var p = Path()
                p.move(to:CGPoint(x:x,y:h))
                p.addLine(to:CGPoint(x:x+4,y:h-4));p.addLine(to:CGPoint(x:x+29,y:h-4))
                p.addLine(to:CGPoint(x:x+25,y:h));p.closeSubpath()
                c.fill(p,with:.color(col))
            }
        }
    }
}


// A self-contained credits screen. No access to the card model or its engine.
struct StudioAbout: View {
    @State private var secret: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    init(secret: Bool = false) {
        _secret = State(initialValue: secret)
    }

    private var version: String {
        let info = Bundle.main.infoDictionary
        let release = info?["CFBundleShortVersionString"] as? String
            ?? ProcessInfo.processInfo.environment["MISTER_PREVIEW_VERSION"] ?? "—"
        let build = info?["CFBundleVersion"] as? String ?? "—"
        return "v\(release) RC1  ·  Build \(build)"
    }

    private var contacts: some View {
        VStack(spacing:10) {
            Link(destination:URL(string:"https://ultimatemister.com/")!) {
                HStack(spacing:5) {
                    Text(verbatim:StudioBrand.credit)
                    Image(systemName:"arrow.up.right").font(.system(size:10,weight:.bold))
                        .accessibilityHidden(true)
                }.foregroundStyle(Color(red:0.80,green:0.84,blue:1))
            }.help("https://ultimatemister.com/")
            HStack(spacing:14) {
                Link(destination:URL(string:"mailto:sales@ultimatemister.com")!) {
                    HStack(spacing:5) {
                        Image(systemName:"envelope.fill").accessibilityHidden(true)
                        Text(verbatim:"sales@ultimatemister.com")
                    }.foregroundStyle(.mint)
                }
                Rectangle().fill(.white.opacity(0.25)).frame(width:1,height:12)
                    .accessibilityHidden(true)
                Link(destination:URL(string:"https://wa.me/351924314187")!) {
                    HStack(spacing:5) {
                        Image(systemName:"message.fill").accessibilityHidden(true)
                        Text(verbatim:"+351 924 314 187")
                    }.foregroundStyle(.mint)
                }
                .accessibilityLabel("WhatsApp +351 924 314 187")
                .help("WhatsApp · Ultimate MiSTer")
            }.font(.system(size:12,weight:.medium,design:.rounded))
        }
        .font(.system(size:13,weight:.medium))
        .buttonStyle(.plain)
        .lineLimit(1)
    }

    private var iconHint: String {
        switch StudioLanguage.code {
        case "pt": return secret ? "Voltar aos créditos" : "Descobrir a surpresa"
        case "es": return secret ? "Volver a los créditos" : "Descubrir la sorpresa"
        case "fr": return secret ? "Retour aux crédits" : "Découvrir la surprise"
        default: return secret ? "Back to credits" : "Reveal the surprise"
        }
    }

    private var stripes: some View {
        HStack(spacing: 3) {
            ForEach([Color.pink, .orange, .yellow, .mint, .cyan].indices, id: \.self) { i in
                Rectangle().fill([Color.pink, .orange, .yellow, .mint, .cyan][i])
                    .frame(width: 19, height: 4)
            }
        }
        .transformEffect(CGAffineTransform(a: 1, b: 0, c: -0.85, d: 1, tx: 1.7, ty: 0))
        .accessibilityHidden(true)
    }

    var body: some View {
        ZStack {
            LinearGradient(colors: [Color(red:0.10,green:0.10,blue:0.24), .studioInk],
                           startPoint:.top, endPoint:.bottom)
            VStack(spacing:0) {
                ZStack {
                    Landscape(time: 0).frame(width: 740,height: 126).offset(x: -48)
                        .accessibilityHidden(true).allowsHitTesting(false)
                    Button {
                        secret.toggle()
                    } label: {
                        Image(nsImage: NSApplication.shared.applicationIconImage)
                            .resizable().interpolation(.high).frame(width: 100, height: 100)
                            .shadow(color:.black.opacity(0.45), radius:8, y:4)
                    }
                    .buttonStyle(.plain).accessibilityLabel(Text(iconHint)).help(iconHint)
                }
                .frame(width: 420, height: 126).clipped()
                if secret {
                    demo.frame(height: 142)
                } else {
                    VStack(spacing: 7) {
                        Text("MiSTer SDCard Studio")
                            .font(.system(size:25,weight:.bold,design:.rounded))
                        Text(verbatim:version)
                            .font(.system(size:13,weight:.medium,design:.monospaced))
                            .foregroundStyle(.mint)
                        stripes.padding(.vertical, 6)
                        HStack(spacing:5) {
                            Text(verbatim:"Developed by")
                                .font(.system(size:15,weight:.medium,design:.rounded))
                                .foregroundStyle(Color(red:0.79,green:0.83,blue:1))
                            Text(verbatim:"Ricardo Saraiva")
                                .font(.system(size:17,weight:.bold,design:.rounded))
                        }
                        .accessibilityElement(children:.combine)
                    }.frame(height:142)
                }
                contacts.frame(height:46).padding(.bottom,16)
            }
        }
        .frame(width:420,height:330)
        .foregroundStyle(.white)
        .environment(\.colorScheme,.dark)
    }

    private var demo: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 24.0, paused: reduceMotion)) { tick in
            let time = reduceMotion ? 0.0 : tick.date.timeIntervalSinceReferenceDate
            VStack(spacing: 11) {
                Text(verbatim:"LOAD \"\"")
                    .font(.system(size:13,weight:.bold,design:.monospaced))
                    .foregroundStyle(.mint)
                HStack(spacing: 1) {
                    ForEach(Array("RickDangerous".enumerated()), id:\.offset) { index, letter in
                        Text(verbatim:String(letter))
                            .font(.system(size:31,weight:.black,design:.rounded))
                            .foregroundStyle(Color(hue:(Double(index)*0.057+0.49).truncatingRemainder(dividingBy:1),
                                                   saturation:0.59,brightness:1))
                            .shadow(color:.purple.opacity(0.65),radius:0,y:3)
                            .offset(y:reduceMotion ? 0 : 7 * sin(time*3 - Double(index)*0.56))
                    }
                }
                .frame(height:54)
                .accessibilityElement(children:.ignore).accessibilityLabel("RickDangerous")
                Text("ZX SPECTRUM   /   AMIGA   /   MiSTer")
                    .font(.system(size:12,weight:.semibold,design:.monospaced))
                stripes
            }
        }
    }
}

private struct ChipShape: Shape {
    func path(in r: CGRect) -> Path {
        var p=Path()
        let w=r.width,h=r.height
        p.move(to:CGPoint(x:0,y:h*0.23))
        p.addLine(to:CGPoint(x:w*0.26,y:0))
        p.addLine(to:CGPoint(x:w*0.93,y:0))
        p.addQuadCurve(to:CGPoint(x:w,y:h*0.06),control:CGPoint(x:w,y:0))
        p.addLine(to:CGPoint(x:w,y:h*0.94))
        p.addQuadCurve(to:CGPoint(x:w*0.92,y:h),control:CGPoint(x:w,y:h))
        p.addLine(to:CGPoint(x:w*0.08,y:h))
        p.addQuadCurve(to:CGPoint(x:0,y:h*0.94),control:CGPoint(x:0,y:h))
        p.addLine(to:CGPoint(x:0,y:h*0.51));p.addLine(to:CGPoint(x:w*0.07,y:h*0.46))
        p.addLine(to:CGPoint(x:w*0.07,y:h*0.37));p.addLine(to:CGPoint(x:0,y:h*0.37))
        p.closeSubpath()
        return p
    }
}

struct CardArt: View {
    let color: Color
    let capacity: String
    var height: CGFloat = 57
    var body: some View {
        let w=height*0.76
        ZStack {
            LinearGradient(colors:[Color(white:0.28),Color(white:0.13),Color(white:0.055)],startPoint:.topLeading,endPoint:.bottomTrailing)
            VStack(spacing:0) {
                HStack(spacing:w*0.021) {
                    ForEach(0..<7,id:\.self) { n in
                        RoundedRectangle(cornerRadius:0.7).fill(LinearGradient(colors:[Color(red:0.77,green:0.48,blue:0.15),Color(red:1,green:0.87,blue:0.51)], startPoint:.top,endPoint:.bottom))
                            .frame(width:w*0.07,height:height*(n==2 || n==5 ? 0.195 : 0.15))
                    }
                }.padding(.leading,w*0.18).padding(.top,height*0.04)
                Spacer()
                Text("MiSTer").font(.system(size:w*0.19,weight:.black,design:.rounded)).italic()
                Rectangle().fill(color.gradient).frame(height:height*0.078).rotationEffect(.degrees(-9))
                    .padding(.vertical,height*0.048)
                Text(capacity).font(.system(size:w*0.16,weight:.bold,design:.rounded)).lineLimit(1).minimumScaleFactor(0.65)
            }.padding(.bottom,height*0.095)
        }.frame(width:w,height:height).foregroundStyle(.white).clipShape(ChipShape())
            .overlay(ChipShape().stroke(.white.opacity(0.26),lineWidth:0.8))
            .shadow(color:.black.opacity(0.21),radius:3,y:2).accessibilityHidden(true)
    }
}

private struct StudioMark: View {
    let image: NSImage?
    let title: String
    @Environment(\.colorScheme) private var scheme
    static let mister = load("MiSTer", "svg")
    static let xtreme = load("XTREME", "png")

    private static func load(_ name: String, _ ext: String) -> NSImage? {
        if let url = Bundle.main.url(forResource: name, withExtension: ext),
           let image = NSImage(contentsOf: url) { return image }
        guard Bundle.main.bundleURL.pathExtension != "app" else { return nil }
        let folder = ProcessInfo.processInfo.environment["MISTER_PREVIEW_RESOURCES"]
            ?? FileManager.default.currentDirectoryPath
        let url = URL(fileURLWithPath: folder, isDirectory: true).appendingPathComponent(name + "." + ext)
        return NSImage(contentsOf: url)
    }

    var body: some View {
        if let image {
            let mark = Image(nsImage: image).renderingMode(.original).resizable()
                .interpolation(.high).scaledToFit().accessibilityLabel(Text(title))
            if scheme == .dark {
                Image(nsImage: image).renderingMode(.template).resizable()
                    .interpolation(.high).scaledToFit().foregroundStyle(Color.white)
                    .accessibilityLabel(Text(title))
            } else { mark }
        } else {
            Text(title).font(.headline)
        }
    }
}

// Each square represents one percent of the job. Groups of ten keep the scale
// readable on the compact multi-card layout as well as the full-width panel.
private let spectrumInk: [Color] = [
    Color(red:1,green:0.22,blue:0.40), Color(red:1,green:0.52,blue:0.14),
    Color(red:1,green:0.84,blue:0.10), Color(red:0.18,green:0.95,blue:0.52),
    Color(red:0.04,green:0.85,blue:1.00), Color(red:0.38,green:0.59,blue:1.0),
    Color(red:0.79,green:0.51,blue:1)
]

extension Lane {
    var unverifiedResult: Bool { write && !backup && state == "done" && verification == .off }
    var ejectionNotice: String {
        L(fullFormat ? "Montado · sem verificação do volume" : "Ejetado · sem verificação dos dados")
    }
    // The access probe reports 0.11. The first surface-write event starts at 0.12.
    // Preserve the last known progress once formatting or backup reading has begun.
    var failedBeforeTransfer: Bool {
        guard state == "error" else { return false }
        if accessTest { return true }
        if backup { return fraction < 0.03 }
        return write && fraction < 0.12
    }
}

struct SpectrumBlocks: View {
    let lane: Lane?
    let compact: Bool
    var body: some View {
        let preflightFailure = lane?.failedBeforeTransfer == true
        let count = preflightFailure ? 0 : max(0,min(100,lane?.pct ?? 0))
        let complete = lane?.good == true
        let unchecked = lane?.unverifiedResult == true
        let stopped = !preflightFailure && (lane?.state == "error" || lane?.state == "cancelled")
        return Canvas { ctx,size in
            let gap: CGFloat = compact ? 1 : 2
            let gutter: CGFloat = compact ? 2 : 5
            let width = (size.width - 49*gap - 4*gutter) / 50
            let height = (size.height - gap) / 2
            guard width > 1, height > 2 else { return }
            for n in 0..<100 {
                let column=n%50
                let x=CGFloat(column)*(width+gap)+CGFloat(column/10)*gutter
                let y=CGFloat(n/50)*(height+gap)
                let frame=CGRect(x:x,y:y,width:width,height:height)
                let shape=Path(roundedRect:frame,cornerRadius:compact ? 0.85 : 1.5)
                let color: Color
                if n < count {
                    color = unchecked ? .orange : complete ? Color(red:0.10,green:0.94,blue:0.70) : spectrumInk[column/10]
                } else if stopped && n == count { color = .red }
                else { color = Color(red:0.115,green:0.16,blue:0.24) }
                ctx.fill(shape,with:.color(color))
                let bright = n<count ? 0.50 : 0.10
                let inset:CGFloat = compact ? 0.4 : 1
                ctx.fill(Path(CGRect(x:x+inset,y:y+1,width:width-inset*2,height:1)),with:.color(.white.opacity(bright)))
                ctx.fill(Path(CGRect(x:x+inset,y:frame.maxY-2,width:width-inset*2,height:1)),with:.color(.black.opacity(0.32)))
                if n == count && lane?.active == true && (lane?.fraction ?? -1) >= 0 {
                    ctx.stroke(shape,with:.color(.white.opacity(0.85)),lineWidth:1)
                }
            }
        }.padding(compact ? 4 : 6).background(Color.studioInk,in:RoundedRectangle(cornerRadius:compact ? 5 : 7))
    }
}

struct SpectrumStages: View {
    @ObservedObject var model: StudioModel
    let names: [String]
    let step: Int
    let lane: Lane
    let readbackIndex: Int?
    var body: some View {
        HStack(spacing:5) {
            ForEach(names.indices,id:\.self) { index in
                if index == readbackIndex && lane.hasReadbackControl {
                    ReadbackButton(model:model,lane:lane) { stage(index) }
                        .frame(maxWidth:.infinity)
                } else {
                    stage(index)
                }
            }
        }
    }
    private func stage(_ index:Int) -> some View {
        let done = lane.good || index < step
        let current = !done && index == step
        let failed = current && (lane.state=="error" || lane.state=="cancelled")
        let adjustable = index == readbackIndex && lane.hasReadbackControl
        let skipped = index == readbackIndex && !lane.readbackStage.isEmpty && !lane.readbackEnabled
        let stripe = failed ? Color.red : skipped ? .orange : spectrumInk[index%7]
        let ink: Color = current ? .white : skipped ? .orange : adjustable ? .accentColor : done ? .primary : .secondary
        return HStack(spacing:adjustable ? 3 : 5) {
            if adjustable && lane.readbackPending {
                ProgressView().controlSize(.mini)
            } else if skipped {
                Image(systemName:"shield.slash.fill").foregroundStyle(.orange)
            } else if done {
                Image(systemName:lane.unverifiedResult ? "circle.fill" : "checkmark.circle.fill")
                    .foregroundStyle(lane.unverifiedResult ? Color.orange : Color.studioMint)
            } else if failed {
                Image(systemName:"exclamationmark.triangle.fill").foregroundStyle(.red)
            } else {
                Text(String(format:"%02d",index+1)).font(.system(size:10,weight:.bold,design:.monospaced))
                    .foregroundStyle(current ? stripe : Color.secondary)
            }
            Text(skipped ? L(adjustable ? "Desligada" : "Omitida") : names[index])
                .lineLimit(1).minimumScaleFactor(0.76)
            if adjustable { Image(systemName:"chevron.down").font(.system(size:9,weight:.bold)) }
        }
        .font(.system(size:12,weight:current || adjustable ? .bold : .medium))
        .foregroundStyle(ink)
        .frame(maxWidth:.infinity,minHeight:30)
        .background(current ? Color.studioInk : adjustable ? ink.opacity(0.12) : .secondary.opacity(0.085))
        .overlay(alignment:.bottom) {
            if current {
                HStack(spacing:0) {
                    ForEach(0..<5,id:\.self) { i in Rectangle().fill(failed ? Color.red : spectrumInk[i]) }
                }.frame(height:3)
            } else {
                Rectangle().fill(stripe.opacity(done ? 0.88 : 0.30)).frame(height:2)
            }
        }.clipShape(RoundedRectangle(cornerRadius:5))
        .help(skipped ? L("Sem verificação dos dados") : names[index])
    }
}
