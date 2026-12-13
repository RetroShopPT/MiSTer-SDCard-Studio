import SwiftUI

extension View {
    func studioPanel(tint: Color? = nil, spacing: CGFloat = 14) -> some View {
        self.padding(spacing).frame(maxWidth:.infinity,alignment:.leading)
            .background(Color(nsColor:.controlBackgroundColor),in:RoundedRectangle(cornerRadius:14))
            .overlay(RoundedRectangle(cornerRadius:14).strokeBorder(tint?.opacity(0.74) ?? Color.primary.opacity(0.10),lineWidth:tint == nil ? 1 : 1.5))
    }
}

struct TodayView: View {
    @ObservedObject var history: HistoryStore
    let open: () -> Void
    var body: some View {
        HStack(spacing:10) {
            ViewThatFits(in:.horizontal) {
                HStack(spacing:10) {
                    Text(L("Hoje")).foregroundStyle(.secondary)
                    totals
                    Text(history.todayBytes == 0 ? L("0 MB") : history.todayBytes.formatted(ByteCountFormatStyle(style:.decimal,spellsOutZero:false).locale(StudioLanguage.locale))).foregroundStyle(.secondary)
                }
                HStack(spacing:8) { totals }
            }
            if let warning = history.warning { Image(systemName:"exclamationmark.circle").foregroundStyle(.orange).help(warning) }
            Button(action:open) { Label(L("Histórico"),systemImage:"clock.arrow.circlepath") }
                .help(L("Estatísticas e exportação CSV"))
        }.font(.system(size:12,weight:.medium)).monospacedDigit().lineLimit(1).minimumScaleFactor(0.88)
    }
    @ViewBuilder private var totals: some View {
        Label("\(history.todayDone)",systemImage:"checkmark.circle.fill").foregroundStyle(.green).help(L("Cartões preparados hoje"))
        Label("\(history.todayErrors)",systemImage:"exclamationmark.triangle.fill").foregroundStyle(history.todayErrors > 0 ? Color.orange : Color.secondary).help(L("Preparações com erro"))
    }
}

struct BackupPanel: View {
    @ObservedObject var model: StudioModel
    @Environment(\.colorScheme) private var scheme
    private var file: URL? { model.busy ? model.backupURL : model.savedBackup }
    private var caption: String {
        if model.busy { return L("DESTINO DO BACKUP") }
        return model.savedBackup == nil ? L("IMAGEM INTEGRAL DO CARTÃO") : L("ÚLTIMO BACKUP VERIFICADO")
    }
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:12) {
                Image(systemName:model.savedBackup != nil && !model.busy ? "externaldrive.badge.checkmark" : "externaldrive.fill")
                    .font(.system(size:23,weight:.medium)).foregroundStyle(Color.accentColor).frame(width:36)
                VStack(alignment:.leading,spacing:2) {
                    Text(caption).font(.system(size:10,weight:.semibold)).tracking(1).foregroundStyle(.secondary)
                        .lineLimit(1).minimumScaleFactor(0.80)
                    Text(file?.lastPathComponent ?? (model.compressBackup ? ".img.gz  +  2 × .sha256" : ".img  +  .sha256"))
                        .font(.system(size:15,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                        .help(file?.path ?? L("Imagem de disco"))
                }
                if model.savedBackup != nil && !model.busy {
                    Button { model.showBackup() } label: { Image(systemName:"folder") }
                        .help(L("Mostrar backup no Finder")).accessibilityLabel(L("Mostrar backup no Finder"))
                }
                Spacer(minLength:0)
                Picker(L("Formato do backup"),selection:$model.compressBackup) {
                    Text(L("Comprimido · IMG.GZ")).tag(true)
                    Text(L("Sem compressão · IMG")).tag(false)
                }.pickerStyle(.segmented).fixedSize().frame(minWidth:330).labelsHidden().disabled(model.busy)
                Label(L("Só de leitura"),systemImage:"lock.shield.fill")
                    .font(.callout.weight(.medium)).foregroundStyle(scheme == .dark ? Color.mint : Color(red:0,green:0.44,blue:0.29)).fixedSize()
            }.studioPanel(spacing:12)
            Label(model.compressBackup
                  ? L("Inclui arranque, partições e espaço livre. São gerados dois ficheiros .sha256, um para o IMG e outro para o GZ.")
                  : L("Inclui arranque, partições e espaço livre. A soma de verificação fica num ficheiro .sha256."),
                  systemImage:"checkmark.shield")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
        }
    }
}

// Automatic discovery stays silent. A manual refresh uses the existing icon slot.
struct RefreshReaders: View {
    @ObservedObject var model: StudioModel
    var body: some View {
        Button { model.refresh(manual:true) } label: {
            Label {
                Text(L("Atualizar"))
            } icon: {
                Image(systemName:"arrow.clockwise")
                    .opacity(model.manualScan ? 0 : 1)
                    .overlay {
                        if model.manualScan { ProgressView().controlSize(.mini) }
                    }
            }
        }
        .fixedSize()
        .disabled(!model.canScanReaders || model.manualScan)
        .keyboardShortcut("r",modifiers:.command)
    }
}

