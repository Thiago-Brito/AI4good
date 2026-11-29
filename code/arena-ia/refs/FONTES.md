# Fontes

- OpenAI — Responses API (`instructions`, `input`, `max_output_tokens`, `store`, `text.format`
  com `json_schema` estrito). https://platform.openai.com/docs/api-reference/responses
- OpenAI — Reasoning models (`reasoning.effort`, `reasoning.summary`).
  https://platform.openai.com/docs/guides/reasoning
- OpenAI — Web search tool (`tools: [{"type": "web_search"}]`, `web_search_call`,
  `url_citation`, `include: ["web_search_call.action.sources"]`).
  https://platform.openai.com/docs/guides/tools-web-search

## Verificações locais (2026-11-29, gpt-5.4-mini-2026-03-17)

- `temperature` + `reasoning.effort="none"`: aceito; 0 tokens de raciocínio.
- `reasoning.effort="medium"`, `summary="auto"`: raciocínio ocorre, resumo veio vazio.
- `reasoning.effort="high"`, `summary="detailed"`: resumo do raciocínio devolvido (em inglês).
- `web_search`: várias chamadas `web_search_call` e citações `url_citation` na resposta.
- Juiz com `max_output_tokens=8000` na síntese final: parou por `max_output_tokens`;
  a síntese passou a usar 20 000.

## Backend Codex (2026-11-29, codex-cli 0.162.1, login ChatGPT)

- `codex exec --help`: `--json` (eventos JSONL), `--output-schema`, `--ephemeral`,
  `--ignore-user-config`, `-s read-only`, `-C <dir>`, prompt por stdin com `-`.
- `-c web_search=live`: eventos `item.completed` com `type = web_search` e `query`.
- `-m gpt-6.1-sol -c model_reasoning_summary=detailed`: eventos `type = reasoning` com o resumo;
  `turn.completed.usage.reasoning_output_tokens` informa os tokens de raciocínio.
- `model_reasoning_effort=none|minimal`: erro 400 no gpt-6.1-sol (aceita low..max).
- O CLI não tem opção de temperatura.
