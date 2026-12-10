# MiSTer SDCard Studio 2.5.2

**Production Edition · by RickDangerous (UltimateMiSTer)**

[Guia ilustrado em inglês](https://ultimatemister.com/tutorials/mister-sdcard-studio/) · [Projeto público](https://github.com/RetroShopPT/MiSTer-SDCard-Studio) · [Código da versão 2.5.2](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/archive/refs/tags/v2.5.2.zip)

> **Pré-lançamento para testes.** Compila o projeto no Xcode. Começa por um cartão de teste sem dados importantes e conserva o original até confirmares que a cópia arranca na DE10-Nano. A designação Production Edition identifica as funções de preparação em lote. Os ensaios automáticos usam cartões simulados.

Aplicação SwiftUI multilingue para macOS 14 ou posterior, exclusivamente para Apple Silicon (arm64). O modo **Um cartão** apresenta um destino em detalhe. **Vários cartões** organiza até oito operações numa grelha e permite reutilizar leitores enquanto os outros continuam ocupados. **Backup** lê um cartão de cada vez e guarda uma imagem integral para restauro. **Clonar** transfere a instalação MiSTer de um cartão para outro e ajusta a partição de dados ao espaço disponível.

No menu do globo, escolhe **Seguir o macOS**, **Português**, **English**, **Español** ou **Français**. A escolha fica guardada. O modo automático segue a ordem dos idiomas preferidos no Mac e usa inglês quando nenhum é suportado. O idioma pode ser alterado entre operações. A interface, os avisos da aplicação, o progresso, o histórico e os cabeçalhos do CSV acompanham a escolha. As linhas já escritas no registo conservam o idioma original. Os diálogos do sistema seguem as preferências do macOS.

> A preparação apaga integralmente os cartões selecionados. Confirma o identificador, o leitor, a capacidade e o nome de cada destino. Usa primeiro **Verificar sem gravar** e, nos primeiros ensaios de hardware, cartões de teste sem dados importantes.

## Primeiros passos no Mac

1. Descarrega o ZIP do código, descomprime-o e abre o projeto MiSTerSD.xcodeproj no Xcode. Escolhe **MiSTerSD → My Mac** e carrega em **⌘R**. Precisas de macOS 14 ou posterior e de um Mac com Apple Silicon. A aplicação usa o Python 3 das ferramentas do Xcode.
2. Desliga outros dispositivos de armazenamento que não precises de usar. Em **Um cartão**, escolhe o cartão de teste e confirma o nome, a capacidade e o leitor.
3. Para diagnosticar permissões, escolhe **Testar acesso**. O macOS pede autorização para uma leitura de 512 bytes. Este teste não desmonta o cartão nem grava dados. **Leitura autorizada** indica que o primeiro setor foi lido. A capacidade de escrita é verificada separadamente na preparação.
4. Se o macOS bloquear o acesso, usa o escudo junto de **Testar acesso**. Em **Privacidade e Segurança → Ficheiros e pastas**, verifica se a aplicação tem acesso a volumes amovíveis. Se o acesso direto continuar bloqueado, revê **Acesso total ao disco**. É uma permissão ampla. Só a concedas à app se confiares na compilação. Usa **Mostrar app no Finder** para identificar o executável correto. A autorização de administrador é independente desta permissão. [Privacidade no macOS](https://support.apple.com/guide/security/secddd1d86a6/web).
5. Aguarda o fim das operações antes de fechar e reabrir a aplicação. Repete o teste. Se falhar, não avances para a formatação. Não retires cartões montados sem os ejetar no Finder.

**Na versão 2.5.2**, podes formatar um cartão sem escolher uma imagem. A confirmação de apagamento faz-se por clique. Revê os destinos na janela e escolhe o botão vermelho da operação. Podes cancelar com Esc. O macOS trata da autenticação, sem abrir o Terminal.

| Objetivo | Modo e origem | O que acontece ao espaço livre |
| --- | --- | --- |
| Deixar um cartão vazio em exFAT | **Um cartão → Formatação completa…** | Um único volume MISTER_SD, sem instalação MiSTer. |
| Começar com um cartão novo | **Um cartão → Mr. Fusion** | A instalação termina na DE10-Nano e usa o espaço disponível. |
| Passar de 128 para 256 GB | **Clonar**, com dois leitores | O exFAT é recriado à medida do destino. |
| Guardar uma cópia integral | **Backup → IMG.GZ ou IMG** | A imagem inclui todos os setores, mesmo os livres. |
| Repor uma imagem com um leitor | **Um cartão → Imagem de disco** | A geometria é preservada. Espaço adicional fica por alocar. |
| Preparar várias unidades | **Vários cartões** | Cada destino segue o modo de origem escolhido. |

**Acesso no macOS 27.3** — O acesso a uma pasta pode deixar a leitura direta dos setores bloqueada. Não concedas acesso total a um interpretador ou a uma shell. Consulta as [opções de privacidade da Apple](https://support.apple.com/en-us/149699) e testa de novo após reabrir a aplicação.

## Formatação completa

Escolhe esta opção se quiseres entregar um cartão vazio em exFAT ou verificar a escrita e releitura de toda a capacidade lógica. **Se vais instalar ou clonar a MiSTer, segue diretamente para essa operação.** A preparação e a clonagem já incluem estas duas passagens.

![Formatação completa com a releitura em curso e a terceira etapa em destaque](docs/Format-PT.png)

*Interface da aplicação com um cartão simulado. A grelha inspirada no X-Copy tem 100 blocos. Cada bloco representa 1% da operação. A faixa nas cores do ZX Spectrum identifica a etapa ativa. Os GB, a velocidade e o tempo restante referem-se à passagem em curso.*

1. Em **Um cartão**, seleciona o destino. Podes deixar a origem por escolher. Se tiveres uma imagem ou pasta selecionada, a app bloqueia a formatação do cartão que contém essa origem. Confirma o nome, o identificador, o leitor e a capacidade. Se tiveres dúvidas quanto às permissões, usa **Testar acesso**.
2. Clica em **Formatação completa…** no canto inferior esquerdo. **Esta opção elimina todas as partições, incluindo o arranque.** Confirma o cartão na janela e clica em **Apagar e formatar**. Autoriza a operação no macOS.
3. O motor mantém o cartão aberto desde o teste inicial até ao fim da releitura. Escreve zeros em todos os setores lógicos e volta a lê-los para confirmar os zeros. Se o volume voltar a ser montado antes de começar a escrever, a app interrompe a operação. Cria uma tabela MBR com uma única partição exFAT chamada `MISTER_SD`, verifica o volume e ejeta o cartão.
4. Aguarda **Cartão formatado e ejetado** antes de o retirares. Se a operação for interrompida, o cartão pode precisar de nova formatação. Esta operação fica fora do total de cartões preparados.

O cartão fica sem arranque MiSTer. A formatação é uma função própria da app, independente do SD Memory Card Formatter da SD Association. A releitura de zeros não deteta todas as falsificações de capacidade nem garante o apagamento físico de células de memória remapeadas.

## Clonar para um cartão maior

Usa **Clonar** para passar, por exemplo, de 128 GB para 256 GB com dois leitores. A app recria o arranque da DE10-Nano e reserva para a partição exFAT MiSTer_Data todo o espaço disponível depois do arranque e do alinhamento. Copia os ficheiros diretamente entre cartões, incluindo configurações, cores e jogos guardados. Não precisa de guardar uma imagem intermédia no Mac.

![Clonagem de 128 para 256 GB em modo escuro](docs/Clonar-PT.png)

*Interface SwiftUI com cartões e valores simulados. A grelha inspirada no X-Copy da Amiga mostra o progresso da operação. Cada bloco corresponde a um ponto percentual.*

1. Liga os dois leitores. Em **Clonar**, seleciona primeiro o **Cartão de origem**. A app usa o volume FAT ou exFAT já montado pelo macOS e só o abre para leitura. Se o cartão tiver proteção física contra escrita, podes mantê-la ativa. A origem tem de apresentar um único volume montado e os cinco ficheiros indicados em [Cópia de ficheiros](#cópia-de-ficheiros), com a versão de U-Boot suportada.
2. Seleciona o **Cartão de destino**. Compara a capacidade, o nome, o leitor e o identificador dos dois cartões. O mesmo cartão não pode ocupar os dois lugares.
3. Clica em **Analisar sem gravar**. A app valida o arranque, calcula o SHA-256 dos ficheiros e confirma se há espaço suficiente. Revê a quantidade de ficheiros e o tamanho da cópia. Uma mudança de seleção exige nova análise.
4. **A clonagem apaga todas as partições e todos os dados do destino.** Clica em **Clonar…**, confere de novo os dois leitores e confirma **Apagar e clonar**. A app reconfirma a origem e pede autorização na janela do macOS para preparar o destino. Mantém ambos os cartões ligados e não alteres os ficheiros durante a operação.
5. A app escreve zeros em toda a superfície lógica do destino e relê os setores. Esta etapa pode demorar mesmo que a origem tenha poucos ficheiros. Depois cria as partições, instala e relê o U-Boot, copia os ficheiros e verifica os SHA-256 depois de voltar a montar a partição. A limpeza de metadados do macOS é feita apenas no destino.
6. Aguarda a indicação **Cartão preparado e ejetado**. Ejeta a origem no Finder antes de a retirar. Testa o arranque do novo cartão na DE10-Nano e confirma os teus jogos guardados e configurações antes de reutilizares o original.

A clonagem recria uma instalação MiSTer compatível a partir dos ficheiros. Não conserva partições personalizadas, setores livres ou alterações feitas diretamente nos setores de arranque. Cada clonagem prepara de novo todo o destino. Para preservar a disposição exata das partições ou trabalhar com um único leitor, usa **Backup** e restaura a imagem. Nesse caso, a partição de dados mantém o tamanho original mesmo num cartão maior.

## Criar e restaurar um backup

O modo **Backup** lê todos os setores de um cartão de origem. A imagem conserva a tabela de partições, o U-Boot, os ficheiros ocultos e o espaço livre. Pode incluir vestígios de ficheiros eliminados. Protege a imagem como protegerias o original. A compressão não cifra os dados.

![Modo Backup da versão 2.5 com um cartão simulado](docs/Backup-PT.png)

*Demonstração gerada pela interface SwiftUI com dados simulados.*

1. Escolhe **Backup** no topo e seleciona o cartão de origem. Confere o identificador, a capacidade e o leitor. Os cartões MiSTer elegíveis com proteção contra escrita também podem ser lidos.
2. Escolhe **Comprimido · IMG.GZ** ou **Sem compressão · IMG**. As duas opções preservam o cartão completo. O tamanho do ficheiro comprimido depende também do conteúdo dos setores livres.
3. Clica em **Criar backup…** e indica um nome novo numa pasta fora do cartão. Guarda em APFS ou exFAT se o ficheiro puder atingir 4 GiB. A app verifica o espaço disponível, reserva 1 GiB e recusa substituir ficheiros. Se o espaço livre deixar de ser suficiente, interrompe a operação e tenta remover os temporários.
4. Autoriza o acesso de leitura na janela do macOS. O utilitário authopen do macOS abre o dispositivo apenas para leitura. O processo da tua conta guarda o ficheiro. A app desmonta o cartão, lê os setores e tenta ejetá-lo no fim da leitura. A verificação da imagem pode continuar no Mac após a ejeção. Se a ejeção falhar, confirma o estado do leitor no Finder.
5. Aguarda **Backup verificado**. O motor relê o ficheiro guardado e compara o SHA-256 da imagem original com o da leitura do cartão. Usa o ícone de pasta para o localizar. Mantém as somas de verificação ao lado do ficheiro. O registo acompanha a operação, que fica fora da contagem de cartões preparados.

| Formato | Ficheiros para um backup com o nome MiSTer | Verificação |
| --- | --- | --- |
| IMG.GZ | `MiSTer.img.gz`, `MiSTer.img.gz.sha256`, `MiSTer.img.sha256` | SHA-256 do ficheiro comprimido e da imagem descomprimida. |
| IMG | `MiSTer.img`, `MiSTer.img.sha256` | SHA-256 da imagem integral. |

Para restaurar o último backup da sessão, clica em **Usar como origem**. A aplicação passa para **Um cartão** e **Imagem de disco**, sem selecionar um destino nem gravar. Podes também voltar a abrir a imagem mais tarde em **Imagem de disco**. Um IMG.GZ é descomprimido por blocos na verificação e no restauro, sem guardar uma segunda imagem integral no Mac.

> **O restauro apaga o cartão de destino.** Usa outro cartão com pelo menos o mesmo número de setores do original. Mesmo dois cartões anunciados como 128 GB podem ter capacidades reais diferentes. Seleciona o destino, executa **Verificar sem gravar** e só depois escolhe **Preparar cartão…**. A confirmação de apagamento é independente da autorização de leitura. O espaço adicional de um cartão maior não é expandido automaticamente.

## Escolher uma origem

| Origem | Conteúdo | Resultado esperado |
| --- | --- | --- |
| **Cópia MiSTer** | Pasta, ZIP ou TAR.GZ com uma cópia de ficheiros compatível | Recria as partições da DE10-Nano e instala o sistema personalizado. |
| **Mr. Fusion** | Instalador oficial v2.10 obtido diretamente no GitHub | Grava a imagem de instalação base. A DE10-Nano termina a instalação e expande o cartão ao arrancar. |
| **Imagem de disco** | IMG, RAW ou ISO, também em GZ, XZ ou ZIP com uma única imagem | Reproduz os bytes da imagem a partir do primeiro setor. As partições dependem da imagem escolhida. |

### Mr. Fusion

Escolhe **Mr. Fusion** na lista da origem. Se a imagem ainda não estiver no Mac, usa **Descarregar**. A aplicação guarda o [ZIP oficial v2.10](https://github.com/MiSTer-devel/mr-fusion/releases/tag/v2.10) na pasta de suporte local. **Voltar a obter** permite renovar a cópia. Uma imagem diferente pode ser aberta manualmente em **Imagem de disco**.

![Verificação da formatação com o Mr. Fusion num cartão simulado](docs/Fusion-EN.png)

A aplicação confere o ZIP e a imagem extraída com os valores SHA-256 calculados a partir da versão descarregada do projeto MiSTer-devel. Estes valores permitem detetar alterações. A aplicação confirma igualmente o tamanho da imagem de 120 MiB e a tabela MBR, incluindo a partição 0xA2. A versão está fixa para manter a mesma imagem entre lotes.

Depois da ejeção, coloca o microSD no leitor da própria DE10-Nano e liga a placa. Aguarda a conclusão do instalador. Para cartões com os ficheiros personalizados da loja, escolhe **Cópia MiSTer**. [Guia oficial de instalação](https://mister-devel.github.io/MkDocs_MiSTer/setup/software/).

### Cópia de ficheiros

A origem sugerida é procurada em `~/MiSTer-SD-Masters`. A pasta de conteúdo deve ter MiSTer, menu.rbf, linux/linux.img, linux/zImage_dtb e linux/uboot.img. O U-Boot suportado tem 515 141 bytes e SHA-256 `e2d46cf9fe1ec40ca2c9c7409870249f267e06f70e5736dc6d30b4e21fe62a64`. Uma versão diferente requer validação prévia.

O motor cria MBR, exFAT MiSTer_Data e arranque de tipo 0xA2. Relê o arranque, copia os ficheiros e verifica cada SHA-256 após desmontar e voltar a montar a partição. A limpeza seletiva remove .DS_Store, ficheiros ._* e diretórios __MACOSX vazios. Preserva os ficheiros ocultos da cópia, incluindo .MiSTer.old, e os diretórios de sistema geridos pelo macOS.

### Imagem de disco

![Restauro de uma imagem de teste](docs/Restore-EN.png)

Usa apenas imagens completas e de confiança. A aplicação valida o tamanho em setores de 512 bytes, a capacidade de cada destino e as somas de referência associadas, quando disponíveis. ZIP aceita uma única imagem armazenada ou comprimida por Deflate. GZ e XZ aceitam um único fluxo. O formato IMG.GZ é processado por blocos. A extração dos outros formatos comprimidos requer espaço para a imagem integral e pelo menos 1 GiB de reserva. As imagens simples são lidas diretamente.

Depois de gravar, a aplicação relê e compara o SHA-256 da zona ocupada pela imagem. Este modo preserva a estrutura de origem e não faz limpeza ou expansão. A gravação de um ISO ou de uma imagem genérica não garante compatibilidade com a DE10-Nano.

## Preparar um lote

![Quatro operações em simultâneo com dados simulados](docs/Multi-EN.png)

1. Escolhe **Um cartão** ou **Vários cartões** e confirma a origem. A seleção do modo é memorizada.
2. Liga os leitores. Confere os identificadores e, em **Vários cartões**, seleciona explicitamente os destinos. Se houver leitores iguais, liga-os um de cada vez para identificar o disco correspondente.
3. Usa **Verificar sem gravar** para confirmar a origem, o espaço e os cartões sem autorização administrativa. Esta ação não testa os setores físicos.
4. Seleciona **Preparar**, revê a lista de destinos e confirma **Apagar e instalar**. Autoriza o lote na janela do macOS. A aplicação não recebe nem guarda a palavra-passe. Se necessário, permite ao macOS o acesso aos volumes amovíveis.
5. A primeira fase de escrita grava zeros em toda a superfície lógica e volta a lê-la. Num cartão de 128 GB, as duas passagens movimentam cerca de 256 GB antes da instalação. O tempo depende do cartão, do leitor e da largura de banda USB. A estimativa de tempo é relativa à passagem atual.
6. Aguarda a indicação de **ejeção** de cada destino. Podes substituí-lo e confirmar outro lote enquanto as restantes operações continuam. Cada novo lote requer nova confirmação e autorização. O botão de paragem de um painel cancela apenas essa operação. Uma interrupção após o início da escrita pode deixar o cartão incompleto.

A mesma origem é extraída e validada uma vez por sessão. Alterações à origem invalidam a reutilização. Usa o botão circular ao lado de **Origem verificada** para libertar os temporários. A mudança de modo ou de origem fica bloqueada durante operações. Os pedidos de autorização e a criação de tabelas de partições são coordenados para evitar sobreposição. A formatação integral, as cópias e as verificações de diferentes cartões podem decorrer em paralelo.

## Confirmar o resultado

- Num cartão clonado, desliga a DE10-Nano, insere o novo microSD na própria placa e liga-a. Confirma o menu, abre um core que conheces, carrega um jogo guardado e verifica os teus comandos. Mantém o original intacto até concluíres estes passos.
- Se a verificação SHA-256 falhar, guarda o original. Volta a validar a origem e verifica o leitor e o cartão de destino antes de tentar outra vez. Não uses como cópia de segurança um cartão com erro ou uma preparação interrompida.
- Se o macOS indicar uma ejeção incorreta, confirma no Finder qual foi o volume afetado. A indicação de sucesso num leitor não confirma a ejeção de outro.

## Histórico e segurança

- **Histórico** apresenta totais diários, tempo médio, erros e exportação CSV por filtro. Os registos ficam na conta local em `~/Library/Application Support/MiSTer SDCard Studio Production`. O registo textual fica em `~/Library/Logs/MiSTer SDCard Studio Production`.
- Cada tarefa tem uma identidade de cartão, identificação de operação e canal local próprio. O motor Python corre com a conta do utilizador. A app pede ao macOS direitos de acesso específicos para cada dispositivo e recebe um descritor do utilitário authopen. O teste de acesso e o backup só pedem leitura. A app confirma a identidade do cartão antes e depois da autorização. Um novo cartão não herda a autorização do anterior. O motor exclui discos internos do sistema, dispositivos virtuais, volumes protegidos, leitores não reconhecidos e setores de tamanho incompatível.
- O registo pode ser filtrado por disco. **Escrita mecânica** pode ser desligada e respeita a redução de movimento. A opção **Copiar** utiliza o texto disponível mesmo durante a animação.
- A escrita de zeros na superfície lógica não equivale a eliminação forense dos dados da memória flash.

## Xcode e testes

Abre `MiSTerSD.xcodeproj`, seleciona **MiSTerSD** e **My Mac**, e compila com ⌘R. O projeto usa o Python 3 disponibilizado pelas ferramentas de desenvolvimento da Apple, sem pacotes Python adicionais. O projeto usa assinatura local por predefinição. Se tiveres uma identidade Apple Development, podes usá-la no Xcode para manter a identidade da tua compilação. O macOS controla as permissões em separado. A app não está notarizada para distribuição pública. A imagem Mr. Fusion, as cópias personalizadas, os jogos e os registos de produção ficam fora do repositório.

Para verificar e compilar na raiz do projeto, executa os comandos seguintes.

```sh
/usr/bin/python3 -B -m unittest discover -s Tests
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift Master.swift History.swift Seal.swift Model.swift Fusion.swift Tests/ModelChecks.swift -o .model-check && ./.model-check
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift History.swift Tests/HistoryChecks.swift -o .history-check && ./.history-check
/bin/sh Tests/check-bridge.sh
xcodebuild -project MiSTerSD.xcodeproj -scheme MiSTerSD -configuration Release -destination 'platform=macOS,arch=arm64' -derivedDataPath .build build
```

A soma de `tools.py` está fixada em `Seal.swift`. Se alterares o motor, revê as alterações, corre os testes e atualiza a constante com o resultado de `shasum -a 256 tools.py` antes de recompilar. O utilitário authopen recebe a autorização pela entrada padrão. O motor verifica o tipo de dispositivo, a identidade e o modo de acesso do descritor recebido.

Os testes usam ficheiros temporários, canais UNIX e discos virtuais em memória. Os ensaios cobrem concorrência, substituição de cartão, cancelamento, alterações da origem, ZIP, GZ, XZ, SHA-256, falhas de leitura, histórico e CSV. O renderizador em Tests/Preview.swift utiliza dados de demonstração. Nenhum teste automático autoriza escrita física. Os testes de backup simulam cartões protegidos, mudança de leitor, cancelamento, falta de espaço, adulteração dos dados, conflitos de nomes e restauro por blocos. Os testes de clonagem incluem a passagem simulada de 128 para 256 GB, a exclusão da própria origem como destino, alterações antes de confirmar, erros de leitura e a verificação dos ficheiros copiados. Os testes de acesso cobrem a leitura limitada a 512 bytes, a mudança do cartão e a recusa de permissões. Os testes de formatação incluem falhas de leitura, cancelamento, troca de cartão e validação da partição. Na versão 2.5.2 falta validar em equipamento real o acesso direto após a autorização do macOS, a formatação independente, o backup e o restauro, a clonagem com dois leitores e o arranque na DE10-Nano.
