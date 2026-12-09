# Plano — SlideDSL na feira (dezembro de 2026)

Objetivo: preparar o aplicativo Android e o editor do PC para uma demonstração ao vivo numa feira. Nada aqui muda o artigo: o código
do artigo está congelado na tag `artigo-v2` (app 0.7.7) e os números do artigo não devem ser refeitos.

Executor: Fable. Revisor: Claude. Fonte de verdade do app: `code/slidedsl/mobile/app`; núcleo: `packages/slidedsl-core`.

## Regras

- **Tudo vale para o celular e para o PC** (app Android e editor web + API). Cada função só está pronta quando funciona nos
  dois, com o mesmo comportamento. A única parte só do celular é a do llama.rn na etapa 3.

- Trabalhar no branch `feat/feira`, criado a partir de `docs/flx`. Não mexer em `congelado/artigo-v2` nem na tag.
- Ler `AGENTS.md` do slidedsl e os chamadores antes de editar (`App.tsx`, `src/screens/ResultScreen.tsx`, `src/pipeline/edit.ts`).
- Toda edição continua passando por `rebuild()` em `edit.ts`: se o compilador recusar, a versão anterior fica.
- Testes de cada etapa em `mobile/app/test/` (`node --test`), rodando `npm test` no fim de cada etapa.
- Build do APK só pelo ambiente do D: (`. scripts\android_env.ps1` e `scripts\mobile_build.ps1`; npm pelo PowerShell,
  não pelo Git Bash). O C: está quase cheio.
- Commits pequenos, um por etapa, **sem** linha `Co-Authored-By`. Não fazer push.
- Ao fim de cada etapa, uma linha no `ROADMAP.md` (seção "Feira — dezembro de 2026").

## Etapa 1 — Foto do próprio aparelho num slide (celular **e** PC)

Hoje o botão "Foto" só aparece em slides `imagem` e só busca no Openverse/NASA (precisa de internet).

### Celular
1. Dependência `expo-image-picker` (versão compatível com Expo 58). Registrar em `app.json` com o texto de permissão em português.
   Pedir só a galeria e a câmera; nada de localização.
2. Em `edit.ts`, nova função `setOwnPhoto(result, index, photo: {base64: string; mime; width; height})`:
   - se o slide já é `imagem`, troca `image_file`;
   - se não é, converte para `imagem` mantendo título e o primeiro texto/legenda que couber; usar `jsonToSlide` e
     deixar o compilador validar (o limite de legenda em imagem é 70 caracteres);
   - nome do arquivo novo `foto_usuario_<n>_<carimbo>.jpg`; `images.info[nome] = {width, height, metadata: {author: 'Foto do usuário', license: 'Própria'}}`;
     conferir como `resolveImages` grava `metadata` para o crédito sair igual no slide e nas notas;
   - `image_query` = null; checar se o A002 aceita imagem com arquivo e sem busca (deve aceitar; se não, ajustar no núcleo
     **e** no Python `src/slidedsl/alto.py` para manter a paridade PC/celular, e rodar a paridade).
3. Tamanho: reduzir a foto antes de embutir (lado maior ≤ 1600 px, JPEG qualidade ~0,8), com as opções do picker ou
   `expo-image-manipulator`. O .pptx não deve crescer mais de ~5 MB por foto.
4. Nova função `insertPhotoSlide(result, after, photo, title)`: cria um slide `imagem` depois do slide `after`
   (o roteiro `outline.slides` ganha um plano correspondente, `tipo: 'imagem'`).
5. Tela (`ResultScreen.tsx`): em todo slide, botão "Foto" com "Da galeria", "Tirar foto" e, se for slide `imagem`, as já
   existentes "Buscar na internet"/"Remover". No fim da lista, botão "Novo slide com foto".

### PC (editor web + API)
O backend já tem quase tudo: `POST /api/images/local` (envio de imagem com autor/licença) e `foto_arquivo` em
`AltoEditPayload` (`/api/criar/{id}/editar`), e `ContextPanel.tsx` já tem `uploadImage`.
6. Em `editor/src/AltoSlideEdits.tsx`, ao lado de "Trocar foto"/"Remover foto", um botão "Enviar foto do computador"
   (input `file` com `accept="image/*"`) que chama `/api/images/local` e depois `editar` com `acao: "ajustar"` e
   `foto_arquivo`. Mostrar em **todos** os slides, não só nos de imagem.
