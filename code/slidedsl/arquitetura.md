# SlideDSL · fluxograma e arquitetura

O caminho de uma apresentação, do pedido do estudante até o PowerPoint que volta para ele.
Caminho desenhado: a demo do seminário 2 (notebook, pedido curto + anotações, sem web).
Artefato [3] da disciplina IA for Good; a folha está em `academy/ai4good/va2/flx.md`.

Legenda: pessoa `([ ])`, IA `{{ }}`, regra `[ ]`, dado guardado `[( )]`.
As caixas mostram onde cada peça roda. Linha tracejada: só acontece se o estudante escolher.

```mermaid
flowchart TD
    subgraph NB["notebook do estudante: caminho padrão, tudo roda aqui"]
        A(["1 · pessoa<br/>estudante escreve o pedido<br/>e anexa as anotações"])
        B["2 · regra<br/>separa as seções ## e<br/>corta em trechos"]
        C{{"3 · IA · Qwen3 4B<br/>extrai fatos de cada trecho"}}
        D["4 · regra<br/>confere trecho literal e número;<br/>senão descarta"]
        E["5 · regra<br/>tópicos = seções ##, na ordem"]
        F{{"6 · IA · Qwen3 4B<br/>escolhe o tipo de cada slide<br/>(mensagem e fatos vêm da seção)"}}
        G{{"7 · IA · Qwen3 4B<br/>escreve o slide na SlideDSL Alto"}}
        H["8 · regra<br/>LALR + validação A0xx"]
        I["9 · regra<br/>melhor de N versões"]
        J{{"10 · IA · Qwen3 4B<br/>a frase é sustentada pelos fatos?"}}
        K["11 · regra<br/>layout → .sld → LALR → IR → PPTX"]
        L(["12 · pessoa<br/>estudante revisa no editor<br/>as frases a revisar"])
        M(["13 · pessoa<br/>estudante recebe o PPTX editável"])
        DOC[("outputs/references<br/>anotações em trechos")]
        JOB[("outputs/generation_jobs<br/>pedido, chamadas.jsonl, PPTX")]
    end

    subgraph OAI["servidor da OpenAI, EUA: opcional"]
        API{{"gpt-5.4-mini<br/>no lugar do Qwen3 4B"}}
    end

    subgraph GOO["Google Drive do estudante: opcional"]
        GS(["link de uma apresentação<br/>nova e editável"])
    end

    A -- "pedido + .md" --> B
    B --> DOC
    B --> C --> D
    B --> E
    D -- "dossiê F1..Fn" --> F
    E --> F
    F -- "roteiro" --> G
    G --> H
    H -- "erro, até 2 correções" --> G
    H --> I --> J
    J -- "não sustentada" --> G
    J --> K --> L --> M
    K --> JOB
    C -. "pedido e trechos, se escolher a API" .-> API
    M -. "PPTX, se clicar no botão" .-> GS
```

## Os dados

| dado pessoal | onde fica | quem vê | por quanto tempo |
| --- | --- | --- | --- |
| pedido, anotações, registros de chamadas, deck | notebook do estudante (`outputs/`) | o estudante | até ele excluir |
| pedido e trechos, se escolher a API | servidor da OpenAI | a OpenAI | até 30 dias |
| deck, se clicar no Google Slides | Drive do estudante | o estudante e o Google | até ele apagar |

No caminho padrão nada sai do notebook. A tabela completa está na folha `flx.md`, § 3.