// StudioView observes the model. Compare snapshots so progress updates do not
// keep rebuilding the source picker and its native buttons during a transfer.
struct SourcePanel: View, Equatable {
    private struct StateKey: Equatable {
        let source: URL?
        let name: String
        let format: OriginKind
        let verification: VerifyMode
        let cached, busy, refreshing, downloading, latestFusion: Bool
        let language: String
    }
    let model: StudioModel
    private let key: StateKey
    @MainActor init(model:StudioModel) {
        self.model = model
        key = StateKey(source:model.source,name:model.masterName,format:model.format,
                       verification:model.verification,cached:model.cached,busy:model.busy,
                       refreshing:model.refreshing,downloading:model.downloading,
                       latestFusion:model.format == .fusion && !model.checkingFusion && model.fusionStatus?.isLatest == true,
                       language:StudioLanguage.code)
    }
    nonisolated static func ==(lhs:Self,rhs:Self) -> Bool {
        lhs.model === rhs.model && lhs.key == rhs.key
    }
    @Environment(\.colorScheme) private var scheme
    private var latestBadge: some View {
        HStack(spacing:4) {
            Image(systemName:"checkmark.circle.fill").accessibilityHidden(true)
            Text(L("Última versão"))
        }
        .font(.system(size:11,weight:.semibold))
        .foregroundStyle(scheme == .dark ? Color.mint : Color(red:0.01,green:0.42,blue:0.32))
        .padding(.horizontal,7).padding(.vertical,2)
        .background(Color.studioMint.opacity(0.12),in:Capsule())
        .fixedSize()
        .help("GitHub · Mr. Fusion "+FusionReleaseStatus.approvedTag+" · "+L("Última versão"))
    }
    private var sourceTitle: some View {
        Text(model.format == .fusion ? L("IMAGEM MR. FUSION") : model.format == .image ? L("IMAGEM DE DISCO") : L("CÓPIA DE ORIGEM"))
            .font(.system(size:10,weight:.semibold)).tracking(1).foregroundStyle(.secondary).lineLimit(1).minimumScaleFactor(0.85)
    }
    private var sourceName: some View {
        Text(model.masterName).font(.system(size:15,weight:.semibold)).lineLimit(1).truncationMode(.middle)
            .help(model.source?.path ?? (model.format == .fusion ? model.masterName : L("Pasta, ZIP ou TAR.GZ")))
    }
    var body: some View {
        HStack(spacing:12) {
            Image(systemName:model.format == .fusion ? "cpu.fill" : model.format == .image ? "externaldrive.fill" : model.source?.hasDirectoryPath == true ? "folder.fill" : "doc.zipper")
                .font(.system(size:23,weight:.medium)).foregroundStyle(Color.accentColor)
                .frame(width:36)
            if key.latestFusion {
                ViewThatFits(in:.horizontal) {
                    VStack(alignment:.leading,spacing:2) {
                        sourceTitle
                        HStack(spacing:10) { sourceName; latestBadge }
                    }.fixedSize()
                    VStack(alignment:.leading,spacing:2) { latestBadge; sourceName.minimumScaleFactor(0.8) }
                }
            } else {
                VStack(alignment:.leading,spacing:2) { sourceTitle; sourceName }
            }
            Spacer()
            Picker(L("Tipo de origem"),selection:Binding(get:{model.format},set:{model.switchFormat($0)})) {
                ForEach(OriginKind.allCases) { f in Text(f.name).tag(f) }
            }.labelsHidden().frame(minWidth:162,idealWidth:192,maxWidth:217).disabled(model.busy || model.refreshing || model.downloading)
            Label(model.verification == .off ? L("Origem")+" · SHA-256" : model.cached ? L("Origem verificada") : "SHA-256",systemImage:model.cached && model.verification != .off ? "checkmark.shield.fill" : "shield.lefthalf.filled")
                .foregroundStyle(model.cached ? Color.studioMint : Color.secondary).font(.callout).fixedSize()
            if model.cached {
                Button { model.release() } label: { Image(systemName:"arrow.counterclockwise") }
                    .help(L("Libertar a extração temporária e reler a origem na operação seguinte"))
                    .accessibilityLabel(L("Libertar a extração temporária e reler a origem na operação seguinte"))
                    .disabled(model.busy || model.refreshing)
            }
            if model.format == .fusion {
                if model.downloading { ProgressView().controlSize(.small) }
                Button(model.source == nil ? L("Descarregar") : L("Voltar a obter")) { model.obtainFusion() }
                    .disabled(model.busy || model.refreshing || model.downloading)
                    .help(L("Obter o instalador na página oficial do GitHub e confirmar a soma SHA-256"))
            } else {
                Button(L("Escolher…")) { model.chooseSource() }.disabled(model.busy || model.refreshing)
            }
        }.studioPanel(spacing:12)
    }
}

struct SourceReviewPanel: View {
    @ObservedObject var model: StudioModel
    let review: SourceReview
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:10) {
                Image(systemName:review.good ? "checkmark.shield.fill" : "doc.zipper")
                    .foregroundStyle(review.good ? Color.studioMint : Color.accentColor)
                    .font(.system(size:25,weight:.medium))
                VStack(alignment:.leading,spacing:3) {
                    Text(L("Origem")+" · "+L("Sem cartão SD")).font(.headline)
                    Text(review.source.lastPathComponent).font(.callout).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                }
                Spacer()
                if review.active {
                    Button { model.cancelSourceReview() } label: { Label(L("Cancelar operação"),systemImage:"stop.circle") }
                        .disabled(review.cancelling)
                }
            }
            HStack {
                Text(L(review.cancelling && review.active ? "A parar em segurança…" : review.phaseKey)).font(.headline).foregroundStyle(review.state == "error" ? Color.red : Color.primary)
                Spacer()
                Text("\(review.pct)%").font(.system(size:21,weight:.semibold,design:.rounded)).monospacedDigit()
            }
            SpectrumBlocks(lane:nil,compact:false,review:review).frame(height:40).accessibilityHidden(true)
            Text(review.displayDetail).font(.callout).foregroundStyle(.secondary).lineLimit(2).truncationMode(.middle)
        }.studioPanel(spacing:16)
    }
}

