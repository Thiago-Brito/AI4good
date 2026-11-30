# Experimentos

## E1 — execução curta (2 rodadas), 2026-11-29

Comando: `python code/arena-ia/arena.py --rodadas 2`. Pasta: `outputs/arena-ia/20261129_194727/`.
Parâmetros: os de [agents.toml](agents.toml) naquele dia (Juiz com 8 000 tokens também na síntese).

| Rodada | Foco | Utopista | Distopista | Mais plausível | Buscas na web | Fontes citadas |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | trabalho e emprego | 6 | 5 | empate | 1 | 6 |
| 2 | informação, democracia e eleições | 6 | 7 | distopia | 2 | 7 |

- **Busca:** o Pesquisador fez consultas reais, por exemplo `OECD AI and the labour market 2024 report…`
  e `site:ilo.org generative AI jobs report 2024…`. O dossiê trouxe WEF 2025, OIT 2025/2026, FMI 2024 e OCDE 2024, todos com URL.
- **Raciocínio:** foram 9 875 tokens de raciocínio em 8 chamadas. O Juiz conferiu se as citações `[F1]..[F7]`
  batiam com o dossiê e, na rodada 2, listou 5 alegações sem fonte, dos dois lados.
- **Encadeamento:** a pergunta do Juiz da rodada 1 orientou a rodada 2. Na rodada 2, ele pediu limiares
  quantitativos e um método causal para atribuir mudanças à IA.
- **Uso:** 42 444 tokens de entrada e 16 000 de saída, cerca de US$ 0,10 em tokens (sem contar as buscas).
- **Falha:** a síntese final parou por `max_output_tokens` (8 000). A execução foi marcada como
  interrompida e nada foi completado. Correção: `max_saida_tokens_sintese = 20000`.

## E2 — execução completa (5 rodadas), 2026-11-29: interrompida

Pasta: `outputs/arena-ia/20261129_195042/`. A rodada 1 passou pelo Pesquisador e pelos dois debatedores e
parou no Juiz com **HTTP 429: a conta OpenAI ficou sem créditos**. Nenhuma rodada foi concluída. Depois disso,
falta de crédito ou cota passou a encerrar a execução na hora, sem novas tentativas.


## E3 — execução completa pelo backend Codex (5 rodadas + síntese), 2026-11-29

Comando: `python code/arena-ia/arena.py` (backend padrão `codex`, gpt-6.1-sol, assinatura ChatGPT).
Pasta: `outputs/arena-ia/20261129_200146/`. Estado: **concluído** em 9 minutos, com 21 chamadas.

| Rodada | Foco | Utopista | Distopista | Mais plausível | Buscas na web | Fontes citadas |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | trabalho e emprego | 8 | 8 | empate | 2 | 6 |
| 2 | informação, democracia e eleições | 8 | 8 | empate | 3 | 6 |
| 3 | saúde e ciência | 9 | 9 | empate | 2 | 6 |
| 4 | desigualdade e concentração de poder | 9 | 9 | empate | 2 | 4 |
| 5 | segurança, vigilância e controle da IA | 8 | 9 | empate | 2 | 7 |

- **Busca:** 11 consultas reais. As fontes incluem QJE, NBER, OIT, Stanford Digital Economy Lab e WEF.
- **Raciocínio:** 3 748 tokens de raciocínio. Os resumos do Juiz são curtos (títulos em português).
- **Uso:** 635 460 tokens de entrada (361 472 em cache) e 19 273 de saída, todos da cota do ChatGPT.
  O prompt base do Codex pesa cerca de 15 mil tokens por chamada.
- **Síntese:** separou os cenários e qualificou os sinais de alerta sem exagerar a causalidade
  (por exemplo, "distância de uma trajetória comparativa, não queda absoluta").

### Comparação E1 (API) × E3 (Codex)

- O Juiz do Codex deu notas altas e **empate em todas as rodadas**. O Juiz da API foi mais discriminante
  (6×5 e 6×7) e listou mais alegações sem fonte. Hipótese: o prompt base do Codex e o esforço de raciocínio
  menor deixam o veredito mais conservador. Próximo teste: Juiz com `raciocinio_codex = "xhigh"`.
- O Codex não permite controlar temperatura nem o limite de saída. Para isso, use `--backend openai`.

## E4 — 5 agentes: Codex + Cidadão local pelo Ollama (5 rodadas + síntese), 2026-11-29

Comando: `python code/arena-ia/arena.py`. Pasta: `outputs/arena-ia/20261129_201721/`.
Estado: **concluído** em 10 minutos. Foram 21 chamadas remotas (Codex, gpt-6.1-sol) e 5 locais
(Ollama, qwen3:4b-instruct, temp 0.7, num_ctx 8192).

| Rodada | Foco | Utopista | Distopista | Mais plausível | Buscas | Fontes citadas |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | trabalho e emprego | 8 | 8 | empate | 2 | 7 |
| 2 | informação, democracia e eleições | 8 | 8 | empate | 3 | 6 |
| 3 | saúde e ciência | 9 | 9 | empate | 3 | 7 |
| 4 | desigualdade e concentração de poder | 9 | 9 | empate | 3 | 7 |
| 5 | segurança, vigilância e controle da IA | 8 | 9 | empate | 2 | 6 |

- **Uso:** remoto, 722 693 tokens de entrada (483 584 em cache) e 20 049 de saída. Local, 11 404 de
  entrada e 1 196 de saída. O modelo local consumiu cerca de 1,6% dos tokens de entrada da execução.
