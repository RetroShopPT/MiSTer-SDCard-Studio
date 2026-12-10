import Foundation
import SwiftUI

enum StudioLanguage {
    static var overrideForTests: String?
    static let key = "productionLanguage"
    static let supported = ["pt","en","es","fr"]
    static let names = ["Português","English","Español","Français"]
    static func resolve(_ selection: String, _ system: [String]) -> String {
        if supported.contains(selection) { return selection }
        for name in system {
            let prefix = String(name.lowercased().prefix(2))
            if supported.contains(prefix) { return prefix }
        }
        return "en"
    }
    static var code: String {
        overrideForTests ?? resolve(Foundation.UserDefaults.standard.string(forKey:key) ?? "auto",Locale.preferredLanguages)
    }
    static var index: Int { (supported.firstIndex(of:code) ?? 1)-1 }
    static var locale: Locale { Locale(identifier:code=="pt" ? "pt_PT" : code) }
    static let all = localText.merging(engineText,uniquingKeysWith:{a,_ in a})
        .merging(historyText,uniquingKeysWith:{a,_ in a}).merging(viewsText,uniquingKeysWith:{a,_ in a})
    static let parts = engineText.keys.sorted { $0.count > $1.count }
}

func L(_ pt: String) -> String {
    let i=StudioLanguage.index
    guard i>=0,let versions=StudioLanguage.all[pt],versions.indices.contains(i) else { return pt }
    return versions[i]
}