// The live elapsed readout ticks once per second; ETA changes only when
// the engine reports a fresh measurement. No simulated countdown.
private struct LaneTimingRow:View {
    let lane:Lane
    let detail:String
    let compact:Bool
    let detailHelp:String
    @Environment(\.colorScheme) private var scheme
    private var estimateInk:Color {
        scheme == .dark ? .mint : Color(red:0.00,green:0.43,blue:0.34)
    }
    private var description:some View {
        Text(detail).font(.system(size:12)).monospacedDigit()
            .foregroundStyle(lane.state=="error" ? Color.red:Color.secondary)
            .lineLimit(compact ? 1:3).truncationMode(.tail).help(detailHelp)
            .frame(maxWidth:.infinity,alignment:.leading)
    }
    private func tile(_ title:String,_ symbol:String,_ value:String,_ ink:Color)->some View {
        VStack(alignment:.leading,spacing:3) {
            Label(title,systemImage:symbol)
                .font(.system(size:compact ? 9:11,weight:.medium))
                .foregroundStyle(.secondary).lineLimit(1).minimumScaleFactor(0.75)
            Text(value)
                .font(.system(size:compact ? 14:20,weight:.semibold,design:.monospaced))
                .monospacedDigit().foregroundStyle(ink).lineLimit(1).fixedSize()
        }.padding(.horizontal,compact ? 7:11).padding(.vertical,compact ? 5:8)
         .frame(minWidth:compact ? 87:132,alignment:.leading)
         .background(ink.opacity(scheme == .dark ? 0.12:0.055),in:RoundedRectangle(cornerRadius:8))
         .overlay(RoundedRectangle(cornerRadius:8).strokeBorder(ink.opacity(0.14),lineWidth:1))
         .accessibilityElement(children:.combine)
    }
    @ViewBuilder private var elapsedTile:some View {
        if lane.start != nil {
            if lane.active && lane.end==nil {
                TimelineView(.periodic(from:.now,by:1)) { tick in
                    tile(LaneTimingText.label(LaneTimingText.elapsed),"clock",
                         lane.elapsedTime(at:tick.date).map(studioTime) ?? "—",.primary)
                }
            } else if let elapsed=lane.elapsedTime(at:.now) {
                tile(LaneTimingText.label(LaneTimingText.elapsed),"clock",studioTime(elapsed),.primary)
            }
        }
    }
    private var timing:some View {
        HStack(spacing:7) {
            elapsedTile
            if lane.active && !lane.cancelling {
                tile(LaneTimingText.label(LaneTimingText.phaseLeft),"hourglass",
                     lane.phaseTimeLeft.map{"≈ "+studioTime($0)} ?? "—",estimateInk)
            }
        }.fixedSize(horizontal:true,vertical:false)
    }
    var body:some View {
        if lane.start==nil {
            description
        } else if compact {
            VStack(alignment:.leading,spacing:6) {description;timing}
        } else {
            ViewThatFits(in:.horizontal) {
                HStack(spacing:12) {description;Spacer(minLength:0);timing}
                VStack(alignment:.leading,spacing:8) {description;timing}
            }
        }
    }
}

