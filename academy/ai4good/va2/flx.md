# flx · fluxograma e arquitetura do SlideDSL

> folha do artefato [3] "fluxograma e arquitetura" (código `flx`).
> diagrama: [`code/slidedsl/arquitetura.md`](../../../code/slidedsl/arquitetura.md).
> o caminho desenhado é o do artigo e do código de hoje: o "fluxo completo" da seção SlideDSL de
> `academy/papers/artigo-overleaf/samplepaper.tex` e da § 4.2 de
> `code/slidedsl/docs/artigo/ARTIGO_CIENTIFICO_SLIDEDSL.md`, no notebook, pelo painel "Criar com pesquisa".
> a versão para celular (§ "Versão móvel" do artigo) é outro caminho e fica fora desta folha.
> não há `brw.md` nem `tec.md` nesta pasta: a ideia e as medidas vêm de `sem2_slidedsl.md` (01/11/2026),
> `sem3_slidedsl.md` (18/11/2026) e do estudo E11 do artigo (12/10/2026).

## § 0 · a minha ideia e o que eu medi

**ideia.** um estudante precisa apresentar um trabalho. ele escreve um pedido em texto
("seminário em 6 slides sobre o meu projeto") e, se quiser, anexa as próprias anotações
(Markdown, PDF, DOCX). o SlideDSL pesquisa na web pelo SearXNG e/ou lê os documentos dele, extrai
fatos com trecho literal conferido, um modelo pequeno escreve o conteúdo de cada slide na SlideDSL
Alto, uma gramática (GLC, analisador LALR) e as regras do compilador conferem o texto, e o compilador
calcula posição, fonte e cor. o estudante recebe um PowerPoint editável, com as fontes nas notas,
que pode corrigir no editor ou mandar para o Google Drive como apresentação do Google.

**o que eu medi** (máquina: Windows 10, i5-10400, 16 GB RAM, RTX 3060 12 GB):

| condição | tempo por deck | chamadas | tokens entrada / saída | máquina | custo | fonte |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3 4B local, **com pesquisa na web** (6 decks, 6 slides) | 174,7 a 265,7 s | 24 a 32 | não registrado no E11 | GPU local | sem cobrança por token | medido · E11, 12/10/2026, tabela 16 do artigo longo |
| Qwen3 4B local, com anotações e sem web (demo) | 160 s | 44 | 70.154 / 10.901 | pico 61 MB RAM no SlideDSL, 4.639 MB VRAM | sem cobrança por token | medido · sem2, 01/11/2026 |
| gpt-4.1-mini pela API (4 temas, média) | 20,7 s | 9,25 | saída média 1.793 | sem GPU | US$ 0,0071 por deck | medido · sem2, 01/11/2026 |
| gpt-5.4-mini pela API, mesma demo | 65,7 s | 29 | 35.141 / 6.311 | sem GPU | US$ 0,051 | medido · sem2, 01/11/2026 |

- **falha medida:** com o artigo do TCC inteiro (138 mil caracteres), 298 s e 52 chamadas sem
  nenhum PowerPoint (erro A010: o tamanho do texto só é conferido no fim).
- **sem a GLC de alto nível:** geração direta da DSL de baixo nível, 0 de 5 programas válidos.

## § 1 · o fluxograma

caminho: o estudante abre o editor no notebook, escreve o pedido no painel "Criar com pesquisa"
(a pesquisa vem ligada por padrão com o modelo local, `editor/src/CriarPanel.tsx:128`) e recebe o PowerPoint.