/// O protocolo mantém os nomes das fases em português. A tradução ocorre apenas na apresentação.
func E(_ source: String) -> String {
    let i=StudioLanguage.index
    guard i>=0, !source.isEmpty else { return source }
    if let values=StudioLanguage.all[source],values.indices.contains(i) { return values[i] }
    // Traduz campos separados por pontos médios. Nunca voltar a processar os excertos já traduzidos.
    let words = [" of "," de "," sur "]
    let text = source.replacingOccurrences(of:#"(?<=\d) de (?=\d)"#,with:words[i],options:.regularExpression)
    let measured=text.replacingOccurrences(of:#"(?<=GB|MB) de (?=\d)"#,with:words[i],options:.regularExpression)
    var pending=measured[...]
    var out=""
    while !pending.isEmpty {
        var hit:Range<Substring.Index>?
        var matched:String?
        for pt in StudioLanguage.parts where !pt.isEmpty {
            if let found = pending.range(of:pt,options:.literal),hit==nil || found.lowerBound < hit!.lowerBound {
                hit=found; matched=pt
                if found.lowerBound==pending.startIndex { break }
            }
        }
        guard let hit,let key=matched,let vals=engineText[key],vals.indices.contains(i) else {
            out += pending
            break
        }
        out += pending[..<hit.lowerBound]
        out += vals[i]
        pending=pending[hit.upperBound...]
    }
    return i==0 ? out.replacingOccurrences(of:#"(?<=\d),(?=\d+ (?:GB|MB))"#,with:".",options:.regularExpression) : out
}

struct LanguageMenu: View {
    @AppStorage(StudioLanguage.key) var language = "auto"
    var body: some View {
        Menu {
            Picker(L("Idioma"),selection:$language) {
                Text(L("Seguir o macOS")).tag("auto")
                ForEach(StudioLanguage.supported.indices,id:\.self) { i in
                    Text(StudioLanguage.names[i]).tag(StudioLanguage.supported[i])
                }
            }.pickerStyle(.inline)
        } label: {
            HStack(spacing:5) {
                Image(systemName:"globe")
                Text(StudioLanguage.code.uppercased()).font(.callout.weight(.medium))
            }
        }.frame(width:79).help(L("Idioma")).accessibilityLabel(L("Idioma"))
    }
}

private let localText: [String:[String]] = [
    "Backup": ["Backup", "Copia", "Sauvegarde"],
    "Clonar": ["Clone", "Clonar", "Cloner"],
    "A origem mudou. Volta a selecionar o cartão.": ["The source changed. Select the card again.", "El origen ha cambiado. Vuelve a seleccionar la tarjeta.", "La source a changé. Sélectionnez à nouveau la carte."],
    "Confirma o cartão e a extensão do backup.": ["Check the card and the backup file extension.", "Comprueba la tarjeta y la extensión de la copia.", "Vérifiez la carte et l’extension du fichier de sauvegarde."],
    "O backup ou a soma SHA-256 já não está disponível.": ["The backup or its SHA-256 checksum is no longer available.", "La copia o su suma SHA-256 ya no está disponible.", "La sauvegarde ou sa somme SHA-256 n’est plus disponible."],
    "Imagem selecionada. Escolhe e confirma um destino para restaurar.": ["Image selected. Choose and confirm a target to restore it.", "Imagen seleccionada. Elige y confirma un destino para restaurarla.", "Image sélectionnée. Choisissez et confirmez une destination pour la restaurer."],
    "Guardar backup do cartão": ["Save card backup", "Guardar copia de la tarjeta", "Enregistrer la sauvegarde de la carte"],
    "Criar backup": ["Create backup", "Crear copia", "Sauvegarder"],
    "Inclui todas as partições e o espaço livre. Escolhe um nome novo e uma pasta fora do cartão.": ["Includes all partitions and free space. Choose a new name and a folder outside the card.", "Incluye todas las particiones y el espacio libre. Elige un nombre nuevo y una carpeta fuera de la tarjeta.", "Toutes les partitions et l’espace libre sont inclus. Choisissez un nouveau nom et un dossier hors de la carte."],
    "Idioma":["Language","Idioma","Langue"],
    "Seguir o macOS":["Use macOS language","Usar el idioma de macOS","Utiliser la langue de macOS"],
    "Acerca do MiSTer SDCard Studio":["About MiSTer SDCard Studio","Acerca de MiSTer SDCard Studio","À propos de MiSTer SDCard Studio"],
    "Há cartões em preparação":["Cards are still being prepared","Hay tarjetas en preparación","Des cartes sont en cours de préparation"],
    "Aguarda o fim das operações ou cancela cada uma no respetivo painel antes de sair.":["Wait for all jobs to finish or cancel each one on its panel before quitting.","Antes de salir, espera a que terminen las tareas o cancela cada una en su panel.","Avant de quitter, attendez la fin des opérations ou annulez chacune dans son panneau."],
    "Escolher imagem de disco":["Choose a disk image","Elegir una imagen de disco","Choisir une image disque"],
    "IMG, RAW ou ISO, também em XZ, GZ ou num ZIP com uma imagem.":["IMG, RAW or ISO, including XZ, GZ or a ZIP with one image.","IMG, RAW o ISO, también en XZ, GZ o en un ZIP con una sola imagen.","IMG, RAW ou ISO, y compris XZ, GZ ou un ZIP contenant une seule image."],
    "Usar imagem":["Use Image","Usar imagen","Utiliser l’image"],
    "Escolher a cópia MiSTer":["Choose a MiSTer backup","Elegir una copia de MiSTer","Choisir une sauvegarde MiSTer"],
    "Seleciona uma pasta com o sistema MiSTer ou um arquivo ZIP ou TAR.GZ.":["Select a MiSTer folder, ZIP or TAR.GZ archive.","Selecciona una carpeta de MiSTer o un archivo ZIP o TAR.GZ.","Sélectionnez un dossier MiSTer ou une archive ZIP ou TAR.GZ."],
    "Usar cópia":["Use Backup","Usar copia","Utiliser la sauvegarde"],
    "Falta o motor de instalação ou o Python 3 das ferramentas de desenvolvimento do Xcode.":["The engine or Python 3 from Xcode developer tools is missing.","Falta el motor de instalación o Python 3 de las herramientas de Xcode.","Le moteur ou Python 3 des outils de développement Xcode est absent."],
    "Imagem de disco":["Disk Image","Imagen de disco","Image disque"],
    "Cópia MiSTer":["MiSTer Backup","Copia MiSTer","Sauvegarde MiSTer"],
    "Disponível":["Available","Disponible","Disponible"],
    "Escolhe um ficheiro de imagem":["Choose an image file","Selecciona una imagen","Choisissez un fichier image"],
    "Escolhe uma cópia da MiSTer":["Choose a MiSTer backup","Elige una copia de MiSTer","Choisissez une sauvegarde MiSTer"],
    "Sessão iniciada. A gravação requer confirmação dos destinos.":["Session started. Confirm the selected cards before writing.","Sesión iniciada. Confirma las tarjetas de destino antes de grabar.","Session ouverte. Confirmez les cartes choisies avant l’écriture."],
    "A instalação termina no primeiro arranque na DE10-Nano.":["Setup finishes on first boot in the DE10-Nano.","La instalación termina en el primer arranque de la DE10-Nano.","L’installation se termine au premier démarrage de la DE10-Nano."],
    "Imagem de disco · Gravação integral sem alterar as partições da imagem.":["Disk image · Preserves the original partition layout.","Imagen de disco · Se conservan las particiones de la imagen.","Image disque · Les partitions de l’image sont conservées."],
    "Cópia MiSTer · Partições e arranque para a DE10-Nano.":["MiSTer backup · Partitions and startup for the DE10-Nano.","Copia MiSTer · Particiones y arranque para la DE10-Nano.","Sauvegarde MiSTer · Partitions et démarrage pour la DE10-Nano."],
    "A descarregar o Mr. Fusion do GitHub · MiSTer-devel":["Downloading Mr. Fusion from GitHub · MiSTer-devel","Descargando Mr. Fusion de GitHub · MiSTer-devel","Téléchargement de Mr. Fusion sur GitHub · MiSTer-devel"],
    "Mr. Fusion descarregado · SHA-256 do ZIP confirmado.":["Mr. Fusion downloaded · ZIP SHA-256 verified.","Mr. Fusion descargado · SHA-256 del ZIP verificado.","Mr. Fusion téléchargé · SHA-256 du ZIP vérifié."],
    "Não foi possível obter o Mr. Fusion.":["Mr. Fusion download failed.","Error al descargar Mr. Fusion.","Échec du téléchargement de Mr. Fusion."],
    "Origem":["Source","Origen","Source"],
    "A confirmar o destino":["Confirming target","Confirmando destino","Confirmation de la destination"],
    "A verificar a origem":["Checking source","Verificando el origen","Vérification de la source"],
    "A identificar o leitor e o cartão.":["Identifying reader and card.","Identificando el lector y la tarjeta.","Identification du lecteur et de la carte."],
    "Cancelamento solicitado. Aguarda o fim da operação.":["Cancellation requested. Please wait for the job to stop.","Cancelación solicitada. Espera a que termine la operación.","Annulation demandée. Attendez la fin de l’opération."],
    "Preparar cartões MiSTer":["Prepare MiSTer cards","Preparar tarjetas MiSTer","Préparer les cartes MiSTer"],
    "Não foi possível iniciar o motor.":["The engine could not start.","No se ha podido iniciar el motor.","Le moteur n’a pas pu démarrer."],
    "O motor parou. Confirma os cartões antes de atualizar a lista.":["The engine stopped. Check the cards before refreshing.","El motor se ha detenido. Comprueba las tarjetas antes de actualizar.","Le moteur s’est arrêté. Vérifiez les cartes avant d’actualiser la liste."],
    "Nenhum cartão livre.":["No available cards.","No hay tarjetas disponibles.","Aucune carte disponible."],
    "1 cartão disponível.":["1 card available.","1 tarjeta disponible.","1 carte disponible."],
    "cartões disponíveis.":["cards available.","tarjetas disponibles.","cartes disponibles."],
    "Deteção":["Detection","Detección","Détection"],
    "Falha ao procurar os cartões.":["Could not scan for cards.","No se han podido detectar las tarjetas.","Échec de la détection des cartes."],
    "A origem foi libertada. A próxima operação volta a verificar os ficheiros.":["Source released. Files will be checked again on the next run.","Origen liberado. Se comprobarán los archivos en la próxima operación.","Source libérée. Les fichiers seront vérifiés lors de la prochaine opération."],
    "Pedido recusado.":["Request denied.","Solicitud rechazada.","Demande refusée."],
    "Ejetado. Insere o cartão na DE10-Nano para terminar a instalação.":["Ejected. Insert this card in the DE10-Nano to finish setup.","Tarjeta expulsada. Insértala en la DE10-Nano para completar la instalación.","Carte éjectée. Insérez-la dans la DE10-Nano pour terminer l’installation."],
    "Imagem":["Image","Imagen","Image"],
    "Idioma alterado.":["Language changed.","Idioma cambiado.","Langue modifiée."]
]