7. Conferir em `alto_jobs.edit_job`/`alto_edit.py` o que acontece com `foto_arquivo` num slide que não é `imagem`; fazer o
   mesmo comportamento do celular (vira `imagem`, mantém título e legenda que couber). Acrescentar "Novo slide com foto"
   (nova `acao: "inserir_foto"` com `slide` = posição depois da qual entra).
8. Reduzir a imagem no servidor (Pillow, mesmo limite de 1600 px) se ainda não houver redução.

### Testes
Celular: foto em slide `topicos` vira `imagem` válido; foto em `imagem` mantém legenda; inserir aumenta deck e roteiro em 1;
desfazer volta ao deck anterior; foto grande é reduzida. PC: pytest para `ajustar` + `foto_arquivo` em slide não-imagem e para
`inserir_foto`; teste do editor (Playwright, se já houver padrão em `editor/tests`) para o botão de envio.

## Etapa 2 — Usar um documento na edição (celular e PC)

Pedido do usuário: na edição, mandar um documento e pedir o que quiser com ele ("resuma em tópicos", "compare os dois
planos", "faça um gráfico das vendas"). **Não é sempre gráfico**: o tipo do slide sai da instrução.

1. Tipo do slide pela instrução, com a regra que já existe no PC (`allowed_kinds` e `KIND_WORDS` em `src/slidedsl/alto_edit.py`):
   o tipo atual fica, salvo pedido explícito ("em gráfico", "compare", "linha do tempo", "passo a passo"...). Portar essa
   função para o celular (`src/pipeline/edit.ts`) com os mesmos casos de teste nos dois lados. Na tela, um seletor opcional
   "Tipo: automático | tópicos | números | gráfico | comparação | etapas | linha do tempo" sobrepõe a regra.
2. Leitura: reaproveitar `readDocument`/`readingPlan` (celular) e `documents.py` (PC). Os fatos do documento são extraídos com
   o mesmo caminho da geração (frases literais nos modelos pequenos) e entram em `result.facts` com ids novos (`F_doc_<n>`),
   para o A007 (número inventado) e a citação valerem.
3. O slide é escrito com `writeSlide` (celular) / `refazer_slide` (PC), com o pedido do usuário e só esses fatos.
4. **Atalho sem IA só para gráfico**: quando o tipo for `grafico` e o documento tiver tabela (CSV, tabela Markdown, linhas
   `rótulo; número`/`rótulo: número`), montar as barras direto da tabela (2–8 barras, mesma unidade; número no formato
   brasileiro com o critério de `numberTokens`). Aceitar `.csv` em `documentKind`/`documents.py` (tratar como texto).
   Escolher a tabela com mais palavras em comum com a instrução. Sem tabela, segue pelo caminho da IA normal.
5. Ação: "Substituir este slide" ou "Inserir depois". Celular: `editWithDocument(result, index | 'novo', doc, instruction, kind?, model)`
   e botão "Usar documento" em cada slide (`pickDocument()`); documento compartilhado de outro app enquanto está na tela de
   resultado pergunta "Usar neste slide?" em vez de voltar para a tela de pedido. PC: nova `acao: "documento"` em
   `AltoEditPayload` (com o id devolvido por `POST /api/documents`) e botão no `AltoSlideEdits.tsx`.
6. Testes com fixtures: `.md` pedindo tópicos (sai `topicos`, não gráfico); CSV pedindo gráfico (sem chamada à IA);
   `.txt` com frases numéricas pedindo gráfico; pedido de comparação; documento sem números pedindo gráfico (erro amigável:
   "Não achei números comparáveis nesse documento").

## Etapa 2b — Editar os slides por voz (celular e PC)

O celular já tem `src/VoiceInput.tsx` (expo-speech-recognition, usado só no pedido inicial).

1. **Ditado nos campos**: microfone no campo "Refazer com IA", no campo de instrução do documento e no editor de texto do slide.
2. **Comando de voz por slide**: cada slide tem o seu botão de microfone ("Falar uma edição"), no celular (`ResultScreen.tsx`)
   e no PC (`AltoSlideEdits.tsx`). O comando vale **só para aquele slide**, sem precisar dizer o número. O texto reconhecido
   passa por um interpretador determinístico, sem IA (`voiceCommands.ts`, o mesmo arquivo TypeScript usado pelo app e pelo
   editor web: colocar em `packages/slidedsl-core` ou copiar com teste de igualdade):
   - "apaga/exclui este slide" → excluir;
   - "sobe"/"desce"/"move para a posição 2"/"coloca no começo/no fim" → mover;
   - "o título é ..." / "muda o título para ..." / "troca o subtítulo para ..." → editar o texto do campo;
   - "põe uma foto" → abre a galeria (celular) / o seletor de arquivo (PC) para este slide; "busca uma foto de ..." → busca na internet;
   - "usa um documento" → abre o seletor de documento para este slide;
   - "transforma em gráfico/tópicos/comparação..." ou qualquer outra frase ("deixa mais curto", "põe um exemplo do dia a dia")
     → Refazer com IA deste slide com essa instrução (o tipo sai da regra da etapa 2).
   Números por extenso ("posição três") também. Sempre mostrar o que foi entendido ("Excluir este slide?") e pedir
   confirmação com um toque antes de aplicar. Testes com uma lista de frases → ação esperada, iguais nas duas plataformas.
   Ações que não são de um slide (estilo, desfazer) continuam nos botões de cima; não precisam de voz.
3. **PC**: Web Speech API do navegador (`SpeechRecognition`/`webkitSpeechRecognition`, `lang = 'pt-BR'`) no editor web,
   com os mesmos usos de 1 e 2. Se o navegador não tiver, esconder o botão. Avisar na tela que o Chrome/Edge envia o áudio
   para o serviço de reconhecimento do navegador (precisa de internet). Não adicionar Whisper agora.

## Etapa 3 — Velocidade (celular e PC)

PC: conferir que o modelo local continua carregado entre a geração e as edições (Ollama `keep_alive` longo, ou o
`llama-server` já aberto) e que o "Refazer com IA", o documento e a voz do editor não recarregam nada. Medir o tempo de uma
edição no PC antes/depois.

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
   gerar 5 slides a partir de um pedido curto → trocar estilo → foto da galeria num slide → documento em tópicos num slide →
   gráfico de um CSV → "no slide 3, deixa mais curto" por voz → compartilhar o .pptx. Repetir foto, documento e voz no editor do PC. Anotar o tempo de cada passo.
3. Deixar 2 apresentações prontas salvas no aparelho como plano B (se a geração demorar demais ao vivo).
4. `npm test`, núcleo e paridade PC/celular passando; contratos mobile em sincronia.

## Etapa 6: ajustes de edição, GPT com chave, versões e Google Slides (pedido de 08/12/2026)

Vale para o celular (Android e iOS) e para o editor do PC, com os mesmos nomes e comportamentos. Versão do app 0.9.0.

1. **Uma caixa só de edição por slide.** Hoje há o campo de editar (com ditado) e o botão "Falar uma edição".
   - Junte os dois: um campo por slide, com o microfone dentro. O usuário escreve ou fala.
   - Ao enviar, tente primeiro `voiceCommands.ts`, os comandos determinísticos e sem IA.
   - Se o texto for um comando conhecido, mostre o que foi entendido e peça confirmação, como hoje.
   - Se não for, mande como pedido para a IA ("Refazer com IA"), com a mesma confirmação.
   - Remova o botão separado.
   - Ajuste `voiceCommands` dos dois lados (`mobile/app/src/pipeline/voiceCommands.ts` e `editor/src/voiceCommands.ts`) e o teste de igualdade byte a byte (`tests/test_feira_voz.py`), se precisar.
2. **Foto no "Refazer com IA".**
   - No refazer de um slide, permita anexar uma foto: galeria ou câmera no celular, upload no PC.
   - A IA reescreve o slide a partir do pedido, e a foto entra no slide resultante. Use o mesmo caminho da Etapa 1 (`setOwnPhoto`, `foto_arquivo`).
   - Sem foto, nada muda.
3. **Voltar e avançar versões.**
   - Guarde um histórico de estados da apresentação inteira: cada edição, troca de estilo, foto, documento ou voz empilha um estado.
   - Botões "Desfazer" e "Refazer", com limite de 30 estados.
   - Uma edição nova depois de desfazer descarta o ramo à frente.
   - O histórico vale enquanto a apresentação está aberta. Se for barato, salve junto da apresentação no celular e no PC.
   - **Carrossel de versões por slide.**
     - Cada edição de um slide guarda a versão anterior.
     - A edição do slide mostra um carrossel: deslizar no celular, setas no PC, "versão 2 de 3" e a prévia de cada versão.
     - Botão "Usar esta versão". Escolher não apaga as outras, e uma edição nova parte da versão escolhida e entra no fim da lista.
     - Limite de 10 versões por slide.
     - A troca de versão entra no histórico de Desfazer e Refazer, sem conflito entre os dois. As versões salvam junto com o histórico.
3b. **Aba "Minhas apresentações".** Hoje o celular só guarda a apresentação atual, e o PC não lista as anteriores.
   - Celular: nova aba ao lado de Pedido, Modelo e Resultado. Cada apresentação gerada fica salva no aparelho, com o deck, o .pptx, as versões dos slides e o histórico.
   - PC: o mesmo painel no editor, listando `outputs/criar/<id>/` por uma rota nova `GET /api/criar`, mais recente primeiro.
   - Cada item mostra título, data, número de slides, prévia do 1º slide e o modelo usado.
   - Ações de cada item: abrir para continuar editando (volta com o carrossel e o Desfazer), compartilhar ou baixar o .pptx, renomear e apagar (com confirmação).
   - Serve de plano B na feira: apresentações prontas abrem na hora.
4. **GPT com a chave do usuário.**
   - Na tela Modelo do app e nas configurações do editor do PC: campo para colar a chave da OpenAI, campo do modelo (texto livre, com um padrão atual) e um botão "Testar chave".
   - Quando escolhido, a geração e as edições usam a OpenAI em vez do modelo local. Use saída estruturada (`response_format` com `json_schema` estrito) a partir do mesmo esquema por slide que hoje vira gramática.
   - No celular, guarde a chave com `expo-secure-store`. É uma dependência nova e precisa funcionar no Android e no iOS.
   - No PC, o servidor já tem `src/slidedsl/models/openai_model.py`: reaproveite. A chave fica fora do repositório (arquivo de config do usuário ou variável de ambiente, nunca em arquivo versionado), e a interface só mostra os últimos 4 caracteres.
   - Nunca registre a chave em log, em dados de teste exportados ou em mensagem de erro.
   - Sem internet ou com chave inválida: mensagem clara e opção de voltar ao modelo local.
   - Testes com `fetch` simulado. Não há chave real disponível: não faça chamadas reais.
5. **Abrir no Google Slides.**
   - Celular: botão que gera o .pptx e abre o compartilhamento do sistema, para o usuário escolher Google Apresentações ou Drive, que convertem.
   - PC: botão que baixa o .pptx e abre o Google Drive numa aba, com uma instrução curta ("envie o arquivo e abra com Google Apresentações").
   - Sem login do Google dentro do app.
6. **Fechar a etapa.**
   - `npm test` e typecheck do app, núcleo TS, pytest e Playwright do editor.
   - APK 0.9.0 release.
   - Atualizar `docs/RESULTADOS_FEIRA.md` e o `ROADMAP.md`.
   - Use o emulador só para conferir telas, sempre com `-no-window`, e encerre no fim: o PC do usuário fica pesado.

## O que entregar ao revisor

- Commits por etapa no `feat/feira`, com a lista do que mudou e os números medidos.
- Caminho do APK gerado.
- Capturas de tela do emulador para: foto da galeria num slide, gráfico de documento, tela de resultado.
- O que não deu para fazer, e por quê.
