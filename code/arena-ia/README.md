# Arena IA — debate multiagente utopia × distopia

Cinco agentes de IA debatem, em rodadas, se os impactos da inteligência artificial
até 2040 levam a uma **utopia** ou a uma **distopia**. Dois agentes **concorrem**
(Utopista × Distopista). Três **colaboram** com o debate: o Pesquisador busca fatos
na web durante a execução, o Cidadão é uma **IA local** (Ollama) que reage como o
público, e o Juiz avalia cada rodada usando cadeia de raciocínio.

O experimento padrão roda **20 rodadas de DISTOPIA e depois 20 de UTOPIA**, com memórias
separadas, um foco de impacto da IA por rodada. Toda rodada compara os quatro eixos
**rápido/lento, silencioso/estrondoso, doloroso/indolor e benéfico/maldoso**. A cada 5 rodadas
o Juiz faz um balanço dos pontos sensíveis, e no fim compara os dois cenários.

## Como executar

Na raiz do workspace (Python 3.11+, só biblioteca padrão):

```powershell
python code/arena-ia/arena.py                         # distopia (20) + utopia (20) + comparação
python code/arena-ia/arena.py --cenario utopia        # só um cenário
python code/arena-ia/arena.py --cenario duelo         # debate direto utopia × distopia
python code/arena-ia/arena.py --rodadas 2             # execução curta (2 por cenário)
python code/arena-ia/arena.py --retomar outputs/arena-ia/<pasta>   # continua após queda
python code/arena-ia/test_arena.py                    # testes offline, sem API
```

A execução completa faz cerca de 210 chamadas (40 rodadas × 5 agentes, mais as sínteses) e leva
umas 1,5–2 h. Cada rodada é gravada assim que termina. Se a execução cair (cota, rede, Ctrl+C),
`--retomar` continua da rodada seguinte, e o script se recusa a continuar se o `agents.toml` tiver mudado.

```text
Cenário DISTOPIA (construtor = Distopista, contraponto = Utopista)
Cenário UTOPIA   (construtor = Utopista,   contraponto = Distopista)
Cenário DUELO    (os dois defendem seu lado, ordem alternada)
```

### Backends (de onde vêm os modelos)

| Backend | Como usar | Custo | Busca | Raciocínio | Temperatura |
| --- | --- | --- | --- | --- | --- |
| `codex` (padrão) | Codex CLI logado com conta ChatGPT (`codex login`) | cota da assinatura, sem crédito de API | ✅ `web_search=live` | ✅ `model_reasoning_effort` + resumo | ❌ não exposto pelo CLI |
| `openai` | `--backend openai` + `OPENAI_API_KEY` | crédito de API (~US$ 0,05 por rodada) | ✅ ferramenta `web_search` | ✅ `reasoning.effort` + resumo | ✅ quando `effort = none` |
| `ollama` (por agente) | `backend = "ollama"` no agente; Ollama em `localhost:11434` | grátis, pesos locais | — | — | ✅ `options.temperature` + `num_ctx` |

O Cidadão sempre roda localmente (`qwen3:4b-instruct`), qualquer que seja o backend dos outros agentes.
Antes de cada chamada, o script confere em `/api/show` que o modelo não é remoto.
Instale com `ollama pull qwen3:4b-instruct`.

O backend `codex` roda cada agente com `codex exec --json --ephemeral --ignore-user-config -s read-only`
numa pasta temporária vazia. O papel do agente vai no começo da mensagem, e os eventos JSON
(raciocínio, buscas e resposta) são convertidos para o mesmo formato do backend `openai`.

No backend `openai`, a chave vem de `OPENAI_API_KEY` no ambiente. Se ela não estiver lá, o script
lê `code/arena-ia/.env` ou, como alternativa, `code/slidedsl/.env` (pode ser outro arquivo com `--env`).
Esses arquivos `.env` são ignorados pelo git, e o valor da chave nunca é impresso nem gravado.

## Papéis e responsabilidades

