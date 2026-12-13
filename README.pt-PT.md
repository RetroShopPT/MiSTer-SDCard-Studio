# MiSTer SDCard Studio 3.2.1 — Pré-lançamento público de código (Build 25)

Consulta o [manual interativo e ilustrado](https://ultimatemister.com/tutorials/mister-sdcard-studio/#msd-pt). As imagens da versão anterior demonstram os fluxos de trabalho, não a interface exata da Build 25.

## Primeira utilização

Num Mac Apple Silicon com macOS 14+ e Xcode, segue o [README](README.md) para compilar o código numa pasta temporária. Abre a aplicação compilada localmente. Não existe instalador notarizado. O Sparkle 2.10.1 está integrado, mas o feed Stable assinado permanece desativado até à qualificação.

| Operação | Procedimento seguro |
|---|---|
| Formatar | Seleciona o cartão dispensável, escolhe formatação rápida ou completa, verifica a identidade e confirma a eliminação. |
| Preparar MiSTer | Escolhe uma origem de confiança ou Mr. Fusion oficial. Verifica sem gravar, confirma o destino e mantém a verificação ativa. Testa o arranque na placa. |
| Backup | Escolhe o cartão original. Guarda IMG ou IMG.GZ noutro disco, espera pela verificação e conserva os SHA-256. |
| Restaurar | Escolhe uma imagem de confiança e um cartão com capacidade suficiente. O restauro mantém as partições originais. |
| Clonar e expandir | Usa dois leitores, identifica origem e destino e analisa antes de gravar. Só o destino é apagado. Verifica e testa. |
| Vários cartões | Usa uma origem testada, confirma cada destino e aguarda pela respetiva ejeção. |

Não desligues o leitor durante a gravação ou verificação. Se omitires a releitura, o destino não foi verificado. Em caso de erro exFAT −69673, confirma o cartão, fecha as aplicações que o utilizam e verifica-o no Utilitário de Discos. Mantém a cópia original até confirmares o arranque na MiSTer.

## Atualizar a aplicação

A opção **Procurar atualizações…** indica que o canal assinado ainda não está configurado. Não é o Update All da MiSTer. A linha 3.2 destina-se à preparação e manutenção; os módulos da 3.3+ são desenvolvidos separadamente.

[Manual interativo](https://ultimatemister.com/tutorials/mister-sdcard-studio/) · [Versões públicas](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases)