struct LanePanel: View {
    @ObservedObject var model: StudioModel
    let lane: Lane
    let stop: (Lane)->Void
    var single = false
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduced
    private var c: SDCard { lane.card }
    private var backup: Bool { lane.backup || model.mode == .backup }
    private var selected: Bool { single || model.checked.contains(c.id) }
    private var accent: Color {
        if lane.unverifiedResult { return .orange }
        if lane.good { return scheme == .dark ? .mint : .studioMint }
        if lane.state == "error" { return .red }
        if lane.state == "cancelled" { return .orange }
        if backup { return lane.fraction >= 0.70 ? .cyan : .blue }
        if !lane.active { return selected ? .pink : .secondary }
        if !lane.write { return .blue }
        let colors: [Color] = [.purple,.blue,.orange,.purple,.pink,.cyan,.studioMint]
        return colors[lane.step]
    }
    private var ink: Color {
        if lane.unverifiedResult { return scheme == .dark ? .orange : Color(red:0.65,green:0.32,blue:0.02) }
        if lane.good { return scheme == .dark ? .mint : Color(red:0,green:0.44,blue:0.29) }
        if lane.state == "error" { return .red }
        return .primary
    }
    private var status: String {
        if model.isEjecting(c) { return L("A ejetar o cartão") }
        if lane.cancelling { return L("A parar em segurança…") }
        if lane.unverifiedResult { return lane.ejectionNotice }
        if lane.fullFormat { return lane.phase }
        if backup { return lane.state == "idle" ? L("Pronto para leitura") : lane.phase }
        if lane.state=="done" { return L("Ejetado · pronto a retirar") }
        if lane.state=="idle" { return selected ? L("Pronto para preparar") : L("Disponível") }
        return lane.phase
    }
    private var smallDetail: String {
        if lane.state == "idle" { return E(c.detail)+" · "+L("%@ usados").replacingOccurrences(of:"%@",with:c.displayUsed) }
        if lane.cancelling { return L("Mantém o leitor ligado.") }
        if lane.active && lane.speed > 0 {
            return lane.speed.isFinite ? studioRate(lane.speed) : lane.timingDetail
        }
        return lane.displayDetail
    }
    var body: some View {
        VStack(alignment:.leading,spacing:single ? 15 : 9) {
            HStack(spacing:12) {
                CardArt(color:accent,capacity:c.displayCapacity,height:single ? 76 : 48)
                VStack(alignment:.leading,spacing:4) {
                    HStack(spacing:8) {
                        Text(c.displayLabel).font(.system(size:single ? 19 : 15,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                        Text(c.displayCapacity).font(.system(size:single ? 14 : 12,weight:.medium)).foregroundStyle(.secondary).fixedSize()
                    }
                    HStack(spacing:7) {
                        Text(c.disk).font(.system(size:12,weight:.semibold,design:.monospaced)).fixedSize()
                        Text(L(c.reader)).lineLimit(1).truncationMode(.middle)
                    }.font(.system(size:12)).foregroundStyle(.secondary).help(L(c.reader)+" · "+c.bus)
                }
                Spacer(minLength:0)
                rowActions
            }
            VStack(alignment:.leading,spacing:7) {
                HStack(spacing:7) {
                    Image(systemName:lane.unverifiedResult ? "exclamationmark.triangle.fill" : lane.good ? "checkmark.circle.fill" : lane.state == "error" ? "exclamationmark.triangle.fill" : "circle.fill")
                        .font(.system(size:lane.good || lane.state=="error" ? 13 : 8)).foregroundStyle(accent)
                        .shadow(color:accent.opacity(0.35),radius:3)
                        .symbolEffect(.bounce, value:lane.good && !reduced)
                    Text(status).font(.system(size:single ? 15 : 13,weight:.semibold)).foregroundStyle(ink).lineLimit(1).help(status)
                    Spacer(minLength:2)
                    if lane.active || lane.good {
                        Text(lane.fraction < 0 ? "…" : "\(lane.pct)%").font(.system(size:single ? 21 : 15,weight:.semibold,design:.rounded)).monospacedDigit()
                    }
                }
                SpectrumBlocks(lane:lane,compact:!single)
                    .frame(height:single ? 40 : 23).accessibilityHidden(true)
                if single && (lane.write || (backup && lane.state != "idle")) { OperationStages(model:model,lane:lane).padding(.vertical,4) }
                LaneTimingRow(lane:lane,detail:single && !lane.timingDetail.isEmpty ? lane.timingDetail : smallDetail,
                              compact:!single,detailHelp:lane.displayDetail)
            }
        }.studioPanel(tint:selected && !single && !lane.active && model.selectable(c) ? .studioPink : nil,spacing:single ? 18 : 13)
    }

    @ViewBuilder var rowActions: some View {
        HStack(spacing:10) {
            if !backup && !lane.active && model.selectable(c) {
                Button { model.eject(c) } label: {
                    HStack(spacing:5) {
                        Image(systemName:"eject.fill")
                            .opacity(model.isEjecting(c) ? 0 : 1)
                            .overlay { if model.isEjecting(c) { ProgressView().controlSize(.mini) } }
                        if single { Text(L("Ejetar")) }
                    }
                }
                .fixedSize()
                .disabled(!model.canEject(c))
                .accessibilityLabel(L("Ejetar %@").replacingOccurrences(of:"%@",with:c.displayLabel+" · "+c.disk))
                .help(L("Ejetar %@").replacingOccurrences(of:"%@",with:c.displayLabel+" · "+c.disk))
            }
            if !single && lane.hasReadbackControl {
                ReadbackButton(model:model,lane:lane) {
                    HStack(spacing:3) {
                        if lane.readbackPending { ProgressView().controlSize(.mini) }
                        else { Image(systemName:lane.readbackEnabled ? "shield.fill" : "shield.slash.fill") }
                        Image(systemName:"chevron.down").font(.system(size:9,weight:.bold))
                    }
                    .font(.system(size:14,weight:.semibold)).foregroundStyle(lane.readbackEnabled ? Color.accentColor : Color.orange)
                    .frame(width:42,height:24).background(.secondary.opacity(0.10),in:RoundedRectangle(cornerRadius:6))
                }
            }
            if !single && !lane.log.isEmpty {
                Button { model.filter = model.filter == c.id ? "" : c.id } label: {
                    Image(systemName:model.filter == c.id ? "text.bubble.fill" : "text.bubble")
                }.buttonStyle(.plain).foregroundStyle(model.filter == c.id ? Color.pink : Color.secondary)
                    .help(L("Ver o registo de %@").replacingOccurrences(of:"%@",with:c.disk)).accessibilityLabel(L("Registo de %@").replacingOccurrences(of:"%@",with:c.disk))
            }
            if lane.active {
                Button { stop(lane) } label: { Image(systemName:"stop.circle").font(.system(size:19)) }
                    .buttonStyle(.plain).foregroundStyle(.secondary).disabled(lane.cancelling || lane.fraction >= 0.995)
                    .help(L("Cancelar apenas %@").replacingOccurrences(of:"%@",with:c.disk)).accessibilityLabel(L("Cancelar %@").replacingOccurrences(of:"%@",with:c.disk))
            } else if !single && model.selectable(c) {
                Toggle(L("Selecionar %@").replacingOccurrences(of:"%@",with:c.disk),isOn:Binding(get:{selected},set:{_ in model.toggle(c)}))
                    .toggleStyle(.checkbox).labelsHidden().controlSize(.large).tint(.studioPink)
                    .disabled(!selected && model.chosen.count+model.running.count>=8)
            } else if !model.selectable(c) {
                Button { model.dismiss(lane) } label: { Image(systemName:"xmark.circle.fill") }
                    .buttonStyle(.plain).foregroundStyle(.secondary).help(L("Fechar o resultado")).accessibilityLabel(L("Fechar o resultado"))
            }
        }
    }
}

// This button changes only the readback of the current target. The original
// formatting and verification options remain frozen for the rest of the job.
extension Lane {
    var hasReadbackControl: Bool {
        active && write && !fullFormat && !backup &&
        (readbackStage == "copy" || readbackStage == "verify")
    }
}

struct ReadbackButton<Content: View>: View {
    @ObservedObject var model: StudioModel
    let lane: Lane
    @ViewBuilder let content: () -> Content
    @State private var request: Lane?

    private func action(_ item: Lane) -> String {
        if item.readbackStage == "verify" { return L("Parar verificação") }
        return L(item.readbackEnabled ? "Saltar verificação" : "Verificar após a cópia")
    }

    private func explanation(_ item: Lane) -> String {
        if item.readbackStage == "verify" {
            return L("A cópia terminou. Só a releitura vai parar. Aguarda a ejeção. O histórico indicará que os dados não foram verificados.")
        }
        if item.readbackEnabled {
            return L("A cópia continua até ao fim. O cartão será ejetado sem verificar os dados. Podes voltar a ativar a verificação durante a cópia.")
        }
        return L("A aplicação vai reler os dados gravados neste cartão e comparar as somas SHA-256 antes de o ejetar.")
    }

    private func confirmation(_ item: Lane) -> some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:7) {
                Image(systemName:item.readbackEnabled ? "exclamationmark.triangle.fill" : "shield")
                    .foregroundStyle(item.readbackEnabled ? Color.orange : Color.accentColor)
                Text(L("Verificação do destino")).font(.headline)
            }
            Text(item.card.displayLabel+" · "+item.card.displayCapacity+" · "+item.card.disk)
                .font(.system(.callout,design:.monospaced)).foregroundStyle(.secondary)
                .lineLimit(2).truncationMode(.middle)
            Text(explanation(item)).fixedSize(horizontal:false,vertical:true)
            HStack {
                Spacer(minLength:0)
                Button(L("Cancelar")) { request = nil }.keyboardShortcut(.cancelAction)
                Button(action(item)) {
                    request = nil
                    // The model rechecks this original target, job and phase.
                    model.setReadback(item,enabled:!item.readbackEnabled)
                }.buttonStyle(.borderedProminent)
            }
        }
        .controlSize(.regular).padding(16).frame(width:348)
    }

    private var trigger: some View {
        let help = action(lane) + " · " + lane.card.disk
        let caption = L("Verificação") + " · " + help
        return Button(action:{ request = lane },label:{ content().contentShape(Rectangle()) })
            .buttonStyle(.plain)
            .disabled(!lane.canAdjustReadback || lane.readbackPending)
            .accessibilityLabel(Text(caption))
            .help(Text(help))
    }

    var body: some View {
        trigger
            .popover(item:$request,arrowEdge:.bottom) { (item: Lane) in confirmation(item) }
            .onChange(of:lane.readbackStage) { _,_ in request = nil }
            .onChange(of:lane.readbackEnabled) { _,_ in request = nil }
            .onChange(of:lane.batch) { _,_ in request = nil }
    }
}

