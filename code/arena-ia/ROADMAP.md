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
- [ ] Cidadão repete a dúvida entre rodadas: testar sem histórico ou pedir uma dúvida nova.
- [ ] Testar Juiz com `raciocinio_codex = "xhigh"` para notas mais discriminantes.
- [x] Execução E4 versionada em `exemplo/`.
