# Resultados — preparação para a feira (dezembro de 2026)

Registro das medições e conferências do plano [PLANO_FEIRA.md](PLANO_FEIRA.md). Nada aqui entra no artigo.
Só entram números medidos; o que não foi medido está escrito como não medido.

## Etapa 1 — Foto do próprio aparelho num slide

| Conferência | Resultado |
| --- | --- |
| Testes do app (`npm test` em `D:/slidedsl-mobile/app`) | 114 de 114 (109 antes + 5 de `test/photo.test.mjs`) |
| Pytest do PC (`tests/test_feira_foto.py`) | 7 de 7; com `test_contextual.py`, `test_documentos_edicao_r7.py` e `test_edicao_tipo.py`: 98 de 98 |
| Editor web | `tsc --noEmit`, ESLint e Prettier sem erros |
| A002 com arquivo e sem busca | aceito pelo núcleo TS e pelo Python; nenhuma regra do núcleo mudou |
| Foto em capa e conclusão | o compilador aceita (o slide vira `imagem`) |
| Redução | celular: lado maior ≤ 1600 px, JPEG 0,8 (depois 1280/0,7 e 960/0,6 se passar de 5 MB); PC: navegador reduz para 1600 px e o servidor reduz de novo se preciso (foto de 4000×3000 → 1600×1200 no teste) |

Não conferido nesta etapa: galeria e câmera num aparelho ou emulador, e o envio de foto num navegador real.

## Etapa 3.1 e 3.2 — Modelo carregado entre a geração e as edições

O que mudou no celular: `src/pipeline/modelKeeper.ts` guarda o modelo depois da geração; "Refazer com IA" usa o mesmo
contexto. Liberação: troca de modelo ou de GPU, 5 min sem uso, ou app mais de 1 min em segundo plano (o plano pedia
liberar ao ir para segundo plano; ficou 1 min de tolerância porque galeria, câmera e compartilhar deixam o app em
segundo plano por alguns segundos). Na tela de pedido, o modelo já baixado e conferido é carregado enquanto o usuário
escreve. Os dados do teste exportados pelo app passam a trazer `model.load_ms` e `model.already_loaded`.

| Medição | Antes | Depois | Como foi medido |
| --- | --- | --- | --- |
| Cargas do modelo em 1 geração + 2 edições com IA (celular) | 3 | 1 | contagem no teste `test/model-keeper.test.mjs` (lógica, sem aparelho) |
| Segundos por carga no celular | não medido | não medido | depende de aparelho ou emulador; ver a etapa 4 |
| PC, Ollama, `qwen3:4b-instruct`, carga fria × modelo já carregado | 2,82–2,84 s | 0,00–0,01 s | `load_duration` de `/api/chat`, 3 repetições, `num_ctx` 8192, i5-10400 + RTX 3060, arquivo já no cache do sistema |
| PC, Ollama, `qwen3:0.6b`, carga fria × modelo já carregado | 2,05–2,11 s | 0,00–0,01 s | idem |

PC: o adaptador do Ollama não enviava `keep_alive`, então valia o padrão do Ollama (5 min) e uma edição feita depois disso
pagava a carga fria da tabela. Agora envia `keep_alive` de 30 min (`SLIDEDSL_OLLAMA_KEEP_ALIVE` muda o valor). No motor
"igual ao celular" e no provedor llama.cpp o `llama-server` já ficava aberto entre a geração e as edições
(`ServidorLlama.garantir` reaproveita o processo quando o modelo é o mesmo); nada mudou ali.

Reuso de prefixo (item 3.4), conferido no código do llama.rn 0.13.0-rc.12 (`cpp/rn-completion.cpp`): cada `completion`
compara o prompt novo com os tokens já avaliados e só processa o que vem depois do prefixo comum. O prompt do app já
começa pela parte fixa (sistema, pedido, roteiro) e termina na parte que muda por slide; a ordem não foi alterada.

## Etapa 2 — Usar um documento na edição

Vale no celular (`editWithDocument`, botão "Usar documento" em cada slide) e no PC (`acao: "documento"`, botões
"Usar documento: substituir este slide" e "inserir depois"). O tipo sai do pedido ou do seletor; os casos de tipo
(`feira_tipos.json`, 18) e de tabela (`feira_tabelas.json`, 9 documentos) são os mesmos arquivos nos testes dos dois lados.

