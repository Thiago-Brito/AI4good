# Resultados — preparação para a feira (dezembro de 2026)

Registro das medições e conferências do plano [PLANO_FEIRA.md](PLANO_FEIRA.md). Nada aqui entra no artigo.
Só entram números medidos; o que não foi medido está escrito como não medido.

## Etapa 1 — Foto do próprio aparelho num slide

| Conferência | Resultado |
| --- | --- |
| Testes do app (`npm test` em `D:\slidedsl-mobile\app`) | 114 de 114 (109 antes + 5 de `test/photo.test.mjs`) |
| Pytest do PC (`tests/test_feira_foto.py`) | 7 de 7; com `test_contextual.py`, `test_documentos_edicao_r7.py` e `test_edicao_tipo.py`: 98 de 98 |
| Editor web | `tsc --noEmit`, ESLint e Prettier sem erros |
| A002 com arquivo e sem busca | aceito pelo núcleo TS e pelo Python; nenhuma regra do núcleo mudou |
| Foto em capa e conclusão | o compilador aceita (o slide vira `imagem`) |
| Redução | celular: lado maior ≤ 1600 px, JPEG 0,8 (depois 1280/0,7 e 960/0,6 se passar de 5 MB); PC: navegador reduz para 1600 px e o servidor reduz de novo se preciso (foto de 4000×3000 → 1600×1200 no teste) |

Não conferido nesta etapa: galeria e câmera num aparelho ou emulador, e o envio de foto num navegador real.
