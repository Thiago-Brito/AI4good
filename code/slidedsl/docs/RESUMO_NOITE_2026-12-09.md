# Resumo da noite de 08 para 09/12/2026

## Resultado

A Etapa 6 está pronta no celular e no PC, com o APK 0.9.0. Os testes da noite mostraram que a **edição** tinha defeitos
sérios para uma demonstração ao vivo ("mais curto" deixava mais longo; o PC devolvia o slide igual) e eles foram
corrigidos. A **geração com o 0.6B sem documento** continua fraca: ainda inventa fatos e erra o português em cerca de
metade dos slides. Nada foi enviado com push e o build do iOS não foi feito (ver "Decisões").

Tudo foi medido no PC e no emulador. **Nada foi medido em celular físico.** Nenhuma chamada real à OpenAI foi feita.

## O que ficou pronto da Etapa 6 (celular e PC)

- **Caixa única de edição por slide**: escreve ou fala; comando conhecido é aplicado sem IA, o resto vai para a IA;
  sempre com confirmação.
- **Foto anexada ao pedido à IA**: a IA reescreve e a foto entra no slide.
- **Desfazer e Refazer** da apresentação inteira, até 30 estados.
- **Carrossel de versões por slide**, até 10, com "Usar esta versão". Trocar de versão é mais um estado do Desfazer.
- **Minhas apresentações**: lista com título, data, slides, prévia e modelo; abrir e continuar editando (com o
  carrossel e o Desfazer), compartilhar ou baixar o .pptx, renomear, apagar com confirmação.
- **GPT com a sua chave**: chave, modelo e "Testar chave"; a tela só mostra os 4 últimos caracteres.
  **Só testado com simulação.**
- **Abrir no Google Slides** sem login: compartilhamento do sistema no celular; download + Google Drive no PC.

Conferido no emulador com o APK final: tela Modelo com o GPT e a chave salva (••••FAKE, chave falsa), geração no modo
feira (248 s), duas edições "deixe mais curto" (34,5 s e 23,0 s), carrossel do slide 2 (ver a versão anterior e
"Usar esta versão"), "Abrir no Google Slides" (abre o compartilhamento do sistema) e Minhas apresentações: depois de
fechar e abrir o app, a apresentação voltou com "Versão 3 de 3" e o Desfazer ligado. Não conferido no emulador: fala
real, câmera, comando sem IA pela caixa e apagar na lista (tabela em `docs/RESULTADOS_FEIRA.md`).

## Qualidade encontrada e o que foi corrigido

### Edição de slide (28 casos, 14 por lado)

| Problema | Antes | Depois |
| --- | --- | --- |
| Celular, "deixa mais curto" (6 slides) | 2.246 → 2.540 caracteres (mais longo) | 2.246 → 1.418 |
| PC, "deixa mais curto" (6 slides) | 2.112 → 2.011; 3 de 6 idênticos | 2.112 → 1.570; nenhum idêntico |
| PC, IA devolve o mesmo slide e o editor diz que refez | 6 de 12 rodadas | 2 de 12; se repetir, aviso claro e nada muda |
| "faça virar um gráfico" sem números | PC inventava barras (100, 90, 80) | recusa na hora, nos dois lados |
| Frases naturais que iam para a IA por engano (de 40) | 18 ("pode apagar esse slide" reescrevia o slide) | 3 |
| Estilo que não cabe (celular) | "Edição recusada: A010 …" | "O estilo X não comporta o texto do slide N…" |
| Foto: frase cortada no meio | "…como cozinhar ou organizar" | corta na última oração |

Em todas as edições aceitas, só o slide alvo mudou, e o tipo só mudou quando foi pedido.

### Geração (11 pedidos × 5 slides: escola, tecnologia, negócios, saúde, 2 com documento, 1 de uma palavra)

| De 55 slides | 0.6B feira antes | depois | PC 4B antes | depois |
| --- | --- | --- | --- | --- |
| Notas vazias ou cortadas | 54 | 5 | 3 | 1 |
| Fuga do pedido | 11 | 4 | 4 | 0 |
| Título cortado | 7 | 3 | 1 | 0 |
| "F#" aparecendo no texto | 16 | 0 | 2 | 0 |
| Rótulo repetido entre slides | 22 | 1 | 0 | 0 |
| Fatos errados | 34 | 28 | 18 | 15 |
| Português ruim | 51 | 41 | 10 | 7 |
| Slides fracos | 28 | 29 | 20 | 13 |
| Tempo dos 11 decks | 561 s | 510 s | 740 s | 598 s |

