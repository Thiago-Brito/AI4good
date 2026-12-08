# report-arena — relatório técnico da arena (arn·p)

Relatório em LaTeX (classe LNCS) sobre a arena `code/arena-ia`: metodologia, sete alavancas,
condições técnicas, resultados e limitações da execução E6 (20 rodadas de distopia + 20 de utopia).

| Caminho | Conteúdo |
| --- | --- |
| `report-arena.tex` | documento principal (tabelas geradas já coladas no texto) |
| `figs/` | figuras PDF geradas pelo script |
| `analise/analisar.py` | lê `code/arena-ia/exemplo` e gera `figs/` e `gerado/` |
| `gerado/` | `numeros.json` e linhas de tabela usadas no texto |
| `refs/FONTES.md` | referências registradas antes da escrita |

Compilar localmente: `latexmk -pdf -outdir=build report-arena.tex` (MiKTeX tem `llncs`).
Para o Overleaf, envie `report-arena.tex` e a pasta `figs/`; o Overleaf já tem `llncs.cls`.
Regenerar números e figuras: `python academy/papers/report-arena/analise/analisar.py`
(se mudar algum número, atualize as linhas coladas das Tabelas 4 e 6).
