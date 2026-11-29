# SlideDSL × AutoPresent no SlidesBench — 29/11/2026

Fontes e versões: [refs/COMPARACAO_AUTOPRESENT_FONTES.md](../refs/COMPARACAO_AUTOPRESENT_FONTES.md).
Scripts: [experiments/comparacao/autopresent/](../experiments/comparacao/autopresent/).
Dados: `outputs/comparacao_autopresent/20261129/`, local e fora do git. Lá ficam as métricas por caso, os logs, `resumo.json` e as folhas de contato.

## O que foi rodado

- **Conjunto:** SlidesBench, teste completo. São 10 decks, 195 slides e 1 tarefa por slide.
- **Modos:** dois modos de instrução do benchmark.
  - `high_level`: pedido curto.
  - `no_image`: descrição detalhada do slide, sem imagem.

**AutoPresent**
- Modelo: Llama-3.1-8B-Instruct com os adaptadores LoRA dos autores, um por modo, em 4 bits (NF4) numa RTX 3060 12 GB.
- Prompt e amostragem: os mesmos do `generate.py` do repositório. Temperatura 0,6, top_p 0,9, até 2048 tokens, 1 amostra por caso.
- Execução do código gerado: com `SlidesLib` do repositório. A busca e a geração de imagem foram trocadas por uma imagem cinza.

**SlideDSL** (fluxo do PC)
- Modelo: Qwen3-4B-Instruct-2507 no Ollama.
- Parâmetros: `--slides 1 --buscador nenhum --sem-fatos --seed 11`, 1 amostra por caso.
- Duas variantes:
  - **padrao:** o CLI sem mudança.
  - **unico:** adaptação mínima para um slide, em tempo de execução, sem mudar o repositório ([slidedsl_slide_unico.py](../experiments/comparacao/autopresent/slidedsl_slide_unico.py)). Sem ela, todo deck de 1 slide vira capa: a regra do prompt, o `fix_outline` e o próprio modelo empurram para isso. Com ela, a capa só é permitida quando a instrução pede abertura. Isso é decidido por uma expressão regular fixa, que liberou 3 de 195 casos no `high_level` e nenhum no `no_image`.

## Métricas

Todas são calculadas sobre o slide renderizado: LibreOffice gera o PDF e o PyMuPDF lê as linhas de texto. A regra é a mesma para os dois sistemas. Não usam API nem referência.

| Métrica | Critério |
|---|---|
| gerou | Existe PPTX que abre. |
| texto fora | Alguma linha passa da borda em mais de 2%. |
| colisão | Duas linhas se sobrepõem em mais de 20% da menor. |
| fonte pequena | Corpo abaixo de 12 pt, normalizado para um slide de 10". |
| vazio | Nenhum texto visível. |
| repetição | 2 ou mais linhas longas repetidas e pelo menos 25% das linhas longas. |
| **limpo** | Gerou, sem texto fora, sem colisão, não vazio e sem repetição. |

Número de página sozinho ("1/1") não entra em nenhuma métrica. Na primeira passada ele entrava e marcava 95% dos slides do SlideDSL como fonte pequena. Depois da correção, os 6 conjuntos foram recalculados.

## Resultados (195 casos por coluna)

| | AP high_level | AP no_image | SDL unico high_level | SDL unico no_image | SDL padrao high_level | SDL padrao no_image |
|---|---|---|---|---|---|---|
| gerou | 84,6% | 90,8% | 98,5% | 94,4% | 99,5% | 100% |
| texto fora (dos gerados) | 2,4% | 7,9% | 0% | 0% | 0% | 0% |
| colisão (dos gerados) | 3,6% | 11,9% | 0,5% | 0,5% | 0% | 2,6% |
| fonte pequena (dos gerados) | 0% | 1,7% | 1,6% | 2,2% | 0% | 0% |
| vazio (dos gerados) | 1,2% | 1,1% | 0% | 0% | 0% | 0% |
| repetição (dos gerados) | 1,8% | 0% | 0% | 0% | 0% | 0% |
| **limpo (do total)** | **77,4%** | **74,4%** | **97,9%** | **93,8%** | 99,5% | 97,4% |
| palavras visíveis (mediana) | 29 | 26 | 50,5 | 52 | 18 | 17 |
| com imagem | 38,2% | 46,9% | 0% | 0% | 0% | 0% |
| tempo por slide (mediana) | 33,2 s | 32,4 s | 16,0 s | 23,4 s | 12,0 s | 14,2 s |
| tempo total | 192 min | 137 min | 54 min | 85 min | 41 min | 49 min |
| chamadas ao modelo por slide | 1 | 1 | 4 (mediana) | 5 (mediana) | 4 | 5 |
| tokens de saída (mediana) | 271 | 282 | 1.032 | 1.098 | 710 | 861 |

**Teste pareado no "limpo"** (McNemar exato, mesmo caso nos dois sistemas):

| Comparação | Só o SlideDSL limpo | Só o AutoPresent limpo | p |
|---|---|---|---|
| AP × SDL unico, high_level | 41 casos | 1 caso | 2,0e-11 |
| AP × SDL unico, no_image | 46 casos | 8 casos | 1,4e-7 |

