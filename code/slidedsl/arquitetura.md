# SlideDSL · fluxograma e arquitetura

O caminho de uma apresentação, do pedido do estudante até o PowerPoint que volta para ele.
É o "fluxo completo" do artigo (`academy/papers/artigo-overleaf/samplepaper.tex`, seção SlideDSL;
`docs/artigo/ARTIGO_CIENTIFICO_SLIDEDSL.md`, § 4.2), no notebook, pelo painel "Criar com pesquisa".
Artefato [3] da disciplina IA for Good; a folha está em `academy/ai4good/va2/flx.md`.

Legenda: pessoa `([ ])`, IA `{{ }}`, regra `[ ]`, dado guardado `[( )]`.
As caixas mostram onde cada peça roda. Linha tracejada: só acontece se o estudante escolher.

```mermaid
flowchart TD
    subgraph NB["notebook do estudante: caminho padrão, Qwen3 4B no Ollama"]
        A(["1 · pessoa<br/>estudante escreve o pedido<br/>e, se quiser, anexa documentos"])
        Q{{"2 · IA<br/>consultas de busca<br/>e termos centrais"}}
        S["3 · regra<br/>SearXNG, download das páginas,<br/>trechos por termos e números"]
        F{{"4 · IA<br/>extrai fichas de fatos<br/>de cada trecho"}}
        V["5 · regra<br/>verify_fact: trecho literal,<br/>número, termo central"]
        T{{"6 · IA<br/>tópicos exigidos pelo pedido<br/>(seções ## entram por regra)"}}
        R{{"7 · IA<br/>roteiro: tipo, mensagem,<br/>fatos e tópicos por slide"}}
        W{{"8 · IA<br/>escreve cada slide<br/>na SlideDSL Alto"}}
        VA["9 · regra<br/>validação A0xx, layout,<br/>cobertura"]
        BN["10 · regra<br/>melhor de N"]
        SU{{"11 · IA<br/>a frase é sustentada<br/>pelos fatos?"}}
        C["12 · regra<br/>layout → .sld → LALR → IR<br/>→ D001–D010 → PPTX"]
        E(["13 · pessoa<br/>estudante revisa no editor<br/>as frases a revisar"])
        X(["14 · pessoa<br/>estudante recebe o PPTX editável"])
        DOC[("outputs/references<br/>documentos em trechos")]
        JOB[("pasta do trabalho em outputs/<br/>pedido, dossie.json,<br/>chamadas.jsonl, PPTX")]
    end

    subgraph WEB["internet: caminho padrão"]
        BUS["buscadores: Google, Bing,<br/>DuckDuckGo, Wikipedia e outros"]
        SITES["sites das páginas escolhidas"]
    end

    subgraph IMG["serviços de imagem: opcional, desligado por padrão"]
        IM["Openverse, Wikimedia<br/>ou imagem por IA (OpenAI)"]
    end

    subgraph OAI["servidor da OpenAI, EUA: opcional"]
        API{{"gpt-4.1-mini<br/>no lugar do Qwen3 4B<br/>nos passos 2, 4, 6, 7, 8 e 11"}}
    end

    subgraph GOO["Google Drive do estudante: opcional"]
        GS(["apresentação do Google<br/>nova e editável"])
    end

    A -- "pedido" --> Q
    A -- "documentos" --> DOC
    Q -- "consultas" --> S
    S -- "consultas" --> BUS
    BUS -- "links" --> S
    S -- "download (HTTPS)" --> SITES
    SITES -- "texto das páginas" --> S
    DOC -- "seções ##" --> T
    W -.->|"termos de imagem, se ligar imagens"| IM
    DOC --> S
    S --> F --> V
    V -- "dossiê F1..Fn" --> R
    A -- "pedido" --> T --> R
    R --> W --> VA
    VA -- "erro, com o campo exato" --> W
    VA --> BN --> SU
    SU -- "não sustentada" --> W
    SU --> C --> E --> X

    Q & F & T & R & W & SU -.->|"prompt e resposta de cada chamada"| JOB
    C --> JOB
    Q & F & T & R & W & SU -.->|"se escolher a API"| API
    X -.->|"PPTX, se clicar no botão (Drive API)"| GS
```

## Os dados

| dado pessoal | onde fica | quem vê | por quanto tempo |
| --- | --- | --- | --- |
| pedido, documentos, registros de chamadas, deck | notebook do estudante (`outputs/`) | o estudante | até ele excluir |
| consultas de busca geradas do pedido | buscadores de fora, pelo SearXNG | os buscadores | pela política de cada um |
| pedido, trechos e fatos, se escolher a API | servidor da OpenAI | a OpenAI | até 30 dias |
| deck, se clicar no Google | Drive do estudante | o estudante e o Google | até ele apagar |

O texto dos documentos anexados não sai do notebook no caminho padrão. Se a pasta estiver num
serviço de sincronização (OneDrive), `outputs/` também vai para essa nuvem. A tabela completa está
na folha `flx.md`, § 3.
