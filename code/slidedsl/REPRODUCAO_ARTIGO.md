# Reprodução do artigo SlideDSL (BRACIS)

Este guia lista, para cada seção, tabela e figura do artigo, o código usado, o comando, as entradas, as saídas e o que fica fora do repositório. Ele foi preparado em 04/12/2026 a partir dos registros das execuções. O artigo está em `academy/papers/artigo-overleaf/artigo-foco.tex`.

Os commits seguem esta convenção:
- **confirmado** quando o commit está gravado nos próprios resultados ou numa tag;
- **inferido** quando foi deduzido do histórico do git;
- **não identificado** quando não foi possível determinar.

O branch atual inclui mudanças posteriores às execuções. Para repetir uma execução, use o commit indicado. Para só refazer tabelas e números a partir dos registros, basta o branch atual.

## Ambiente

| Item | Versão | Observação |
|---|---|---|
| Python | 3.12 | `.venv` do projeto; dependências em `pyproject.toml` e versões fixadas em `requirements-lock.txt` |
| Node | 22 | núcleo TypeScript (`packages/slidedsl-core`) e bancadas do aplicativo (`mobile/app/bench`) |
| llama.cpp | `llama-server` build b12648 (Windows, CUDA 12.4), `-ngl 99 -c 8192 --jinja` | Seções 5.1 e 5.2 e bancadas do aplicativo |
| Ollama | `qwen3:4b-instruct` (Qwen3-4B-Instruct-2507) | dossiês e Seção 5.3 |
| GPU / CPU | RTX 3060 12 GB; tempos do compilador em i5-10400 | |
| LibreOffice | renderização dos slides (Seção 5.3 e figuras) | |
| API OpenAI | GPT-4o, juízes da Seção 5.3 | precisa de chave própria (variável de ambiente); custo registrado em `docs/RESULTADOS_AUTOPRESENT.md` |

## Modelos (externos ao repositório)

