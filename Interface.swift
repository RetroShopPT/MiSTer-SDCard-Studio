import SwiftUI
import AppKit

@MainActor
struct StudioView: View {
    @ObservedObject var model: StudioModel
    @State private var approval: Approval?
    @State private var formatApproval: FullFormatPlan?
    @State private var history=false
    @State private var accessHelp=false
    @State private var toStop: Lane?
    @State private var expanded=true
    private var multi: Bool { model.mode == .multi }
    private var backup: Bool { model.mode == .backup }
    private var clone: Bool { model.mode == .clone }
    private var count: Int { model.chosen.count }
    private var modePicker: some View {
        Picker(L("Modo"), selection: Binding(get: { model.mode.rawValue }, set: { value in
            guard !model.busy && !model.downloading && !model.refreshing else {return}
            if let mode=StudioMode(rawValue:value) { model.switchMode(mode) }
        })) {
            ForEach(StudioMode.allCases) { mode in Text(mode.name).tag(mode.rawValue) }
        }.labelsHidden()
    }
    var body: some View {
        VStack(spacing:0) {
            BrandStrip()
            HStack(spacing:12) {
                modePicker.pickerStyle(.segmented).layoutPriority(1)
                .disabled(model.busy || model.downloading || model.refreshing)
                .help(L("A mudança de modo fica bloqueada durante uma operação."))
                
                Spacer(minLength: 4)
                TodayView(history:model.history) { history=true }
            }.padding(.horizontal,24).padding(.vertical,12)
            Divider()
                if model.mode == .single, let card=model.primary?.card {
                    HStack(spacing:8) {
                        Image(systemName:card.previewInstallation == "prepared" ? "checkmark.circle.fill" : "info.circle")
                            .foregroundStyle(card.previewInstallation == "prepared" ? Color.green : Color.secondary)
                        Text(card.previewInstallation == "prepared" ? (StudioLanguage.code == "pt" ? "Instalação MiSTer reconhecida" : "MiSTer installation recognised") :
                             card.previewInstallation == "notPrepared" ? (StudioLanguage.code == "pt" ? "Cartão por preparar" : "Card needs preparation") :
                             (StudioLanguage.code == "pt" ? "Instalação MiSTer não confirmada" : "MiSTer installation not confirmed"))
                            .font(.callout.weight(.medium))
                        Spacer()
                        Text(card.displayLabel+" · "+card.displayCapacity).font(.caption).foregroundStyle(.secondary)
                    }.padding(.horizontal,24).padding(.vertical,5)
                }
                VStack(spacing:0) {
            if !model.error.isEmpty { errorBanner }
            GeometryReader { proxy in
                ScrollView {
                    VStack(alignment:.leading,spacing:13) {
                        if clone {
                            ClonePanel(model:model,stop:stop)
                        } else {
                            if backup { BackupPanel(model:model) }
                            else if !multi && model.primary?.fullFormat == true && model.busy {
                                Label((model.primary?.eraseMode ?? model.eraseMode).name+" · MISTER_SD · exFAT",systemImage:"eraser.fill")
                                    .font(.headline).studioPanel()
                            } else { sourceControls }
                            deviceBar
                            if !backup, let review=model.currentSourceReview,
                               review.active || (multi ? model.visible.isEmpty : model.primary == nil) {
                                SourceReviewPanel(model:model,review:review)
                            } else if multi { grid(width:proxy.size.width) }
                            else if let lane=model.primary { LanePanel(model:model,lane:lane,stop:stop,single:true) }
                            else { emptyState }
                        }
                        journal(height:logHeight(proxy.size.height))
                    }.padding(.horizontal,24).padding(.vertical,15)
                        .frame(width:proxy.size.width,alignment:.topLeading)
                }
                .frame(width:proxy.size.width,height:proxy.size.height,alignment:.top)
                .clipped()
            }.clipped()
            Divider()
            if clone { cloneControls }
            else if backup { backupControls }
            else { controls }
                }
        }
        .overlay(alignment:.top) {
            if !model.ejectNotice.isEmpty {
                Label(model.ejectNotice,systemImage:"eject.fill")
                    .font(.headline).padding(.horizontal,16).padding(.vertical,9)
                    .background(.regularMaterial,in:Capsule()).shadow(radius:5).padding(.top,12)
                    .allowsHitTesting(false)
            }
        }
        .background(Color(nsColor:.windowBackgroundColor))
        .frame(minWidth:830,minHeight:610)
        .sheet(item:$approval) { plan in ApprovalSheet(model:model,plan:plan) }
        .sheet(item:$formatApproval) { plan in FullFormatSheet(model:model,plan:plan) }
        .sheet(isPresented:$accessHelp) { AccessHelpView(busy:model.busy) }
        .sheet(isPresented:$history) { HistoryView(store:model.history) }
        .alert(stopTitle,isPresented:Binding(get:{toStop != nil},set:{if !$0 { toStop=nil }}),presenting:toStop) { lane in
            Button(L("Continuar"),role:.cancel) {}
            Button(L("Cancelar operação"),role:.destructive) { model.cancel(lane) }
        } message: { lane in
            if lane.fullFormat {
                Text(L("Se parares agora, o cartão poderá ficar inutilizável até o voltares a formatar. Aguarda o fim da operação antes de o retirar."))
            } else if clone && lane.write {
                Text(L("A origem fica intacta. O destino poderá ficar incompleto. Aguarda o fim da operação antes de desligar os leitores."))
            } else if lane.backup || clone {
                Text(L("O cartão fica intacto. Mantém o leitor ligado até a operação parar."))
            } else {
                Text(lane.write ? L("O cartão poderá ficar incompleto. Aguarda que a operação pare antes de mexer no leitor. Os outros cartões continuam.") : L("O cartão fica intacto. As restantes operações continuam."))
            }
        }
    }
    private var errorBanner: some View {
        let key = "O macOS bloqueou o acesso direto ao cartão."
        let blocked = ([key] + (StudioLanguage.all[key] ?? [])).contains { model.error.contains($0) }
        return HStack(alignment:.center,spacing:12) {
            Image(systemName:"exclamationmark.triangle.fill").foregroundStyle(.red)
            Text(model.error)
                .textSelection(.enabled).lineLimit(3).fixedSize(horizontal:false,vertical:true)
                .frame(maxWidth:.infinity,alignment:.leading).help(model.error)
            if blocked {
                Button(L("Permissões…")) { accessHelp=true }.fixedSize()
            }
            Button { model.error="" } label: {
                Image(systemName:"xmark.circle.fill").font(.system(size:16)).foregroundStyle(.secondary)
            }.buttonStyle(.plain).accessibilityLabel(L("Fechar aviso"))
        }
        .padding(.horizontal,24).padding(.vertical,11)
        .frame(maxWidth:.infinity,minHeight:46)
        .background(Color.red.opacity(0.075))
        .background(Color(nsColor:.windowBackgroundColor).opacity(1))
        .overlay(alignment:.bottom) { Divider() }
        .fixedSize(horizontal:false,vertical:true).layoutPriority(1).zIndex(1)
    }
    @ViewBuilder private var sourceControls: some View {
        SourcePanel(model:model).equatable()
        if model.primary?.fullFormat != true && model.format == .fusion {
            FusionNotice(status:model.fusionStatus,checking:model.checkingFusion,
                         locked:model.busy || model.downloading,retry:model.checkFusionRelease)
        } else if model.primary?.fullFormat != true && model.format == .image {
            Label(model.source == nil ? L("Escolhe IMG, RAW, ISO, IMG.XZ, IMG.GZ ou ZIP com uma única imagem.") : L("Gravação integral · As partições da imagem são preservadas. O espaço restante fica por alocar."),systemImage:"externaldrive.badge.checkmark")
                .font(.callout).foregroundStyle(.secondary)
        }
    }
    private var stopTitle: String {
        L("Cancelar a operação em %@?").replacingOccurrences(of:"%@",with:toStop?.card.disk ?? "")
    }
    private func stop(_ l: Lane) { toStop=l }
    private func columns(_ width: CGFloat) -> Int {
        let n=model.visible.count
        if (n == 3 || n == 6) && width>=1010 { return 3 }
        if n>=7 && width>=1320 { return 4 }
        if n>=5 && width>=1010 { return 3 }
        return n < 2 ? 1 : 2
    }
    @ViewBuilder private func grid(width: CGFloat) -> some View {
        if model.visible.isEmpty { emptyState }
        else {
            LazyVGrid(columns:Array(repeating:GridItem(.flexible(),spacing:12),count:columns(width)),spacing:12) {
                ForEach(model.visible) { row in
                    LanePanel(model:model,lane:row,stop:stop)
                }
            }
        }
    }
    private var emptyState: some View {
        VStack(spacing:9) {
            Group {
                if backup {
                    BackupArt()
                } else {
                    HStack(spacing:-1) {
                        if multi { CardArt(color:.cyan,capacity:"SD",height:62).rotationEffect(.degrees(-14)).offset(x:6,y:6) }
                        CardArt(color:Color.studioPink,capacity:"SD",height:72)
                        if multi { CardArt(color:.orange,capacity:"SD",height:62).rotationEffect(.degrees(14)).offset(x:-6,y:6) }
                    }
                }
            }.padding(.bottom,6)
            Text(model.cards.isEmpty ? (multi ? L("Liga os leitores ao Mac") : L("Insere um cartão SD")) : L(backup ? "Escolhe o cartão de origem" : "Escolhe o cartão de destino"))
                .font(.system(size:17,weight:.semibold,design:.rounded))
            Text(backup ? L("Seleciona o cartão e escolhe onde guardar a imagem.") : multi ? L("Seleciona até oito cartões. Cada novo lote exige confirmação.") : L("A preparação só começa depois de confirmares o destino."))
                .foregroundStyle(.secondary).multilineTextAlignment(.center)
        }.frame(maxWidth:.infinity,minHeight:165).studioPanel()
    }
    private var deviceBar: some View {
        HStack(spacing:11) {
            Text(backup ? L("Cartão de origem") : multi ? L("Cartões de destino") : L("Cartão de destino")).font(.headline)
            if multi {
                if model.busy {
                    Text(L("%@ em curso").replacingOccurrences(of:"%@",with:String(model.running.count))+" · "+studioRate(model.running.reduce(0.0){$0+$1.speed}))
                        .font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                }
                Spacer()
                if !model.cards.isEmpty && model.cards.count+model.running.count<=8 {
                    Button(count == model.cards.count ? L("Desmarcar todos") : L("Selecionar todos")) {
                        if count == model.cards.count { model.checked.removeAll() }
                        else { model.checked=Set(model.cards.map(\.id)) }
                    }.disabled(model.cards.count+model.running.count>8)
                }
            } else {
                if !model.busy && !model.cards.isEmpty {
                    Picker(L(backup ? "Cartão de origem" : "Destino"),selection:Binding(get:{ model.singleID },set:{ model.chooseDestination($0) })) {
                        Text(L("Selecionar cartão")).tag("")
                        if let l = model.primary, !model.cards.contains(where:{$0.id==l.id}) {
                            Text(l.card.disk+" · "+l.phase).tag(l.id)
                        }
                        ForEach(model.cards) { c in Text(c.displayLabel+" · "+c.displayCapacity+" · "+c.disk).tag(c.id) }
                    }.labelsHidden().frame(maxWidth:320)
                }
                Spacer(minLength:0)
                if !backup && model.cards.count>1 && !model.busy {
                    Button(L("Usar vários cartões")) { model.switchMode(.multi) }.foregroundStyle(.pink)
                }
            }
            if model.mode == .single {
                Button { model.testAccess() } label: {
                    HStack(spacing:5) {
                        switch model.readAccess {
                        case .checking: ProgressView().controlSize(.mini)
                        case .confirmed: Image(systemName:"checkmark.circle.fill").foregroundStyle(.green)
                        case .pending: Image(systemName:"lock.fill").foregroundStyle(.orange)
                        case .failed: Image(systemName:"exclamationmark.triangle.fill").foregroundStyle(.red)
                        case nil: Image(systemName:"checkmark.shield")
                        }
                        Text(model.readAccess == .confirmed ? L("Leitura OK") :
                             model.readAccess == .pending ? L("Teste opcional") :
                             model.readAccess == .checking ? L("A testar…") : L("Testar acesso"))
                            .lineLimit(1)
                    }
                }.disabled(!model.canTestAccess).help(model.readAccess == .pending
                    ? L("Podes avançar para a preparação. Este teste de leitura em separado pode pedir a palavra-passe mais uma vez.")
                    : L("Lê o primeiro setor sem desmontar nem gravar. Requer autorização do macOS."))
                Button { accessHelp=true } label: { Image(systemName:"lock.shield") }
                    .accessibilityLabel(L("Permissões…")).help(L("Permissões…"))
            }
            RefreshReaders(model:model)
        }.frame(height:24)
    }
    private func logHeight(_ height: CGFloat) -> CGFloat {
        let reserve: CGFloat
        if clone { return max(105,height - 442) }
        if backup { return max(110,height - (model.primary?.backup == true ? 483 : 433)) }
        if multi && !model.visible.isEmpty {
            reserve = model.visible.count < 2 ? 364 : 528
        } else { reserve = (model.primary?.write == true && !multi) ? 454 : 404 }
        return max(110,height-reserve-(model.format != .mister ? 29 : 0))
    }
    private func journal(height: CGFloat) -> some View {
        VStack(spacing:8) {
            HStack(spacing:12) {
                Button { expanded.toggle() } label: {
                    HStack(spacing:6) {
                        Image(systemName:expanded ? "chevron.down" : "chevron.right").font(.caption.bold())
                        Text(L("Registo")).font(.headline)
                    }
                }.buttonStyle(.plain)
                if multi {
                    Picker(L("Filtrar por cartão"),selection:$model.filter) {
                        Text(L("Todos")).tag("")
                        ForEach(model.visible.filter{!$0.log.isEmpty}) { l in Text(l.card.disk).tag(l.id) }
                    }.labelsHidden().frame(width:105)
                }
                Spacer()
                ViewThatFits(in:.horizontal) {
                    journalTools(compact:false,icons:false)
                    journalTools(compact:false,icons:true)
                    journalTools(compact:true,icons:true)
                }
            }.controlSize(.small)
            if expanded { MechanicalLog(text:model.currentLog,height:height).id(model.filter) }
        }.onChange(of:model.filter) { _,v in if !v.isEmpty { expanded=true } }
    }