Contra a variante padrao: 44–1 e 47–2 casos, p ≤ 3e-12.

**Onde cada um falha:**
- **AutoPresent:** as falhas de geração são código que não executa. No `high_level` foram 29 SyntaxError e 1 erro sem mensagem. No `no_image` foram 17 SyntaxError e 1 TypeError. Muitas saídas entram em laço de repetição até o limite de 2048 tokens e terminam cortadas no meio de uma string. Isso aconteceu em 22 casos no `high_level` e 4 no `no_image`.
- **SlideDSL unico:** 3 casos no `high_level` e 11 no `no_image` terminaram inválidos. O compilador recusou o slide por texto acima do limite (A005) ou por bloco passando do limite inferior (A010, com A030/D0xx). A falha é recusa, não arquivo quebrado.
- **SlideDSL padrao:** 194 de 195 slides viraram capa, ou seja, título e subtítulo, com mediana de 18 palavras. Por isso a taxa "limpo" alta dessa variante não significa que o pedido foi atendido. Ela mostra só que o CLI sem mudança não serve para tarefas de slide único.

## Juiz sem referência do SlidesBench (GPT-4o)

Rodado com [juiz_sem_referencia.py](../experiments/comparacao/autopresent/juiz_sem_referencia.py), que reproduz `evaluate/reference_free_eval.py`. São iguais ao original:
- o texto da instrução e os 4 critérios, com nota de 0 a 5;
- `gpt-4o` com temperatura 0 e até 100 tokens;
- a imagem em JPEG q95;
- os textos das caixas do PPTX, que só entram no critério de texto;
- a nota 0 quando a resposta não começa com número.

A imagem é a mesma para os dois sistemas: LibreOffice, 960 px de largura. Resultados por caso em `juiz_*.jsonl` e `resumo_juiz.json`; agregação em [agregar_juiz.py](../experiments/comparacao/autopresent/agregar_juiz.py).

| Média entre os gerados | AP high_level | SDL unico high_level | AP no_image | SDL unico no_image |
|---|---|---|---|---|
| texto | 2,54 | 3,21 | 2,49 | 3,15 |
| imagem | 1,31 | 0,91 | 1,50 | 1,04 |
| layout | 3,25 | 4,91 | 3,01 | 4,77 |
| cor | 3,63 | 4,44 | 3,32 | 4,25 |
| **total (0–20)** | **10,73** | **13,46** | **10,32** | **13,21** |
| total sem imagem (0–15) | 9,42 | 12,55 | 8,82 | 12,16 |
| total com falha = 0, 195 casos | 9,08 | 13,26 | 9,37 | 12,46 |

**Teste pareado** (Wilcoxon, total com falha = 0):

| Modo | SDL maior | AP maior | p |
|---|---|---|---|
| high_level | 166 casos | 13 casos | 6e-25 |
| no_image | 151 casos | 28 casos | 4e-17 |

- **Sem o critério de imagem:** 172–10 e 158–24.
- **Só casos em que os dois geraram:** 163 casos no high_level, 13,50 × 10,75; 168 no no_image, 13,21 × 10,39. p < 1e-19 nos dois.

**Cuidados na leitura:**
- **Critério de imagem:** não serve para separar os sistemas. Sem imagem no slide, o juiz às vezes dá nota e às vezes responde "The slide does not contain any images…" sem número, e o script oficial conta isso como 0. Isso aconteceu em 47 a 56 slides por conjunto. O marcador cinza do AutoPresent leva nota baixa. Por isso, a comparação mais limpa é o total sem esse critério.
- **Juiz:** um modelo só, que julga cada slide isolado e não confere se o slide atende à instrução. Também viu texto em português nos slides do SlideDSL e em inglês nos do AutoPresent.
- **Custo e execução:** 2,65 milhões de tokens de entrada e 69 mil de saída, cerca de US$ 7,44, em 29/11/2026. A primeira passada parou em 3 conjuntos por limite de taxa (429) e foi retomada caso a caso, com novas tentativas no cliente. Nenhum caso foi julgado duas vezes.

## Juiz de fidelidade ao pedido (GPT-4o) — protocolo escrito antes de rodar, 29/11/2026

O juiz oficial avalia o slide sozinho e não diz se o slide faz o que a instrução pediu. Este juiz complementar recebe a instrução do SlidesBench do modo correspondente e a mesma imagem do juiz oficial (`juiz.jpg`). Ele dá duas notas inteiras de 0 a 5:
- **conteúdo:** o slide tem o título e as informações pedidas, com o mesmo sentido;
- **elementos visuais:** o slide tem as imagens, gráficos, disposição e cores pedidos.