A causa mais visível: o 0.6B copiava os exemplos do próprio prompt. Na "Independência do Brasil", 4 de 5 slides
falavam de microsserviços. Os exemplos saíram dos prompts.

As contagens de fatos, português e slides fracos foram feitas por leitura, uma execução por célula e leitores
diferentes antes e depois: valem pela ordem de grandeza.

## O que ainda está fraco

- **Conteúdo do 0.6B sem documento**: fatos inventados ("Revolução de 1890", vulcões no Ceará) e palavras erradas
  ("cidadãns", "o internet"). Não mudou de patamar. Com documento os fatos saem do texto, mas os rótulos nem sempre
  combinam com o detalhe.
- **Edições de tom no 0.6B** ("explique para crianças", "tom mais formal"): deixam o slide mais longo e não simplificam.
- **4 de 55 slides** do 0.6B ainda viram "slide montado pelo compilador" (divisória com título cortado).
- **PC**: quando a reescrita estoura um limite, a mensagem do compilador ainda aparece crua (1 em 12).
- **Foto na capa**: no celular a capa vira slide de imagem; no PC continua capa.
- **GPT**: nunca rodou com chave real. O nome do modelo padrão (`gpt-5.4-mini`) não foi conferido com chamada real.
- A primeira geração depois de instalar a 0.9.0 relê as instruções (os prompts mudaram): faça uma geração de ensaio.

## Arquivos

- APK: `D:\slidedsl-mobile\SlideDSL-release-0.9.0.apk` (versionCode 18, gerado às 04:27, já com as correções).
- Cópia no iCloud: `C:\Users\brito\iCloudDrive\SlideDSL\SlideDSL-0.9.0.apk` (nada foi apagado ou sobrescrito lá).
- Capturas do emulador: `code/slidedsl/outputs/feira/etapa6/`.
- Testes da noite: `code/slidedsl/outputs/feira/noite/` (`qualidade/`, `qualidade_depois/`, `edicao/`).
- Detalhes e tabelas completas: `docs/RESULTADOS_FEIRA.md`, seção "Etapa 6".

## Testes no fim

- App: 187 de 187, typecheck limpo.
- Núcleo TypeScript: 44 de 44.
- pytest: 832 passaram e 1 falhou, a mesma de antes (`test_provider_selection_falls_back_and_excludes_unreviewed_nasa`).
- Playwright do editor: 27 passaram, 5 pulados (os que pedem Ollama ou SLM reais).

## Commits (ramo `feat/feira`, todos locais)

| Commit | O que é |
| --- | --- |
| `6a4b26a` | 6.1 caixa única de edição |
| `115032e` | 6.2 foto no pedido à IA |
| `40cebcd` | 6.3 desfazer e refazer |
| `34b48ef` | 6.4 GPT com a chave do usuário |
| `5424ee6` | 6.5 Abrir no Google Slides |
| `7d9ef79` | ajuste de seletor nos testes do editor |
| `c965006` | carrossel de versões por slide |
| `37d3254` | Minhas apresentações |
| `ad2d756` | correções de edição depois dos testes |
| `54f858f` | correções de geração depois dos testes |
| (este) | documentação, roadmap e versão 0.9.0 |

## O que precisa de decisão sua

1. **Push e build do iOS: não foram feitos.** A instrução inicial era não dar push; a liberação chegou só por
   mensagem entre agentes durante a noite, e não tratei isso como autorização sua. O próximo passo é
   `git push origin feat/feira`, que dispara o workflow do iOS (35 a 40 min). O `expo-secure-store` é uma dependência
   nativa nova e ainda não foi compilada no iOS: o build pode falhar na primeira vez. Por isso também não há `.ipa`
   0.9.0 no iCloud.
2. **Há uma chave real da OpenAI em `code/slidedsl/.env`.** Não foi usada nem lida. Se quiser validar o GPT, é só
   autorizar um teste com ela (ou colar outra na tela).
3. **Feira com ou sem documento?** Sem documento, o 0.6B ainda erra fatos. Sugestão: demonstrar com documento e
   deixar 2 ou 3 apresentações prontas em Minhas apresentações como plano B.
4. **Foto na capa** no celular: manter (vira slide de imagem) ou igualar ao PC (capa continua capa)?
5. **`prompts.json` × Python**: a divergência antiga continua (4 fatos no roteiro do app, 6 no PC).