Medido no PC em 08/12/2026 (i5-10400 + RTX 3060, Ollama `qwen3:4b-instruct`, `usar_documento` direto, 1 execução cada,
script descartável; o slide de cada linha compilou sem erro):

| Documento e pedido | Tipo que saiu | Tempo | Chamadas à IA |
| --- | --- | --- | --- |
| `vendas.csv` (3 linhas), "faça um gráfico das vendas por mês" | grafico | 0,27 s | 0 |
| `clinica.md` (2 trechos), "Resuma em tópicos", modelo ainda não carregado | topicos | 16,6 s | 3 (2 leituras + 1 slide) |
| `clinica.md`, "Resuma em tópicos", modelo já carregado | topicos | 9,5 s | 3 |
| `clinica.md`, "compare os dois planos" | comparacao | 14,8 s | 4 (2 leituras + slide + 1 reparo) |
| `casos.txt` (3 frases com número), "transforme em gráfico dos casos por ano" | grafico | 4,3 s | 1 |

As duas linhas de "Resuma em tópicos" são a mesma edição antes e depois de o modelo estar na memória: 16,6 s contra 9,5 s
(uma execução de cada; a diferença inclui a carga do modelo e o cache do prompt, não só a carga).

No celular os tempos não foram medidos nesta etapa (só a lógica, com modelo simulado, em `test/document-edit.test.mjs`).

Diferenças em relação ao plano:
- Os fatos novos recebem o próximo id numérico (`F7`, `F8`...), não `F_doc_<n>`: a gramática da linguagem só aceita `F` + dígitos.
- O gráfico mostra no máximo 7 barras (limite do tipo `grafico`); tabela maior usa as 7 primeiras linhas e as notas dizem isso.
- Para pedidos como "faça um gráfico das vendas" mudarem o tipo, a lista de verbos de troca ganhou "faça um/uma",
  "monte", "crie", "gere", "resuma em", "em gráfico/tópicos/etapas/números", nos dois lados.
- No PC a leitura do documento usa os 2 trechos que mais combinam com o pedido (ou os 2 primeiros, se o pedido não
  tem palavra do documento).

## Etapa 2b — Edição por voz

Cada slide tem um microfone ("Falar uma edição"), no celular e no PC. A fala é interpretada sem IA por
`voiceCommands.ts`, um arquivo só para as duas plataformas (cópia em `editor/src/`, com teste de igualdade byte a byte).
A tela mostra a frase ouvida e a pergunta ("Excluir o slide 3?"); nada é aplicado sem o toque em Confirmar.

| Fala | Ação |
| --- | --- |
| "apaga este slide", "exclui" | excluir |
| "sobe", "desce", "move para a posição 2", "posição três", "coloca no começo", "coloca no fim" | mover |
| "o título é ...", "muda o título para ...", "troca o subtítulo para ..." | texto do campo |
| "põe uma foto", "tira uma foto" | galeria ou câmera (celular); seletor de arquivo (PC) |
| "busca uma foto de ..." | foto da internet (só em slide de imagem, como no botão) |
| "tira a foto" | remover a foto |
| "usa um documento" | seletor de documento deste slide |
| qualquer outra ("deixa mais curto", "transforma em gráfico") | refazer com a IA; o tipo sai da regra da etapa 2 |

O que foi conferido: 41 frases → ação esperada (`test/voice-commands.test.mjs`); no PC, a tela com um reconhecedor
simulado (`editor/tests/feira.spec.ts`: confirma, cancela, posição inexistente, ditado no campo, botão escondido sem a API).
O que não foi conferido: fala real. Não havia aparelho nem microfone nesta etapa, então a taxa de acerto do reconhecedor do
Android e do navegador em pt-BR não foi medida.

No PC o Chrome e o Edge enviam o áudio ao serviço de reconhecimento do navegador (a tela avisa); no celular vale a voz
offline do Android quando o modelo pt-BR está instalado, como já era no pedido inicial.

## Etapa 3.3 a 3.5 — Parâmetros do llama.rn, teste de velocidade e modo feira

Os parâmetros do plano existem no llama.rn 0.13.0-rc.12 (`n_threads`, `flash_attn_type`, `cache_type_k`/`cache_type_v`,
`n_batch`). O padrão do app não mudou (`n_ctx` 4096, `n_batch` 256, CPU): sem aparelho para medir, nenhum ajuste foi
ligado por conta própria. O que entrou:

- **Teste de velocidade no aparelho** (tela Modelo, "Medir velocidade neste aparelho"): carrega o modelo selecionado com
  cada ajuste (padrão, 4 threads, 6 threads, flash attention, flash attention + cache KV em 8 bits, lote de 512, GPU),
  faz a chamada real de um slide de tópicos (mesmo prompt e mesma gramática da geração) e escreve 48 tokens com a
  mesma semente, e mostra carga, leitura e escrita em tokens por segundo. Variante que falha (GPU sem suporte) aparece
  como "falhou" e o teste continua. A primeira versão do teste usava texto livre, sem gramática; foi trocada depois da
  medição no emulador (Etapa 4), porque a gramática muda a velocidade de escrita.
- **Regra**: o teste indica um ajuste só se ele for pelo menos 5% mais rápido que o padrão numa chamada típica
  (1.550 tokens lidos + 230 escritos, média medida na geração do emulador); entre ajustes a menos de 5 pontos do
  melhor, fica o primeiro da lista (`tuning.ts`, 5 testes). O ajuste indicado **não é aplicado sozinho**: a chave
  "Usar o ajuste do teste" vem desligada, pelo resultado da Etapa 4.
- **Modo feira**: Qwen3 0.6B SlideDSL (LoRA) se estiver no aparelho (senão o 0.6B) e no máximo 5 slides. A estimativa
  de tempo vem da última geração real neste aparelho com o mesmo modelo e ajuste, proporcional ao número de slides;
  sem geração anterior não há estimativa. A estimativa calculada pelo teste foi retirada: deu 5 min para uma geração
  que levou 34 min no emulador.

Medição no PC, só para indicar a direção (não é tempo de celular). `llama-bench` do llama.cpp, CPU do i5-10400
(`-ngl 0`), `Qwen3-0.6B-SlideDSL-LoRA-Q4_K_M.gguf`, 512 tokens lidos e 128 escritos, 3 repetições, 08/12/2026:

| Ajuste | Leitura (tok/s) | Escrita (tok/s) | Contra a 1ª linha |
| --- | --- | --- | --- |
| 4 threads, lote 256 (equivale ao padrão do app) | 1626 ± 62 | 55,0 ± 0,2 | — |
| 2 threads | 1521 ± 42 | 40,9 ± 0,1 | escrita −26% |
| 6 threads | 1655 ± 83 | 57,3 ± 0,7 | escrita +4% |
| flash attention | 1901 ± 41 | 57,8 ± 0,4 | leitura +17%, escrita +5% |
| flash attention + cache KV q8_0 | 1867 ± 54 | 33,0 ± 5,0 | escrita −40% |
| lote 512 | 2502 ± 177 | 52,8 ± 2,3 | leitura +54%, escrita −4% |

Leitura: no PC a escrita domina o tempo de uma chamada (220 tokens a 55 tok/s = 4 s; 700 lidos a 1626 tok/s = 0,4 s),
então só flash attention e 6 threads ajudaram, e pouco; o cache em 8 bits piorou. A velocidade de leitura acima é alta
para CPU e o binário é o build com CUDA: não foi conferido se a leitura teve ajuda da placa, então a coluna de leitura
vale menos que a de escrita. Em celular ARM a proporção entre leitura e escrita é outra; por isso a decisão fica com o
teste no próprio aparelho.


## Etapa 4 — Roteiro de demonstração (APK 0.8.0)

Tudo abaixo foi medido no **emulador** (AVD `slidedsl35`, x86_64, 4 vCPUs, 4 GB, Android 15, no i5-10400), em
08/12/2026, com o APK 0.8.0 e o `Qwen3 0.6B SlideDSL (LoRA)` em CPU. **Não é tempo de celular**: nenhum aparelho
físico foi usado nesta rodada. Uma execução por linha, sem repetição. Arquivos de demonstração: `vendas.csv`
(4 meses), `horta.md` e `foto_horta.jpg`, em `outputs/feira/`. Capturas, dados de teste exportados pelo app e os
`.pptx` em `outputs/feira/emulador/`.

### Teste de velocidade no emulador

Versão final do teste (chamada real de um slide, com gramática, 48 tokens escritos):