    private var settingsLocked: Bool {
        model.busy || model.scanning || model.refreshing || model.downloading
    }

    private var liveReadback: Lane? {
        guard !multi && !backup, let item = clone ? model.cloneLane : model.primary,
              item.hasReadbackControl else { return nil }
        return item
    }

    private func journalTools(compact: Bool, icons: Bool) -> some View {
        HStack(spacing:compact ? 6 : 10) {
            if backup {
                Label(L("Verificação SHA-256 obrigatória"),systemImage:"lock.shield")
                    .font(.callout).foregroundStyle(.secondary)
            } else {
                HStack(spacing:5) {
                    if compact { Image(systemName:"eraser").foregroundStyle(.secondary) }
                    else { Text(L("Formatação")).font(.callout) }
                    Picker(L("Formatação"),selection:$model.eraseMode) {
                        ForEach(EraseMode.allCases,id:\.self) { option in
                            Text(option.name).tag(option)
                        }
                    }.labelsHidden().pickerStyle(.menu).disabled(settingsLocked)
                }.help(model.eraseMode.note(verification:model.verification))
                if let item = liveReadback {
                    ReadbackButton(model:model,lane:item) {
                        HStack(spacing:5) {
                            if item.readbackPending { ProgressView().controlSize(.mini) }
                            else { Image(systemName:item.readbackEnabled ? "shield.fill" : "shield.slash.fill") }
                            if !compact {
                                Text(L(item.readbackEnabled ? "Verificação ativa" : "Sem verificação dos dados"))
                            }
                            Image(systemName:"chevron.down").font(.system(size:9,weight:.bold))
                        }
                        .foregroundStyle(item.readbackEnabled ? Color.accentColor : Color.orange)
                        .font(.callout.weight(.medium)).padding(.horizontal,8).padding(.vertical,3)
                        .background(.secondary.opacity(0.11),in:RoundedRectangle(cornerRadius:5))
                    }
                } else {
                    HStack(spacing:5) {
                        if model.verification == .off {
                            Image(systemName:"exclamationmark.triangle.fill").foregroundStyle(.orange)
                        } else if compact {
                            Image(systemName:"shield").foregroundStyle(.secondary)
                        }
                        if !compact { Text(L("Verificação")).font(.callout) }
                        Picker(L("Verificação do destino"),selection:$model.verification) {
                            ForEach(VerifyMode.allCases,id:\.self) { option in
                                Text(option.name).tag(option)
                            }
                        }.labelsHidden().pickerStyle(.menu).disabled(settingsLocked)
                    }.help(multi && model.busy ? L("Ajusta a verificação no escudo de cada cartão.") : model.verification.note(volumeOnly:false))
                }
            }
            Button {
                let pb=NSPasteboard.general
                pb.clearContents()
                pb.setString(model.currentLog,forType:.string)
            } label: {
                if icons { Image(systemName:"doc.on.doc").accessibilityLabel(L("Copiar")) }
                else { Label(L("Copiar"),systemImage:"doc.on.doc") }
            }.disabled(model.currentLog.isEmpty).help(L("Copiar"))
            Button { model.showLog() } label:{
                if icons { Image(systemName:"folder").accessibilityLabel(L("Mostrar no Finder")) }
                else { Label(L("Mostrar no Finder"),systemImage:"folder") }
            }.help(L("Mostrar no Finder"))
        }.fixedSize(horizontal:true,vertical:false)
    }