Regras fixadas antes de rodar:
- **Configuração:** `gpt-4o`, temperatura 0, saída JSON, 1 chamada por slide gerado. O juiz não sabe qual sistema gerou o slide.
- **Idioma:** o slide pode estar em português e a instrução em inglês. Uma tradução fiel conta como atendida e o idioma não é penalizado.
- **Imagens:** foram desligadas nos dois sistemas. Um retângulo cinza na posição de uma imagem pedida conta como a imagem presente. Isso favorece o AutoPresent, que insere o marcador; o SlideDSL não insere imagem.
- **Análise:** média entre os gerados e média com falha de geração = 0. Wilcoxon pareado por caso em cada nota, nos dois modos.
- **Hipótese:** o SlideDSL não fica abaixo do AutoPresent em conteúdo e fica abaixo em elementos visuais, porque não insere imagens e não segue posições.
- **Sem segunda rodada:** o prompt não será ajustado depois de ver os resultados. Uma resposta inválida é repetida uma vez; se falhar de novo, o caso fica sem nota e entra na contagem.

Script: [juiz_fidelidade.py](../experiments/comparacao/autopresent/juiz_fidelidade.py).

### Resultado (rodado depois do protocolo acima, sem ajuste do prompt)

Nenhuma resposta inválida. Custo de cerca de US$ 2,32. Dados em `fidelidade_*.jsonl` e `resumo_fidelidade.json`.

| Média entre os gerados (0–5) | AP high_level | SDL unico high_level | AP no_image | SDL unico no_image |
|---|---|---|---|---|
| conteúdo | **3,89** | 2,90 | **3,71** | 1,53 |
| elementos visuais | 2,19 | 2,23 | **1,85** | 1,13 |
| conteúdo, falha = 0 | 3,29 | 2,85 | 3,36 | 1,45 |
| visuais, falha = 0 | 1,86 | 2,20 | 1,68 | 1,07 |

**Teste pareado** (Wilcoxon):

| Modo e nota | Falha = 0 | Só onde os dois geraram |
|---|---|---|
| high_level, conteúdo | AP maior em 103 casos, SDL em 57 (p = 0,006) | 3,91 × 2,88 (p = 3e-10) |
| high_level, visual | SDL maior em 103, AP em 64 (p = 0,013) | 2,19 × 2,18 (p = 0,70) |
| no_image, conteúdo | AP maior em 149, SDL em 26 (p = 4e-22) | 3,68 × 1,54 (p = 1e-22) |
| no_image, visual | AP maior em 106, SDL em 46 (p = 2e-7) | 1,83 × 1,12 (p = 5e-9) |

**Hipótese:** refutada na parte de conteúdo. O SlideDSL fica abaixo do AutoPresent em conteúdo nos dois modos. Em elementos visuais, empata no high_level e fica abaixo no no_image.

**Causa, pelas justificativas do juiz:** o SlideDSL troca o título pedido, resume ou reescreve os tópicos e completa o slide com conteúdo próprio. Isso pesa mais no no_image, que dita os textos literais. O juiz também mistura aspectos visuais na nota de conteúdo, como cores e imagens ausentes, o que pesa contra o SlideDSL.

**Consequência:** o compilador garante a integridade, mas não a fidelidade. Uma melhoria possível é um modo "literal" que preserve título e textos dados na instrução, como o app já faz com o documento.

## O que a inspeção visual mostra

Folhas de contato com os mesmos 12 casos sorteados (semente 20261128) estão em `outputs/.../contato_*.png`.

- **AutoPresent:** monta quase sempre texto corrido em caixas soltas, com fundo branco e sem hierarquia visual. Coloca imagem quando o código pede, que aqui é o placeholder cinza.
- **SlideDSL unico:** monta quase sempre título com cartões. Foram 154 e 152 slides do tipo `topicos`. O resultado é consistente e legível, mas pouco variado. Como o SlidesBench descreve slides com fotos, isso conta contra o SlideDSL nesse benchmark.

## Limitações (declarar no artigo)

1. **Modelo do AutoPresent:** rodou em 4 bits, enquanto o artigo usa bf16. Pode haver perda de qualidade.
2. **Modelos diferentes:** Llama 8B ajustado contra Qwen3 4B sem ajuste. A comparação é entre sistemas, não entre modelos.
3. **Métricas oficiais:** a avaliação com referência não foi feita, porque os PPTX de referência estão no SlideShare com login. A avaliação sem referência foi feita com o juiz GPT-4o (seção acima).
   - As métricas próprias medem a integridade do slide. O juiz mede a qualidade visual do slide isolado. Nenhuma das duas mede a fidelidade ao pedido.
   - A fidelidade de conteúdo não foi medida.
4. **Idioma:** o SlideDSL responde em português e o benchmark é em inglês. Por isso só foram usadas métricas que não dependem do idioma. Foi encontrado ao menos um erro de português ("Aprezar" no lugar de "Apreciar").
5. **Imagens:** busca e geração de imagem foram desligadas nos dois sistemas. O AutoPresent recebeu um placeholder (58 casos no total). O SlideDSL rodou sem buscador. O modo com imagens do benchmark não foi rodado.
6. **Amostras e métricas:** 1 amostra por caso. As métricas são heurísticas sobre a renderização do LibreOffice, e o PowerPoint pode renderizar diferente.
7. **Adaptação do SlideDSL:** a variante `unico` é uma adaptação do SlideDSL ao formato de tarefa, feita em tempo de execução. A variante `padrao` mostra o comportamento sem ela.