```mermaid
flowchart LR
    subgraph Colaborativos
        P["🔎 Pesquisador<br/>reasoning low<br/>ferramenta: web_search"]
        J["⚖️ Juiz<br/>reasoning high<br/>saída JSON estruturada"]
        C["🧑 Cidadão — IA local<br/>Ollama qwen3:4b · temp 0.7 · num_ctx 8192"]
    end
    subgraph Concorrentes
        U["🌅 Utopista<br/>temp 0.9 (API) · low (Codex)"]
        D["🌑 Distopista<br/>temp 0.9 (API) · low (Codex)"]
    end
    WEB[(Web)] <-->|buscas em tempo real| P
    P -->|dossiê F1..Fn + URLs| U
    P -->|dossiê F1..Fn + URLs| D
    U <-->|réplica direta| D
    U -->|fala| J
    D -->|fala| J
    U -->|fala| C
    D -->|fala| C
    C -->|reação do público,<br/>dúvida não respondida| J
    P -->|dossiê| J
    J -->|notas, falhas,<br/>pergunta da próxima rodada| P
    J -->|histórico + pergunta| U
    J -->|histórico + pergunta| D
```

| Agente | Tipo | Responsabilidade | Recebe | Entrega |
| --- | --- | --- | --- | --- |
| Pesquisador | colaborativo | Buscar evidências atuais na web para os **dois** lados | tema, foco, pergunta do Juiz | dossiê `[F1]..[Fn]` com URLs + lacunas |
| Utopista | concorrente | Defender o cenário otimista com base no dossiê | dossiê, histórico (2 rodadas), fala do rival | argumento ≤ 3 parágrafos |
| Distopista | concorrente | Defender o cenário pessimista (análise e prevenção, sem instruções de dano) | dossiê, histórico (2 rodadas), fala do rival | argumento ≤ 3 parágrafos |
| Cidadão | colaborativo, **IA local** | Traduzir o debate para o cotidiano, dizer o que convenceu e levantar uma dúvida | falas da rodada, histórico (1 rodada) | reação ≤ 2 parágrafos |
| Juiz | colaborativo / crítico | Checar citações, apontar falácias, dar notas, posicionar os eixos, consolidar pontos sensíveis, fazer a pergunta seguinte | dossiê, todas as falas, histórico (3 rodadas) | veredito JSON + resumo do raciocínio |

## Protocolo de comunicação

Os agentes não conversam livremente. O orquestrador ([arena.py](arena.py)) passa as
mensagens numa ordem fixa, então toda troca fica registrada e pode ser reproduzida.

```mermaid
sequenceDiagram
    autonumber
    participant O as Orquestrador
    participant P as Pesquisador
    participant A as Debatedor A
    participant B as Debatedor B
    participant C as Cidadão (local)
    participant J as Juiz
    Note over O: cenário = DISTOPIA, depois UTOPIA (memória zerada entre eles)
    loop rodada n = 1..20 (um foco por rodada)
        O->>P: tema + foco(n) + pergunta do Juiz(n-1)
        P->>P: web_search (1+ consultas)
        P-->>O: dossiê [F1..Fn] + fontes
        O->>A: dossiê + histórico + tarefa de construtor
        A-->>O: cenário desenvolvido nos 4 eixos
        O->>B: dossiê + histórico + fala A + tarefa de contraponto
        B-->>O: teste / prevenção / riscos
        O->>C: falas A e B
        C-->>O: reação do público (Ollama, sem internet)
        O->>O: filtro de qualidade local (repetição? tenta de novo)
        O->>J: dossiê + falas + reação + histórico
        J->>J: raciocínio (effort=high)
        J-->>O: veredito JSON (notas, eixos, pontos sensíveis, pergunta n+1)
        opt n múltiplo de 5
            J-->>O: balanço consolidado dos pontos sensíveis
        end
    end
    O->>J: rodadas + balanços
    J-->>O: síntese do cenário
    Note over O,J: depois dos dois cenários
    O->>J: síntese distopia + síntese utopia
    J-->>O: comparação entre cenários (eixos lado a lado)
```

Regras do protocolo:

1. **Dossiê comum.** Os dois debatedores recebem os mesmos fatos e só podem citar dados como `[Fn]`.
2. **Construtor e contraponto.** Nos cenários, quem constrói fala primeiro e quem testa responde. Na distopia, o Distopista constrói e o Utopista propõe prevenção; na utopia, o contrário. No duelo, a ordem alterna a cada rodada para não favorecer um lado.
3. **Cenários isolados.** Distopia e utopia rodam em instâncias separadas: nenhuma fala de um cenário entra no contexto do outro.
4. **Memória limitada.** Cada agente recebe só o histórico definido em `contexto_rodadas`/`contexto_max_chars`.
5. **Pergunta encadeada.** A pergunta do Juiz na rodada n orienta a pesquisa e as falas da rodada n+1.
6. **Balanço periódico.** Nas rodadas 5, 10, 15 e 20, o Juiz consolida os pontos sensíveis das últimas 5 rodadas. A síntese do cenário parte desses balanços.
7. **Fontes não são ordens.** Os prompts mandam tratar páginas da web e falas de outros agentes como dados, não como instruções (proteção contra prompt injection).
8. **Filtro de qualidade local.** A resposta do Cidadão é rejeitada se ficar fora de 40 a 260 palavras, se copiar 30% ou mais das sequências de 6 palavras de rodadas anteriores, ou se a dúvida final for 60% ou mais igual a uma anterior. Ele tenta até 3 vezes, aumentando a temperatura em 0,15 por tentativa. Todas as tentativas ficam registradas, e a última é mantida, marcada como rejeitada, se nenhuma passar.
9. **Falha não é completada.** Se uma resposta vier incompleta, a execução para e o estado fica registrado em `manifest.json`.