// Keep the engine’s step numbers stable and only show stages the chosen job executes.
private struct OperationStages: View {
    @ObservedObject var model: StudioModel
    let lane: Lane
    private var entries: [(Int,String)] {
        if lane.backup { return [(0,L("Autorização")),(1,L("Leitura")),(2,L("Verificação"))] }
        let check = lane.verification != .off || (!lane.fullFormat && !lane.readbackStage.isEmpty)
        let quick = lane.eraseMode == .quick
        var rows = [(0,L("Autorização"))]
        if lane.fullFormat {
            if !quick {
                rows.append((1,L("Escrever zeros")))
                if lane.verification == .full { rows.append((2,L("Reler setores"))) }
            }
            rows.append((3,"exFAT"))
            if check { rows.append((4,L("Verificação"))) }
            rows.append((5,L("Montagem")))
        } else if lane.raw {
            rows.append((1,L("Imagem")))
            if !quick { rows.append((2,L("Formatação"))) }
            rows.append((3,L("Gravação")))
            if check { rows.append((5,L("Verificação"))) }
            rows.append((6,L("Ejeção")))
        } else {
            if lane.cloneSource != nil { rows = [(0,L("Origem")),(1,L("Autorização"))] }
            else { rows.append((1,L("Origem"))) }
            rows.append((2,quick ? lane.eraseMode.name : L("Formatação")))
            rows.append((3,L("Arranque")))
            rows.append((4,L("Cópia")))
            if check { rows.append((5,L("Verificação"))) }
            rows.append((6,L("Limpeza")))
        }
        return rows
    }
    private var current: Int {
        if lane.backup { return lane.fraction < 0.03 ? 0 : lane.fraction < 0.70 ? 1 : 2 }
        if lane.cloneSource != nil {
            if lane.fraction < 0 || (lane.fraction >= 0.10 && lane.fraction < 0.12) { return 1 }
            if lane.fraction < 0.10 { return 0 }
        }
        return lane.failedBeforeTransfer ? 0 : lane.step
    }
    var body: some View {
        let rows = entries
        let visible = rows.lastIndex { $0.0 <= current } ?? 0
        let readback = lane.backup || lane.fullFormat ? nil : rows.firstIndex { $0.0 == 5 }
        return SpectrumStages(model:model,names:rows.map { $0.1 },step:visible,lane:lane,readbackIndex:readback)
    }
}

