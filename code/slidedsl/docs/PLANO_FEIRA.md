# Plano — SlideDSL na feira (dezembro de 2026)

Objetivo: preparar o aplicativo Android para uma demonstração ao vivo numa feira. Nada aqui muda o artigo: o código
do artigo está congelado na tag `artigo-v2` (app 0.7.7) e os números do artigo não devem ser refeitos.

Executor: Fable. Revisor: Claude. Fonte de verdade do app: `code/slidedsl/mobile/app`; núcleo: `packages/slidedsl-core`.

## Regras

- Trabalhar no branch `feat/feira`, criado a partir de `docs/flx`. Não mexer em `congelado/artigo-v2` nem na tag.
- Ler `AGENTS.md` do slidedsl e os chamadores antes de editar (`App.tsx`, `src/screens/ResultScreen.tsx`, `src/pipeline/edit.ts`).
- Toda edição continua passando por `rebuild()` em `edit.ts`: se o compilador recusar, a versão anterior fica.
- Testes de cada etapa em `mobile/app/test/` (`node --test`), rodando `npm test` no fim de cada etapa.
- Build do APK só pelo ambiente do D: (`. scripts\android_env.ps1` e `scripts\mobile_build.ps1`; npm pelo PowerShell,
  não pelo Git Bash). O C: está quase cheio.
- Commits pequenos, um por etapa, **sem** linha `Co-Authored-By`. Não fazer push.
- Ao fim de cada etapa, uma linha no `ROADMAP.md` (seção "Feira — dezembro de 2026").

## Etapa 1 — Foto do próprio celular num slide

Hoje o botão "Foto" só aparece em slides `imagem` e só busca no Openverse/NASA (precisa de internet).

1. Dependência `expo-image-picker` (versão compatível com Expo 58). Registrar em `app.json` com o texto de permissão em português.
   Pedir só a galeria e a câmera; nada de localização. Remover EXIF não é necessário porque a foto é reescrita (ver 3).
2. Em `edit.ts`, nova função `setOwnPhoto(result, index, photo: {base64: string; mime; width; height})`:
   - se o slide já é `imagem`, troca `image_file`;
   - se não é, converte para `imagem` mantendo título e o primeiro texto/legenda que couber; usar `jsonToSlide` e
     deixar o compilador validar (o limite de legenda em imagem é 70 caracteres);
   - nome do arquivo novo `foto_usuario_<n>_<carimbo>.jpg`; `images.info[nome] = {width, height, metadata: {author: 'Foto do usuário', license: 'Própria'}}`;
     conferir como `resolveImages` grava `metadata` para o crédito sair igual no slide e nas notas;
   - `image_query` = null; checar se o A002 aceita imagem com arquivo e sem busca (deve aceitar; se não, ajustar no núcleo
     **e** no Python `src/slidedsl/alto.py` para manter a paridade PC/celular, e rodar a paridade).
3. Tamanho: reduzir a foto antes de embutir (lado maior ≤ 1600 px, JPEG qualidade ~0,8) com `expo-image-manipulator`
   ou com as opções do próprio picker (`quality`, sem `allowsEditing` obrigatório). O .pptx não deve passar de ~5 MB por foto.
4. Nova função `insertPhotoSlide(result, after, photo, title)`: cria um slide `imagem` depois do slide `after`
   (o roteiro `outline.slides` ganha um plano correspondente, `tipo: 'imagem'`).
5. Tela (`ResultScreen.tsx`): em todo slide, botão "Foto" com três ações: "Da galeria", "Tirar foto", e, se for slide
   `imagem`, as já existentes "Buscar na internet"/"Remover". No fim da lista de slides, botão "Novo slide com foto".
6. Testes: foto em slide `topicos` vira `imagem` válido; foto em `imagem` mantém legenda; inserir aumenta o deck em 1 e o
   roteiro em 1; desfazer volta ao deck anterior; foto grande é recusada ou reduzida.

## Etapa 2 — Documento → gráfico

Pedido do usuário: na edição, mandar um documento e pedir "faça um gráfico disso". O núcleo já tem o tipo `grafico`
(`bars: {label, value}[]`, `unit`) e o A007 bloqueia número que não está nos fatos.

1. Leitura determinística primeiro (sem IA), em `src/pipeline/chart.ts`:
   - `tableFromDocument(doc: DocumentText)`: procura tabelas no texto (linhas `rótulo; número`, `rótulo: número`,
     `rótulo | número`, tabelas Markdown, CSV). Aceitar também `.csv` em `documentKind` (tratar como texto).
   - número no formato brasileiro (`1.300`, `6,5`, `20 mil`) com o mesmo critério de `numberTokens` em `generate.ts`.
   - devolve candidatos `{titulo, unidade?, barras: {label, value}[]}` com 2–8 barras, mesma unidade.
