# Validação da 2.9 RC1 no Mac

A 2.9 concentra-se na estabilidade da versão para macOS. O projeto da RC1 utiliza a base da 2.8.0 build 36, com identificador de aplicação, histórico, preferências, cache Mr. Fusion e registos próprios. Mantém a proteção de leitores em comum com a 2.8.

## Antes de usar um cartão

- Usa o comando incluído para incorporar as exclusões de volumes do projeto local e da aplicação de produção numa cópia temporária. Compilar diretamente no Xcode usa a lista pública vazia.
- A opção `--test-only` testa e compila sem instalar. A opção `--no-open` também instala, mas deixa a aplicação fechada. A aplicação usa o Python 3 das ferramentas de desenvolvimento da Apple.
- Para repetir a simulação com 27 541 ficheiros pequenos em 2 077 pastas, executa `/usr/bin/python3 -B Tests/stress29.py`. O ensaio copia e verifica 28 188 000 bytes, altera um bit do último ficheiro e exige que a segunda leitura detete a diferença.
- Permissões do macOS podem ser solicitadas de novo devido ao identificador próprio da RC1. A aplicação nunca deve pedir a palavra-passe só por inserir o cartão. O visto exige uma leitura confirmada.

## Primeira sessão sem escrita no cartão

| Ensaio | Como confirmar |
| --- | --- |
| Inserir um cartão | O único destino elegível fica selecionado. O estado de leitura só fica verde depois de uma leitura válida. |
| Verificar sem gravar | Confirma a origem. Os bytes verificados no destino não aumentam. |
| Ejetar e voltar a inserir | Espera pela confirmação de ejeção antes de retirar. A nova deteção exige uma leitura nova, sem reutilizar o resultado anterior. |
| Dois leitores | Confirma os dois cartões pelo tamanho, nome e leitor. Ejetar um deixa o outro disponível. Ao mudar de modo, a pesquisa anterior não deve repor o destino antigo. |
| Histórico e registo | Compara os resultados com a janela principal. Confirma que o histórico da 2.8 ficou intacto. |

## Ensaios de escrita com cartões dispensáveis

Desliga os restantes discos externos e conserva sempre o original. Confirma o leitor e a capacidade antes de cada operação. Espera pela confirmação de ejeção. Se o estado for incerto, usa o Finder antes de retirar o cartão.

1. **Quick Format com verificação completa.** Deve ficar montado e selecionado. Se o macOS devolver −69673, a aplicação valida a identidade do cartão e do volume e tenta de novo apenas a verificação, uma vez. Se falhar, o volume fica por verificar. Não forces a desmontagem.
2. **Preparar e verificar.** Faz uma instalação com verificação completa, confirma a ejeção e testa o arranque na DE10-Nano. Repete em três ciclos e regista qualquer erro de cópia, pedido de autorização repetido ou alteração da posição dos botões.
3. **Controlo da releitura.** Numa nova preparação, desativa e reativa durante a cópia. Depois para a releitura enquanto decorre. Confirma a limpeza, a ejeção e zero bytes verificados no histórico e no CSV. Uma divergência SHA-256 já detetada deve continuar visível como erro.
4. **Backup e restauro.** Testa IMG e IMG.GZ em pastas novas, confirma as somas de controlo e restaura para outro cartão de teste. Verifica o conteúdo e o arranque. Não uses a única cópia de uma instalação.
5. **Clonar e preparar em paralelo.** Confirma a separação da origem e dos destinos, o resultado individual, a estabilidade dos controlos e os totais após a ejeção. Repete no leitor integrado e num leitor USB, quando disponível.

## Decisão de lançamento

Regista a versão do macOS, leitor, cartão, operação, resultado e ficheiro de registo em `~/Library/Logs/MiSTer SDCard Studio 2.9 RC1`. Mantém a versão como candidata enquanto houver falhas de integridade, seleção, autorização, ejeção ou arranque por esclarecer. Só um ensaio físico permite confirmar a compatibilidade com o equipamento utilizado.
