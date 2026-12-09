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

## Etapa 5 — Tempo de geração e de edição de 1 slide (APK 0.8.1)

Tudo nesta seção foi medido no **emulador** (AVD `slidedsl35`, x86_64, 4 vCPUs, 4 GB, sem janela), em 08/12/2026,
salvo onde está escrito **PC**. O llama.rn do emulador é compilado só com SSE4.2 (sem AVX), então os tempos não
valem para o PC nem para um celular ARM: **não é tempo de celular**. Mesmo pedido de antes ("Horta na escola para
alunos do sexto ano"), `Qwen3 0.6B SlideDSL (LoRA)`, modo feira, 5 slides, sem fontes, uma execução por linha.
Dados, scripts e `.pptx` em `outputs/feira/velocidade_emulador/`; a medição é feita por `scripts/emulador_feira.py`.

### Antes e depois

| | 0.8.0 (Etapa 4) | Só o modo rápido | 0.8.1 |
| --- | --- | --- | --- |
| O que vale | — | reparo só com erro, notas até 160 caracteres | modo rápido + instruções lidas guardadas em disco + tela de geração sem animação |
| Gerar 5 slides | 1.628 s (27 min) | 1.341 s (22 min) | **341 s (5 min 41 s)** |
| Chamadas | 7 (1 reparo) | 6 | 6 |
| Tokens de prompt / escritos | 10.534 / 1.645 | 8.406 / 1.109 | 8.406 / 1.109 |
| Tokens realmente lidos | 4.121 | 3.478 | 1.647 |
| Leitura | 718 s (5,7 tok/s) | cerca de 650 s | 118 s (13,9 tok/s) |
| Escrita | 904 s (1,82 tok/s) | 683 s (1,62 tok/s) | 216 s (5,14 tok/s) |

A coluna do meio é a 1ª geração depois de instalar: as instruções ainda são lidas (e salvas), então ela mostra só o
efeito do modo rápido (menos 1 chamada e menos 536 tokens escritos). As três colunas escreveram o roteiro com 281 a
286 tokens; as duas últimas geraram exatamente o mesmo texto (mesmos 8.406 / 1.109 tokens): guardar as instruções e
tirar a animação não mudam a saída.

De onde veio o ganho da 0.8.1, pelas medições por chamada:

1. **Tela de geração sem animação** (o maior). Com o `ActivityIndicator` girando, o modelo lia a 4–6 tok/s e
   escrevia a 1,4–2,3 tok/s; o mesmo modelo, fora da tela de geração (bancada abaixo), lia a 16,6 e escrevia a 5,2.
   Durante a geração, `top -H` mostrou a `RenderThread` do app com 46–70% de um núcleo e o serviço de composição com
   33–35%, ao lado das 2 threads do modelo. Sem o indicador, a geração inteira ficou em 13,9 / 5,14 tok/s. O emulador
   desenha por software (`swiftshader`); num celular com GPU o custo da animação deve ser bem menor, e **isso não foi
   medido**.
2. **Instruções guardadas em disco** (`prefixCache.ts`). O roteiro e o slide 1 liam as instruções do sistema inteiras
   a cada geração (749 e 1.082 tokens). Agora o estado do modelo depois de lê-las é salvo uma vez
   (`saveSession` do llama.rn) e recarregado: o roteiro leu 44 tokens e o slide 1, 315. Carregar o arquivo levou de
   0,2 a 3,1 s; salvar, 0,1 s. Arquivos: 86 MB (roteiro) e 124 MB (slide), em `files/prefixos/`; no máximo 4, só no
   modo feira (com modelos maiores cada arquivo passaria de 200 MB), e só se houver 1 GB livre. Com a animação ainda
   ligada, a chamada do roteiro caiu de 258 s para 133 s e a do slide 1 de 320 s para 123 s.
3. **Modo rápido**: 1 chamada a menos e notas mais curtas (coluna do meio).

### Edição de 1 slide ("Refazer com IA: deixe mais curto", slide 2)

| | Tempo | Chamadas | Lidos | Escritos |
| --- | --- | --- | --- | --- |
| 0.8.0, Etapa 4 (era o slide 6 de outra apresentação) | 37 s | não registrado | não registrado | não registrado |
| Só o modo rápido, slide 2 | 63,6 s | não registrado | não registrado | não registrado |
| 0.8.1, slide 2, 1ª edição | 68,3 s | 1 | 407 em 28,3 s | 176 em 40,2 s |
| 0.8.1, slide 2, 2ª edição seguida | 49,6 s | 1 | 112 em 8,6 s | 180 em 41,2 s |

**A edição não ficou mais rápida no emulador.** A tela de edição nunca teve a animação, as instruções já estavam no
contexto (a edição vem depois da geração) e o reparo não aconteceu em nenhuma das medições. Os 37 s da Etapa 4 foram
de outro slide, e não servem de comparação. O tempo é quase todo escrita: 176 a 180 tokens a 4,4 tok/s. No PC o modo
rápido evitou o reparo em parte dos casos (10–28 s contra 10–12 s, medição anterior); no emulador isso não foi
observado. O app passou a exportar as chamadas de cada edição nos dados do teste (campo `edits`).

### Custo da gramática no llama.rn (bancada no emulador)

A hipótese era que a gramática custava cerca de 10 vezes no llama.rn. **Não custa.** Bancada temporária dentro do
app (lê `files/lab.json`, chama o llama.rn direto e grava os tempos; o código ficou em
`outputs/feira/velocidade_emulador/lab.ts.txt` e não vai no APK), com as chamadas reais da geração capturadas no PC,
fora da tela de geração, modelo recém-carregado:

| Chamada do slide 2 (prompt já lido) | Escrita |
| --- | --- |
| gramática, temperatura 0,2 (como o app) | 140 tokens, 5,15 tok/s |
| sem gramática | 133 tokens, 5,24 tok/s |
| gramática, temperatura 0 | 140 tokens, 5,22 tok/s |
| gramática, amostrador só com `top_k` e temperatura | 140 tokens, 5,12 tok/s |

A gramática custou cerca de 2%, e nenhum parâmetro de amostragem mudou a velocidade; por isso **nenhum foi
alterado**. Os "1,3 tok/s com gramática contra 14 sem" do comentário de `benchmarkCall` comparavam a geração (com a
animação) com um teste fora dela. No PC (llama-server, mesma lógica de amostragem), contando os tokens em que o mais
provável não foi o escolhido: de 6 a 16 por chamada de slide (0 a 8%), o que limita as reamostragens com a gramática
aplicada ao vocabulário inteiro.

Na mesma bancada, leitura e escrita por número de threads (o padrão do llama.rn em aparelho de 4 núcleos é 2):

| | Leitura do slide 1 (1.459 tokens) | Escrita com gramática |
| --- | --- | --- |
| padrão (2 threads) | 87,5 s (16,6 tok/s) | 5,2 tok/s |
| 4 threads | 53,6 s (27,2 tok/s) | 8,0 tok/s |

E o arquivo das instruções: salvar 1.082 tokens levou 0,3 s (124 MB), carregar 0,06 s, e o slide 1 leu 377 tokens em
vez de 1.455 (46,7 s contra 109,6 s na chamada), com o mesmo texto de saída.

### 4 threads na geração inteira (chave "Usar o ajuste do teste")

O teste de velocidade do app na 0.8.1 deu: padrão 16,0 / 5,1 tok/s (leitura / escrita), 4 threads 26,7 / 7,6,
6 threads 27,1 / 8,1, flash attention 15,7 / 4,8, cache KV em 8 bits 14,5 / 7,8, lote de 512 15,7 / 5,3, GPU 16,2 / 5,5;
indicou "4 threads". Com a chave ligada, mesma geração e mesmas edições:

| | Padrão (2 threads) | 4 threads |
| --- | --- | --- |
| Soma das 6 chamadas da geração | 341 s | 210 s |
| Leitura / escrita na geração | 13,9 / 5,14 tok/s | 23,4 / 8,05 tok/s |
| Tempo total da geração | 341 s | 277 s (66 s foram a carga do modelo, que nesta execução não estava pré-carregado) |
| 1ª edição do slide 2 | 68,3 s | 45,8 s |
| 2ª edição seguida | 49,6 s | 30,5 s |

Na Etapa 4 o ajuste de threads não tinha ganhado na geração inteira; aquela medição foi feita com a animação
disputando CPU. Sem ela, o ganho do teste curto apareceu na geração e na edição. Vale para o emulador de 4 vCPUs,
onde o padrão do llama.rn são 2 threads; em aparelho com mais de 4 núcleos o padrão já são 4 threads. O texto gerado
com 4 threads não é idêntico ao de 2 (8.385 / 1.114 tokens contra 8.406 / 1.109). **A chave continua desligada por
padrão**: ligar depois de rodar o teste no aparelho da feira.

### Tela apagada

Com a tela do emulador apagada no meio da geração (`KEYCODE_SLEEP`), o processo do app parou de aparecer no `top` e
a geração só andou de novo com a tela acesa. O app não segura a tela ligada. **Na feira: deixar o tempo de tela do
celular no máximo** (ou tocar na tela durante a geração). Segurar a tela pelo app pede a dependência
`expo-keep-awake`; fica como proposta, não foi feito.

### Proposta: 4 slides no modo feira (não implementado, não medido)

Na 0.8.1 cada slide custou de 45 a 69 s no emulador e o roteiro, 48 s. Com 4 slides a conta dá cerca de 280 s em vez
de 341 s (uns 18% a menos); é estimativa por soma, não medição. Como a geração já caiu de 27 para menos de 6 minutos
no emulador, a sugestão é manter 5 slides e só reduzir para 4 se a medição no celular da feira ficar acima do que dá
para esperar ao vivo. O app já aceita 4 (seletor de slides).

### Testes no fim da Etapa 5

- App (`npm test` em `D:/slidedsl-mobile/app`): 145 de 145 (138 + 7 de `test/prefix-cache.test.mjs`), `tsc --noEmit` limpo.
- Núcleo TypeScript: 44 de 44.
- Python (`pytest`): 790 passaram e 1 falhou, a mesma de antes (`test_provider_selection_falls_back_and_excludes_unreviewed_nasa`).
- APK: `D:\slidedsl-mobile\SlideDSL-release-0.8.1.apk` (versionCode 17).

### O que não foi medido

- Nada em celular físico. O ganho de tirar a animação pode ser pequeno num aparelho com GPU; o das instruções em disco
  depende da velocidade de leitura do aparelho (quanto mais lento, maior o ganho) e do armazenamento.
- Geração com documento ou Wikipedia (as instruções de leitura do documento também são guardadas, mas não foi medido).
- O efeito de cada mudança isolada numa geração inteira: a 0.8.1 foi medida com as três juntas; a separação acima vem
  dos tempos por chamada.

## Etapa 6 — Edição numa caixa só, versões, Minhas apresentações, GPT com chave e Google Slides (APK 0.9.0)

Feito em 08 e 09/12/2026, no celular (app) e no PC (editor e servidor), com os mesmos nomes dos dois lados.
Os tempos com modelo foram medidos no **PC** (llama-server em CPU com o 0.6B LoRA, e Ollama `qwen3:4b-instruct`) e no
**emulador**; **nada foi medido em celular físico**. Nenhuma chamada real à OpenAI foi feita (só `fetch` e cliente
simulados). Dados brutos em `outputs/feira/noite/` e capturas em `outputs/feira/etapa6/`.

### O que entrou

| Item | Celular | PC |
| --- | --- | --- |
| 6.1 Caixa única por slide | campo + "🎤 Falar" + Enviar; `voiceCommands.ts` primeiro, IA depois; sempre com Confirmar | o mesmo em `AltoSlideEdits.tsx` (arquivo `voiceCommands.ts` igual byte a byte) |
| 6.2 Foto no pedido à IA | "📎 Anexar foto" (galeria ou câmera); `redoSlide(..., {photo})` | envio de imagem; `refazer` com `foto_arquivo` |
| 6.3 Desfazer e Refazer | até 30 estados (`history.ts`), salvos com a apresentação | `history`/`future` no `job.json`, ação `avancar` |
| 6.3 Carrossel por slide | deslizar ou ‹ ›, "Versão 2 de 3", "Usar esta versão" (`slideVersions.ts`), até 10 | setas, mesma regra em `slide_versions.py`, ação `usar_versao` |
| 6.3b Minhas apresentações | aba nova; `files/apresentacoes/<id>/` (`library.ts`): abrir, compartilhar, renomear, apagar | painel no editor; `GET /api/criar`, `PATCH`, `DELETE`, `GET /api/criar/<id>/pptx` |
| 6.4 GPT com a chave | tela Modelo; chave no `expo-secure-store`; `openai.ts` com `json_schema` estrito | "GPT com a sua chave"; chave em `~/.slidedsl/config.json`; `/api/openai/config` e `/api/openai/test` |
| 6.5 Abrir no Google Slides | folha de compartilhamento do sistema com o .pptx | baixa o .pptx e abre o Google Drive em outra aba |

Como o carrossel e o Desfazer convivem: as versões de cada slide ficam **dentro** do estado da apresentação. Trocar a
versão de um slide é mais um estado do histórico; desfazer volta a troca e as listas de versões juntas. Estilo, mover,
inserir e excluir não criam versão de slide, só realinham as listas. No limite de 10, a versão original fica e sai a
segunda mais antiga.

### Testes de edição (28 casos, 14 por lado, `outputs/feira/noite/edicao/`)

Antes das correções: comandos sem IA, carrossel, desfazer/refazer e reabrir funcionaram nos dois lados, e em toda
edição aceita só o slide alvo mudou. Os defeitos estavam nos pedidos livres à IA. Depois das correções (commit
`ad2d756`), com os modelos reais:

| Defeito | Antes | Depois |
| --- | --- | --- |
| App, "deixa mais curto" (6 slides) | 2.246 → 2.540 caracteres (ficava mais longo), 43,9 s | 2.246 → 1.418, 33,0 s |
| PC, "deixa mais curto" (6 slides) | 2.112 → 2.011; 3 de 6 idênticos | 2.112 → 1.570; nenhum idêntico |
| PC, IA devolve o slide idêntico (12 rodadas de "explique para crianças" e "tom mais formal") | 6 de 12 na 1ª resposta, aceito em silêncio | 2 de 12; se repetir, erro claro e nada entra no histórico |
| "faça virar um gráfico" sem números | app: erro genérico depois de 2 chamadas; PC: barras inventadas (100, 90, 80) | recusa na hora, sem chamada, nos dois lados |
| Frases naturais que caíam na IA (de 40) | 18 | 3 (as que pedem mexer em itens ou um título "mais curto") |
| "no slide 3 sobe" dito na caixa de outro slide | reescrevia o slide da caixa com a IA | "Use a caixa do slide 3." |
| Estilo que não comporta o texto (app) | "Edição recusada: A010 …" | "O estilo editorial não comporta o texto do slide 5. …" |
| Foto: detalhe cortado no meio da frase | "…como cozinhar ou organizar" | corta na última oração; sem pausa, fica só o rótulo |

Ainda fraco na edição: "explique para crianças" e "tom mais formal" no 0.6B deixam o slide mais longo e não simplificam;
"transforme em etapas" troca o tipo, mas os itens não são passos; no PC, quando a reescrita estoura um limite depois do
reparo, a mensagem do compilador ainda aparece crua (1 em 12); foto na capa: no app a capa vira slide de imagem, no PC
continua capa.

### Testes de qualidade da geração (11 pedidos × 5 slides, `outputs/feira/noite/qualidade/` e `qualidade_depois/`)

Pedidos de escola, tecnologia, negócios, saúde, dois com documento (`horta.md`, `3-agua.txt`) e um de uma palavra
("vulcões"). Uma execução por célula; as contagens de leitura (fatos, português, fuga, slides fracos) foram feitas por
leitores diferentes antes e depois, então valem pela ordem de grandeza. Correções no commit `54f858f`.

| Slides afetados (de 55) | 0.6B feira antes | depois | PC 4B antes | depois |
| --- | --- | --- | --- | --- |
| Fatos errados | 34 | 28 | 18 | 15 |
| Repetição entre slides | 31 | 29 | 14 | 12 |
| Título cortado | 7 | 3 | 1 | 0 |
| Português ruim (ocorrências) | 51 | 41 | 10 | 7 |
| Fuga do pedido | 11 | 4 | 4 | 0 |
| Notas vazias ou cortadas | 54 | 5 | 3 | 1 |
| Slides fracos | 28 | 29 | 20 | 13 |
| Tempo dos 11 decks | 561 s (código antigo, mesma máquina) | 510 s | 740 s | 598 s |
| Chamadas | 79 | 79 | 186 | 181 |

Contagens por script (mesmo critério antes e depois), 0.6B feira: notas cortadas 54 → 4; "F#" no texto 16 → 0; rótulo
repetido entre slides 22 → 1; título terminado em palavra solta 5 → 0; slides com exemplo do prompt 5 → 1 (uso
legítimo); cabeçalho de fonte virando fato 1 → 0.

O que causava e o que mudou: os exemplos do prompt ("microsserviços", "a plataforma cresceu 30%") eram copiados pelo
0.6B (4 de 5 slides da Independência do Brasil falavam de microsserviços) e saíram; "F#" e restos de citação são
tirados sempre; no modo feira as notas pedem 1 frase e são cortadas em frase completa; o bloco "Itens já escritos em
outros slides", que o 0.6B copiava, não vai mais no modo feira; pedido de até 3 palavras ganha uma linha de "tema
amplo"; no PC o reparo do A012 não apaga mais números em decks sem fatos.

Continua fraco: o **conteúdo do 0.6B sem documento** ainda inventa fatos e erra o português em cerca de metade dos
slides; o PC 4B também inventa nomes e lugares sem fonte. Para a feira, gerar com documento (ou deixar apresentações
prontas em Minhas apresentações) continua sendo o caminho seguro.

Atenção: os textos de sistema mudaram, então as instruções guardadas em disco no celular (`files/prefixos/`) são
relidas na primeira geração depois de instalar a 0.9.0.

### Conferência no emulador (APK 0.9.0 final, AVD `slidedsl35`, sem janela; **não é tempo de celular**)

Capturas em `outputs/feira/etapa6/`; a chave usada na tela é falsa (`…FAKE`) e "Testar chave" não foi tocado.

| Passo | Resultado | Captura |
| --- | --- | --- |
| Tela Modelo, "GPT com a sua chave" | chave salva no armazenamento seguro; a tela mostra "••••FAKE" | `02_modelo_gpt_chave_salva.png` |
| Geração no modo feira (0.6B LoRA, 5 slides) | 248 s (1ª geração depois de instalar: relê as instruções) | `emulador/resumo.json` |
| "deixe mais curto" no slide 2, pela caixa única, 2 vezes | 34,5 s e 23,0 s | `emulador/resumo.json` |
| Desfazer e Refazer | botões e "Versão 3 de 3" | `03_resultado_desfazer_refazer.png`, `08_depois_de_desfazer.png` |
| Carrossel do slide 2 | "Versão 2 de 2 · em uso" → ‹ → "Versão 1 de 2" → Usar esta versão → "Versão 1 de 2 · em uso" | `04_`, `05_`, `06_…png` |
| Abrir no Google Slides | abre a folha de compartilhamento do sistema | `09_…png`, `10_…png` |
| Minhas apresentações | apresentação listada com data, "5 slides", modelo e "3 versões" | `11_minhas_apresentacoes.png` |
| Fechar o app, abrir de novo, renomear e Abrir | volta com "Versão 3 de 3" e Desfazer ligado | `12_…png`, `13_antiga_aberta.png` |

Não conferido no emulador: fala real, câmera e galeria, comando sem IA pela caixa única (o script de captura falhou
nesse passo), deslizar o carrossel com o dedo (só as setas), compartilhar e apagar na aba Minhas apresentações, e
qualquer coisa do GPT além de salvar a chave. A chave falsa ficou salva no emulador.

### Testes no fim da Etapa 6

- App (`npm test` em `D:/slidedsl-mobile/app`): 187 de 187, `tsc --noEmit` limpo.
- Núcleo TypeScript: 44 de 44.
- Python (`pytest`): 832 passaram e 1 falhou, a mesma de antes (`test_provider_selection_falls_back_and_excludes_unreviewed_nasa`).
- Playwright do editor: 27 passaram e 5 foram pulados (pedem Ollama ou SLM reais).
- APK: `D:\slidedsl-mobile\SlideDSL-release-0.9.0.apk` (versionCode 18).

### O que não foi feito ou medido

- Nada em celular físico; nada no iOS (o build só sai com push, que não foi feito; `expo-secure-store` é dependência
  nativa nova e ainda não compilou no iOS).
- Nenhuma chamada real à OpenAI: geração, edição, "Testar chave" e as mensagens de erro do GPT só rodaram com `fetch`
  e cliente simulados. O modelo padrão `gpt-5.4-mini` não foi conferido.
- Motor "igual ao celular" do PC (`refazer_celular`) nos testes de edição da noite; busca de foto na internet.
