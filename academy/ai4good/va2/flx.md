# flx · fluxograma e arquitetura do SlideDSL

> folha do artefato [3] "fluxograma e arquitetura" (código `flx`).
> diagrama: `code/slidedsl/arquitetura.md` (a criar no passo 1).
> não há `brw.md` nem `tec.md` nesta pasta: a ideia e as medidas abaixo vêm de `sem2_slidedsl.md`
> (medidas de 01/11/2026) e de `sem3_slidedsl.md` / `sem3/REGISTRO.md` (18/11/2026).

## § 0 · a minha ideia e o que eu medi

**ideia.** um estudante precisa apresentar o próprio trabalho. ele escreve um pedido em texto
("seminário em 6 slides sobre o meu projeto") e, se quiser, manda as próprias anotações
(Markdown, PDF, DOCX). o SlideDSL busca fatos na web ou nos documentos dele, um modelo de
linguagem escreve o conteúdo de cada slide na SlideDSL Alto, uma gramática (GLC, analisador
LALR) confere o texto, e o compilador calcula posição, fonte, cor e diagramas. o estudante
recebe um PowerPoint editável, com as fontes nas notas do apresentador, que pode abrir no
editor ou mandar para o Google Slides.

**o que eu medi** (mesma demo: pedido de 6 slides + anotações de ~4 mil caracteres, sem web;
Windows 10, i5-10400, 16 GB RAM, RTX 3060 12 GB; commit 168c29f):

| condição | tempo | chamadas | tokens entrada / saída | máquina | custo | tipo |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3 4B local (Ollama) | 160 s | 44 | 70.154 / 10.901 | pico 61 MB RAM no SlideDSL, 4.639 MB VRAM | sem cobrança por token; energia não medida | medido |
| gpt-5.4-mini (API OpenAI) | 65,7 s | 29 | 35.141 / 6.311 | sem GPU | US$ 0,051 (preços de 01/11/2026) | medido |

- **falha medida:** com o artigo do TCC inteiro (138 mil caracteres), 298 s e 52 chamadas sem
  nenhum PowerPoint (erro A010: o tamanho do texto só é conferido no fim).
- **sem a GLC de alto nível:** geração direta da DSL de baixo nível, 0 de 5 programas válidos.
- **diagramas (teste pequeno, 18/11, 3 pedidos, 1 seed):** IA desenhando o SVG sozinha 0 de 3;
  SlideDSL 2 de 3 (local) e 3 de 3 (API, US$ 0,0007 contra US$ 0,0051).

## § 1 · o fluxograma

caminho desenhado: a demo do sem2 (notebook, pedido curto + anotações em Markdown, sem web).
diagrama: [`code/slidedsl/arquitetura.md`](../../../code/slidedsl/arquitetura.md).

| nº | passo | IA, regra ou pessoa | por que IA, e não uma regra (sem IA) |
| --- | --- | --- | --- |
| 1 | estudante escreve o pedido ("seminário em 6 slides sobre o meu projeto") e anexa as anotações | pessoa | |
| 2 | ler o documento, separar as seções `##` e cortar cada seção em trechos | regra | |
| 3 | extrair fatos de cada trecho (afirmação, tipo, valor, trecho literal) | IA | uma regra que pega toda frase com número não sabe a que o número se refere: aceitaria "08–12/10/2026" e "Qwen3 4B" como resultados. separar o valor medido da data e do nome de modelo exige entender a frase. |
| 4 | conferir cada fato: trecho literal ≥ 85% no documento, número presente na afirmação; senão, descarta | regra | |
| 5 | tópicos obrigatórios = seções `##` do documento, na ordem (pedido com menos de 15 palavras não chama a IA) | regra | |
| 6 | roteiro: mensagem e fatos de cada slide vêm da seção (regra); a IA escolhe só o tipo de slide | IA | a regra "tem número, slide de números; tem data, linha do tempo; senão, tópicos" acerta os casos fáceis, mas erra numa seção que compara duas coisas sem número, como "IA sozinha × SlideDSL". perceber que o texto opõe dois lados não cabe numa lista de palavras. |
| 7 | escrever cada slide na SlideDSL Alto (título, itens, notas), uma chamada por slide | IA | um molde fixo só copiaria os fatos. o slide precisa de título que afirme algo e de itens curtos que resumam o trecho, e as anotações mudam a cada seminário: não há uma página de casos que cubra todas as frases. |
| 8 | validar: analisador LALR (GLC) + regras A0xx (tamanho, número sem fato, tópico ausente); erro volta ao 7, até 2 correções | regra | |
| 9 | escolher a melhor de N versões pela pontuação de concretude | regra | |
| 10 | conferir se cada frase com número ou nome é sustentada pelos fatos citados (A014); não sustentada volta ao 7 | IA | a regra "o número da frase aparece no fato" deixa passar troca de sujeito com o mesmo número: "a plataforma cresceu 30%" virou "o ecossistema cresceu 30%". pegar isso exige comparar o sentido das frases. |
| 11 | compilar: layouts determinísticos → SlideDSL 1.1 → LALR → IR → regras de design D001–D010 → PPTX + prévia | regra | |
| 12 | estudante abre no editor, lê as "frases a revisar", corrige e decide | pessoa | |
| 13 | estudante recebe o PowerPoint editável (ou o link do Google Slides, se clicar no botão) | pessoa | |

## § 2 · as peças: o que entra, o que sai, onde roda e quanto custa

_(passo 2)_

## § 3 · a arquitetura: onde roda cada peça e para onde vão os dados

_(passo 3)_

## § 4 · o que mudou na ideia, sem IA

_(passo 4: escrito pelo estudante, sem IA)_

## § 5 · auditoria cega

_(passo 5: roda numa conversa nova; a resposta abaixo da tabela é do estudante, sem IA)_
