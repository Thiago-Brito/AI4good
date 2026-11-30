# artigo · Thiago Barbosa · SlideDSL

> registro do artefato [artigo](../6-artigo.md): o esqueleto do artigo inteiro, marco a marco. o texto
> do artigo mora no Overleaf; aqui ficam o argumento, de onde veio cada parte, a auditoria e a sua
> resposta. veja o [excelente](excelente.md) e o [raso](raso.md).

## passo 0 · veículo e modelo

**o veículo alvo:** BRACIS (Brazilian Conference on Intelligent Systems), conferência, na lista de
veículos de excelência da disciplina (IA e agentes). anais pela Springer, série LNAI, no modelo LNCS,
o mesmo em que o artigo já está escrito. a edição de 2026 (Cuiabá, 19–22/10) já passou: submissão em
20/04/2026 ([chamada 2026](https://bracis.sbc.org.br/2026/?p=297)). o alvo é o BRACIS 2027 (Porto
Alegre, UFRGS e PUCRS), chamada ainda não publicada em 30/11/2026. a chamada de 2025 pedia inglês e no
máximo 15 páginas, contando tabelas, figuras, referências e apêndices; conferir na chamada de 2027.
pendências do formato: traduzir para inglês (fica para depois, decisão do autor em 30/11) e cortar de
32 para 15 páginas.

**o artigo base:** Marcelo Archanjo José e Fabio Gagliardi Cozman (2021). *mRAT-SQL+GAP: A Portuguese
Text-to-SQL Transformer*. BRACIS 2021, Intelligent Systems, LNCS vol. 13074, pp. 511–525. página:
[sol.sbc.org.br/…/19088](https://sol.sbc.org.br/index.php/bracis/article/view/19088) (bibtex copiado
de lá pelo autor em 30/11); versão aberta: [arXiv 2110.03546](https://arxiv.org/abs/2110.03546).
tipo: um sistema em que o modelo gera uma linguagem formal (SQL), avaliado por experimentos.
estrutura (versão do arXiv, 16 p. em carta, ~3.900 palavras de corpo): introdução com os trabalhos
relacionados dentro (3 p.), tarefas preliminares (3 p.), experimentos (2 p.), análise e discussão
(1 p.), conclusão (1,5 p.), referências (~4 p.). 11 figuras e tabelas.
candidatos descartados: *Towards Small Language Models for Text-to-SQL* (BRACIS 2025), sem acesso ao
PDF; o AutoPresent, que fica como competidor e não como molde, por ser do CVPR.

**por que é do mesmo tipo que o meu, nas minhas palavras:** [preencha]

**o modelo compila:** [preencha: link do Overleaf, só leitura]

## marco 1 · introdução

**o argumento, sem IA** (30/11/2026; tópicos propostos a partir das folhas e corrigidos pelo autor):

motivação, nas palavras do autor: "funcionar sem rede e reduzir o custo, sem depender de uma API
paga". correções do autor: "é comum usar" em vez de "exige serviço externo"; nada de "garantia";
o celular só é afirmado no tamanho do que foi medido.

1. **o problema e quem sofre:** é comum gerar apresentações com IA por uma API paga e conectada; em
   2025, 64 milhões de pessoas (39% de quem tem celular) ficaram sem pacote de dados ao menos uma
   vez em três meses (TIC Domicílios 2025, gráfico E; conferido pelo autor no PDF).
2. **o que se usa hoje e onde falha:** pedir à IA o programa da apresentação (python-pptx,
   AutoPresent); "executar o programa não garante que o texto caiba": 23/24 decks com texto além
   da caixa; 23–26% dos slides do AutoPresent com defeito no SlidesBench.
3. **a proposta e o óbvio abandonado:** o modelo escreve a intenção, o compilador calcula o layout e
   valida as regras; abandona-se deixar a IA desenhar o slide; "neste teste, não houve redução
   demonstrada nos tokens de saída nem no tempo".
4. **as contribuições:** (1) "validação automática de estrutura e layout pelo compilador" → E2
   (python-pptx, 24 pares) e E1 (AutoPresent, SlidesBench); (2) execução local no Android → bancada
   (limites na gramática, frases numeradas, LoRA) e três execuções sem rede em um telefone.

**de onde veio cada frase:** ¶1 ← linhas 45 e 47 da versão anterior + `tic2025`; ¶2 ←
`outputs/teste2/analise.json` e Tabela `tab:autopresent` (100 − 77,4 e 100 − 74,4); ¶3 ← linha 49
da versão anterior, resumo e discussão (linhas 62 e 446); ¶4 ← contribuições 4–6 da versão
anterior, juntadas. versão anterior preservada em `relatorio-completo.tex`.

## marco 2 · trabalhos relacionados

fonte: folha cmp (`C:/Users/brito/cmp-slidedsl-entrega.md`, § 3 catálogo e § 5 matriz; página em
claude.ai/artifact/GNxQoTMnTqGN5TPj1giutx). agrupamento aprovado pelo autor em 30/11/2026, com três
ajustes dele: "sem imagens na configuração avaliada"; conferir o alcance de cada trabalho do grupo 2
em vez de dizer que todos garantem só sintaxe; "sem redução demonstrada nos tokens de saída e no
tempo no E2" em vez de "sem redução de custo".

| abordagem | os artigos | a diferença | a concessão |
|:--|:--|:--|:--|
| gerar a apresentação de ponta a ponta | DOC2PPT, D2S, PPTAgent, AutoPresent, PPTC | o compilador calcula a geometria e recusa o que viola as regras; mais slides íntegros que o AutoPresent no SlidesBench | catálogo fechado de tipos; slides parecidos, sem imagens na configuração avaliada, menos fiéis ao conteúdo pedido; sem avaliação comparável ao PPTEval |
| restringir a saída do modelo | Geng (GCD), Outlines, XGrammar, SynCode, Tam | limites do compilador dentro da gramática; layout e design verificados antes de exportar | sem algoritmo novo de decodificação; a restrição não resolve o conteúdo; sem redução demonstrada em tokens de saída e tempo no E2 |
| modelos pequenos e celular (fora do cmp) | Lu, MELT, PalmBench, Tummalapalli, LoRA, Kim e Rush | aplicativo completo medido no aparelho; LoRA com dados filtrados pelo compilador | uma bancada e três execuções em um único telefone |

**a ficha de cada artigo:** as dos 10 estão no § 3 da folha cmp (o que propõe · no que é bom · onde
falha); alcance do grupo 2 conferido nas páginas oficiais.

**a tabela comparativa:** Tabela 1 do artigo = matriz do cmp (§ 5), só as linhas de artigos
(AutoPresent, PPTAgent, GCD), eixos 2–7; linha do SlideDSL atualizada pelos resultados (tokens
medidos ✔, sem redução demonstrada na saída; avaliação "em parte", só automática).

**referências:** bibtex de DOC2PPT (DOI AAAI), D2S e PPTC (ACL Anthology), SynCode (página TMLR) e
PPTAgent (ACL Anthology, EMNLP 2025, no lugar do arXiv), baixados das páginas oficiais em 30/11.

## marco 3 · método

**a figura:** [preencha: o fluxograma do flx, e o parágrafo que a percorre]

| componente | recebe | faz, com | produz | onde roda | custo, medido ou estimado |
|:--|:--|:--|:--|:--|:--|
| [preencha] | [preencha] | [preencha] | [preencha] | [preencha] | [preencha] |

**a técnica base:** [preencha: referência, e o que você mudou nela]

**reprodução:** [preencha: modelo e versão, onde estão os parâmetros, e um comando com entrada e saída]

## marco 4 · desenho dos experimentos

| hipótese | o número que a derruba | o commit, antes de 25/11 |
|:--|:--|:--|
| [preencha] | [preencha] | [preencha] |

**a receita:** [preencha: casos → condições → gabarito → métricas]

**dados:** [preencha: origem, tamanho, a separação entre ajuste e teste, e como a incerteza é reportada]

**linhas de base e ablação:** [preencha: o jeito de hoje, o competidor mais forte, e as peças retiradas]

**ética:** [preencha: consentimento, ou por que não há pessoas; e o que foi simulado]

**emendas:** [preencha: cada mudança depois do piloto, com data e motivo]

## marco 5 · resultados e discussão

| hipótese | resultado, com n e intervalo | veredito |
|:--|:--|:--|
| [preencha] | [preencha: o número, e o script que o produziu] | [preencha: sustentada, contrariada ou inconclusiva] |

**ablação e erros:** [preencha: exemplos reais dos dados, o que passou a funcionar e o que deixou de funcionar]

**a discussão:** observamos [preencha]; comparado a [preencha], isso sugere [preencha]; não permite concluir [preencha].

**limitações:** [preencha]

## marco 6 · pronto para submissão

**título:** [preencha: o problema e a abordagem]

**resumo, em cinco movimentos:** [preencha: problema → proposta → método → resultado com número → conclusão]

**a conclusão responde a:** [preencha: cada contribuição da introdução, e o que mudou nela depois dos resultados]

**referências conferidas:** [preencha: quantas, e onde cada bibtex foi pego]

**formato:** [preencha: páginas, modelo do veículo, anonimização]

## auditoria cega

**o veredito da conversa nova:** [preencha: a tabela, colada sem editar]

**a minha resposta, sem IA:** [preencha: uma linha por pendência]