    private var prepareTitle: String {
        guard multi else { return L("Preparar cartão…") }
        if count == 0 { return L("Preparar cartões…") }
        if count == 1 { return L("Preparar 1 cartão…") }
        return L("Preparar %@ cartões…").replacingOccurrences(of:"%@",with:String(count))
    }

    private var cloneFootnote: String {
        if model.busy { return L("Mantém os dois cartões ligados.") }
        if model.cloneLane?.state == "done" { return L("Destino ejetado. Ejeta a origem no Finder antes de a retirar.") }
        return L("A partição exFAT ajusta-se à capacidade do destino.")
    }
    private var cloneControls: some View {
        HStack(spacing:11) {
            Label(cloneFootnote,systemImage:model.busy ? "sdcard" : model.cloneLane?.state == "done" ? "eject" : "arrow.up.left.and.arrow.down.right")
                .font(.callout).foregroundStyle(.secondary)
            Spacer(minLength:0)
            Button(L("Analisar sem gravar")) { model.analyseClone() }
                .disabled(!model.canAnalyseClone || model.busy)
            Button { approval=model.cloneSelection } label: {
                Label(L("Clonar…"),systemImage:"rectangle.on.rectangle")
            }.buttonStyle(.borderedProminent).tint(Color.studioPink).disabled(!model.cloneReady || model.busy)
        }.controlSize(.large).lineLimit(2).minimumScaleFactor(0.9).padding(.horizontal,24).padding(.vertical,13)
    }