private struct WritePolicySummary: View {
    let erase: EraseMode
    let verify: VerifyMode
    var volumeOnly = false
    var body: some View {
        VStack(alignment:.leading,spacing:5) {
            Label(erase.name+"  ·  "+L("Verificação")+"  ·  "+verify.name,
                  systemImage:verify == .off ? "exclamationmark.triangle.fill" : "slider.horizontal.3")
                .font(.callout.bold()).foregroundStyle(verify == .off ? Color.red : Color.primary)
            Text(erase.note(verification:verify))
            Text(verify.note(volumeOnly:volumeOnly))
                .foregroundStyle(verify == .off ? Color.red : Color.primary)
        }.font(.callout).fixedSize(horizontal:false,vertical:true)
    }
}

struct FullFormatSheet: View {
    @ObservedObject var model: StudioModel
    let plan: FullFormatPlan
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        let target = plan.target
        VStack(alignment:.leading,spacing:14) {
            Label(L(plan.eraseMode == .quick ? "Formatar com Quick Format?" : "Formatar todo o cartão?"),systemImage:"exclamationmark.triangle.fill")
                .font(.title2.bold()).foregroundStyle(.red)
            Text(L("Esta ação apaga todos os dados e partições deste cartão. É irreversível."))
                .fixedSize(horizontal:false,vertical:true)
            HStack(spacing:12) {
                CardArt(color:.studioPink,capacity:target.displayCapacity,height:55)
                VStack(alignment:.leading,spacing:4) {
                    Text(target.displayLabel).bold().lineLimit(2).truncationMode(.middle).help(target.displayLabel)
                    Text(target.disk+" · "+L(target.reader)).font(.system(size:12,design:.monospaced))
                        .lineLimit(2).truncationMode(.middle).help(L(target.reader))
                }
                Spacer(minLength:4)
                Text(target.displayCapacity).font(.headline).fixedSize()
            }.studioPanel(tint:.red)
            WritePolicySummary(erase:plan.eraseMode,verify:plan.verification,volumeOnly:true)
            Text(L("O macOS vai pedir autorização para criar o volume exFAT MISTER_SD. O cartão fica montado para continuares."))
                .fixedSize(horizontal:false,vertical:true)
            Label(L("Sem instalação nem arranque da MiSTer."),systemImage:"info.circle").font(.callout.bold())
            if !model.stillCurrent(plan) && !model.scanning {
                Text(L("A seleção mudou. Fecha esta janela e volta a confirmar os destinos.")).foregroundStyle(.red)
            }
            HStack {
                Spacer()
                Button(L("Cancelar")) { dismiss() }.keyboardShortcut(.cancelAction)
                Button(L("Apagar e formatar"),role:.destructive) {
                    guard !model.scanning, model.stillCurrent(plan) else { return }
                    model.approveFullFormat(plan)
                    dismiss()
                }.buttonStyle(.borderedProminent).tint(.red).disabled(model.scanning || !model.stillCurrent(plan))
            }
        }.padding(24).frame(width:535)
    }
}

struct ApprovalSheet: View {
    @ObservedObject var model: StudioModel
    let plan: Approval
    @Environment(\.dismiss) private var dismiss
    private func cloneRow(_ card: SDCard, source: Bool) -> some View {
        HStack(spacing:12) {
            CardArt(color:source ? .mint : .studioPink,capacity:card.displayCapacity,height:52)
            VStack(alignment:.leading,spacing:3) {
                Label(L(source ? "Origem · Só de leitura" : "Destino · Todos os dados serão apagados"),
                      systemImage:source ? "lock.shield.fill" : "exclamationmark.triangle.fill")
                    .font(.callout.bold()).foregroundStyle(source ? Color.primary : Color.red)
                Text(card.displayLabel).bold().lineLimit(1).truncationMode(.middle).help(card.displayLabel)
                Text(card.disk+" · "+L(card.reader)).font(.system(size:12,design:.monospaced))
                    .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
            }
            Spacer(minLength:4)
            Text(card.displayCapacity).font(.headline).fixedSize()
        }.studioPanel(tint:source ? .studioMint : .red,spacing:11)
    }