| nº | passo | IA, regra ou pessoa | por que IA, e não uma regra (sem IA) |
| --- | --- | --- | --- |
| 1 | estudante escreve o pedido no editor e, se quiser, anexa documentos | pessoa | |
| 2 | gerar de 3 a 5 consultas de busca e a lista de termos centrais do assunto | IA | o pedido pode ser sobre qualquer assunto; uma regra que só copia as palavras do pedido não sabe quais termos o assunto exige nem como dividir o tema em buscas diferentes. |
| 3 | buscar no SearXNG local, baixar as páginas (só HTTPS, sem endereço privado) e escolher trechos por termos e números; documentos anexados são cortados em trechos | regra | |
| 4 | extrair fichas de fatos de cada trecho (afirmação, tipo, valor, trecho literal) | IA | uma regra que pega toda frase com número não sabe a que o número se refere: aceitaria "08–12/10/2026" e "Qwen3 4B" como resultados. separar o valor medido da data e do nome de modelo exige entender a frase. |
| 5 | conferir cada ficha (`verify_fact`): trecho literal ≥ 85% na página, número no texto, termo central, no máximo 5 por fonte; senão, rejeita com motivo | regra | |
| 6 | listar os tópicos que o pedido exige (só pedidos com 15 palavras ou mais); seções `##` de documento anexado entram como tópicos por regra | IA | um pedido detalhado pede coisas com palavras soltas no meio da frase ("compare latência e custo de transações"); uma lista de palavras não sabe o que é tópico e o que é instrução de forma, como "conclusão" ou "exemplos". |
| 7 | montar o roteiro: para cada slide, tipo, mensagem, fatos e tópicos (JSON Schema só com IDs de fatos reais) | IA | a regra "tem número, slide de números; tem data, linha do tempo; senão, tópicos" acerta os casos fáceis, mas erra numa seção que compara duas coisas sem número, como "IA sozinha × SlideDSL". perceber que o texto opõe dois lados, e qual mensagem os fatos sustentam, não cabe numa lista de palavras. |
| 8 | escrever cada slide na SlideDSL Alto (título, itens, notas), uma chamada por slide | IA | um molde fixo só copiaria os fatos. o slide precisa de título que afirme algo e de itens curtos que resumam o trecho, e o assunto muda a cada pedido: não há uma página de casos que cubra todas as frases. |
| 9 | validar: regras A0xx, layout (A010) e cobertura (A016); erro volta ao 8 com o campo exato | regra | |
| 10 | escolher o melhor de N candidatos pela pontuação de concretude | regra | |
| 11 | conferir se cada frase com número ou nome é sustentada pelos fatos citados (A014); não sustentada volta ao 8 | IA | a regra "o número da frase aparece no fato" deixa passar troca de sujeito com o mesmo número: "a plataforma cresceu 30%" virou "o ecossistema cresceu 30%". pegar isso exige comparar o sentido das frases. |
| 12 | compilar: layouts determinísticos → SlideDSL 1.1 → LALR → IR → regras de design D001–D010 → PPTX e prévia | regra | |
| 13 | estudante abre no editor, lê as "frases a revisar", corrige e decide | pessoa | |
| 14 | estudante recebe o PowerPoint editável (ou, se clicar no botão, o link de uma apresentação nova no próprio Google Drive) | pessoa | |

## § 2 · as peças: o que entra, o que sai, onde roda e quanto custa

