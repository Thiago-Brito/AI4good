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
