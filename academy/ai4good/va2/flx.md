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

**escala declarada:** só eu, 4 apresentações por mês (os meus seminários). preços consultados em 29/11/2026.

| peça | entra | sai | onde roda, e por quê | tempo e máquina por uso | R$ por mês na escala | medido ou estimado · fonte e data |
| --- | --- | --- | --- | --- | --- | --- |
| editor (navegador + API local FastAPI, `api/main.py`) | pedido e anotações do estudante | deck na tela, frases a revisar, PPTX para baixar | notebook do estudante · o pedido e as anotações não precisam sair da máquina para aparecer na tela | — | 0 | sem custo de uso; código próprio |
| leitor do documento (seções e trechos, passos 2, 4, 5) | arquivo `.md` | seções, trechos, fatos conferidos | notebook · é código fixo e leve: não há motivo para mandar o documento a outro lugar | dentro dos 160 s da demo; sem modelo | 0 | estimado (não medido separado) |
| **modelo de linguagem: Qwen3 4B no Ollama** (passos 3, 6, 7, 10) | um trecho ou um slide por chamada | fatos, tipo de slide, slide em SlideDSL Alto, veredito de sustentação | **padrão**: notebook, GPU · as anotações do estudante não saem da máquina, funciona sem internet e sem chave, e o custo por uso é zero (objetivo do TCC: rodar num computador comum) | 160 s, 44 chamadas, 70.154 / 10.901 tokens, 4.639 MB de VRAM | sem cobrança por token; energia: ≤ 7,6 Wh por deck só da GPU (170 W × 160 s) → ≤ 0,03 kWh/mês, menos de R$ 0,05 com tarifa de até R$ 1/kWh | tempo, tokens e VRAM **medidos** (sem2, 01/11/2026); energia **estimada** pela potência máxima da placa, [NVIDIA RTX 3060](https://www.nvidia.com/en-us/geforce/graphics-cards/30-series/rtx-3060-3060ti/) (29/11/2026); tarifa oficial não encontrada |
| alternativa: gpt-5.4-mini na API da OpenAI | as mesmas chamadas | as mesmas saídas | servidor da OpenAI (EUA) · **opcional**: só se o estudante escolher, para quem não tem GPU ou tem pressa (2,4× mais rápido); avisado de que o texto vai para a OpenAI | 65,7 s, 29 chamadas, 35.141 / 6.311 tokens, sem GPU | US$ 0,051 a 0,055 por deck × 4 = US$ 0,20 a 0,22 → **R$ 1,10 a 1,19/mês** | tempo e tokens **medidos** (sem2); preço US$ 0,75 / 4,50 por milhão de tokens, [OpenAI, gpt-5.4-mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) (29/11/2026); US$ 0,051 é o custo registrado no sem2, US$ 0,055 é a conta pelo preço de tabela; câmbio R$ 5,40 **estimado**, [IstoÉ Dinheiro, 30/10/2026](https://istoedinheiro.com.br/dolar-hoje-30-10-2026-ptax) |
| validador e compilador (Lark LALR + regras A0xx/D0xx em Python, PptxGenJS em Node) | texto em SlideDSL Alto | PPTX editável + prévia, ou erro com linha e coluna | notebook · determinístico e leve (61 MB), mesma resposta para o mesmo texto | dentro dos 160 s; pico de 61 MB de RAM no SlideDSL | 0 | RAM **medida** (sem2); licenças abertas |
| Google Slides (opcional, botão) | PPTX + login Google do estudante | link de uma apresentação nova no Drive dele | servidor do Google | 1 envio por deck | 0 dentro da cota (600 escritas por minuto por projeto, 60 por usuário) | [Google Slides API, usage limits](https://developers.google.com/workspace/slides/api/limits) (29/11/2026): uso padrão sem custo; a página avisa cobrança futura acima da cota |

## § 3 · a arquitetura: onde roda cada peça e para onde vão os dados

diagrama com as caixas de onde cada peça roda: [`code/slidedsl/arquitetura.md`](../../../code/slidedsl/arquitetura.md).
caminho padrão: tudo roda no notebook do estudante. só saem dados se ele escolher a API ou o botão do Google Slides.

| dado pessoal | de quem é | onde fica | quem vê | por quanto tempo | quando é apagado |
| --- | --- | --- | --- | --- | --- |
| pedido em texto | estudante | memória do SlideDSL e `outputs/generation_jobs/<id>/` no notebook | o estudante | até ele excluir a geração; **não há prazo automático** | quando ele clica em excluir a geração (`server.py:640`) |
| anotações enviadas (texto inteiro, pode citar colegas, notas, dados do projeto) | estudante e quem estiver citado | `outputs/references/<id>/index.json` no notebook, com todos os trechos | o estudante | até ele excluir o documento; **não há prazo automático** | quando ele exclui o documento (`documents.py:450`) |
| cópia dos trechos nos registros de chamadas (`chamadas.jsonl`: prompt e resposta inteiros de cada chamada) | estudante | `outputs/generation_jobs/<id>/` no notebook | o estudante | junto com a geração | junto com a geração |
| deck gerado (PPTX, prévia, roteiro) | estudante | `outputs/generation_jobs/<id>/` no notebook | o estudante e quem ele escolher | até ele excluir | quando ele exclui a geração |
| **sai do notebook, só se ele escolher a API:** pedido e trechos das anotações | estudante | servidor da OpenAI (EUA) | a OpenAI | até 30 dias nos registros de abuso; não é usado para treino | pela OpenAI, após até 30 dias · fonte: [OpenAI, data controls](https://developers.openai.com/api/docs/guides/your-data) (29/11/2026) |
| **sai do notebook, só se ele clicar no Google Slides:** o deck | estudante | Google Drive do próprio estudante | o estudante e o Google | até ele apagar no Drive | quando ele apaga no Drive |
| token do login Google | estudante | `config/google_token.json` no notebook; acesso só aos arquivos criados pelo app (escopo `drive.file`) | o SlideDSL no notebook | até sair da conta | quando ele sai da conta ou o token é recusado (`google_slides.py:206`) |

**o mínimo que a ideia precisa guardar:** para funcionar, só o deck. hoje o SlideDSL guarda mais: as anotações em trechos, uma segunda cópia do texto nos registros de chamadas (`chamadas.jsonl`) e o pedido, tudo sem prazo automático. **escolha consciente:** fica como está, porque tudo fica no notebook do próprio estudante, ninguém mais vê, e ele apaga quando quiser pelo botão de excluir. os registros completos também são a evidência de custo e de erro usada no TCC. o que sai do notebook só sai se ele escolher (API ou Google Slides), e a tabela diz para onde vai e por quanto tempo.

## § 4 · o que mudou na ideia, sem IA

_(passo 4: escrito pelo estudante, sem IA)_

## § 5 · auditoria cega

_(passo 5: roda numa conversa nova; a resposta abaixo da tabela é do estudante, sem IA)_