2. Se não achar tabela: usar a IA com a mesma gramática/JSON Schema do slide `grafico` (`writeSlide` com `plan.tipo = 'grafico'`),
   passando como fatos só as frases do documento que têm número (`sentences.ts` + `numberTokens`). O A007 já impede número
   inventado; se o modelo falhar, mensagem clara: "Não achei números comparáveis nesse documento".
3. A instrução do usuário (ex.: "gráfico das vendas por mês") filtra qual tabela/frases usar: escolher a de maior
   sobreposição de palavras com a instrução.
4. `edit.ts`: `chartFromDocument(result, index | 'novo', doc, instruction, model?)` → substitui o slide `index` ou insere
   um slide novo depois do atual. Os fatos usados entram em `result.facts` (ids novos, `F_doc_<n>`), para o A007 e para a citação.
5. Tela: em cada slide, botão "Gráfico de documento" → `pickDocument()` (já existe em `storage/documents.ts`) + campo de
   instrução opcional + "Substituir este slide" / "Inserir depois". Também receber documento compartilhado de outro app
   enquanto está na tela de resultado (hoje `onIncomingDocument` sempre leva para a tela de pedido; na tela de resultado,
   perguntar "Usar para gerar um gráfico?").
6. Testes com fixtures: CSV simples, `.md` com tabela, `.txt` com frases ("Em 2022 foram 1.300 casos; em 2023, 1.800"),
   documento sem números (erro amigável), número no formato `6,5` e `20 mil`.

## Etapa 3 — Velocidade no celular

Medir antes de mudar. Referência: `docs/RESULTADOS_T4.md` (velocidades do moto g(8) power lite) e `bench/app_bench.mjs`.

1. **Manter o modelo carregado.** Hoje `App.tsx` libera o modelo no fim da geração e `redo()` carrega de novo para cada
   slide refeito (vários segundos por edição). Guardar o `LocalModel` num `useRef` depois da geração e liberar só quando:
   trocar de modelo, o app for para segundo plano (`AppState`), ou após 5 min sem uso. Usar o mesmo modelo no "Refazer com IA"
   e no gráfico da etapa 2. Esta é a mudança de maior ganho percebido na feira.
2. **Pré-carregar** o modelo quando o usuário abre a tela de pedido (em paralelo à digitação), se já estiver baixado e conferido.
3. Parâmetros do `initLlama` em `src/llm/llamaRn.ts` (conferir os nomes exatos na versão `llama.rn 0.13.0-rc.12`):
   - `n_threads`: número de núcleos grandes (testar 4 e o padrão);
   - `flash_attn` ligado na CPU (se a versão suportar);
   - `cache_type_k`/`cache_type_v` = `q8_0` (menos memória, prefill mais rápido em CPU fraca);
   - `n_batch` 512 em vez de 256 para o prefill;
   - `n_ctx`: manter 4096 (o pipeline conta com isso; ver mensagem de contexto excedido).
   Medir cada mudança isolada no emulador e, se possível, no aparelho, com o mesmo pedido e semente (tempo total e
   tokens/s de prefill e decode, que já vêm em `usage.timings`). Manter só o que ganhar e não mudar o texto gerado de forma visível.
4. **Reuso de prefixo.** Conferir se o llama.rn reaproveita o KV do prefixo comum entre chamadas (`cache_prompt`/padrão).
   Se o prompt do sistema for igual entre slides, colocar a parte fixa primeiro e a parte variável no fim do `user` para o
   prefixo ser reaproveitado. Não mudar o conteúdo dos prompts, só a ordem, e só se a bancada mostrar ganho.
5. **Modo feira**: um interruptor na tela Modelo que escolhe o 0.6B LoRA (mais rápido medido, 17,8 min no aparelho para
   o caso da água), 4–5 slides e GPU ligada se o aparelho aguentar. Mostrar o tempo estimado antes de gerar.
6. Registrar as medições em `docs/RESULTADOS_FEIRA.md` (tabela antes/depois, aparelho, modelo, pedido) e não no artigo.

## Etapa 4 — Pronto para a feira

1. Versão do app 0.8.0 (`app.json`: `version`, `versionCode` + 1). Build do APK release.
2. No emulador (ou aparelho), roteiro de demonstração gravado em `docs/RESULTADOS_FEIRA.md`:
   gerar 5 slides a partir de um pedido curto → trocar estilo → foto da galeria num slide → gráfico de um CSV → refazer um
   slide com IA → compartilhar o .pptx. Anotar o tempo de cada passo.
3. Deixar 2 apresentações prontas salvas no aparelho como plano B (se a geração demorar demais ao vivo).
4. `npm test`, núcleo e paridade PC/celular passando; contratos mobile em sincronia.

## O que entregar ao revisor

- Commits por etapa no `feat/feira`, com a lista do que mudou e os números medidos.
- Caminho do APK gerado.
- Capturas de tela do emulador para: foto da galeria num slide, gráfico de documento, tela de resultado.
- O que não deu para fazer, e por quê.
