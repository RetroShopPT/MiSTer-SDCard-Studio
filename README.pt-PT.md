# MiSTer SDCard Studio v2.9.0 RC1 · Build 37 · Manual

**Production Studio by UltimateMiSTer.com**

[Resumo](README.md) · [Código-fonte ZIP](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/archive/refs/tags/v2.9.0-rc.1.zip) · [Ensaios da RC1](VALIDACAO.md) · [English manual](Guide-EN.md) · [Tutorial ilustrado](https://ultimatemister.com/tutorials/mister-sdcard-studio/?studio=28036)

> **Pré-lançamento de código-fonte para testes.** As imagens e o tutorial ilustram a versão 2.8. Começa por um cartão de teste sem dados importantes e conserva o original até confirmares que a cópia arranca na DE10-Nano. Os ensaios automáticos usam cartões simulados.

Aplicação SwiftUI multilingue para macOS 14 ou posterior, exclusivamente para Apple Silicon (arm64). O modo **Um cartão** apresenta um destino em detalhe. **Vários cartões** organiza até oito operações numa grelha e permite reutilizar leitores enquanto os outros continuam ocupados. **Backup** lê um cartão de cada vez e guarda uma imagem integral para restauro. **Clonar** transfere a instalação MiSTer de um cartão para outro e ajusta a partição de dados ao espaço disponível.

No menu do globo, escolhe **Seguir o macOS**, **Português**, **English**, **Español** ou **Français**. A escolha fica guardada. O modo automático segue a ordem dos idiomas preferidos no Mac e usa inglês quando nenhum é suportado. O idioma pode ser alterado entre operações. A interface, os avisos da aplicação, o progresso, o histórico e os cabeçalhos do CSV acompanham a escolha. As linhas já escritas no registo conservam o idioma original. Os diálogos do sistema seguem as preferências do macOS.

> **A formatação, a instalação, o restauro e a clonagem eliminam as partições e os ficheiros do destino.** Confirma sempre o identificador, o leitor, a capacidade e o nome do cartão. Guarda uma cópia dos dados importantes noutro dispositivo.

Na v2.9, cada sessão começa com **Quick Format** e **Verificação → Completa**. Esta combinação dispensa a escrita de zeros em todo o cartão e confirma por releitura os dados que a app instalou. **Os setores que ficarem por utilizar podem conservar dados recuperáveis.**

![Um cartão com Mr. Fusion selecionado, Quick Format e verificação completa antes da gravação](docs/Fusion-Quick-EN.png)

*Exemplo com um cartão simulado. A versão aparece junto ao título, no cabeçalho com o sol e as montanhas. Os dois seletores ficam junto ao registo.*

## Correções da RC1

- Ao detetar a remoção de um cartão, o Studio descarta a verificação anterior. Uma pesquisa atrasada já não apaga um resultado mais recente.
- Só uma confirmação explícita da releitura acrescenta bytes verificados ao histórico. Se parares a verificação no último bloco de um ficheiro, o Studio continua a comunicar qualquer divergência SHA-256 detetada nesse ficheiro.
- Antes de confirmar um backup, o Studio volta a verificar os ficheiros de controlo e os metadados da imagem. Se o macOS indicar −69673 depois de uma formatação isolada, o Studio confirma o cartão e o volume antes de repetir a verificação uma vez.

## Primeiros passos no Mac

1. Descomprime o ZIP e abre **Validar-e-Instalar.command** com o Xcode instalado. A instalação fica em `~/Applications/MiSTer SDCard Studio 2.9 RC1.app`, com histórico próprio. O comando preserva as exclusões de volumes da instalação de produção e recusa substituir outra RC1. Precisas de macOS 14 ou posterior e de um Mac com Apple Silicon. A aplicação usa o Python 3 das ferramentas do Xcode.
2. Desliga os dispositivos de armazenamento de que não precisas. Em **Um cartão**, insere um cartão de teste. Se só houver um destino elegível, a aplicação seleciona-o e tenta ler os primeiros 512 bytes. Se houver vários, escolhe o destino. Confirma sempre o nome, a capacidade, o leitor e o número do disco. Ao sair de **Backup** ou **Clonar**, podes ter de voltar a escolher o destino.
3. Para instalar ou restaurar, usa **Verificar sem gravar** para confirmar a origem e a capacidade disponível. Revê o destino em **Preparar cartão…**. Confirma no botão vermelho ou carrega em Esc para cancelar.

### O que significa o cadeado?

![Dois exemplos da mesma barra. Leitura OK aparece com um visto verde e Teste opcional com um cadeado laranja.](docs/Access-PT.png)

| Estado | O que fazer |
| --- | --- |
| Visto verde · **Leitura OK** | A aplicação conseguiu ler o primeiro setor. Podes continuar. A permissão de escrita é verificada em separado. |
| Cadeado laranja · **Teste opcional** | Podes avançar para **Preparar cartão…**. A aplicação confirma o acesso com a mesma autorização antes de apagar dados. Usa o teste em separado apenas para diagnosticar permissões. |
| Aviso vermelho | Para e verifica as permissões, o leitor e o cartão selecionado antes de voltares a tentar. |

A inserção do cartão nunca inicia uma gravação. O teste automático usa as permissões disponíveis, sem pedir privilégios de administrador. Quando retiras o cartão, o resultado desaparece. A aplicação nunca guarda a palavra-passe.

**Para evitar pedidos adicionais de palavra-passe**, dispensa o teste manual e a formatação isolada quando vais instalar a MiSTer. A preparação já inclui a formatação. O teste manual, uma formatação em separado ou uma nova operação podem exigir outra autorização do macOS.

### Se o macOS bloquear o acesso

Usa o escudo junto ao indicador de leitura. Em **Privacidade e Segurança → Ficheiros e pastas**, verifica o acesso a volumes amovíveis. Se o acesso direto continuar bloqueado, revê **Acesso total ao disco**. É uma permissão ampla. Só a concedas se confiares na compilação. Usa **Mostrar app no Finder** para identificar o executável certo. A autorização de administrador é independente desta permissão. [Privacidade no macOS](https://support.apple.com/guide/security/secddd1d86a6/web).

Se alterares as permissões, aguarda o fim das operações, fecha e reabre a aplicação e repete o teste. Se falhar, não avances para a formatação. Ejeta os cartões montados no Finder antes de os retirar.

### Escolhe a operação

| Objetivo | Modo e origem | O que acontece ao espaço livre |
| --- | --- | --- |
| Deixar um cartão vazio em exFAT | **Um cartão → Quick Format…** ou **Formatação completa…** | Um único volume MISTER_SD montado no Mac, sem instalação MiSTer. |
| Começar com um cartão novo | **Um cartão → Mr. Fusion** | A instalação termina na DE10-Nano e usa o espaço disponível. |
| Passar de 128 para 256 GB | **Clonar**, com dois leitores | O exFAT é recriado à medida do destino. |
| Guardar uma cópia integral | **Backup → IMG.GZ ou IMG** | A imagem inclui todos os setores, mesmo os livres. |
| Repor uma imagem com um leitor | **Um cartão → Imagem de disco** | A geometria é preservada. Espaço adicional fica por alocar. |
| Preparar várias unidades | **Vários cartões** | Cada destino segue o modo de origem escolhido. |

O acesso a uma pasta pode deixar a leitura direta dos setores bloqueada. Não concedas acesso total a um interpretador ou a uma shell. Consulta as [opções de privacidade da Apple](https://support.apple.com/en-us/149699) e testa de novo após reabrir a aplicação.

## Escolher a formatação e a verificação

Os dois menus ficam na linha do **Registo**. Em janelas estreitas, procura os ícones da borracha e do escudo. Revê as opções iniciais antes de confirmar. Aplicam-se a todos os destinos selecionados. A formatação fica bloqueada durante a operação. Podes [alterar a releitura final de cada cartão](#alterar-a-verificação-durante-a-cópia).

Em **Formatação**, escolhe uma das opções seguintes.

- **Quick Format** é a predefinição. Ao instalar ficheiros ou clonar, a app recria as partições. Ao gravar uma imagem, começa no primeiro setor e mantém a estrutura da imagem. Em ambos os casos, dispensa a passagem de zeros por todo o cartão.
- **Formatação completa** escreve zeros em todos os setores lógicos antes de criar o volume ou instalar o conteúdo. Para confirmar também esses zeros, usa **Verificação → Completa**. Num cartão de 128 GB, estas duas passagens movimentam cerca de 256 GB antes da instalação.

| Verificação | Instalação, imagem ou clonagem | Cartão vazio em exFAT | Releitura dos zeros |
| --- | --- | --- | --- |
| **Completa** (predefinição) | Relê os ficheiros ou a zona da imagem e compara os SHA-256. | Verifica o volume exFAT. | Apenas com **Formatação completa**. |
| **Só dados gravados** | Relê os mesmos dados e compara os SHA-256. | Verifica o volume exFAT. | Não. |
| **Desligada** | Omite a releitura dos ficheiros ou da imagem. | Omite a verificação do sistema de ficheiros. | Não. |

Com **Quick Format**, as duas primeiras opções fazem as mesmas verificações. Para escrever zeros e reler toda a capacidade lógica, escolhe **Formatação completa** e **Verificação → Completa**.

Com a verificação **Desligada**, alguns erros de gravação podem passar despercebidos. A app mantém a validação da origem e da identidade do cartão. Confirma a estrutura das partições que cria e, na instalação por ficheiros ou na clonagem, relê sempre o MBR e o U-Boot. A gravação de uma imagem genérica mantém a estrutura fornecida pela própria imagem.

**Backup** usa sempre verificação SHA-256. **Verificar sem gravar** e **Analisar sem gravar** continuam disponíveis antes da escrita. Estas ações avaliam a origem e o destino sem testar a gravação física.

## Alterar a verificação durante a cópia

Para terminar a cópia sem esperar pela releitura, abre o menu **06 Verificação** enquanto decorre a etapa **05 Cópia**. Confere o nome, a capacidade e o número do disco na janela que aparece antes de confirmar. A alteração aplica-se apenas a esse cartão e a essa operação.

- **Um cartão** ou **Clonar** · Usa a etapa de verificação ou o escudo na barra do **Registo**. A barra indica **Verificação ativa** ou **Sem verificação dos dados**. Numa janela estreita, procura o escudo com a seta.
- **Vários cartões** · Clica no escudo do painel do cartão pretendido. Os outros cartões mantêm as suas opções.
- **Imagem de disco** ou **Mr. Fusion** · Usa a etapa de verificação ou o escudo durante a gravação da imagem. O número da etapa pode ser diferente do de uma cópia de ficheiros.

![Controlos da verificação do destino durante uma cópia simulada](docs/Live-PT.png)

| Momento | Ação | Resultado |
| --- | --- | --- |
| Cópia com verificação ativa | **Saltar verificação** | A aplicação termina a gravação e dispensa a releitura do destino. |
| Cópia com verificação desligada | **Verificar após a cópia** | A aplicação vai reler os ficheiros ou a imagem e comparar as somas SHA-256. Podes voltar a mudar de opção enquanto a cópia decorre. |
| Releitura do destino | **Parar verificação** | A releitura termina. Já não podes retomá-la nesta operação. |

![Releitura dos dados gravados num cartão simulado](docs/Verify-PT.png)

**Aguarda a ejeção.** A aplicação mantém a limpeza habitual na cópia de ficheiros e na clonagem e ejeta o destino. Uma imagem conserva o conteúdo e a estrutura originais. O botão de paragem do painel cancela toda a operação desse cartão e pode deixar a cópia incompleta.

Se saltares ou parares a releitura, o **Histórico** e o CSV exportado indicam **Dados não verificados** e **0 bytes verificados**, mesmo que a aplicação já tenha verificado parte do cartão. Guarda o original até confirmares o resultado.

Estes controlos alteram apenas a releitura final dos dados. Mantêm-se as verificações da origem, da identidade do cartão e do arranque, quando aplicáveis. A formatação e as passagens de zeros mantêm as opções iniciais. O **Backup** verifica sempre a imagem guardada e a formatação isolada em exFAT usa as opções confirmadas antes do início.

## Ejetar um cartão

Em **Um cartão**, clica em **⏏ Ejetar** no canto superior direito do painel do cartão. Podes fazê-lo depois de **Verificar sem gravar**, de uma formatação isolada ou sempre que o cartão selecionado estiver livre. Em **Vários cartões**, espera que todas as operações terminem e usa o ícone de ejeção do cartão pretendido.

![Botão Ejetar à direita depois da verificação da origem](docs/Eject-PT.png)

Aguarda a mensagem **Ejetado · pronto a retirar** antes de desligar o leitor. A ejeção não verifica os ficheiros no destino nem acrescenta uma gravação ao Histórico. **Origem verificada** refere-se aos ficheiros originais. Se o leitor estiver ocupado, mantém o cartão ligado, fecha os ficheiros abertos e tenta de novo. Se o macOS demorar a identificar os discos, aguarda a pesquisa seguinte ou clica em **Atualizar**. A aplicação nunca força a ejeção.

## Formatar um cartão vazio

Usa esta operação para obter um único volume exFAT com o nome `MISTER_SD`, sem arranque MiSTer. **Tanto Quick Format como Formatação completa deixam o cartão montado no Mac quando usados apenas para formatar.**

Se o objetivo é instalar, restaurar ou clonar, podes passar diretamente à operação pretendida. A app já aplica a formatação escolhida durante essa operação e ejeta o destino no fim.

1. Em **Um cartão**, seleciona o destino. Podes deixar a origem por escolher. Se tiveres selecionado uma imagem ou pasta no próprio cartão, a app bloqueia a formatação desse destino. Confirma o nome, o identificador, o leitor e a capacidade.
2. Escolhe **Formatação** e **Verificação** junto ao **Registo**. O botão no canto inferior esquerdo muda para **Quick Format…** ou **Formatação completa…**, conforme a escolha.
3. Clica nesse botão. **Todas as partições do destino serão eliminadas, incluindo o arranque.** Revê as opções, clica em **Apagar e formatar** e autoriza no macOS.
4. A app cria uma tabela MBR com uma única partição exFAT e confirma a estrutura. Se a verificação estiver ativa, verifica também o volume. A última etapa é **Montagem**. Aguarda a mensagem **Cartão formatado e montado**.
5. Para continuar a preparar o cartão, deixa-o no leitor. Confirma que `MISTER_SD` está disponível como destino, escolhe a origem e usa **Verificar sem gravar** antes de **Preparar cartão…**. A gravação requer uma nova confirmação.

> **Antes de retirar o cartão ou desligar o leitor**, clica em **Ejetar** no painel de `MISTER_SD` e aguarda a confirmação. Também podes ejetá-lo no Finder. O fim da formatação independente confirma que o cartão está montado e disponível para usar.

Uma interrupção pode obrigar a repetir a formatação. A formatação independente fica fora do total de cartões preparados.

### Erro 69673 na verificação do exFAT

Na formatação isolada, a RC1 aguarda 1,5 segundos se o volume estiver ocupado (−69673). Confirma o cartão, o UUID, a partição e a montagem antes de repetir a verificação uma única vez. Nunca repete a formatação.

> **Se o macOS voltar a indicar `-69673` (Unable to unmount volume for repair), a formatação ficou por verificar.** O cartão pode aparecer no Finder mesmo depois de a verificação ter falhado. Aguarda que o Studio pare, fecha os ficheiros e as aplicações que estejam a usar o cartão e executa a função de reparação (First Aid) no volume correto no Utilitário de Discos. Mantém a verificação ativa. Se a verificação voltar a falhar, põe o cartão de parte. Ejeta-o no Finder antes de desligar o leitor.

### Formatação completa

![Formatação completa com a releitura em curso e a terceira etapa em destaque](docs/Format-PT.png)

*A terceira etapa, **Reler setores**, está em curso nesta simulação com formatação completa e verificação completa. Cada um dos 100 blocos inspirados no X-Copy representa um ponto percentual da operação. A faixa nas cores do ZX Spectrum identifica a etapa ativa. A velocidade e o tempo restante referem-se à passagem em curso.*

A app mantém o dispositivo aberto desde a leitura inicial até ao fim da passagem de zeros e da respetiva releitura, quando selecionada. A releitura de zeros não deteta todas as falsificações de capacidade nem garante a eliminação física dos dados em células de memória remapeadas. A função de formatação é independente do SD Memory Card Formatter da SD Association.

## Clonar para um cartão maior

Usa **Clonar** para passar, por exemplo, de 128 GB para 256 GB com dois leitores. A app recria o arranque da DE10-Nano e reserva para a partição exFAT MiSTer_Data todo o espaço disponível depois do arranque e do alinhamento. Copia os ficheiros diretamente entre cartões, incluindo configurações, cores e jogos guardados. Não precisa de guardar uma imagem intermédia no Mac.

![Clonagem de 128 para 256 GB em modo escuro](docs/Clonar-PT.png)

*Interface SwiftUI com cartões e valores simulados. A grelha inspirada no X-Copy da Amiga mostra o progresso da operação. Cada bloco corresponde a um ponto percentual.*

1. Liga os dois leitores. Em **Clonar**, seleciona primeiro o **Cartão de origem**. A app usa o volume FAT ou exFAT já montado pelo macOS e só o abre para leitura. Se o cartão tiver proteção física contra escrita, podes mantê-la ativa. A origem tem de apresentar um único volume montado e os cinco ficheiros indicados em [Cópia de ficheiros](#cópia-de-ficheiros), com a versão de U-Boot suportada.
2. Seleciona o **Cartão de destino**. Compara a capacidade, o nome, o leitor e o identificador dos dois cartões. O mesmo cartão não pode ocupar os dois lugares.
3. Clica em **Analisar sem gravar**. A app valida o arranque, calcula o SHA-256 dos ficheiros e confirma se há espaço suficiente. Revê a quantidade de ficheiros e o tamanho da cópia. Uma mudança de seleção exige nova análise.
4. **A clonagem substitui todas as partições do destino.** Revê a formatação e a verificação, clica em **Clonar…**, confere os dois leitores e confirma **Apagar e clonar**. A app reconfirma a origem e pede autorização na janela do macOS para preparar o destino. Mantém ambos os cartões ligados e não alteres os ficheiros durante a operação.
5. A app aplica a formatação escolhida, cria as partições, instala e relê o U-Boot e copia os ficheiros. Se a verificação estiver ativa, volta a montar a partição e compara os SHA-256 dos ficheiros copiados. A limpeza de metadados do macOS é feita apenas no destino.
6. Aguarda a indicação de ejeção do destino. Se a verificação estiver desligada, o painel assinala que os dados ficaram por verificar. Ejeta a origem no Finder antes de a retirar. Testa o arranque do novo cartão na DE10-Nano e confirma os teus jogos guardados e configurações antes de reutilizares o original.

A clonagem recria uma instalação MiSTer compatível a partir dos ficheiros. Não conserva partições personalizadas, setores livres ou alterações feitas diretamente nos setores de arranque. Cada clonagem prepara de novo todo o destino. Para preservar a disposição exata das partições ou trabalhar com um único leitor, usa **Backup** e restaura a imagem. Nesse caso, a partição de dados mantém o tamanho original mesmo num cartão maior.

## Criar e restaurar um backup

O modo **Backup** lê todos os setores do cartão de origem e verifica sempre a imagem guardada, mesmo que tenhas desligado a verificação para a operação anterior. A imagem conserva a tabela de partições, o U-Boot, os ficheiros ocultos e o espaço livre. Pode incluir vestígios de ficheiros eliminados. Protege a imagem como protegerias o original. A compressão não cifra os dados.

![Modo Backup com um cartão simulado](docs/Backup-PT.png)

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

![Releitura dos zeros com Formatação completa e Mr. Fusion num cartão simulado](docs/Fusion-EN.png)

*Esta simulação mostra a passagem adicional de releitura dos zeros. Com Quick Format, a app segue para a gravação da imagem após as verificações iniciais.*

A aplicação confere o ZIP e a imagem extraída com os valores SHA-256 calculados a partir da versão descarregada do projeto MiSTer-devel. Estes valores permitem detetar alterações. A aplicação confirma igualmente o tamanho da imagem de 120 MiB e a tabela MBR, incluindo a partição 0xA2. A versão está fixa para manter a mesma imagem entre lotes.

Escolhe o destino, usa **Verificar sem gravar**, clica em **Preparar cartão…** e confirma **Apagar e instalar**. Aguarda a ejeção. Com a DE10-Nano desligada, coloca o microSD no leitor da própria placa e liga-a. Aguarda a conclusão do instalador. Para cartões com os ficheiros personalizados da loja, escolhe **Cópia MiSTer**. [Guia oficial de instalação](https://mister-devel.github.io/MkDocs_MiSTer/setup/software/).

### Cópia de ficheiros

A origem sugerida é procurada em `~/MiSTer-SD-Masters`. A pasta de conteúdo deve ter MiSTer, menu.rbf, linux/linux.img, linux/zImage_dtb e linux/uboot.img. O U-Boot suportado tem 515 141 bytes e SHA-256 `e2d46cf9fe1ec40ca2c9c7409870249f267e06f70e5736dc6d30b4e21fe62a64`. Uma versão diferente requer validação prévia.

O motor cria uma tabela MBR, a partição exFAT `MiSTer_Data` e a partição de arranque de tipo 0xA2. Relê sempre o arranque e copia os ficheiros. Com a verificação ativa, desmonta e volta a montar a partição de dados e confirma cada SHA-256. A limpeza seletiva remove `.DS_Store`, ficheiros `._*` e diretórios `__MACOSX` vazios. Preserva os ficheiros ocultos da cópia, incluindo `.MiSTer.old`, e os diretórios de sistema geridos pelo macOS.

### Imagem de disco

![Restauro de uma imagem de teste](docs/Restore-EN.png)

Usa apenas imagens completas e de confiança. A aplicação valida o tamanho em setores de 512 bytes, a capacidade de cada destino e as somas de referência associadas, quando disponíveis. ZIP aceita uma única imagem armazenada ou comprimida por Deflate. GZ e XZ aceitam um único fluxo. O formato IMG.GZ é processado por blocos. A extração dos outros formatos comprimidos requer espaço para a imagem integral e pelo menos 1 GiB de reserva. As imagens simples são lidas diretamente.

Se mantiveres a verificação ativa, a aplicação relê a zona ocupada pela imagem e compara o respetivo SHA-256. Se saltares ou parares a releitura, os dados do destino ficam por verificar. Este modo preserva a estrutura de origem e não faz limpeza ou expansão. A gravação de um ISO ou de uma imagem genérica não garante compatibilidade com a DE10-Nano.

## Preparar um lote

![Quatro operações em simultâneo com dados simulados](docs/Multi-EN.png)

1. Escolhe **Um cartão** ou **Vários cartões** e confirma a origem. A seleção do modo é memorizada.
2. Liga os leitores. Confere os identificadores e, em **Vários cartões**, seleciona explicitamente os destinos. Se houver leitores iguais, liga-os um de cada vez para identificar o disco correspondente.
3. Usa **Verificar sem gravar** para confirmar a origem, o espaço e os cartões sem autorização administrativa. Esta ação não testa os setores físicos.
4. Escolhe a formatação e a verificação para todo o lote. Seleciona **Preparar**, revê a lista de destinos e confirma **Apagar e instalar**. Autoriza o lote na janela do macOS. A aplicação não recebe nem guarda a palavra-passe. Se necessário, permite ao macOS o acesso aos volumes amovíveis.
5. Acompanha cada painel e usa o respetivo escudo se precisares de ajustar a releitura desse cartão. Com **Quick Format**, a app dispensa a passagem de zeros. Com **Formatação completa**, a passagem inicial pode demorar mesmo que a origem tenha poucos ficheiros. O tempo depende do cartão, do leitor e da largura de banda USB. A estimativa refere-se à passagem atual.
6. Aguarda a indicação de **ejeção** de cada destino. Podes substituí-lo e confirmar outro lote enquanto as restantes operações continuam. Cada novo lote requer nova confirmação e autorização. O botão de paragem de um painel cancela apenas essa operação. Uma interrupção após o início da escrita pode deixar o cartão incompleto.

A app pode reutilizar uma origem extraída e validada durante a sessão. Alterações à origem invalidam a reutilização. Usa o botão circular ao lado de **Origem verificada** para libertar os temporários. A mudança de modo ou de origem fica bloqueada durante operações. Os pedidos de autorização e a criação de tabelas de partições são coordenados para evitar sobreposição. A formatação integral, as cópias e as verificações de diferentes cartões podem decorrer em paralelo.

## Confirmar o resultado

- Num cartão clonado, desliga a DE10-Nano, insere o novo microSD na própria placa e liga-a. Confirma o menu, abre um core que conheces, carrega um jogo guardado e verifica os teus comandos. Mantém o original intacto até concluíres estes passos.
- Se a verificação SHA-256 falhar, guarda o original. Volta a validar a origem e verifica o leitor e o cartão de destino antes de tentar outra vez. Não uses como cópia de segurança um cartão com erro ou uma preparação interrompida.
- Se o macOS indicar uma ejeção incorreta, confirma no Finder qual foi o volume afetado. A indicação de sucesso num leitor não confirma a ejeção de outro.

### Porque está bloqueado o seletor de verificação?

O seletor define a opção inicial antes da confirmação. Durante a cópia ou a releitura, usa a [etapa de verificação ou o escudo](#alterar-a-verificação-durante-a-cópia) do destino. Não podes retomar uma releitura interrompida nem alterá-la na limpeza ou ejeção. A verificação do backup é obrigatória.

### Porque aparece «Ejetado · sem verificação dos dados»?

A releitura final estava desligada ou foi omitida ou interrompida. A ejeção, por si só, não confirma a integridade dos ficheiros ou da imagem. Conserva a origem. Na próxima preparação, mantém a verificação ativa até ao fim.

## Histórico e segurança

- **Histórico** apresenta totais diários, tempo médio, erros e exportação CSV por filtro. O detalhe de cada preparação ou clonagem inclui as opções de formatação e verificação. Apenas os dados verificados no destino entram em **Dados verificados**. Se saltares ou interromperes a releitura, a gravação acrescenta zero bytes a esse total. Os registos ficam na conta local em `~/Library/Application Support/MiSTer SDCard Studio 2.9 RC1`. O registo textual fica em `~/Library/Logs/MiSTer SDCard Studio 2.9 RC1`.
- Cada tarefa tem uma identidade de cartão, identificação de operação e canal local próprio. O motor Python corre com a conta do utilizador. A app pede ao macOS direitos de acesso específicos para cada dispositivo e recebe um descritor do utilitário authopen. O teste de acesso e o backup só pedem leitura. A app confirma a identidade do cartão antes e depois da autorização. Um novo cartão não herda a autorização do anterior. O motor exclui discos internos do sistema, dispositivos virtuais, volumes protegidos, leitores não reconhecidos e setores de tamanho incompatível.
- Podes filtrar o registo por disco. Na barra de menus do macOS, usa **Visualização → Escrita mecânica** para ligar ou desligar a animação. O nome do menu depende do idioma do macOS (**View** em inglês). A animação respeita a redução de movimento. **Copiar** inclui todo o texto disponível mesmo durante a animação.
- Se o cartão for mudar de mãos, tem em conta que **Quick Format** pode deixar dados recuperáveis e que a escrita de zeros na superfície lógica não garante uma eliminação forense.

## Acerca do MiSTer SDCard Studio

Abre **MiSTer SDCard Studio → Acerca do MiSTer SDCard Studio** para confirmar a versão e o número da compilação. Se tiveres várias cópias no Mac, procura **v2.9.0 RC1 · Build 37**. A linha de créditos diz «Developed by Ricardo Saraiva».

**Contacto** · [sales@ultimatemister.com](mailto:sales@ultimatemister.com) · [WhatsApp](https://wa.me/351924314187) · [UltimateMiSTer.com](https://ultimatemister.com/)

## Xcode e testes

Para a RC1, usa o comando de instalação. A compilação direta no Xcode usa a lista pública de exclusões vazia. O projeto usa o Python 3 disponibilizado pelas ferramentas de desenvolvimento da Apple, sem pacotes Python adicionais. O projeto usa assinatura local por predefinição. Se tiveres uma identidade Apple Development, podes usá-la no Xcode para manter a identidade da tua compilação. O macOS controla as permissões em separado. A app não está notarizada para distribuição pública. A imagem Mr. Fusion, as cópias personalizadas, os jogos e os registos de produção ficam fora do repositório.

Para verificar e compilar na raiz do projeto, executa os comandos seguintes.

```sh
/usr/bin/python3 -B -m unittest discover -s Tests
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift Master.swift History.swift Seal.swift Model.swift Fusion.swift Tests/ModelChecks.swift -o .model-check && ./.model-check
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift History.swift Tests/HistoryChecks.swift -o .history-check && ./.history-check
/bin/sh Tests/check-bridge.sh
xcodebuild -project MiSTerSD.xcodeproj -scheme MiSTerSD -configuration Release -destination 'platform=macOS,arch=arm64' -derivedDataPath .build build
```

A soma de `tools.py` está fixada em `Seal.swift`. Se alterares o motor, revê as alterações, corre os testes e atualiza a constante com o resultado de `shasum -a 256 tools.py` antes de recompilar. O utilitário authopen recebe a autorização pela entrada padrão. O motor verifica o tipo de dispositivo, a identidade e o modo de acesso do descritor recebido.

Os testes usam ficheiros temporários, canais UNIX e discos virtuais em memória. Os ensaios cobrem concorrência, substituição de cartão, cancelamento, alterações da origem, ZIP, GZ, XZ, SHA-256, falhas de leitura, histórico e CSV. O renderizador em Tests/Preview.swift utiliza dados de demonstração. Nenhum teste automático autoriza escrita física. Os testes de backup simulam cartões protegidos, mudança de leitor, cancelamento, falta de espaço, adulteração dos dados, conflitos de nomes e restauro por blocos. Os testes de clonagem incluem a passagem simulada de 128 para 256 GB, a exclusão da própria origem como destino, alterações antes de confirmar, erros de leitura e a verificação dos ficheiros copiados. Os testes de acesso cobrem a leitura limitada a 512 bytes, a mudança do cartão e a recusa de permissões. Os testes de formatação incluem falhas de leitura, cancelamento, troca de cartão e validação da partição. Os testes da interface com o motor simulado cobrem a predefinição Quick Format com verificação completa, as mudanças de opções antes da confirmação e a alteração da releitura final de um único cartão sem alterar a formatação.

**Validação em equipamento real**

- **2.6.0** concluiu a formatação rápida independente num cartão físico, verificou o volume exFAT e ejetou o cartão, como previsto nessa versão.
- **2.6.1 de desenvolvimento** registou o erro `-69673` na verificação do exFAT após a formatação isolada. Numa operação separada, a instalação a partir de ficheiros passou na verificação SHA-256 e o cartão foi ejetado.
- **2.7.0 (build 32)** verificou o exFAT, montou o cartão e voltou a selecioná-lo após um Quick Format isolado num Mac com leitor SD integrado. Na instalação seguinte, os 27 541 ficheiros passaram na verificação SHA-256 e a aplicação ejetou o cartão. O erro `-69673` ainda pode ocorrer noutras tentativas. Falta validar em equipamento real o backup, o restauro, a clonagem com dois leitores e o arranque na DE10-Nano.
- **As builds 33 e 34** incluem o teste automático de leitura. Os testes simulados abrangem a remoção, a reinserção, o adiamento da autorização até à preparação, leituras incompletas e trocas de cartão. Falta testar em equipamento real uma gravação completa com a autorização adiada até à preparação.
- **2.8.0 (build 35)** concluiu uma cópia de 27 541 ficheiros num cartão físico e ejetou-o depois de se desligar a verificação durante a cópia. Os dados no destino ficaram por verificar. A interrupção de uma releitura já iniciada foi testada em simulação.
- **Build 36** acrescenta a ejeção manual. Os testes simulam um leitor ocupado, a troca do cartão, erros do macOS e um clique durante a pesquisa. Num teste com um cartão SD de 31,3 GB no leitor integrado de um Mac, a aplicação confirmou **Ejetado · pronto a retirar** ao fim de dois segundos. O cartão deixou de aparecer na pesquisa seguinte. A ejeção não verifica o conteúdo do cartão.