- **Busca e raciocínio:** 13 consultas na web e 3 542 tokens de raciocínio.
- **Cidadão (modelo local pequeno):** traduziu o debate para o cotidiano (filhos, emprego, celular).
  Da rodada 2 em diante, porém, **repetiu quase a mesma dúvida** ("a IA vai ensinar de forma clara para
  quem tem pouca escolaridade…"), copiando a própria fala anterior que recebe no histórico. A rodada 1
  levantou outra dúvida (os trabalhadores com pouca escolaridade ficam para trás?), e a dúvida da
  rodada 1 do teste curto foi sobre a divisão dos ganhos. Os modelos grandes não mostraram essa
  repetição: o Juiz trocou de pergunta a cada rodada.
  Próximo teste: `contexto_rodadas = 0` para o Cidadão, ou pedir explicitamente uma dúvida nova.
- O placar ficou igual ao do E3: o Juiz do Codex segue dando empate em todas as rodadas.

## E5 — formato da disciplina: cenários separados, eixos e balanços (teste curto), 2026-11-29

Comando: `python code/arena-ia/arena.py --rodadas 2`. Pasta: `outputs/arena-ia/20261129_205419/`.
Mudanças desde o E4: 20 focos; `--cenario ambos` (distopia e depois utopia, instâncias separadas);
construtor e contraponto por cenário; eixos no veredito do Juiz; balanço de pontos sensíveis a cada
5 rodadas; prompts com proteção contra prompt injection; filtro de qualidade com até 3 tentativas
no Cidadão; checkpoint com `--retomar`; Juiz com 3 rodadas de histórico, em vez de 5.

- **Estado:** concluído. Foram 2 rodadas por cenário, 2 sínteses e a comparação: 19 chamadas remotas, 4 locais e 11 buscas.
- **Placar:** distopia R1 8×8, R2 9×9; utopia R1 8×9, R2 9×9.
- **Cidadão:** as 4 respostas foram aceitas na primeira tentativa.
- **Comparação:** tabela com os eixos lado a lado. A conclusão favorece "uma transição desigual"
  (o núcleo moderado da distopia), sem afirmar exclusão generalizada.

## E6 — execução completa no formato da disciplina (em andamento), 2026-11-29

Comando: `python code/arena-ia/arena.py`. Pasta: `outputs/arena-ia/20261129_210426/`, copiada para `exemplo/`.

- **Distopia: concluída**, com 20 rodadas e a síntese. Foram 81 chamadas remotas, 50 buscas na web,
  12 631 tokens de raciocínio e 29 chamadas locais.
- **Utopia: interrompida após a rodada 6**. O Codex respondeu "You've hit your usage limit", porque a cota
  da assinatura ChatGPT acabou e só volta em 30/11 às 00:12. Nada foi completado; a retomada usa
  `--retomar` a partir da rodada 7.
- **Placar da distopia:** o Juiz deu empate em 19 de 20 rodadas e "distopia" na rodada 3. As notas
  variaram mais que no E4: Distopista entre 6 e 9, Utopista entre 8 e 9. Na distopia o Utopista é o
  contraponto (prevenção) e teve nota maior em 8 rodadas.
- **Filtro do Cidadão (local):** 8 de 20 rodadas precisaram de nova tentativa, com 10 tentativas rejeitadas.
  Os motivos foram texto longo demais, cópia de 32–72% das sequências de 6 palavras e dúvida 96–100% igual
  a uma anterior. Em 7 rodadas a nova tentativa passou. Na rodada 7, as 3 tentativas falharam, e a última
  ficou registrada como rejeitada. No E4, sem filtro, a mesma dúvida se repetiu da rodada 2 à 5.
- **Uso até a interrupção:** cerca de 3,7 milhões de tokens de entrada remotos (2,4 milhões em cache)
  em 105 chamadas ao Codex. É isso que esgota a cota de uma assinatura Plus em uma execução.

### E6, continuação: retomada econômica da utopia (rodada 7 em diante), 2026-11-29

Retomado com `--retomar … --aceitar-config-nova`. A troca de configuração ficou registrada em
`manifest.json` (`trocas_de_config`, com as rodadas já feitas em cada cenário). Mudanças, depois de
medir o gasto por agente (o Pesquisador consumia ~93 mil tokens por chamada, 65% do total):

- O prompt base do Codex foi trocado por um curto (`model_instructions_file`): de 12,4 mil para 8,3 mil tokens numa chamada mínima.
- Pesquisador: no máximo 2 buscas, usando só os trechos dos resultados.
- Juiz no Codex com raciocínio `medium` em vez de `high`.

Rodada 7 medida: Pesquisador com 30 606 tokens (antes ~93 mil), debatedores com ~11 mil (antes ~15 mil)
e Juiz com 13 930 (antes ~18 mil). Essa foi a rodada mais barata. **Média medida nas rodadas 7–20: 85,4 mil tokens remotos por rodada,
contra 141,5 mil na configuração A (−40%)**, e 107 s por rodada, contra 125 s (análise em
`academy/papers/report-arena/analise/analisar.py`).
Atenção: as rodadas 1–6 da utopia e toda a distopia usaram a configuração anterior.

**Resultado final do E6: concluído.** Distopia com 20 rodadas, utopia com 20, duas sínteses e `comparacao_cenarios.md`.
A utopia teve 82 chamadas remotas, 37 buscas e 7 tentativas rejeitadas do Cidadão. As 14 rodadas econômicas
levaram cerca de 27 minutos.