    private var backupControls: some View {
        HStack(spacing:11) {
            Label(model.busy ? L("Mantém o leitor ligado.") : model.compressBackup ? L("O tamanho comprimido depende dos dados no cartão.") : L("A imagem ocupa a capacidade total do cartão."),systemImage:model.busy ? "sdcard" : "externaldrive")
                .font(.callout).foregroundStyle(.secondary)
            Spacer(minLength:0)
            if model.savedBackup != nil {
                Button { model.useBackup() } label: {
                    Label(L("Usar como origem"),systemImage:"arrow.uturn.forward")
                }.disabled(model.busy || model.refreshing || model.downloading)
                    .help(L("Abre esta imagem no modo de preparação para a restaurar noutro cartão."))
            }
            Button { model.chooseBackup() } label: {
                Label(L("Criar backup…"),systemImage:"square.and.arrow.down")
            }.buttonStyle(.borderedProminent).tint(Color.studioPink).disabled(!model.canBackup || model.busy)
        }.controlSize(.large).lineLimit(2).minimumScaleFactor(0.9).padding(.horizontal,24).padding(.vertical,13)
    }

    private var controls: some View {
        HStack(spacing:11) {
            if multi {
                Text(count == 0 ? L("Nenhum selecionado") : count == 1 ? L("1 selecionado") : L("%@ selecionados").replacingOccurrences(of:"%@",with:String(count))).font(.callout.bold()).monospacedDigit()
                if model.busy { Text(L(model.reviewingSource ? "Sem cartão SD" : "Aguarda a ejeção de cada cartão.")).font(.callout).foregroundStyle(.secondary) }
                else { Text(L("Máximo de 8 em simultâneo")).font(.callout).foregroundStyle(.secondary) }
            } else {
                Button { formatApproval = model.fullFormatPlan } label: {
                    Label(model.eraseMode.button,systemImage:"eraser")
                }.disabled(model.fullFormatPlan == nil).fixedSize()
                    .help(L("Apaga o cartão e cria um volume exFAT vazio. Não requer origem."))
                ViewThatFits(in:.horizontal) {
                    Label(model.reviewingSource ? L("Sem cartão SD") : model.busy ? (model.primary?.fullFormat == true ? L("O cartão ficará montado.") : L("Mantém o cartão ligado até à ejeção.")) : "MISTER_SD · exFAT",systemImage:model.reviewingSource ? "doc.zipper" : model.busy && model.primary?.fullFormat != true ? "eject" : "sdcard")
                        .font(.callout).foregroundStyle(.secondary).fixedSize()
                    Color.clear.frame(width:0,height:0)
                }
            }
            Spacer(minLength:0)
            Button(L("Verificar sem gravar")) { model.verify() }.disabled(!model.canVerify).fixedSize()
                .help(L("Podes verificar a origem sem um cartão SD."))
            Button { approval=model.selection } label: {
                Label(prepareTitle,systemImage:"sdcard")
            }.buttonStyle(.borderedProminent).tint(Color.studioPink).disabled(!model.canStart || model.scanning).fixedSize()
        }.controlSize(.large).lineLimit(2).minimumScaleFactor(0.9).padding(.horizontal,24).padding(.vertical,13)
    }
}