    @ViewBuilder private var confirmation: some View {
        if let source = plan.cloneSource, let destination = plan.cards.first {
            Label(L("Apagar o destino e clonar?"),systemImage:"exclamationmark.triangle.fill")
                .font(.title2.bold()).foregroundStyle(.red)
            cloneRow(source,source:true)
            cloneRow(destination,source:false)
            Text(L("A clonagem apaga todas as partições do destino, recria o arranque e ajusta o exFAT ao espaço disponível. A origem fica intacta."))
                .fixedSize(horizontal:false,vertical:true)
        } else {
            Label(plan.cards.count==1 ? L("Apagar este cartão?") : L("Apagar estes %@ cartões?").replacingOccurrences(of:"%@",with:String(plan.cards.count)),systemImage:"exclamationmark.triangle.fill")
                .font(.title2.bold()).foregroundStyle(.red)
            Text(L("Todos os ficheiros e partições dos destinos abaixo serão apagados. Esta ação é irreversível."))
            if plan.format == .fusion {
                Text(L("O instalador Mr. Fusion substitui todas as partições. A instalação base e a expansão do cartão terminam na DE10-Nano. A tua cópia personalizada não será incluída.")).font(.callout.weight(.medium))
            } else if plan.format == .image {
                Text(L("A imagem substitui a tabela de partições e o arranque. O espaço restante não é expandido. A app preserva o conteúdo da imagem sem fazer limpeza."))
                    .font(.callout.weight(.medium))
            }
            Text(plan.format.name+" · "+plan.source.path).lineLimit(2).truncationMode(.middle).foregroundStyle(.secondary)
            ScrollView {
                VStack(spacing:9) {
                    ForEach(plan.cards) { card in
                        HStack {
                            Text(card.disk).font(.system(.body,design:.monospaced).bold())
                            VStack(alignment:.leading) {
                                Text(card.displayLabel).bold().lineLimit(1).truncationMode(.middle).help(card.displayLabel)
                                Text(L(card.reader)+" · "+L("%@ usados").replacingOccurrences(of:"%@",with:card.displayUsed)).foregroundStyle(.secondary).font(.callout).lineLimit(1).truncationMode(.middle)
                            }
                            Spacer()
                            Text(card.displayCapacity).font(.headline).fixedSize()
                        }
                        if card.id != plan.cards.last?.id { Divider() }
                    }
                }
            }.frame(height:min(151,CGFloat(plan.cards.count)*55)).studioPanel()
            Text(L("Confirma cada leitor. O macOS vai pedir autorização para este lote. Um novo cartão exige outra confirmação."))
        }
    }

    var body: some View {
        VStack(alignment:.leading,spacing:11) {
            confirmation
            WritePolicySummary(erase:plan.eraseMode,verify:plan.verification)
            if !model.stillCurrent(plan) && !model.scanning { Text(L("A seleção mudou. Fecha esta janela e volta a confirmar os destinos.")).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button(L("Cancelar")) { dismiss() }.keyboardShortcut(.cancelAction)
                Button(L(plan.cloneSource == nil ? "Apagar e instalar" : "Apagar e clonar"),role:.destructive) {
                    guard !model.scanning, model.stillCurrent(plan) else { return }
                    model.approve(plan)
                    dismiss()
                }.buttonStyle(.borderedProminent).tint(.red).disabled(model.scanning || !model.stillCurrent(plan))
            }
        }.padding(24).frame(width:535)
    }
}

// A grelha representa a percentagem comunicada pelo motor, uma célula por ponto percentual.
struct ClonePanel: View {
    @ObservedObject var model: StudioModel
    let stop: (Lane) -> Void
    private var source: SDCard? { model.cloneSource }
    private var target: SDCard? { model.cloneTarget ?? model.cloneLane?.card }
    private var heading: String {
        if let item = model.cloneLane, item.write, !item.readbackStage.isEmpty {
            return L(item.readbackEnabled ? "Arranque e ficheiros · Verificação SHA-256" : "Sem verificação dos dados")
        }
        if !model.cloneSummary.isEmpty { return model.cloneSummary }
        return model.verification == .off ? L("Arranque e ficheiros")+" · "+L("Sem verificação dos dados") : L("Arranque e ficheiros · Verificação SHA-256")
    }

    var body: some View {
        VStack(spacing:12) {
            HStack(spacing:12) {
                Text(L("Clonagem MiSTer")).font(.headline)
                Text(heading).font(.callout).foregroundStyle(.secondary).lineLimit(1).help(heading)
                Spacer()
                RefreshReaders(model:model)
            }.frame(height:24)
            HStack(spacing:12) {
                CloneCard(source:true,card:source,options:model.cloneSources,locked:model.busy,
                          result:nil,erase:model.eraseMode,select:model.pickCloneSource)
                TransferArrow()
                CloneCard(source:false,card:target,options:model.cloneTargets,locked:model.busy || source == nil,
                          result:model.cloneLane,erase:model.eraseMode,select:model.pickCloneTarget)
            }
            CloneProgress(model:model,lane:model.cloneLane,hasPair:source != nil && model.cloneTarget != nil,stop:stop)
        }
    }
}

