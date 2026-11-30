# Fontes do report-arena

Referências citadas em `report-arena.tex`. As afirmações atribuídas a cada trabalho se
limitam à contribuição central descrita no resumo do próprio trabalho.

| Chave | Referência | Uso no relatório |
| --- | --- | --- |
| du2024 | Du, Li, Torralba, Tenenbaum, Mordatch. Improving factuality and reasoning in language models through multiagent debate. ICML 2024 (PMLR 235). | Debate entre instâncias de LLM em rodadas. |
| liang2024 | Liang et al. Encouraging divergent thinking in large language models through multi-agent debate. EMNLP 2024. | Debate com juiz contra a "degeneração do pensamento". |
| chan2024 | Chan et al. ChatEval: Towards better LLM-based evaluators through multi-agent debate. ICLR 2024. | Papéis distintos importam no debate. |
| smit2024 | Smit et al. Should we be going MAD? A look at multi-agent debate strategies for LLMs. ICML 2024 (PMLR 235). | Debate não supera de forma confiável alternativas simples. |
| estornell2024 | Estornell, Liu. Multi-LLM debate: Framework, principals, and interventions. NeurIPS 2024. | Convergência para opinião majoritária. |
| zheng2023 | Zheng et al. Judging LLM-as-a-judge with MT-Bench and Chatbot Arena. NeurIPS 2023 (Datasets and Benchmarks). | Vieses de juízes LLM. |
| panickssery2024 | Panickssery, Bowman, Feng. LLM evaluators recognize and favor their own generations. NeurIPS 2024. | Autopreferência do juiz (mesma família de modelo). |
| sharma2024 | Sharma et al. Towards understanding sycophancy in language models. ICLR 2024. | Tendência a concordar com o interlocutor. |
| holtzman2020 | Holtzman, Buys, Du, Forbes, Choi. The curious case of neural text degeneration. ICLR 2020. | Repetição em texto gerado; motiva o filtro do modelo local. |
| wei2022 | Wei et al. Chain-of-thought prompting elicits reasoning in large language models. NeurIPS 2022. | Raciocínio explícito antes da resposta. |
| yao2023 | Yao et al. ReAct: Synergizing reasoning and acting in language models. ICLR 2023. | Agentes que intercalam raciocínio e uso de ferramenta (busca). |
| greshake2023 | Greshake et al. Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. AISec@CCS 2023. | Risco de instruções embutidas em conteúdo da web. |
| qwen3 | Qwen Team. Qwen3 technical report. arXiv:2505.09388, 2025. | Modelo local do Cidadão. |
| openai-docs | OpenAI. Responses API, reasoning e web search tool. https://platform.openai.com/docs (consultado em 29/11/2026). | Backend `openai`; parâmetros testados em `code/arena-ia/refs/FONTES.md`. |
| codex-cli | OpenAI. Codex CLI 0.162.1, `codex exec --help` (consultado localmente em 29/11/2026). | Backend `codex`. |
| ollama | Ollama 0.40.19, API `/api/chat` e `/api/show`. https://github.com/ollama/ollama/blob/main/docs/api.md | Agente local. |

Evidências internas (não bibliográficas): `code/arena-ia/exemplo/` (E6), `code/arena-ia/EXPERIMENTS.md`
(E1–E6) e os números gerados por `analise/analisar.py` em `gerado/numeros.json`.