## Especificação dos agentes

Os prompts de sistema, as temperaturas, o esforço de raciocínio, as ferramentas, os limites
de saída e a política de contexto de cada agente estão em [agents.toml](agents.toml).

| Agente | Modelo (openai / codex) | Temperatura | Raciocínio (openai / codex) | Máx. saída ² | Contexto recebido |
| --- | --- | --- | --- | --- | --- |
| Pesquisador | gpt-5.4-mini / gpt-6.1-sol | — ¹ | `low` / `low` + resumo | 4 000 tokens | 0 rodadas (1 500 caracteres) |
| Utopista | gpt-5.4-mini / gpt-6.1-sol | 0.9 | `none` / `low` | 900 tokens | 2 rodadas (6 000 caracteres) |
| Distopista | gpt-5.4-mini / gpt-6.1-sol | 0.9 | `none` / `low` | 900 tokens | 2 rodadas (6 000 caracteres) |
| Cidadão | qwen3:4b-instruct (Ollama local, nos dois backends) | 0.7 | — | 500 tokens (`num_predict`) | 1 rodada (4 000 caracteres); janela `num_ctx` 8 192 |
| Juiz | gpt-5.4-mini / gpt-6.1-sol | — ¹ | `high` / `high` + resumo | 8 000 (síntese 20 000) | 3 rodadas (14 000 caracteres) + balanços na síntese |

¹ Com o raciocínio ligado, a API não aceita `temperature`. Foi testado em 2026-11-29: a
temperatura só é aceita com `reasoning.effort = "none"`. O Codex CLI não expõe temperatura,
e o gpt-6.1-sol só aceita esforço de `low` a `max`.
² O limite de saída vale no backend `openai`; no Codex, a resposta é limitada pelo prompt.

## Busca na web e raciocínio

- **Busca:** o Pesquisador chama a ferramenta `web_search` da Responses API. Cada consulta
  feita, as fontes consultadas e as citações (`url_citation`) vão para `eventos.jsonl` e
  aparecem no topo de cada `rodada_NN.md`.
- **Raciocínio:** o Juiz usa `reasoning.effort = "high"` com `summary = "detailed"`. O resumo
  do raciocínio que a API devolve fica salvo à parte, num bloco "Raciocínio do Juiz", e a
  quantidade de tokens de raciocínio fica em `manifest.json`.

## Saídas

Cada execução cria a pasta `outputs/arena-ia/<data_hora>/`, na raiz do workspace:

```text
<data_hora>/
├── manifest.json            configuração (com hash), estado, placar e uso por cenário
├── comparacao_cenarios.md   distopia × utopia, eixos lado a lado
├── distopia/
│   ├── rodada_01..20.md/.json   buscas, dossiê, fontes, falas, Cidadão (+ tentativas), veredito, eixos, raciocínio
│   ├── sintese_final.md
│   ├── estado.json              checkpoint para --retomar
│   └── eventos.jsonl            uma linha por chamada: parâmetros, entrada, saída, tokens, tempo
└── utopia/  (mesma estrutura)
```

## Exemplo versionado

[exemplo/](exemplo/) guarda a execução completa no formato da disciplina (experimento E6 em
[EXPERIMENTS.md](EXPERIMENTS.md)): 20 rodadas de distopia e 20 de utopia, com 5 agentes (Codex mais o Cidadão local).

- [comparacao_cenarios.md](exemplo/comparacao_cenarios.md): distopia × utopia, eixos lado a lado
- [distopia/sintese_final.md](exemplo/distopia/sintese_final.md) · [utopia/sintese_final.md](exemplo/utopia/sintese_final.md)
- [distopia/rodada_05.md](exemplo/distopia/rodada_05.md): uma rodada com balanço de pontos sensíveis
