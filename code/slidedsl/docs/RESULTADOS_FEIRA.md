# Resultados — preparação para a feira (dezembro de 2026)

Registro das medições e conferências do plano [PLANO_FEIRA.md](PLANO_FEIRA.md). Nada aqui entra no artigo.
Só entram números medidos; o que não foi medido está escrito como não medido.

## Etapa 1 — Foto do próprio aparelho num slide

| Conferência | Resultado |
| --- | --- |
| Testes do app (`npm test` em `D:/slidedsl-mobile/app`) | 114 de 114 (109 antes + 5 de `test/photo.test.mjs`) |
| Pytest do PC (`tests/test_feira_foto.py`) | 7 de 7; com `test_contextual.py`, `test_documentos_edicao_r7.py` e `test_edicao_tipo.py`: 98 de 98 |
| Editor web | `tsc --noEmit`, ESLint e Prettier sem erros |
| A002 com arquivo e sem busca | aceito pelo núcleo TS e pelo Python; nenhuma regra do núcleo mudou |
| Foto em capa e conclusão | o compilador aceita (o slide vira `imagem`) |
| Redução | celular: lado maior ≤ 1600 px, JPEG 0,8 (depois 1280/0,7 e 960/0,6 se passar de 5 MB); PC: navegador reduz para 1600 px e o servidor reduz de novo se preciso (foto de 4000×3000 → 1600×1200 no teste) |

Não conferido nesta etapa: galeria e câmera num aparelho ou emulador, e o envio de foto num navegador real.

## Etapa 3.1 e 3.2 — Modelo carregado entre a geração e as edições

O que mudou no celular: `src/pipeline/modelKeeper.ts` guarda o modelo depois da geração; "Refazer com IA" usa o mesmo
contexto. Liberação: troca de modelo ou de GPU, 5 min sem uso, ou app mais de 1 min em segundo plano (o plano pedia
liberar ao ir para segundo plano; ficou 1 min de tolerância porque galeria, câmera e compartilhar deixam o app em
segundo plano por alguns segundos). Na tela de pedido, o modelo já baixado e conferido é carregado enquanto o usuário
escreve. Os dados do teste exportados pelo app passam a trazer `model.load_ms` e `model.already_loaded`.

| Medição | Antes | Depois | Como foi medido |
| --- | --- | --- | --- |
| Cargas do modelo em 1 geração + 2 edições com IA (celular) | 3 | 1 | contagem no teste `test/model-keeper.test.mjs` (lógica, sem aparelho) |
| Segundos por carga no celular | não medido | não medido | depende de aparelho ou emulador; ver a etapa 4 |
| PC, Ollama, `qwen3:4b-instruct`, carga fria × modelo já carregado | 2,82–2,84 s | 0,00–0,01 s | `load_duration` de `/api/chat`, 3 repetições, `num_ctx` 8192, i5-10400 + RTX 3060, arquivo já no cache do sistema |
| PC, Ollama, `qwen3:0.6b`, carga fria × modelo já carregado | 2,05–2,11 s | 0,00–0,01 s | idem |

PC: o adaptador do Ollama não enviava `keep_alive`, então valia o padrão do Ollama (5 min) e uma edição feita depois disso
pagava a carga fria da tabela. Agora envia `keep_alive` de 30 min (`SLIDEDSL_OLLAMA_KEEP_ALIVE` muda o valor). No motor
"igual ao celular" e no provedor llama.cpp o `llama-server` já ficava aberto entre a geração e as edições
(`ServidorLlama.garantir` reaproveita o processo quando o modelo é o mesmo); nada mudou ali.

Reuso de prefixo (item 3.4), conferido no código do llama.rn 0.13.0-rc.12 (`cpp/rn-completion.cpp`): cada `completion`
compara o prompt novo com os tokens já avaliados e só processa o que vem depois do prefixo comum. O prompt do app já
começa pela parte fixa (sistema, pedido, roteiro) e termina na parte que muda por slide; a ordem não foi alterada.