private struct FusionNotice: View {
    let status: FusionReleaseStatus?
    let checking: Bool
    let locked: Bool
    let retry: () -> Void

    private var notes: [String] {
        guard let status else { return [] }
        var items = [String]()
        if let tag = status.newerTag { items.append(L("Nova versão no GitHub")+" · "+tag) }
        switch status.archive {
        case .republished: items.append(L("ZIP republicado")+" · "+FusionReleaseStatus.approvedTag)
        case .missing: items.append(L("ZIP indisponível")+" · "+FusionReleaseStatus.approvedTag)
        case .unknown: items.append(L("Verificação indisponível"))
        case .unchanged:
            if !status.latestKnown { items.append(L("Verificação indisponível")) }
        }
        return items
    }

    var body: some View {
        VStack(alignment:.leading,spacing:7) {
            HStack(spacing:10) {
                Label(L("A DE10-Nano expande o cartão e instala a MiSTer no primeiro arranque."),systemImage:"cpu")
                    .fixedSize(horizontal:false,vertical:true)
                Spacer(minLength:0)
                if checking {
                    Text(L("A consultar o GitHub…"))
                } else {
                    Link(L("Projeto oficial"),destination:FusionReleaseStatus.releases).fixedSize()
                }
                Button(action:retry) {
                    if status == nil && !checking {
                        Label(L("Verificar atualizações"),systemImage:"arrow.clockwise.circle")
                            .foregroundStyle(Color.accentColor).fixedSize()
                    } else {
                        Image(systemName:"arrow.clockwise.circle").font(.body)
                    }
                }
                .buttonStyle(.plain).disabled(locked || checking)
                .accessibilityLabel(L("Verificar atualizações")).help(L("Verificar atualizações"))
            }
            if !notes.isEmpty {
                HStack(alignment:.top,spacing:7) {
                    Image(systemName:"exclamationmark.triangle.fill").foregroundStyle(.orange).accessibilityHidden(true)
                    VStack(alignment:.leading,spacing:2) {
                        Text(notes.joined(separator:"  ·  ")).fontWeight(.semibold).foregroundStyle(.primary)
                        Text(L("Só a versão %@ foi aprovada para gravação. O aviso não altera a imagem selecionada.")
                            .replacingOccurrences(of:"%@",with:FusionReleaseStatus.approvedTag))
                    }.fixedSize(horizontal:false,vertical:true)
                }.padding(.horizontal,10).padding(.vertical,7).frame(maxWidth:.infinity,alignment:.leading)
                    .background(.orange.opacity(0.09),in:RoundedRectangle(cornerRadius:8))
            }
        }.font(.callout).foregroundStyle(.secondary)
    }
}

