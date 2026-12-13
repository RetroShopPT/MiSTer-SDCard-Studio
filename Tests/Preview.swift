// Renderizador separado. Não chama start(), verify() nem approve().
import AppKit
import SwiftUI

@main struct ProductionPreview {
    @MainActor static func main() {
        NSApplication.shared.setActivationPolicy(.accessory)
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("MiSTerPreview-"+UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:dir) }
        let model=StudioModel(history:HistoryStore(file:dir.appendingPathComponent("sample.jsonl")))
        let options=CommandLine.arguments
        if let language=options.first(where: { StudioLanguage.supported.contains($0) }) { StudioLanguage.overrideForTests=language }
        let multi=options.contains("multi")
        let empty=options.contains("empty")
        let idle=options.contains("idle")
        let backup=options.contains("backup")
        let done=options.contains("done")
        model.mode=backup ? .backup : multi ? .multi : .single
        model.eraseMode = options.contains("quick") ? .quick : .full
        model.verification = options.contains("data") ? .data : options.contains("off") ? .off : .full
        model.compressBackup = !options.contains("raw")
        let destination=URL(fileURLWithPath:"/Users/example/MiSTer-2026-12-10.img"+(model.compressBackup ? ".gz" : ""))
        model.source=URL(fileURLWithPath:"/Users/example/MiSTer-SD-Masters/MiSTer-2026-11-23",isDirectory:true)
        let labels=["SDXC 01","SDXC 02","SDXC 03","SDXC 04","SDXC 05","SDXC 06","SDXC 07","SDXC 08"]
        let capacities=["128 GB","128 GB","256 GB","64 GB"]
        let phases=["Cartão preparado e ejetado","A verificar o cartão","A copiar a MiSTer","A formatar o cartão completo"]
        let speeds=[0.0,42.8,34.9,38.2], fractions=[1.0,0.87,0.64,0.291]
        if options.contains("image") {
            model.format = .image
            model.source = URL(fileURLWithPath:"/Users/example/MiSTer-Backup.img.xz")
        }
        if options.contains("fusion") {
            model.format = .fusion
            // Only these explicit fixture flags simulate release notices. No network access.
            if options.contains("unchecked") {
                model.fusionStatus = nil
            } else if options.contains("new-release") {
                model.fusionStatus = FusionReleaseStatus(newerTag:"v2.11",archive:.unchanged,latestKnown:true)
            } else if options.contains("replaced") {
                model.fusionStatus = FusionReleaseStatus(newerTag:nil,archive:.republished,latestKnown:true)
            } else if options.contains("offline") {
                model.fusionStatus = FusionReleaseStatus.compare(latest:nil,pinned:nil)
            } else {
                model.fusionStatus = FusionReleaseStatus(newerTag:nil,archive:.unchanged,latestKnown:true)
            }
            model.source = options.contains("no-zip") ? nil : URL(fileURLWithPath:"/demo/mr-fusion-v2.10.img.zip")
        }
        model.cached = !empty && !idle
        let count=empty ? 0 : (multi ? (options.contains("eight") ? 8 : 4) : 1)
        for i in 0..<count {
            let k=multi ? i%4 : backup ? 1 : 2
            let card=SDCard(id:String(i),disk:"disk\(i+8)",label:backup ? "MiSTer_Data" : labels[i],capacity:capacities[k],bus:"USB",reader:"USB 3.0 Card Reader",used:backup ? "8,8 GB" : "14 MB",detail:"ExFAT")
            if !multi { model.singleID=card.id }
            if idle { model.cards.append(card);model.checked.insert(card.id);continue }
            var lane=Lane(card:card,batch:"example",write:true,start:Date().addingTimeInterval(-3378))
            lane.eraseMode=model.eraseMode
            lane.verification=model.verification
            lane.raw=model.format == .image
            lane.phase=lane.raw ? ["Imagem verificada e ejetada","A verificar a imagem","A gravar a imagem","A formatar o cartão completo"][k] : phases[k]
            lane.state=k==0 ? "done" : "working"
            if k==0 {
                lane.end=Date().addingTimeInterval(-68)
                model.history.record(card:card,source:model.masterName,result:"done",bytes:8807035218,started:Date().addingTimeInterval(-3310),message:"Cartão verificado")
            }
            lane.speed=speeds[k]*1e6
            lane.fraction=fractions[k]
            lane.eta=[0.0,82,124,422][k]
            lane.detail=k==0 ? "27 541 ficheiros verificados · 8,8 GB" : "13 419 de 27 541 ficheiros · 4,2 GB de 8,8 GB · 34,9 MB/s · faltam cerca de 2 min 4 s"
            if lane.raw { lane.detail = k==0 ? "Imagem validada · 8,8 GB" : "4,2 GB de 8,8 GB · 34,9 MB/s · faltam cerca de 2 min 4 s" }
            lane.log="11:44:00   ["+card.disk+"]  "+lane.phase
            if model.format == .fusion {
                lane.raw=true
                lane.phase="A conferir a formatação"
                lane.fraction=0.416
                lane.eta=696
                lane.speed=98400000
                lane.detail="120,7 GB de 256 GB · 98,4 MB/s · faltam cerca de 22 min 55 s"
            }
            if backup {
                lane.backup = true
                lane.write = false
                lane.start = Date().addingTimeInterval(-1013)
                lane.fraction = done ? 1 : 0.523
                lane.state = done ? "done" : "working"
                lane.phase = done ? "Backup verificado" : "A ler o cartão"
                if done {
                    lane.end = Date()
                    model.savedBackup = destination
                    lane.detail = "Cartão ejetado. · SHA-256 "+String(repeating:"9e9dedb4",count:8)
                } else {
                    model.backupURL = destination
                    lane.detail = "95,6 GB de 128 GB · 94,4 MB/s · faltam cerca de 5 min 43 s"
                }
            }
            model.lanes[card.id]=lane
        }
        model.log = multi ? """
        11:43:10   [disk10]  Arranque verificado · MBR 0xA2 e U-Boot confirmados por releitura.
        11:43:12   [disk10]  A copiar a MiSTer · 27 541 ficheiros
        11:43:22   [disk9]   A verificar o cartão · 27 541 ficheiros
        11:43:45   [disk8]   Limpeza concluída · 2 ficheiros de metadados removidos.
        11:43:47   [disk8]   Cartão preparado e ejetado · Já podes retirar o cartão.
        """ : """
        10:47:10   [disk8]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
        10:47:21   [disk8]  Origem verificada · 27 541 ficheiros
        10:47:23   [disk8]  A formatar o cartão completo · Escrita de zeros em todos os setores
        11:18:41   [disk8]  A conferir a formatação · Leitura integral dos setores
        11:42:50   [disk8]  A criar partições · Formatação completa confirmada por releitura. A preparar o exFAT.
        11:43:02   [disk8]  A instalar o U-Boot · A confirmar as posições físicas e a tabela MBR.
        11:43:10   [disk8]  Arranque verificado · MBR 0xA2 e U-Boot confirmados por releitura.
        11:43:12   [disk8]  A copiar a MiSTer · 27 541 ficheiros
        """
        if model.format == .image {
            model.log = """
            10:47:10   [disk8]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
            10:47:21   [disk8]  A descomprimir a imagem · MiSTer-Backup.img.xz
            10:48:55   [disk8]  Imagem verificada · 8,8 GB
            10:48:56   [disk8]  A formatar o cartão completo · Escrita de zeros em todos os setores
            11:18:41   [disk8]  A conferir a formatação · Leitura integral dos setores
            11:43:12   [disk8]  A gravar a imagem · A manter as partições e o arranque originais.
            """
        }
        if model.format == .fusion {
            model.log = """
            10:47:10   [disk8]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
            10:47:11   [disk8]  A conferir o Mr. Fusion · A validar a versão 2.10 do instalador.
            10:47:12   [disk8]  A descomprimir a imagem · mr-fusion-v2.10.img.zip
            10:47:13   [disk8]  Imagem verificada · 125,8 MB
            10:47:14   [disk8]  A confirmar o acesso · A testar o leitor antes da formatação completa.
            10:47:16   [disk8]  A formatar o cartão completo · Escrita de zeros em todos os setores
            11:23:02   [disk8]  A conferir a formatação · Leitura integral dos setores
            """
        }
        if empty || idle { model.log="11:10:12   "+L("Sessão iniciada. A gravação requer confirmação dos destinos.") }
        if backup && !empty && !idle {
            model.log = """
            11:10:03   [disk8]  A confirmar o cartão de origem · A identificar o leitor e o cartão.
            11:10:04   [disk8]  A aguardar autorização · Confirma a leitura do cartão no macOS.
            11:10:10   [disk8]  Autorização confirmada · Acesso ao cartão só para leitura.
            11:10:10   [disk8]  A desmontar o cartão · Acesso ao cartão só para leitura.
            11:10:13   [disk8]  A ler o cartão · 128 GB
            """
            if done { model.log += "\n11:32:45   [disk8]  A verificar o backup · 128 GB\n11:36:09   [disk8]  Backup verificado · Cartão ejetado." }
        }
        if backup && (idle || empty) { model.log = "11:10:12   Acesso ao cartão só para leitura." }
        if options.contains("clone") {
            let src = SDCard(id:"read-8",disk:"disk8",label:"MiSTer_Data",capacity:"128 GB",bus:"Secure Digital",reader:"Leitor SD integrado",used:"8,8 GB",detail:"ExFAT · 119,2 GB livres",bytes:128000000000)
            let dst = SDCard(id:"write-9",disk:"disk9",label:"SDXC 02",capacity:"256 GB",bus:"USB",reader:"USB 3.0 Card Reader",used:"0 MB",detail:"ExFAT · 256 GB livres",bytes:256000000000)
            model.mode = .clone
            model.lanes.removeAll()
            model.cards.removeAll()
            model.updateCloneCards(sources:empty ? [] : [src],targets:empty ? [] : [dst])
            if !empty {
                model.pickCloneSource(src.id)
                model.pickCloneTarget(dst.id)
            }
            if !empty && !idle {
                var lane = Lane(card:dst,batch:"example",write:true,start:Date().addingTimeInterval(-6412))
                lane.eraseMode=model.eraseMode
                lane.verification=model.verification
                lane.cloneSource = src
                lane.phase = done ? "Cartão preparado e ejetado" : "A copiar a MiSTer"
                lane.state = done ? "done" : "working"
                lane.fraction = done ? 1 : 0.64
                lane.detail = done ? "27 541 ficheiros verificados · 8,8 GB" : "13 419 de 27 541 ficheiros · 4,2 GB de 8,8 GB · 34,9 MB/s · faltam cerca de 2 min 4 s"
                if done { lane.end = Date() }
                model.lanes[dst.id] = lane
                model.log = """
                09:10:00   [disk9]  Clonar · MiSTer_Data (disk8) → SDXC 02 (disk9)
                09:10:45   [disk9]  Clonagem analisada · 27 541 ficheiros · 8,8 GB
                09:12:08   [disk9]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
                09:12:09   [disk9]  A formatar o cartão completo · Escrita de zeros em todos os setores
                10:37:12   [disk9]  A conferir a formatação · Leitura integral dos setores
                10:54:21   [disk9]  A criar partições · Formatação completa confirmada por releitura. A preparar o exFAT.
                10:54:39   [disk9]  Arranque verificado · MBR 0xA2 e U-Boot confirmados por releitura.
                10:54:42   [disk9]  A copiar a MiSTer · 27 541 ficheiros
                """
                if done { model.log += "\n11:02:36   [disk9]  A verificar o cartão · 27 541 ficheiros\n11:06:01   [disk9]  Cartão preparado e ejetado · 27 541 ficheiros verificados" }
            }
        }
        if options.contains("format"), let first = model.lanes.values.first {
            model.mode = .single
            model.format = .mister
            model.source = nil
            model.cached = false
            var sample = first
            sample.fullFormat = true
            sample.write = true
            sample.fraction = 0.76
            sample.phase = "A conferir a formatação"
            sample.detail = "114,3 GB de 256 GB · 88,4 MB/s · faltam cerca de 26 min 43 s"
            sample.speed = 88400000
            sample.eta = 1603
            sample.start = Date().addingTimeInterval(-5492)
            model.lanes = [sample.id:sample]
            model.log = """
            11:01:01   [disk8]  Formatação completa · SDXC 01 · 256 GB → MISTER_SD · exFAT
            11:01:02   [disk8]  A aguardar autorização · Confirma os destinos no pedido do macOS.
            11:01:10   [disk8]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
            11:01:11   [disk8]  A confirmar o acesso · A testar o leitor antes da formatação completa.
            11:01:12   [disk8]  A formatar o cartão completo · Escrita de zeros em todos os setores
            12:11:00   [disk8]  A conferir a formatação · Leitura integral dos setores
            """
        }
        // Synthetic states only. The preview has no command channel or device.
        if options.contains("readback") || options.contains("copy") {
            if let id=model.lanes.keys.first, var sample=model.lanes[id] {
                let reading=options.contains("readback")
                sample.readbackStage = reading ? "verify" : "copy"
                sample.readbackEnabled = !options.contains("skip")
                sample.start=Date().addingTimeInterval(reading ? -755 : -492)
                sample.phase = reading ? "A verificar o cartão" : "A copiar a MiSTer"
                sample.speed = reading ? 42.8e6 : 13.7e6
                sample.fraction = reading ? 0.89 : 0.70
                sample.eta = reading ? 82 : 191
                sample.detail = reading ? "18 262 de 27 541 ficheiros · 5,3 GB de 8,8 GB · 42,8 MB/s · faltam cerca de 1 min 22 s" : "26 935 de 27 541 ficheiros · 6,2 GB de 8,8 GB · 13,7 MB/s · faltam cerca de 3 min 11 s"
                model.lanes[id] = sample
                model.log = """
                10:10:03   [disk8]  Autorização confirmada · Acesso limitado aos destinos confirmados nesta operação.
                10:10:11   [disk8]  Origem verificada · 27 541 ficheiros
                10:10:14   [disk8]  Formatação rápida · O espaço não utilizado pode conservar dados antigos.
                10:10:15   [disk8]  A criar partições · A preparar o exFAT.
                10:10:20   [disk8]  A instalar o U-Boot · A confirmar as posições físicas e a tabela MBR.
                10:10:24   [disk8]  Arranque verificado · MBR 0xA2 e U-Boot confirmados por releitura.
                10:10:28   [disk8]  A copiar a MiSTer · 27 541 ficheiros
                """
                if reading { model.log += "\n10:19:36   [disk8]  A sincronizar · 8,8 GB\n10:19:49   [disk8]  A verificar o cartão · 27 541 ficheiros" }
            }
        }
        // A real extraction-phase fixture; this renderer never opens a real archive or card.
        if options.contains("decrunch") {
            model.cached=false
            if model.format == .mister {
                model.source=URL(fileURLWithPath:"/demo/MiSTer-Master.tar.gz")
            }
            for id in Array(model.lanes.keys) {
                guard var sample=model.lanes[id] else { continue }
                sample.state="working"
                sample.end=nil
                sample.start=Date().addingTimeInterval(-17)
                sample.phase = options.contains("decrunch-finished") ? "A verificar os ficheiros" : model.format == .mister ? "A extrair a cópia" : "A descomprimir a imagem"
                sample.fraction=0.057
                sample.detail=model.format == .mister ? "games/Amiga/Workbench.adf" : "69,2 MB"
                sample.speed=0
                sample.eta=nil
                sample.readbackStage=""
                sample.cancelling=options.contains("decrunch-cancelled")
                model.lanes[id]=sample
            }
            model.log="""
            08:15:00   [disk8]  A confirmar os destinos · A verificar a identidade dos cartões.
            08:15:01   [disk8]  A validar o arquivo · MiSTer-Master.tar.gz
            08:15:05   [disk8]  A extrair a cópia · games/Amiga/Workbench.adf
            """
        }
        for id in Array(model.lanes.keys) {
            guard var item=model.lanes[id], item.supportsReadback, item.active, item.readbackStage.isEmpty else { continue }
            if item.phaseKey == "A verificar o cartão" { item.readbackStage = "verify" }
            if item.phaseKey == "A copiar a MiSTer" || item.phaseKey == "A gravar a imagem" { item.readbackStage = "copy" }
            model.lanes[id] = item
        }
        if StudioLanguage.code != "pt" {
            model.log = model.log.split(separator:"\n").map { item in
                if let index = item.firstIndex(of:"]") {
                    let parts = String(item[item.index(after:index)...]).trimmingCharacters(in:.whitespaces).components(separatedBy:" · ")
                    return String(item[...index])+"  "+parts.map { E($0) }.joined(separator:" · ")
                }
                return E(String(item))
            }.joined(separator:"\n")
        }
        let w:CGFloat=options.contains("eight") ? 1390 : options.contains("small") ? 830 : 1070
        let h:CGFloat=options.contains("small") ? 715 : 826
        let frame=NSRect(x:0,y:0,width:w,height:h)
        let host=NSHostingView(rootView:StudioView(model:model).frame(width:w,height:h))
        let window=NSWindow(contentRect:frame,styleMask:[.titled,.closable,.resizable],backing:.buffered,defer:false)
        window.contentView=host
        window.appearance=NSAppearance(named:options.contains("dark") ? .darkAqua : .aqua)
        host.frame=frame
        window.layoutIfNeeded()
        window.displayIfNeeded()
        let until=Date().addingTimeInterval(0.38)
        while Date()<until { RunLoop.current.run(mode:.default,before:Date().addingTimeInterval(0.05)) }
        host.layoutSubtreeIfNeeded()
        if let img=host.bitmapImageRepForCachingDisplay(in:host.bounds) {
            host.cacheDisplay(in:host.bounds,to:img)
            let data=img.representation(using:.png,properties:[:])!
            try! data.write(to:URL(fileURLWithPath:options[1]))
            print("Rendered",img.pixelsWide,img.pixelsHigh,data.count)
        }
    }
}