| Ajuste | Leitura (tok/s) | Escrita (tok/s) |
| --- | --- | --- |
| padrão do llama.rn | 16,9 | 5,37 |
| 4 threads | 30,4 | 9,29 |
| 6 threads | 29,9 | 9,33 |
| flash attention | 17,1 | 5,41 |
| flash attention + cache KV em 8 bits | 15,4 | 8,47 |
| lote de 512 | 17,1 | 5,65 |
| GPU | 17,0 | 5,50 |

Pela regra, o teste indica "4 threads" (chamada típica de 76 s contra 135 s no padrão). A primeira versão do teste
(texto livre, sem gramática) tinha dado: padrão 17,9 / 8,8; 4 threads 31,6 / 12,8; 6 threads 30,6 / 14,0; flash 17,8 / 9,0;
cache em 8 bits 17,6 / 10,7; lote 512 18,1 / 8,9; GPU 17,4 / 8,5 (leitura / escrita, tok/s) e indicava "6 threads".
No emulador o padrão do llama.rn usa 2 threads (aparelho com 4 núcleos), o que explica o ganho de 4 threads no teste.

### Duas gerações do mesmo pedido

Pedido "Horta na escola para alunos do sexto ano", modo feira, 5 slides, sem fontes, modelo já carregado pela
pré-carga (`already_loaded: true`).

| | Geração 1: 6 threads (ajuste do 1º teste) | Geração 2: padrão |
| --- | --- | --- |
| Tempo total | 2.047,5 s (34 min) | 1.628,4 s (27 min) |
| Chamadas | 8 | 7 |
| Tokens lidos / escritos | 12.432 / 1.838 | 10.534 / 1.645 |
| Tokens realmente lidos (o resto veio do prefixo em cache) | 4.408 | 4.121 |
| Leitura | 505 s (8,7 tok/s) | 718 s (5,7 tok/s) |
| Escrita | 1.532 s (1,20 tok/s) | 904 s (1,82 tok/s) |
| Tempo por chamada | 256 s | 233 s |

Leitura do resultado: com 6 threads a leitura ficou 52% mais rápida, mas a escrita ficou 34% mais lenta, e a escrita
é a maior parte do tempo; a geração inteira não ganhou. O teste curto (48 tokens) previa escrita mais rápida com mais
threads e a geração real mostrou o contrário. São uma execução de cada, com número de chamadas diferente, num emulador
com 4 vCPUs (6 threads em 4 núcleos disputam CPU), então isso não diz como será num celular de 8 núcleos. Por isso:
a chave "Usar o ajuste do teste" vem desligada, a tela Modelo mostra o tempo real da última geração com o padrão e com
o ajuste, e a decisão fica para quem medir no aparelho. A escrita na geração real (1,2 a 1,8 tok/s) é bem mais lenta
que no teste (5,4 a 9,3 tok/s); a causa não foi investigada (o teste escreve só 48 tokens).

Reuso de prefixo (item 3.4) conferido nos dados exportados: a partir do 2º slide o llama.rn leu de 202 a 758 tokens
por chamada, de prompts com 1.428 a 2.263 tokens; o começo comum (instruções e roteiro) veio do cache.

### Passos do roteiro no emulador

| Passo | Tempo | Observação |
| --- | --- | --- |
| Gerar 5 slides | 27 min (padrão) e 34 min (6 threads) | tabela acima; inviável ao vivo no emulador |
| Trocar o estilo para escuro | até 2 s | sem IA; miniaturas passam a mostrar o fundo escuro |
| Foto da galeria no slide 2 | cerca de 2 s depois de escolher a foto | slide virou `imagem`, crédito "Foto do usuário · Própria" |
| `vendas.csv`, tipo gráfico, "Inserir depois" do slide 3 | cerca de 2 s | 0 chamada à IA; "Vendas por mês", 4 barras, "Fonte: vendas.csv" |
| `horta.md` no slide 5, "resuma em topicos" | 106 s | modelo já carregado; slide de tópicos com a fonte `horta.md` |
| "Refazer com IA: deixa mais curto" no slide 6 | 37 s | é o que o comando de voz envia para frase livre |
| "Falar uma edição" | não medido | o microfone abre ("Ouvindo…") e termina em "Não ouvi nada": o emulador não tem fala real |
| Compartilhar o .pptx | imediato | a folha de compartilhamento do Android abre com o arquivo |

