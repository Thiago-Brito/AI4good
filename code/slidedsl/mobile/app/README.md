# SlideDSL no Android — rodada 2

Fonte versionada nesta pasta; dependências, Android gerado e APK ficam em
`D:\slidedsl-mobile`, nunca no C:/OneDrive. A partir da raiz do repositório:

```powershell
. ./scripts/android_env.ps1
.venv/Scripts/python.exe scripts/export_mobile_prompts.py --check
powershell.exe -NoProfile -File scripts/mobile_build.ps1
```

O script compila `@slidedsl/core`, roda typecheck e testes, faz prebuild e gera
`D:\slidedsl-mobile\SlideDSL-release.apk`. Antes de iniciar, aguarde terminar outro
build Java/Gradle. Não use `npm install` nesta pasta do repositório.
Para repetir somente as verificações, depois de sincronizar os fontes para D::

```powershell
. ./scripts/android_env.ps1
Set-Location D:/slidedsl-mobile/app
npm run typecheck
npm test
```

As dependências `expo-network` e `expo-battery` fornecem a política Wi-Fi e a
medição da bateria; versões são as do SDK 58 instalado. `llama.rn` está fixado
em 0.13.0-rc.12. `metro.config.js` observa o núcleo irmão e inclui seus JSONs;
PptxGenJS usa seu mapa browser para desativar dependências de Node no bundle.

No app: abra **Modelo**, selecione e baixe um GGUF; por padrão só Wi-Fi, GPU
desligada. O SHA-256 é calculado nativamente, em blocos de 64 KiB. Interrompa
com **Pausar** e continue em **Baixar / retomar**; o estado é persistido em
`documentDirectory`. Sair da tela, ir ao segundo plano ou perder a rede permitida
pausa o download. A retomada não é automática. **Apagar** remove modelo e parcial.

Em **Pedido**, digite ou dite em pt-BR, escolha 4–8 slides e a fonte. Sem pesquisa
é o padrão, com aviso explícito. Texto colado usa os primeiros 2600 caracteres;
Wikipedia pede um título de página exato em pt/en e conexão à internet. A extração
aceita até três fatos com trechos normalizados literalmente contidos na fonte.
Ela não prova que toda paráfrase do modelo está semanticamente sustentada.

O pipeline faz uma chamada de roteiro, uma por slide e até um reparo por slide.
Extração de texto colado/Wikipedia acrescenta uma chamada. Tetos: `1 + 2*N`
ou `2 + 2*N`. Documento acrescenta até seis: teto `7 + 2*N`.
Não há melhor de N nem verificação de sustentação por outro modelo. Não há busca
de imagens nesta rodada. O adaptador confere os tokens do prompt contra o
contexto 4096 e recusa prompts que não deixam 512 tokens para a resposta.
Prompts excessivos e slides que continuam inválidos produzem erro, sem PPTX.

O resultado mostra miniaturas geométricas em Views, avisos do compilador e botões
para salvar por SAF ou compartilhar. **Exportar dados do teste** também aparece
após falha/cancelamento: JSON `slidedsl.custo.v1` com chamadas, timings, total,
aparelho e bateria antes/depois. Campos não disponíveis ficam `null`; temperatura
não é exposta pelo Expo Battery. Cancelar uma inicialização aguarda a API nativa
retornar para liberar o contexto; durante completion chama `stopCompletion`.

Evidências e limites de validação estão em `docs/APK_APP_RELATORIO.md`, na raiz
do projeto. Os testes de adaptadores simulam apenas as fronteiras nativas e não
substituem JNI, Wi-Fi, voz, SAF, PowerPoint e medição em aparelho real.

Documentos (APK 0.3.0): em **Escolher documento**, selecione PDF, DOCX, TXT ou MD;
também é possível **Compartilhar → SlideDSL** ou abrir o arquivo com o app no
Android. O nome aparece no pedido; com pedido vazio, o app apresenta os pontos
principais. Limites: 10 MB e 200 mil caracteres extraídos. TXT/MD aceitam UTF-8
e fallback Latin-1; DOCX preserva parágrafos e títulos; PDF usa PdfBox-Android
2.0.27.0 no módulo Expo local `modules/slidedsl-documents`, sem OCR. PDF escaneado
produz “PDF sem texto selecionável”. O prebuild deve incluir esse módulo e
`plugins/withDocuments.js`; Expo Go não o contém.

Cada documento vira trechos de até 900 caracteres. Pedidos específicos usam
TF-IDF; pedidos gerais distribuem até seis trechos entre seções, em ordem. Há uma
extração por trecho selecionado, sem truncar o documento aos primeiros 2600
caracteres. A amostragem não garante cobrir todos os detalhes. Fatos inventados
ou com citações ausentes são rejeitados. Nome, tipo, tamanho, caracteres, páginas
(PDF), trechos e fatos ficam no resultado e nos dados do teste. Paginação de
TXT/MD/DOCX é indisponível, pois depende de layout. Receber outro documento
durante uma geração o seleciona quando a operação atual termina. O original
permanece com seu provedor; a cópia privada é apagada ao trocar de documento.