private struct CloneCard: View {
    let source: Bool
    let card: SDCard?
    let options: [SDCard]
    let locked: Bool
    let result: Lane?
    let erase: EraseMode
    private var completed: Bool { result?.state == "done" }
    private var unchecked: Bool { result?.unverifiedResult == true }
    let select: (String) -> Void
    @Environment(\.colorScheme) private var scheme
    private var title: String { L(source ? "Cartão de origem" : "Cartão de destino") }
    private var tint: Color { source ? (scheme == .dark ? .mint : Color(red:0.01,green:0.45,blue:0.38)) : .studioPink }
    private var badge: String {
        if source { return L("Só de leitura") }
        if unchecked { return L("Sem verificação dos dados") }
        return completed ? L("Ejetado · pronto a retirar") : erase.name
    }
    private var description: String {
        if let c = card { return c.disk+" · "+L(c.reader) }
        return L(source ? "Escolhe o cartão de origem" : "Escolhe o cartão de destino")
    }
    private func label(_ c: SDCard) -> String { c.displayLabel+" · "+c.displayCapacity+" · "+c.disk }

    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:6) {
                Text(title).font(.headline)
                Spacer(minLength:2)
                Label(badge,systemImage:source ? "lock.shield.fill" : completed && !unchecked ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                    .font(.system(size:11,weight:.semibold)).foregroundStyle(unchecked ? Color.orange : completed ? Color.studioMint : tint)
            }.lineLimit(1).minimumScaleFactor(0.8)
            HStack(spacing:14) {
                CardArt(color:source ? .mint : .studioPink,capacity:card?.displayCapacity ?? "SD",height:78)
                    .opacity(card == nil ? 0.48 : 1)
                VStack(alignment:.leading,spacing:6) {
                    Menu {
                        ForEach(options) { option in
                            Button { select(option.id) } label: {
                                if option.id == card?.id { Label(label(option),systemImage:"checkmark") }
                                else { Text(label(option)) }
                            }
                        }
                        if card != nil {
                            Divider()
                            Button(L("Limpar seleção")) { select("") }
                        }
                    } label: {
                        HStack {
                            Text(card?.displayLabel ?? L("Selecionar cartão"))
                                .font(.system(size:14,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                            Spacer(minLength:4)
                            if let c = card { Text(c.displayCapacity).fontWeight(.semibold).fixedSize() }
                        }
                    }.controlSize(.large).disabled(locked || options.isEmpty)
                        .accessibilityLabel(title).help(card.map(label) ?? description)
                    Text(description).font(.system(size:12,weight:.medium,design:.monospaced))
                        .lineLimit(1).truncationMode(.middle).help(description)
                    Text(card.map { E($0.detail) } ?? L(source ? "Leitura dos ficheiros MiSTer" : "Ajuste automático do exFAT"))
                        .lineLimit(1).font(.callout).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity,alignment:.leading)
            }
        }.studioPanel(tint:card == nil ? nil : tint.opacity(0.6))
    }
}

private struct CloneProgress: View {
    @ObservedObject var model: StudioModel
    let lane: Lane?
    let hasPair: Bool
    let stop: (Lane) -> Void
    private var pct: Int {
        guard let lane, !lane.failedBeforeTransfer, lane.fraction >= 0 else { return 0 }
        return lane.good ? 100 : min(99,Int(min(1,lane.fraction)*100))
    }
    private var status: String {
        if let lane, lane.unverifiedResult { return lane.ejectionNotice }
        if let lane { return lane.cancelling ? L("A parar em segurança…") : lane.phase }
        return L(hasPair ? "Pronto para analisar" : "Liga dois leitores e seleciona os cartões.")
    }
    private var caption: String {
        if let lane,!lane.detail.isEmpty {return lane.phaseTimeLeft != nil ? lane.timingDetail : lane.detail}
        return L("A análise verifica os ficheiros, o arranque e o espaço no destino sem apagar dados.")
    }
    private var stage: String { L(lane?.write == true ? "Progresso da clonagem" : "Progresso da análise") }
    var body: some View {
        VStack(alignment:.leading,spacing:9) {
            HStack(spacing:10) {
                Text(status).font(.headline).lineLimit(1).truncationMode(.tail).help(status)
                    .foregroundStyle(lane?.unverifiedResult == true ? Color.orange : lane?.state == "error" ? Color.red : Color.primary)
                Spacer(minLength:8)
                if let lane, lane.active {
                    Button { stop(lane) } label: { Image(systemName:"stop.circle").font(.system(size:19)) }
                        .buttonStyle(.plain).disabled(lane.cancelling || lane.fraction >= 0.995)
                        .help(L("Cancelar operação")).accessibilityLabel(L("Cancelar operação"))
                }
                Text(stage).font(.system(size:12,weight:.medium)).foregroundStyle(.secondary)
                Text((lane?.fraction ?? 0) < 0 && lane?.failedBeforeTransfer != true ? "…" : String(pct)+"%")
                    .font(.system(size:20,weight:.bold,design:.rounded)).monospacedDigit().fixedSize()
            }
            SpectrumBlocks(lane:lane,compact:false)
                .frame(height:42).accessibilityHidden(true)
            if let lane, lane.write {
                OperationStages(model:model,lane:lane)
            }
            if let lane {
                LaneTimingRow(lane:lane,detail:caption,compact:false,detailHelp:lane.detail)
            } else {
                Text(caption).font(.system(size:12)).foregroundStyle(.secondary)
                    .lineLimit(2).truncationMode(.middle)
            }
        }.studioPanel()
    }
}