Os tempos das edições foram lidos pela hora de gravação do `.pptx` no aparelho, então têm resolução de 1 a 2 s.
Capturas pedidas pelo plano: `06_foto_no_slide.png` (foto da galeria num slide), `08_grafico_do_csv.png` (gráfico do
documento), `03_resultado.png` (tela de resultado); as outras são `01_teste_velocidade`, `02_modo_feira`,
`04_estilo_escuro`, `05_galeria`, `07_usar_documento`, `09_documento_em_topicos`, `10_voz_ouvindo`, `11_compartilhar`.

Achados da rodada no emulador, já corrigidos no APK final: a miniatura do slide não desenhava o fundo escuro nem a
foto (agora desenha os dois); a estimativa do modo feira e o ajuste automático, descritos na Etapa 3.

### Plano B

Não há apresentação salva em aparelho físico (nenhum aparelho nesta rodada; os dados do emulador não persistem entre
inicializações). Ficaram prontos, para copiar para o celular: `outputs/feira/emulador/horta_feira_editada.pptx`
(6 slides, com a foto, o gráfico do CSV e o slide do documento) e `horta_feira_padrao_editada.pptx` (6 slides, estilo
escuro, foto e gráfico). `outputs/` não é versionado.

### O mesmo roteiro no PC

Pela API real do servidor (`TestClient`, os mesmos endpoints que o editor chama), Ollama `qwen3:4b-instruct` na
RTX 3060, sem pesquisa, 08/12/2026, uma execução:

| Passo | Tempo | Observação |
| --- | --- | --- |
| Gerar 5 slides | 100,3 s | 15 chamadas; capa, tópicos, comparação, etapas, conclusão |
| Trocar o estilo para escuro | 0,7 s | sem IA |
| Foto do computador no slide 2 | 1,8 s | slide virou `imagem` |
| `horta.md` no slide 3, "resuma em tópicos" | 16,3 s | tópicos com os fatos novos F1 a F3 |
| `vendas.csv`, "faça um gráfico das vendas por mês", inserir depois do slide 3 | 0,8 s | sem IA; "Vendas por mês", fato F4 |
| Refazer o slide 3 com "Deixa mais curto" | 8,6 s | é o que o comando de voz envia para frase livre |
| Título "A horta da nossa escola" no slide 3 | 0,8 s | é o que o comando de voz "o título é…" envia |

O `.pptx` final (6 slides) ficou em `outputs/feira/pc/horta_feira_pc.pptx`. A tela do editor (botões de foto, documento
e voz) foi conferida só pelos testes do Playwright com reconhecedor de voz simulado (`editor/tests/feira.spec.ts`);
a fala real no Chrome ou no Edge **não foi testada** (sem microfone nesta rodada).

### Testes no fim da Etapa 4

- App (`mobile/app`, `npm test`): 138 de 138, e `tsc --noEmit` limpo.
- Núcleo TypeScript (`packages/slidedsl-core`, `npm test`): 44 de 44.
- Python (`pytest`): 790 passaram e 1 falhou, `tests/test_visual_planning.py::test_provider_selection_falls_back_and_excludes_unreviewed_nasa`,
  que já falhava antes desta branch (não é do que mudou aqui).
- Editor (Playwright, rodado na Etapa 2b; o editor não mudou depois): 19 passaram, 5 pulados (os que pedem modelo real).
- Contratos mobile: `scripts/export_mobile_prompts.py --check` **acusa divergência** ("prompts.json diverge do Python")
  desde antes desta branch: o roteiro em `alto_generation.py` passou a aceitar até 6 fatos por slide e o `prompts.json`
  do app ficou com 4. Não foi reexportado, porque muda o prompt do celular sem medição; fica para decidir.

### O que não foi feito ou medido

- Nenhum tempo em celular físico (geração, edições, carga do modelo, teste de velocidade).
- Fala real, no celular e no PC: só o interpretador (41 frases), a tela e a abertura do microfone.
- Apresentações do plano B gravadas no aparelho: os arquivos estão prontos em `outputs/feira/`, falta copiar.
- A geração no emulador leva de 27 a 34 min para 5 slides; o tempo num celular real é desconhecido (em 24/11, no
  moto g(8) power lite com o 1.7B e documento, foram 63 min; ver RESULTADOS_T4.md). Vale medir antes da feira e
  levar o plano B.
