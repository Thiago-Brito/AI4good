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
  lê o mesmo texto e escreve 48 tokens com a mesma semente, e mostra carga, leitura e escrita em tokens por segundo.
  Variante que falha (GPU sem suporte) aparece como "falhou" e o teste continua.
- **Regra**: um ajuste só passa a valer se for pelo menos 5% mais rápido que o padrão numa chamada típica
  (700 tokens lidos + 220 escritos), e só no modo feira. Sem teste, ou sem ganho, fica o padrão (`tuning.ts`, 5 testes).
- **Modo feira**: Qwen3 0.6B SlideDSL (LoRA) se estiver no aparelho (senão o 0.6B), no máximo 5 slides, o ajuste que
  ganhou no teste e a estimativa de tempo calculada com o teste (roteiro + 1 chamada por slide + 1 reparo a cada 3).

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

