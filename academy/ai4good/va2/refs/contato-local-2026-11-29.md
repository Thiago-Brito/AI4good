# Contato nos downloads — fontes locais

Consulta em 29/11/2026, branch `docs/flx`.

- `code/slidedsl/src/slidedsl/research.py`, função que constrói o dossiê, linhas 734–741: injeta User-Agent com contato quando existe parâmetro `contact` ou variável `SLIDEDSL_CONTACT`.
- `code/slidedsl/src/slidedsl/media.py`, função `user_agent`, linhas 26–38: sem contato retorna o agente padrão; o comentário registra possibilidade de HTTP 403 na Wikipedia/Commons sem contato.
- `academy/ai4good/va2/flx.md`, §§ 1 e 4 e auditoria 3: regras alternativas precisam ser comparadas com o caminho com modelo; não há resultado novo dessa comparação.

Escopo: retirar a variável do arquivo `.env` não remove valores já carregados em processos, contatos fornecidos pela interface, nem registros que sites já receberam.