private struct AccessHelpView: View {
    var busy: Bool
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(alignment:.leading,spacing:15) {
            Label(L("Acesso ao cartão SD"),systemImage:"lock.shield").font(.title2.bold())
            Text(L("Em Privacidade e Segurança, verifica se o MiSTer SDCard Studio pode aceder a volumes amovíveis em Ficheiros e pastas."))
            Text(L("O acesso a uma pasta permite abrir os seus ficheiros. Para aceder diretamente aos setores do cartão, a app usa o utilitário authopen do macOS. A autorização do sistema é independente das permissões de privacidade."))
            Text(L("Se só vires pastas ou se o bloqueio continuar, revê o Acesso total ao disco. É uma permissão ampla. Se confiares na app, concede-a apenas ao MiSTer SDCard Studio."))
            Label(L("Aguarda o fim das operações, reabre a app e escolhe Um cartão → Testar acesso. O teste só verifica a leitura."),systemImage:"checkmark.shield")
                .font(.callout.weight(.medium)).studioPanel(spacing:11)
            HStack {
                Button(L("Mostrar app no Finder")) {
                    NSWorkspace.shared.activateFileViewerSelecting([Bundle.main.bundleURL])
                }
                Button(L("Privacidade e Segurança")) {
                    if let url = URL(string:"x-apple.systempreferences:com.apple.preference.security?Privacy") {
                        NSWorkspace.shared.open(url)
                    }
                }.disabled(busy)
                Spacer()
                Button("OK") { dismiss() }.keyboardShortcut(.cancelAction)
            }
        }.fixedSize(horizontal:false,vertical:true).padding(24).frame(width:570)
    }
}