**escala declarada:** só eu, 4 apresentações por mês (os meus seminários). preços e páginas consultados em 29/11/2026.
câmbio usado: R$ 5,40 por dólar, **estimado** (cotação das 9h10 de 30/10/2026, não é PTAX; [IstoÉ Dinheiro](https://istoedinheiro.com.br/dolar-hoje-30-10-2026-ptax)).

| peça | entra | sai | onde roda, e por quê | tempo e máquina por uso | R$ por mês na escala | medido ou estimado · fonte e data |
| --- | --- | --- | --- | --- | --- | --- |
| editor (React no navegador + servidor local FastAPI) | pedido, documentos, cliques | deck na tela, frases a revisar, PPTX | notebook · o pedido e os documentos não precisam sair da máquina para aparecer na tela | não medido separado (está dentro do tempo por deck) | 0 | **estimado** · software próprio, sem cobrança |
| **modelo de linguagem: Qwen3 4B no Ollama** (passos 2, 4, 6, 7, 8, 11) | um pedido, um trecho ou um slide por chamada | consultas, fatos, tópicos, roteiro, slide, veredito | **padrão**: notebook, GPU · o texto do estudante não sai da máquina, não precisa de chave, e o custo por uso é zero (objetivo do TCC: rodar num computador comum) | com pesquisa: 174,7 a 265,7 s e 24 a 32 chamadas; com anotações: 160 s, 44 chamadas, 4.639 MB de VRAM | sem cobrança por token. energia não medida; teto só da GPU: 170 W × 266 s ≈ 12,6 Wh por deck ≈ 0,05 kWh/mês; o resto do computador não entra nessa conta | tempos e VRAM **medidos** (E11 e sem2); potência **estimada** pela ficha da placa, [NVIDIA RTX 3060](https://www.nvidia.com/en-us/geforce/graphics-cards/30-series/rtx-3060-3060ti/); tarifa em R$/kWh não encontrada em fonte oficial, por isso não converto a energia em reais |
| alternativa: **gpt-4.1-mini** pela API da OpenAI (o modelo que o editor usa quando o estudante escolhe a API, `server.py:160`) | as mesmas chamadas | as mesmas saídas | servidor da OpenAI (EUA) · **opcional**: para quem não tem GPU ou tem pressa; o estudante precisa ter chave e é avisado de que o texto vai para a OpenAI | 20,7 s, 9,25 chamadas por deck (média de 4 temas) | US$ 0,0071 × 4 = US$ 0,028 → **R$ 0,15/mês** | tempo e custo **medidos** (sem2, 01/11/2026, sem pesquisa); preço US$ 0,40 / 1,60 por milhão de tokens, [OpenAI, gpt-4.1-mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini); câmbio **estimado** |
| SearXNG (metabuscador local em Docker) + download das páginas | consultas | resultados, texto das páginas | notebook · não exige chave nem cadastro e não cobra; o download bloqueia endereço privado | dentro do tempo por deck com pesquisa | 0 | **estimado** · código aberto, sem cobrança; tempo não medido separado |
| buscadores de fora (os que o SearXNG consulta, como Google, Bing, DuckDuckGo, Wikipedia) | as consultas | links e resumos | servidores de cada buscador · é de onde vem o conhecimento que o modelo pequeno não tem | — | 0 | **estimado** · acesso público, sem conta |
| leitor de documentos e verificador de fatos (Python) | arquivo anexado, fichas | trechos, fatos aceitos ou rejeitados | notebook · código fixo e leve | dentro do tempo por deck | 0 | **estimado** · código próprio |
| validador e compilador (Lark LALR + regras A0xx/D0xx em Python, PptxGenJS em Node) | texto em SlideDSL Alto | PPTX editável + prévia, ou erro com linha e coluna | notebook · determinístico: o mesmo texto recebe sempre a mesma resposta | pico de 61 MB de RAM no SlideDSL | 0 | RAM **medida** (sem2) |
| envio ao Google (opcional, botão): **Google Drive API** (`google_slides.py:32`) | PPTX + login Google do estudante | apresentação do Google nova no Drive dele | servidor do Google · só se o estudante quiser editar no Google Slides | 1 envio por deck | 0 | **estimado** · não encontrei página oficial de preço da Drive API; o "0" é estimado |

## § 3 · a arquitetura: onde roda cada peça e para onde vão os dados

diagrama com as caixas de onde cada peça roda: [`code/slidedsl/arquitetura.md`](../../../code/slidedsl/arquitetura.md).
o que sai do notebook no caminho padrão: as **consultas de busca** (passo 2), que vão aos buscadores pelo SearXNG,
e os pedidos de download das páginas. o texto dos documentos anexados não sai. o resto só sai se o estudante escolher.

| dado pessoal | de quem é | onde fica | quem vê | por quanto tempo | quando é apagado |
| --- | --- | --- | --- | --- | --- |
| pedido em texto | estudante | memória do SlideDSL e pasta do trabalho em `outputs/` no notebook | o estudante | até ele excluir o trabalho; **não há prazo automático** | quando ele exclui o trabalho no editor (`server.py:639`) |
| **sai do notebook:** consultas de busca geradas a partir do pedido | estudante | passam pelo SearXNG e vão aos buscadores de fora; cópia no `dossie.json` no notebook | o estudante e os buscadores consultados (Google, Bing etc.), que recebem a consulta sem o nome do estudante, mas com o IP da rede dele | nos buscadores, pela política de cada um (não controlo); no notebook, até excluir o trabalho | no notebook, junto com o trabalho |
| documentos anexados (texto inteiro, pode citar colegas, notas, dados do projeto) | estudante e quem estiver citado | `outputs/references/<id>/index.json` no notebook, com todos os trechos | o estudante | até ele excluir o documento; **não há prazo automático** | quando ele exclui o documento (`documents.py:451`); **os trechos já usados continuam nos trabalhos** até ele excluir também os trabalhos (o próprio editor avisa) |
| cópia dos trechos nos registros de chamadas (`chamadas.jsonl`: prompt e resposta de cada chamada de IA) | estudante | pasta do trabalho em `outputs/` no notebook | o estudante | junto com o trabalho | junto com o trabalho |
| deck gerado (PPTX, prévia, roteiro) | estudante | pasta do trabalho em `outputs/` no notebook | o estudante e quem ele escolher | até ele excluir | quando ele exclui o trabalho |
| **sai do notebook, só se ele escolher a API:** pedido, trechos e fatos | estudante | servidor da OpenAI (EUA) | a OpenAI | até 30 dias nos registros de abuso; não é usado para treino; o código manda `store: false` | pela OpenAI, após até 30 dias · [OpenAI, data controls](https://developers.openai.com/api/docs/guides/your-data) |
| **sai do notebook, só se ele ligar imagens:** termos de busca de imagem (Openverse, Wikimedia) ou a descrição para imagem por IA (OpenAI) | estudante | servidores desses serviços | esses serviços | pela política de cada um | não controlo; desligado por padrão (`CriarPanel.tsx:132`) |
| **sai do notebook, só se ele clicar no Google:** o deck | estudante | Google Drive do próprio estudante | o estudante e o Google | até ele apagar no Drive | quando ele apaga no Drive |
| token do login Google | estudante | `config/google_token.json` no notebook; acesso só aos arquivos criados pelo app (escopo `drive.file`) | o SlideDSL no notebook | até sair da conta | quando ele sai da conta ou o token é recusado (`google_slides.py:206`) |

**atenção, sincronização:** se a pasta do SlideDSL estiver dentro do OneDrive (como está no meu computador),
`outputs/` e `config/google_token.json` são copiados para a nuvem da Microsoft. nesse caso, a Microsoft
também guarda esses dados até eu apagar. o git ignora essas pastas (`.gitignore`), mas o OneDrive não.

**o mínimo que a ideia precisa guardar:** para funcionar, só o deck. hoje o SlideDSL guarda mais: o pedido,
os documentos em trechos e uma segunda cópia do texto nos registros de chamadas, tudo sem prazo automático.
**escolha consciente:** fica como está, porque fica no notebook do próprio estudante e ele apaga quando quiser
pelo botão de excluir; os registros completos são também a evidência de custo e de erro usada no TCC.
quem guarda o projeto numa pasta sincronizada deve saber que a cópia vai para a nuvem.

## § 4 · o que mudou na ideia, sem IA

_(passo 4: escrito pelo estudante, sem IA)_

## § 5 · auditoria cega

auditoria 1 (29/11/2026, sobre a versão do commit cb3a0e5), rodada por um agente separado, sem acesso à conversa em que a folha foi feita. tabela colada sem edição.

| item | passa ou não passa | trecho que prova | o que encontrei (links abertos, regras tentadas) |
| --- | --- | --- | --- |
| 1. fluxograma IA / regra / pessoa | **não passa** | "1 · estudante escreve o pedido [...] pessoa" … "12 · estudante abre no editor, lê as 'frases a revisar' [...] pessoa" … "13 · estudante recebe o PowerPoint editável". O diagrama mermaid está em `code/slidedsl/arquitetura.md`, versionado no commit cb3a0e5. | **O que está certo:** o fluxo começa no gesto da pessoa e termina no que ela recebe. Tem a conferência humana (passo 12) e um diagrama versionado no repositório. **Por que não passa:** consegui escrever uma regra para 3 dos 4 passos IA, usando os próprios exemplos da folha. **Passo 3:** cada frase ou item da seção vira um fato, com trecho literal = a própria frase. Uma regex de data (`\d{1,2}[–-]\d{1,2}/\d{2}/\d{4}`) e uma de nome de modelo (`[A-Za-z]+\d*\s\d+B`) descartam exatamente "08–12/10/2026" e "Qwen3 4B", os dois contraexemplos citados. Como o documento é do próprio estudante e o passo 4 já confere o trecho literal, a regra basta. **Passo 6:** "tem `×`, `vs`, `versus`, `contra` ou `comparação` no título ou no texto da seção → slide de comparação". O exemplo da folha, "IA sozinha × SlideDSL", traz o `×` literal. **Passo 10:** "toda palavra de conteúdo da frase com número precisa aparecer no fato citado". Isso pega "ecossistema", que não está no fato "a plataforma cresceu 30%". O próprio código já mede sobreposição de termos (`documents.py:443`, limiar 0,35). **Passo 7:** só a justificativa deste se sustenta (título que afirma algo e resumo de texto livre). **Outros defeitos:** a seta da API no diagrama sai só do passo 3 (C), mas a folha diz que a API substitui os passos 3, 6, 7 e 10. O dado `chamadas.jsonl` aparece ligado só ao passo 11 (K), embora seja escrito em toda chamada de IA. O cabeçalho da folha ainda diz "arquitetura.md (a criar no passo 1)". |
| 2. peças: entra, sai, onde roda, custo | **não passa** | "**escala declarada:** só eu, 4 apresentações por mês"; "preço US$ 0,75 / 4,50 por milhão de tokens [...] (29/11/2026)"; "tempo, tokens e VRAM **medidos** (sem2, 01/11/2026)" | **Links abertos e conferidos:** **OpenAI gpt-5.4-mini:** a página dá US$ 0,75 de entrada e US$ 4,5 de saída. Bate. A conta 35.141×0,75 + 6.311×4,5 por milhão dá US$ 0,0548, e vezes 4 dá US$ 0,219. Bate. **NVIDIA RTX 3060:** 170 W. Bate, e 170 W × 160 s = 7,56 Wh. Bate. **IstoÉ Dinheiro, 30/10:** R$ 5,400, mas é a cotação das 9h10, e não PTAX nem fechamento, apesar do endereço do link. O valor tem um mês na data da consulta. Aceitável, porque está marcado como estimado. **Falhas:** (a) a tarifa de "até R$ 1/kWh" é estimada sem link nem data ("tarifa oficial não encontrada"), e o custo mensal da peça padrão depende só dela. A energia conta só a GPU; a NVIDIA pede fonte de 550 W para o sistema. (b) **Google Slides:** a folha diz "a página avisa cobrança futura acima da cota". A página diz o contrário: "All use of the Google Slides API is available at no additional cost". Passar da cota não gera cobrança. O faturamento do Scaled Tier vale só para os servidores MCP de Gmail, Calendar e Drive. Pior: o código não usa a Slides API. Ele envia pela Drive API (`google_slides.py:33`, `upload/drive/v3/files`), então a cota e a página citadas são da API errada. Essa linha também não diz se é medida ou estimada. (c) **Leitor:** "estimado (não medido separado)", sem link nem data, e sem tempo próprio ("dentro dos 160 s"). (d) **Editor:** o tempo e a máquina estão como "—", e não há marca de medido ou estimado. (e) **Modelo da API:** o custo é do gpt-5.4-mini, mas o modelo padrão da API no código é o gpt-4.1-mini (`server.py:160`, `editor/src/CriarPanel.tsx:110`). Quem escolhe a API no editor não roda o modelo que foi custeado. |
| 3. dados e privacidade (§ 5 vazio) | **não passa** | "caminho padrão: tudo roda no notebook do estudante. só saem dados se ele escolher a API ou o botão do Google Slides"; tabela de 7 linhas (pedido, anotações, `chamadas.jsonl`, deck, OpenAI, Drive, token) | **§ 5:** está vazio, como esperado, porque esta auditoria é a que vai preenchê-lo. Por isso não há veredito colado nem resposta item por item, e o item não pode passar por inteiro. Avaliei o resto. **O que está certo:** as caixas do diagrama mostram onde cada peça roda. Cada linha da tabela tem onde fica, quem vê, por quanto tempo e quando é apagado. Os links de código conferem: `server.py:639/640` exclui a geração; `documents.py:451` (a folha diz 450) exclui o documento; `google_slides.py:206` apaga o token. A OpenAI dá "retained for up to 30 days" e não usa os dados para treino. Bate, e o código manda `"store": False` (`models/openai_model.py:138`). **Dados que saem sem estar na tabela:** (a) **busca na web:** no editor ela vem ligada por padrão com o Ollama (`CriarPanel.tsx:128`, `pesquisar = provider !== "openai"`; e `buscador: "searxng"` em `server.py`). As buscas montadas a partir do pedido saem do notebook pelo SearXNG para os buscadores de fora. Isso desmente "tudo roda no notebook" no caminho padrão do produto; a demo sem web não é o padrão da tela. (b) **imagens:** a busca de imagens e a imagem por IA (`ai_images.py:63`, OpenAI images) mandam texto para fora e não aparecem na tabela. (c) **OneDrive:** o projeto está em `C:\Users\...\OneDrive\Área de Trabalho\...`, então `outputs/` e `config/google_token.json` podem ser sincronizados com a nuvem da Microsoft. "Ninguém mais vê" não está demonstrado. O git ignora essas pastas (`.gitignore:9` e `:18`), mas isso não resolve o OneDrive. (d) **cópias após excluir o documento:** a própria API avisa "Trechos já usados permanecem nos trabalhos" (`server.py`, perto da linha 633). A linha "anotações [...] apagado quando ele exclui o documento" não diz isso; só a linha do `chamadas.jsonl` cobre em parte. (e) **guardar o mínimo:** a folha admite guardar mais que o necessário, sem prazo automático, inclusive dados de colegas citados, que não consentiram. A justificativa é "fica no notebook", o que (a) e (c) enfraquecem. |

**armadilhas do raso**
- **Armadilha 2 (IA em tudo / IA sem justificativa):** cai em parte. Os passos 3, 6 e 10 justificam a IA com exemplos que a própria regra resolve (datas e nomes de modelo por regex, `×` por palavra-chave, sujeito trocado por sobreposição de termos).
- **Armadilha 3 (custo e medição):** cai em parte. A tarifa de energia é estimada sem link nem data. Linhas sem marca de medido ou estimado (Google e editor). A página do Google foi lida errado e é da API errada. O leitor está estimado sem fonte.
- **Armadilha 4 (dados pessoais):** cai em parte. "Tudo no notebook" é contradito pela busca web ligada por padrão, pelas imagens e pelo OneDrive. Ela guarda mais que o mínimo (anotações com terceiros, `chamadas.jsonl`) sem prazo automático.
- **Armadilha 5 (ideia que não mudou):** o § 4 está vazio. Não dá para julgar ainda, mas hoje nada registra uma mudança na ideia.
- **Armadilha 6 (auditoria cega):** o § 5 está vazio. Fica pendente até colar esta tabela e a resposta do estudante, item por item.
- **Armadilha 1 (começo, fim, diagrama solto):** não cai. Começa no gesto, termina no que a pessoa recebe, tem a conferência humana e o diagrama está versionado. Ressalva: as setas da API e do `chamadas.jsonl` estão incompletas.

**a minha resposta, item por item (sem IA):**

1. _(escrever)_
2. _(escrever)_
3. _(escrever)_
