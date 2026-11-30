# SlideDSL · fluxograma e arquitetura

O caminho de uma apresentação, do pedido do estudante até o PowerPoint que volta para ele.
Caminho desenhado: a demo do seminário 2 (notebook, pedido curto + anotações, sem web).
Artefato [3] da disciplina IA for Good; a folha está em `academy/ai4good/va2/flx.md`.

Legenda: pessoa `([ ])`, IA `{{ }}`, regra `[ ]`.

```mermaid
flowchart TD
    A(["1 · pessoa<br/>estudante escreve o pedido<br/>e anexa as anotações"])
    B["2 · regra<br/>separa as seções ## e<br/>corta em trechos"]
    C{{"3 · IA<br/>extrai fatos de cada trecho"}}
    D["4 · regra<br/>confere trecho literal e número;<br/>senão descarta"]
    E["5 · regra<br/>tópicos = seções ##, na ordem"]
    F{{"6 · IA<br/>escolhe o tipo de cada slide<br/>(mensagem e fatos vêm da seção)"}}
    G{{"7 · IA<br/>escreve o slide na SlideDSL Alto"}}
    H["8 · regra<br/>LALR + validação A0xx"]
    I["9 · regra<br/>melhor de N versões"]
    J{{"10 · IA<br/>a frase é sustentada pelos fatos?"}}
    K["11 · regra<br/>layout → .sld → LALR → IR → PPTX"]
    L(["12 · pessoa<br/>estudante revisa no editor<br/>as frases a revisar"])
    M(["13 · pessoa<br/>estudante recebe o PPTX editável<br/>ou o link do Google Slides"])

    A -- "pedido + .md" --> B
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
```
