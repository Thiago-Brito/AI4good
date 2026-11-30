# Seminário 2 do SlideDSL: demo, GLC, custo, falha e o que mudou desde o sem1

## Demo de ponta a ponta do SlideDSL
Na demo, quem usa o SlideDSL é um estudante que precisa apresentar o próprio trabalho. A entrada do SlideDSL é um pedido em texto, como "Seminário em 6 slides sobre o meu projeto"; com ele, o SlideDSL pode buscar fatos na web ou usar arquivos de base enviados pelo estudante. Na demo, junto com o pedido vai um arquivo curto de anotações do seminário, em Markdown, com cerca de 4 mil caracteres, sem pesquisa na web, porque os números medidos só existem nesse arquivo. A saída da demo é um PowerPoint editável, com as fontes nas notas do apresentador. Com essa saída, o estudante abre o arquivo no editor, corrige o texto e apresenta, em vez de montar os slides do zero.

## Como a GLC do SlideDSL funciona, com exemplo
A GLC do SlideDSL funciona em quatro etapas.
Etapa 1, a regra: na GLC, numeros: "numeros" "{" titulo valor+ "}" e valor: "valor" STRING STRING, ou seja, cada valor tem o número e a legenda.
Etapa 2, o modelo escreve: numeros { titulo "A demo levou 160 s" valor "160 s" "tempo total da demo" }.
Etapa 3, o analisador LALR confere: se o modelo escreve só valor "160 s", sem a legenda, o slide é recusado com o erro P001 e volta ao modelo para correção.
Etapa 4, o compilador desenha: só o texto aceito vira slide; posições, fontes e cores são calculadas pelo compilador, e não pelo modelo.
Sem a GLC, a geração direta da DSL de baixo nível teve 0 de 5 programas válidos.

## O analisador LALR que confere a GLC do SlideDSL
O analisador LALR é o programa que lê o texto do modelo e confere se ele segue a GLC, como um corretor de gramática rígido: ou o texto é aceito, ou é recusado. LALR quer dizer Look-Ahead, Left-to-right, Rightmost derivation: ele lê o texto da esquerda para a direita uma vez só, olha o próximo token para escolher a regra e junta os pedaços de baixo para cima, por exemplo "valor" "160 s" "tempo total da demo" vira um valor, titulo e valor viram um slide de numeros. No exemplo sem legenda, depois de valor "160 s" ele espera outra STRING, encontra "}" e para com o erro P001, informando linha e coluna. O SlideDSL usa a biblioteca Lark, em Python, com a GLC no arquivo slidedsl_alto.lark. O resultado é determinístico: o mesmo texto recebe sempre a mesma resposta.

## Custo medido: modelo local contra API paga
A mesma demo foi medida dos dois jeitos na mesma máquina: Windows 10, Intel Core i5-10400, 16 GB de RAM e GPU RTX 3060 de 12 GB, commit 168c29f com alterações locais. Modelo local, Qwen3 4B no Ollama: 160 s, 44 chamadas, 70.154 tokens de entrada e 10.901 de saída, sem cobrança por token; o custo é ocupar a máquina: pico de 61 MB de RAM no SlideDSL e 4.639 MB de VRAM na GPU. API paga, gpt-5.4-mini da OpenAI: 65,7 s, 29 chamadas, 35.141 tokens de entrada e 6.311 de saída, custo de US$ 0,051 pelos preços de 01/11/2026 (US$ 0,75 por milhão de tokens de entrada e US$ 4,50 por milhão de saída), sem usar a GPU. A API paga foi 2,4 vezes mais rápida e cobra por token; o modelo local é mais lento e paga em tempo, GPU e energia, que não foi medida.

## Custo da API paga sem e com a GLC de alto nível
Numa comparação medida em 01/11/2026 com a API paga, modelo gpt-4.1-mini, 4 temas e uma execução por tema, o mesmo pedido virou slides de dois jeitos. Sem a GLC de alto nível, o modelo escreveu a DSL de baixo nível inteira: em média US$ 0,0081 por deck, 2.784 tokens de saída, 3 chamadas e 17,4 s; os 4 decks abriram, mas com 28 avisos, 26 deles de texto saindo da caixa. Com a GLC de alto nível, a SlideDSL Alto: em média US$ 0,0071 por deck, 1.793 tokens de saída, 9,25 chamadas e 20,7 s; 3 de 4 decks válidos, com 1 erro e 2 avisos. A GLC de alto nível custou 12% menos e quase acabou com o texto saindo da caixa, porque o modelo escreve menos e o compilador calcula o layout; em troca, fez mais chamadas e levou mais tempo.

## Falha do SlideDSL mostrada de propósito
A falha aparece quando a entrada é grande: o artigo completo do TCC, com 138 mil caracteres. O que saiu da falha: depois de 298 s e 52 chamadas, nenhum PowerPoint, porque o slide de números trouxe "08–12/10/2026" e "Qwen3 4B" no lugar de números e o texto não coube no cartão (erro A010). O que devia sair: um slide de números com um valor medido do artigo, como "0 de 5" programas válidos na geração direta. Quem sofre a falha é o estudante, que espera 298 s e fica sem arquivo. A falha revela que o tamanho do texto só é conferido no fim, e não durante a escrita de cada slide.

## O que mudou desde o sem1 no SlideDSL
Desde o sem1, melhorou a qualidade dos slides gerados. Agora o SlideDSL recusa e manda reescrever o slide com item repetido e a comparação com lados chamados só de "X" e "Y", e o rodapé mostra o nome do documento de onde veio o fato. Os documentos do estudante viraram mais uma fonte, ao lado da pesquisa na web, e cada fato precisa ter um trecho literal do documento. E o deck agora vai direto para o Google Slides: o estudante clica no botão, confirma o login do Google e recebe o link de uma apresentação nova e editável no próprio Drive.
