# Roadmap — Arena IA

Checklist do artefato [5] "arena git repo" (`arn·c`):

- [x] Pasta isolada `code/arena-ia/` com `CONTEXT.md` (propósito, pergunta, hipóteses).
- [x] README com diagrama de papéis, tabela de responsabilidades e protocolo (Mermaid).
- [x] `agents.toml`: prompt de sistema, temperatura/raciocínio, máx. de saída e contexto por agente.
- [x] Busca na web em tempo de execução (Pesquisador, `web_search`). Evidência em E1.
- [x] Raciocínio (Juiz, `reasoning.effort=high` com resumo salvo). Evidência em E1.
- [x] Testes offline (`test_arena.py`).
- [x] Backend `codex` (assinatura ChatGPT), sem depender de crédito de API.
- [x] Execução completa (5 rodadas + síntese) pelo Codex (E3). Pela API, segue bloqueada por falta de créditos (E2).
- [x] Agente local (Cidadão, Ollama qwen3:4b-instruct) com temperatura e num_ctx aplicados (E4).
- [x] Formato da disciplina: 20 rodadas de distopia + 20 de utopia, eixos e balanço a cada 5 (E5).
- [x] Proteção contra prompt injection nos prompts; checkpoint com `--retomar`.
- [x] Filtro de qualidade do Cidadão (tamanho, cópia de 6-gramas, dúvida repetida) com até 3 tentativas.
- [x] Execução completa de 40 rodadas (E6) versionada em `exemplo/`.
- [x] Configuração econômica no Codex (~50% menos tokens por rodada).
- [ ] Testar Juiz com `raciocinio_codex = "xhigh"` para notas mais discriminantes.
- [x] Execução E4 versionada em `exemplo/`.