Resultados desta rodada e pendências do aparelho: `docs/APK_DOCUMENTOS_RELATORIO.md`.

## Feira (APK 0.9.0)

Plano em `docs/PLANO_FEIRA.md`; medições e roteiro em `docs/RESULTADOS_FEIRA.md`. Na tela de resultado, cada slide tem:

- **Foto**: foto da galeria ou da câmera (reduzida para até 1600 px, sem EXIF); slide que não é de imagem vira slide de
  imagem. "Novo slide com foto" insere um slide antes da conclusão.
- **Usar documento**: PDF, DOCX, TXT, MD ou CSV. O tipo do slide sai do pedido ("resuma em tópicos", "compare",
  "faça um gráfico") ou do seletor. Gráfico com tabela no documento é montado sem IA; o resto lê até 2 trechos.
- **Uma caixa de edição** (0.9.0): escreva ou toque em "🎤 Falar" e depois em **Enviar**. O pedido passa primeiro pelo
  interpretador sem IA ("sobe", "o título é...", "põe uma foto", "exclui"); o que ele não reconhece vai para a IA
  refazer o slide. O app mostra o que entendeu e só aplica depois de **Confirmar**; "Pedir à IA" manda o mesmo texto
  para a IA quando o interpretador entendeu outra coisa.
- **Anexar foto** ao pedido (0.9.0): galeria ou câmera. A IA reescreve o slide com a instrução e a foto entra no
  resultado; só a foto, sem texto, é colocada sem IA.
- **↶ Desfazer / ↷ Refazer** (0.9.0): volta e avança pelas versões da apresentação inteira (até 30). Uma edição
  nova depois de desfazer descarta as versões à frente. O histórico é salvo junto da apresentação.
- **Carrossel de versões do slide** (0.9.0): cada edição de um slide guarda a versão anterior (até 10). Deslize a
  miniatura para os lados (ou use ‹ ›), veja "Versão 2 de 3" e toque em **Usar esta versão**; as outras continuam
  guardadas e a edição seguinte parte da escolhida. A troca entra no Desfazer da apresentação.
- **Minhas apresentações** (0.9.0): aba ao lado de Pedido, Modelo e Resultado. Cada apresentação gerada fica salva no
  aparelho (`files/apresentacoes/<id>/`), com as versões dos slides e o histórico; dá para abrir e continuar editando,
  compartilhar o .pptx, renomear e apagar (com confirmação). Serve de plano B: gere antes e abra na hora.
- **Abrir no Google Slides** (0.9.0): abre a lista de aplicativos do aparelho com o .pptx; escolha Google
  Apresentações (ou o Drive). O app não pede login do Google.

O modelo fica carregado entre a geração e as edições (5 min sem uso, ou 1 min em segundo plano, liberam a memória).
Na tela **Modelo**:

- **Modo feira**: modelo leve (0.6B LoRA, ou o 0.6B), até 5 slides e a estimativa de tempo tirada da última geração
  feita neste aparelho com esse modelo (sem geração anterior, não mostra estimativa).
- **Teste de velocidade**: "Medir velocidade neste aparelho" roda a chamada real de um slide (com gramática, 48 tokens)
  em cada ajuste do llama.rn. "Usar o ajuste do teste" vem **desligado**. No emulador (4 vCPUs), com a 0.8.1, "4 threads"
  baixou a soma das chamadas da geração de 341 s para 210 s e a edição de um slide de 68 s para 46 s (ver
  `docs/RESULTADOS_FEIRA.md`, Etapa 5). Ligue depois de rodar o teste no aparelho e compare duas gerações; a tela
  mostra o tempo real da última geração com o padrão e com o ajuste.
- **GPT com a sua chave (0.9.0)**: cole a chave da OpenAI, escolha o modelo (texto livre; padrão `gpt-5.4-mini`),
  toque em **Testar chave** e ligue "Usar o GPT (OpenAI) em vez do modelo local". A geração e as edições com IA
  passam a ir para a OpenAI com saída estruturada (`json_schema` estrito, o mesmo esquema por slide do modelo local).
  A chave fica só no aparelho, no `expo-secure-store` (Keystore no Android, Keychain no iOS); a tela mostra os 4
  últimos caracteres e a chave não entra nos dados exportados. Sem internet ou com chave recusada, o app avisa e
  oferece **Voltar ao modelo local**. O uso é cobrado na conta da OpenAI de quem colou a chave.
- **Modo feira, mais rápido (0.8.1)**: reparo só quando há erro, notas curtas, e as instruções do sistema já lidas
  ficam guardadas em `files/prefixos/` (até 4 arquivos de cerca de 90 a 125 MB com o 0.6B; apagados junto com o
  modelo). A 1ª geração depois de instalar ainda lê tudo; faça uma geração de ensaio antes da demonstração.
- **Tela ligada**: o app não segura a tela acesa. Com a tela apagada a geração para (visto no emulador); deixe o
  tempo de tela do celular no máximo durante a feira.