| Modelo | Arquivo | SHA-256 | Onde é usado |
|---|---|---|---|
| Qwen3 4B | `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` (unsloth) | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` | 5.1, 5.2; professor do ajuste |
| Qwen3 1,7B | `Qwen3-1.7B-Q4_K_M.gguf` | começa por `b139949c` (completo em `docs/RESULTADOS_T5.md`) | 5.4, 5.5 |
| Qwen3 0,6B | `Qwen3-0.6B.Q4_K_M.gguf` (484 MB) | não registrado | 5.5 |
| Qwen3 0,6B ajustado | `Qwen3-0.6B-SlideDSL-LoRA-Q4_K_M.gguf` (396,7 MB) | `a58cebfb0e26b7dc70e53f7388bae0df9112d98c6c91cb915f2c8b3ee0a77b53` | 5.5 e telefone; precisa de armazenamento externo |
| AutoPresent | Llama-3.1-8B-Instruct com os adaptadores LoRA dos autores, em 4 bits (NF4) | dos autores | 5.3 |

## Seção 3: compilador, paridade e exemplo

| O quê | Código | Comando | Entrada | Saída |
|---|---|---|---|---|
| Tempos do compilador (572 apresentações) | branch atual | `.venv\Scripts\python scripts\medir_compilacao.py` | `outputs/parity/` | `outputs/compilacao/resumo.json` |
| Paridade Python × TypeScript (866/866) | branch atual | `.venv\Scripts\python scripts\export_parity.py`; `cd packages/slidedsl-core; npm ci; npm test; npm run parity:full` | `outputs/parity/` | `outputs/parity/relatorio.json` |
| Exemplo do ciclo da água; reparo do slide 3 | `c0b8ccf`/`f447d33` (confirmado) | parte da bancada da Seção 5.2 | `benchmark/` | `outputs/teste3/runs/agua_detalhado__gramatica__s11/deck/` (`chamadas.jsonl`, `dossie.json`, `roteiro.json`) |
| Gramática do aplicativo (listagem da 3.5) | branch atual | gerada por `mobile/app/src/pipeline/altoText.ts` (`slideGrammar`) | | |
| Fig. 2 (antes e depois do reparo) | branch atual | `.venv\Scripts\python scripts\figuras_escuro.py --figs ../../academy/papers/artigo-overleaf/figs` | registros acima | `figs/exemplo_antes_depois.png` |

## Seção 5.1: código contra DSL (Tabela 3, Fig. 3)

| O quê | Código | Comando | Saída |
|---|---|---|---|
| Medição anterior (9,3×, 127 apresentações) | branch de 23/11 | `.venv\Scripts\python scripts\format_cost.py` | `outputs/teste1/` |
| Condição A | `e0ed968` (confirmado em `results.csv`) | `.venv\Scripts\python scripts\teste2_codigo.py --seeds 11,22` | `outputs/teste2/` |
| C-mínimo | `e060bf4` (confirmado) | `.venv\Scripts\python scripts\teste2_minimo.py --seeds 11,22` | `outputs/teste2_minimo/` |
| C (recompilado com a correção da A010) | execuções da 5.2 + branch atual | `.venv\Scripts\python scripts\recompilar_teste3.py` | `outputs/teste3_recompilado/` |
| Tabela 3 e testes | branch atual | `.venv\Scripts\python scripts\analise_teste2.py` | `outputs/teste2/analise.json` |
| Conferência no PowerPoint (3 apresentações) | manual | | `outputs/teste2/conferir_no_powerpoint/` |
| Fig. 3 | branch atual | `scripts\figuras_escuro.py` (acima) | `figs/galeria_codigo.png` |

## Seção 5.2: restrição e reparo (Tabela 4)

| O quê | Código | Comando | Saída |
|---|---|---|---|
| 72 execuções (3 modos × 24) | `c0b8ccf` e `f447d33` (confirmado; metade das execuções em cada) | `.venv\Scripts\python scripts\teste3_restricao.py --seeds 11,22` (ver `docs/RESULTADOS_T3.md`) | `outputs/teste3/results.csv`, `outputs/teste3/runs/` |
| Validade e custo | branch atual | `.venv\Scripts\python scripts\analise_teste3.py` | |
| Tabela 4 (reparos) | branch atual | `python scripts/contar_reparos.py --runs outputs/teste3/runs --out outputs/teste3/reparos.json` | `outputs/teste3/reparos.json` |

## Seção 5.3: SlidesBench (Tabela 5, Fig. 4, Tabela 6)

- **Código do SlideDSL:** inferido. O estado do código até `fa0e952` (26/11), mais o script do experimento, commitado em `ea614c1` (29/11). Os registros não gravam o commit.
- **Externos:**
  - os dados de teste do SlidesBench e o repositório do AutoPresent, com os adaptadores (licenças: ver os repositórios dos autores);
  - as renderizações do AutoPresent usadas na Fig. 5, guardadas fora do repositório (`D:/concorrentes/saida`).

| O quê | Comando | Saída |
|---|---|---|
| AutoPresent | `python experiments/comparacao/autopresent/run_autopresent_v3.py <raiz>` | renderizações e programas (externos) |
| SlideDSL (variantes `unico` e `padrao`) | `python experiments/comparacao/autopresent/run_slidedsl_bench.py <modo> <variante> <saida>` | `outputs/comparacao_autopresent/20261129/logs/` |
| Métricas de slide limpo | `metricas_pptx.py`, depois `agregar.py <dir>` | `met_*.jsonl`, `resumo.json` |
| Juiz de imagem | `juiz_sem_referencia.py ...`, depois `agregar_juiz.py <dir>` | `juiz_*.jsonl`, `resumo_juiz.json` |
| Juiz de fidelidade (protocolo em `docs/RESULTADOS_AUTOPRESENT.md`) | `juiz_fidelidade.py <saida> <rotulo> <raiz> <examples> <modo>` | `fidelidade_*.jsonl`, `resumo_fidelidade.json` |
| IC95% originais (Tabelas 5 e 6) | `python experiments/comparacao/ic95.py` | `ic95.md` |
| Medianas das instruções (27 e 109 palavras) | `python experiments/comparacao/autopresent/medianas_instrucoes.py <examples>` | saída no terminal |
| Fig. 4 | `python scripts/figuras_revisao.py --figs ...` (renderizações externas) | `figs/slidesbench_dois.png` |

## Seção 5.4: limites na gramática (Tabela 7, Fig. 5b)

| O quê | Código | Comando | Saída |
|---|---|---|---|
| Bancada do aplicativo 0.4.0 | `f2f9874` (inferido: o commit que leva o aplicativo a 0.4.0; os resultados foram commitados em `9f743d3`) | `node mobile/app/bench/app_bench.mjs` (ver `docs/RESULTADOS_T5.md`) | `outputs/teste5_app/` |
| Tabela e testes | branch atual | `.venv\Scripts\python scripts\analise_teste5.py` | |
| IC95% por pedido | branch atual | `code\slidedsl\.venv\Scripts\python tools\intervalos_artigo.py` (raiz do workspace) | |

## Seção 5.5: celular

| O quê | Código | Comando | Saída |
|---|---|---|---|
| Bancada 0.7.7 (1,7B, 0,6B e 0,6B ajustado) | `498a537`, tag `artigo-v2` (confirmado) | `scripts/bancada_077.sh` | `outputs/teste9_v077_{q17,q06,lora06}/` |
| Testes pareados | branch atual | `.venv/Scripts/python scripts/estatistica_teste9.py --versao v077` | `outputs/teste9_v077_estatistica.json` |
| Ajuste LoRA do 0,6B | `a49a563` (inferido: commit do Teste 8) | 1. `scripts/lora_documentos.py` (36 artigos da Wikipédia, temas fora da bancada); 2. `mobile/app/bench/lora_dataset.mjs` (professor Qwen3 4B; entram só slides sem F001, todos os roteiros e as leituras aceitas por `verifyFact`); 3. `scripts/lora_limpar.py` (textos truncados no limite aparados); 4. `scripts/lora_treino.py` (LoRA r16, alpha 32, em q, k, v, o, gate, up e down; AdamW, lr 2e-4, cosseno; 2 épocas; lote efetivo 16); 5. fusão e conversão para GGUF Q4_K_M (llama.cpp b12648). Detalhes em `docs/RESULTADOS_T8.md` | `outputs/lora/`, `outputs/teste8_lora/` |
| Telefone, versão 0.2.0 (63,0 min) | **não identificado** (APK de 23/11, anterior ao primeiro commit do aplicativo, `0c1d856`, que já é a 0.3.0) | execução manual | `outputs/teste4/celular_agua_1/` |
| Telefone, versões 0.7.2 e 0.7.4 | `b90afc1` e `af1e641` (inferido pelos commits de versão) | execução manual | `outputs/celular_25nov/` |
| Fig. 5 | `scripts/figuras_escuro.py` | | `figs/erros_slidedsl.png` |

## Sensibilidade à dependência entre observações

- **Comando:** `code\slidedsl\.venv\Scripts\python tools\sensibilidade_dependencia.py`, na raiz do workspace.
- **Saída:** `outputs/sensibilidade/sensibilidade.{json,md}`.
- **Método:** bootstrap de pedidos inteiros (12 grupos) e de apresentações do SlidesBench (10 grupos), mais o teste exato de troca de sinais. O método está descrito no próprio script.
- **Leitura dos resultados:** o artigo usa os resultados agrupados como referência. Os resultados originais estão na coluna `p_original` de `sensibilidade.json`, e os scripts que os produziram são os das seções acima. A análise agrupada foi feita depois, em 04/12/2026.
- **SlidesBench:** os IC95% de Wilson por slide, que saíram da Tabela 5 em 04/12/2026, continuam em `outputs/comparacao_autopresent/20261129/ic95.md`, gerados por `experiments/comparacao/ic95.py`.
- **Única conclusão que muda:** JSON Schema contra sem restrição (Seção 5.2) tem a mesma diferença, mas passa de p = 0,035 para p = 0,11.

## Conferência manual no PowerPoint

- **Apresentações de A** (23/11, pelo autor): três escolhidas pelo número de estouros medidos (10, 5 e 0). Arquivos e anotações em `outputs/teste2/conferir_no_powerpoint/`.
- **Apresentações de C-mínimo e C** (pendente): nove sorteadas com a semente 20261204 entre as aprovadas pelo verificador estrito, três por condição.
  - Comando: `.venv\Scripts\python scripts\selecionar_conferencia_powerpoint.py`.
  - Arquivos, instruções e planilha de anotação em `outputs/conferir_powerpoint_c/`.

## Material a versionar e cuidados (levantamento de 04/12/2026)

- **Não versionar, porque tem credencial:** `config/google_token.json`. Hoje ele é ignorado pelo `.gitignore`; nunca usar `git add -f` na pasta `config/`.
- **Dado pessoal:** um deck do conjunto de paridade (`outputs/parity/bc9384e023d6/`) tem o e-mail de um autor de imagem do Wikimedia Commons nos metadados de atribuição. É preciso remover o e-mail ou excluir esse deck antes de versionar.
- **Volume:**
  - o material citado soma cerca de 118 MB;
  - os maiores conjuntos são `outputs/parity/` (42 MB, 4.682 arquivos) e `outputs/teste3/` (30 MB);
  - `outputs/lora/` tem 25 MB.

  Os pesos dos modelos e as renderizações do AutoPresent devem ir para armazenamento externo, referenciado aqui.
- **Licenças a confirmar antes de publicar:**
  - os dados do SlidesBench e os textos das instruções gravados nos arquivos `fidelidade_*.jsonl` e `juiz_*.jsonl`;
  - os adaptadores do AutoPresent (derivados do Llama 3.1, que tem licença própria);
  - os textos da Wikipédia (CC BY-SA) em `outputs/lora/documentos`.

  Os dossiês guardam só trechos curtos citados e a URL, sem a página completa.

## Detalhes retirados do artigo na redução de 04/12/2026

- **Pontuação geométrica do layout** (`src/slidedsl/layout_score.py`):
  - S = min(1, (Σ w_k s_k^−2)^−1/2 + b), com pesos 0,35 (ocupação), 0,20 (equilíbrio), 0,15 (alinhamento), 0,15 (regularidade) e 0,15 (ritmo);
  - um critério igual a zero é tratado como 0,01;
  - a ocupação tem nota máxima quando as caixas cobrem de 55% a 78% da área útil; entre 45% e 55% sobe linearmente, abaixo de 45% cai quadraticamente e acima de 78% cai linearmente;
  - b = bônus de diversidade (até 0,03) + preferência por cartões em tópicos curtos (+0,08) ou por colunas de ações na conclusão (+0,12);
  - as duas preferências também têm prioridade na escolha quando a variante preferida é válida (`alto_layout.py`).
- **Tempos do compilador** (`outputs/compilacao/resumo.json`): 572 apresentações, 2.981 slides, processador i5-10400, três repetições por apresentação; cerca de 0,08 s por slide, somadas validação, layout e gravação.
- **Slide de reserva do aplicativo** (`mobile/app/src/pipeline/generate.ts`, `fallbackSlide`): tópicos com até quatro fatos planejados e o título da mensagem do roteiro, encurtado; se tiver erro, ou se houver menos de dois fatos planejados, usa-se um slide de seção só com o título (60, 40 ou 28 caracteres).
- **AutoPresent** (`docs/RESULTADOS_AUTOPRESENT.md`):
  - limite de 2.048 tokens, temperatura 0,6 e top-p 0,9, os mesmos do script de geração dos autores;
  - das falhas de execução, 29 e 17 foram por erro de sintaxe (instrução geral e detalhada), e em 22 e 4 a saída repetia trechos até o limite de tokens e terminava cortada.
- **Ajuste LoRA:** 1.876 exemplos (1.116 slides, 143 roteiros e 617 leituras) de 36 artigos da Wikipédia; ver a linha da Seção 5.5 acima.
- **Medição dos 9,3×** (`docs/RESULTADOS_T1.md`): razão média por apresentação entre os tokens do código python-pptx gerado da IR e os do texto na DSL, com o tokenizador do Qwen3; o código foi maior em 127 de 127.
- **Projeção do tempo no telefone** (`docs/RESULTADOS_T5.md`, `docs/RESULTADOS_T7.md`): no 1,7B, 3,9 tokens lidos e 1,5 gerado por segundo, medianas medidas na execução da versão 0.2. No 0,6B, 8,9 e 3,4, as velocidades do 1,7B escaladas pela razão entre os tamanhos dos arquivos (2,29); não há medição do 0,6B no telefone.
- **Juiz de imagem do SlidesBench** (`resumo_juiz.json`): médias da soma das quatro notas entre os slides gerados, 13,5 contra 10,7 (instrução geral) e 13,2 contra 10,3 (detalhada), SlideDSL contra AutoPresent. O artigo traz só a diferença com 0 para slide não gerado, da análise agrupada.

