# Distopia · Rodada 8 — diagnóstico médico e sistemas públicos de saúde

## Pesquisador — buscas na web

- `site.nature.com 2025 AI medical diagnosis randomized trial subgroup safety ...`
- `confidence sequences time uniform nonparametric nonasymptotic inference Howard 2021 multiple testing ...`
- `https://www.gov.uk/government/publications/clinical-investigations-statistical-considerations/statistical-considerations`

## Dossiê

DOSSIÊ — diagnóstico médico e sistemas públicos de saúde

[F1] No ensaio randomizado MASAI, com 105.934 mulheres alocadas, a sensibilidade do rastreamento mamográfico foi de 80,5% com apoio de IA contra 73,8% no controle, mantendo especificidade de 98,5% nos dois grupos — fonte: [The Lancet, 2026](https://www.sciencedirect.com/science/article/pii/S014067362502464X).

[F2] Um estudo de 2025 em cinco bases de radiografias torácicas encontrou subdiagnóstico de grupos marginalizados por modelos de visão e linguagem, particularmente em intersecções como mulheres negras, evidenciando riscos que médias gerais podem ocultar — fonte: [Nature Medicine](https://pmc.ncbi.nlm.nih.gov/articles/PMC11939055/).

[F3] Um ensaio de apoio generativo à atenção primária publicado em 2026 encontrou melhorias na documentação e no planejamento terapêutico, mas não tinha poder estatístico para detectar eventos adversos graves raros — fonte: [Nature Medicine](https://www.nature.com/articles/s41591-026-04503-6).

[F4] A orientação da FDA de agosto de 2025 recomenda planos predeterminados de mudanças para dispositivos com IA, incluindo modificações previstas, protocolos de implementação e avaliação de seus impactos — fonte: [FDA](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence).

[F5] Sequências de confiança, formalizadas no trabalho de Howard e colaboradores de 2021, oferecem cobertura simultânea ao longo do tempo sob suas condições estatísticas, permitindo avaliações repetidas sem recorrer a intervalos convencionais a cada consulta — fonte: [The Annals of Statistics](https://doi.org/10.1214/20-AOS1991).

[F6] A orientação britânica de 30 de março de 2026 determina que comparações de subgrupos e análises intermediárias sejam consideradas no controle de multiplicidade e que margens de não inferioridade tenham justificativa clínica e estatística — fonte: [MHRA/GOV.UK](https://www.gov.uk/government/publications/clinical-investigations-statistical-considerations/statistical-considerations).

[F7] Essa mesma orientação explica que randomização reduz vieses de seleção e alocação, enquanto controles históricos podem atribuir ao dispositivo diferenças decorrentes de mudanças na prática médica — fonte: [MHRA/GOV.UK](https://www.gov.uk/government/publications/clinical-investigations-statistical-considerations/statistical-considerations).

**Resposta ao Juiz — proposta quantitativa, não regra universal:** supondo que valores positivos representem aumento de dano em pontos percentuais e que +1 seja uma margem clinicamente justificada, aplicar o limite também a cada subgrupo predefinido: suspender o uso no subgrupo quando seu limite inferior sequencial ultrapassar +1; se o intervalo cruzar +1, corrigir e investigar sob restrição de uso, sem declarar segurança; liberar a versão corrigida somente quando o limite superior ficar abaixo de +1. A estimativa pontual de +2, isoladamente, não informa qual condição foi atingida; eventos graves justificam pausa cautelar independentemente da significância.

Para identificação causal, pré-registrar desfecho, horizonte, subgrupos e versões; randomizar contra cuidado habitual contemporâneo, com avaliadores cegos e análise por intenção de tratar. Cada correção deve ser congelada antes de avaliação prospectiva em dados novos. Uma opção conservadora é distribuir um orçamento total de erro de 5% por todas as comparações e versões, por exemplo, \(\alpha_{v,g}=0{,}05/(2^vG)\), para versões \(v=1,2,\ldots\) e \(G\) comparações predefinidas, usando sequências de confiança válidas em cada uma: a soma dos orçamentos não supera 5%, sem reiniciar a tolerância a erro a cada atualização.

Os achados sustentam benefícios e riscos distributivos; não estabelecem velocidade de impacto até 2040, ausência de sofrimento ou intenção maldosa.

Lacunas: não foram informados o desfecho, a unidade dos “pontos”, a incerteza do +2, a gravidade dos eventos nem a justificativa clínica da margem +1; os estudos citados não confirmam transferência dos resultados ao SUS ou impactos até 2040.

### Fontes citadas

- [https://www.sciencedirect.com/science/article/pii/S014067362502464X](https://www.sciencedirect.com/science/article/pii/S014067362502464X)
- [https://pmc.ncbi.nlm.nih.gov/articles/PMC11939055/](https://pmc.ncbi.nlm.nih.gov/articles/PMC11939055/)
- [https://www.nature.com/articles/s41591-026-04503-6](https://www.nature.com/articles/s41591-026-04503-6)
- [https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence)
- [https://doi.org/10.1214/20-AOS1991](https://doi.org/10.1214/20-AOS1991)
- [https://www.gov.uk/government/publications/clinical-investigations-statistical-considerations/statistical-considerations](https://www.gov.uk/government/publications/clinical-investigations-statistical-considerations/statistical-considerations)

## Distopista (construtor)

A família que antes já não confiava nas mensagens agora encontra a mesma opacidade no posto de saúde: “o sistema não indicou investigação”. O argumento mais forte do Utopista é real: no MASAI, o apoio de IA elevou a sensibilidade de 73,8% para 80,5%, mantendo a especificidade [F1]. Mas esse benefício não garante segurança distributiva: já há subdiagnóstico de grupos marginalizados, particularmente mulheres negras, em modelos avaliados em radiografias torácicas [F2]. Na nossa alegoria até 2040, pacientes desses grupos poderiam acumular atrasos diagnósticos durante meses, enquanto gestores celebram médias melhores e profissionais perdem autonomia para contestar o fornecedor.

Ao Juiz: supondo dano em pontos percentuais e margem +1 clinicamente justificada, **+2 na estimativa do subgrupo não basta para decidir**. Suspenderia seu uso quando o limite inferior da sequência de confiança ultrapassasse +1; se o intervalo incluísse +1, caberiam correção e investigação com uso restrito, sem declaração de segurança; a versão corrigida só seria liberada com limite superior abaixo de +1. Eventos graves justificariam pausa cautelar. A identificação causal exigiria comparação randomizada contemporânea, intenção de tratar e desfechos, horizonte e subgrupos pré-registrados [F6–F7]. Cada versão seria congelada e avaliada prospectivamente em dados novos, com sequências válidas [F5] e orçamento conjunto de erro: por exemplo, αᵥ,ᵍ = 0,05/(2ᵛG), incluindo todas as comparações previstas, sem reiniciar os 5% após cada correção.

O impacto seria **rápido** na mudança das decisões e **lento e silencioso** na acumulação de diagnósticos perdidos; **doloroso** para quem espera tratamento; eticamente **prejudicial**, mesmo com intenção benéfica. O sinal observável hoje é a coexistência de ganhos médios [F1] com desigualdades diagnósticas [F2] e estudos sem poder para detectar eventos graves raros [F3]. A distopia começa quando essa incerteza vira autorização permanente e a população perde meios de contestar decisões sobre o próprio corpo.

## Utopista (contraponto)

O Distopista acerta no risco central: uma média melhor pode esconder dano a grupos marginalizados [F2]. Mas a perda de autonomia profissional e a submissão permanente ao fornecedor são hipóteses, não resultados demonstrados pelo dossiê. Também não podemos transferir diretamente os problemas das radiografias torácicas para a mamografia: o MASAI demonstra benefício naquele ensaio [F1]. A prevenção concreta seria condicionar contratos públicos à auditoria por subgrupo, ao direito de contestação clínica e à suspensão efetiva quando os critérios de segurança falharem.

Ao Juiz: supondo dano em pontos percentuais e margem +1 clinicamente justificada, **a média não absolve o subgrupo**. Com estimativa +2, suspenderia o uso nesse grupo se o limite inferior sequencial ultrapassasse +1; se o intervalo contivesse +1, restringiria o uso e exigiria correção; só autorizaria retomada com limite superior abaixo de +1. Eventos graves permitiriam pausa cautelar [F6]. Para identificar causalidade, cada versão congelada enfrentaria controle contemporâneo randomizado, análise por intenção de tratar e desfecho, horizonte e subgrupos pré-registrados [F7]. Sequências de confiança válidas para o desenho [F5], com orçamento conjunto **αᵥ,ᵍ = 0,05/(2ᵛG)** para todas as comparações e versões, controlariam o erro sem renovar os 5% a cada atualização; mudanças seguiriam plano previamente documentado [F4].

Num cenário proposto, uma rede pública poderia avaliar isso durante **12 meses**, antes de expandir: pacientes ganhariam investigação mais oportuna se o benefício fosse confirmado localmente, com proteção explícita dos grupos vulneráveis. O efeito poderia chegar rapidamente às decisões, enquanto danos surgiriam lenta e silenciosamente; reduzir sofrimento seria benefício a verificar, nunca promessa de impacto indolor [F3]. Até 2040, esse caminho pode ampliar saúde e liberdade, sob uma condição necessária: gestores precisam ter obrigação e capacidade de interromper uma ferramenta que prejudica pacientes, mesmo quando sua média parece boa.

## Cidadão — IA local (qwen3:4b-instruct, num_ctx 8192)

Se o Distopista estiver certo, minha família perde confiança no sistema de saúde. O médico diz “não houve investigação” sem explicar por quê, e eu não sei se é verdade ou não. Meu filho, que tem problemas de saúde, começa a achar que o diagnóstico é só uma máquina que não entende o que é humano. O celular da casa mostra mensagens que parecem reais, mas ninguém diz se foram feitas por IA ou por alguém. Isso me deixa triste porque, quando a gente perde a confiança, perde também a paz de espírito. O que muda é que eu não sei mais o que é verdade, e as decisões sobre saúde ficam entre mãos que não me explicam.

O Distopista me convenceu mais porque mostrou como a IA pode fazer o mal sem gritar — com silêncio, com lentidão, com dano que ninguém vê. A gente acredita em coisas que não são reais, e isso deixa as pessoas tristes e com medo. A pergunta que me deu é: **por que não há uma caixa vermelha, clara e simples, em cada mensagem médica, que diga se foi feita por IA ou por um profissional real?** Sem isso, o sistema continua escondendo erros e deixando os pacientes sozinhos com diagnósticos que podem estar errados.

Mas eu ainda não entendo: **como saber se uma IA está realmente ajudando ou apenas copiando o que já existe, sem ver o que cada pessoa sente, como dor, medo ou esperança?**

_Filtro de qualidade: tentativa 1 (temp 0.7): aceita_

## Juiz — veredito

**Notas:** Utopista 9/10 · Distopista 9/10 · mais plausível: **empate**

As citações foram conferidas contra o dossiê fornecido, sem verificação independente dos documentos externos. F1 sustenta os números apresentados pelo Distopista e o benefício de sensibilidade mencionado pelo Utopista, restrito ao ensaio de mamografia. F2 sustenta subdiagnóstico nos modelos e bases de radiografias avaliados; não demonstra desigualdade no MASAI nem no SUS. O Distopista não afirma diretamente essa transferência, mas sua expressão 'coexistência de ganhos médios com desigualdades' precisa preservar a distinção entre estudos. F3 sustenta insuficiência de poder para eventos graves raros naquele ensaio, sem demonstrar ocorrência desses eventos ou impacto necessariamente doloroso. F4 corresponde à proposta de mudanças previamente documentadas. F5 fundamenta cobertura sequencial sob condições estatísticas. F6 sustenta multiplicidade e justificação das margens; F7 sustenta randomização e controles contemporâneos. A citação de F6 pelo Utopista após a pausa cautelar não encontra apoio explícito no resumo: essa pausa é uma proposta prudencial, não uma regra demonstrada pela fonte.

Ambos respondem bem à pergunta: distinguem estimativa pontual de evidência, impedem que a média compense dano ao subgrupo, especificam suspensão, restrição e retomada e propõem avaliação prospectiva de versões congeladas. O orçamento apresentado soma no máximo 5% para v começando em 1 e G comparações por versão, desde que todas as comparações relevantes estejam abrangidas e cada sequência mantenha sua validade. Dependência entre comparações não invalida, por si só, essa soma conservadora. Contudo, distribuir alfa não resolve identificação causal, falta de poder ou validade dos intervalos após adaptações. Intenção de tratar identifica o efeito da atribuição à estratégia avaliada, condicionado ao desenho e ao tratamento adequado de perdas e mudanças de conduta.

As duas notas são 9 pela resposta quantitativa consistente e pela separação entre evidência e hipótese. Faltam desfecho operacional, justificativa concreta da margem, precisão necessária por subgrupo e condições assistenciais durante a restrição. Há empate de plausibilidade: os dados estabelecem benefícios específicos e riscos distributivos, mas não demonstram nem a trajetória distópica até 2040 nem a eficácia institucional da prevenção proposta. O cenário solicitado pelo orquestrador e a preferência do Cidadão não contam como evidência.

| Eixo | Leitura do Juiz |
| --- | --- |
| rápido / lento | Ambos propõem efeitos rápidos nas decisões clínicas e danos possivelmente lentos; o dossiê não quantifica essa velocidade. |
| silencioso / estrondoso | Predomina o impacto silencioso, com erros e desigualdades potencialmente ocultos pelas médias, sem evidência de manifestação estrondosa. |
| doloroso / indolor | Atrasos podem ampliar sofrimento e melhores diagnósticos podem reduzi-lo, mas nenhum lado demonstra uma trajetória global dolorosa ou indolor. |
| benéfico / maldoso | Há benefícios e efeitos prejudiciais possíveis, enquanto intenção maldosa não é demonstrada e intenção benéfica não garante segurança. |

**Falhas do Utopista:**
- Associa a pausa cautelar por eventos graves a F6, embora o resumo dessa fonte não estabeleça essa regra.
- Auditoria, contestação e suspensão contratual são propostas pertinentes, mas sua execução e eficácia no sistema público permanecem sem demonstração.
- O prazo proposto de 12 meses não vem acompanhado de cálculo de informação suficiente para subgrupos ou eventos raros.
- Não há falácia central demonstrada: os benefícios futuros são apresentados como condicionais.

**Falhas do Distopista:**
- A proximidade entre F1 e F2 pode sugerir benefício médio e desigualdade dentro do mesmo sistema; são resultados de aplicações e estudos diferentes.
- A passagem de erros diagnósticos à perda de autonomia profissional e contestação depende de mecanismos institucionais ainda não demonstrados.
- Não especifica como garantir atendimento alternativo seguro aos pacientes durante restrição ou suspensão.
- Não há ladeira escorregadia estabelecida como argumento factual: a trajetória negativa é explicitamente hipotética.

**Alegações sem fonte:**
- Atrasos acumulados durante meses, celebração seletiva de médias e perda de autonomia frente ao fornecedor são hipóteses do Distopista sem demonstração no dossiê.
- O dossiê não estabelece que 12 meses sejam suficientes para decidir expansão com segurança.
- A eficácia de auditoria contratual e contestação clínica na prevenção do cenário distópico ainda precisa ser testada.
- A pausa cautelar por gravidade é uma proposta normativa defensável, mas não está explicitamente fundamentada em F6 no material fornecido.
- A reação do Cidadão não demonstra que ausência de identificação de IA cause ocultação de erros; identificar autoria também não comprova correção clínica.

**Sinais de alerta:**
- Melhora da média acompanhada de piora persistente em subgrupos.
- Uso prolongado sob incerteza sem prazo, informação mínima ou alternativa assistencial.
- Atualizações implantadas sem congelamento da versão e avaliação prospectiva válida.
- Renovação dos 5% de erro a cada correção ou exclusão de comparações desfavoráveis.
- Eventos graves, contestação clínica ineficaz e gestores incapazes de executar a suspensão.

**Pontos sensíveis:**
- Definição do dano, horizonte de acompanhamento, unidade dos pontos e justificativa clínica da margem +1.
- Proteção de subgrupos pequenos e interseccionais sem confundir ausência de significância com segurança.
- Cobertura do orçamento de erro para média geral, subgrupos, desfechos e todas as versões avaliadas.
- Validade das sequências diante de adaptações, perdas de acompanhamento e mudanças na prática clínica.
- Atendimento alternativo, acesso e consequências distributivas da suspensão por subgrupo.
- Transferência dos achados ao SUS e capacidade efetiva de auditar, contestar e interromper contratos.

**Pergunta para a próxima rodada:** Se o subgrupo permanecer com estimativa de +2 e intervalo cruzando +1 após 12 meses, enquanto a suspensão também puder atrasar diagnósticos, qual regra pré-registrada limitará o tempo de uso restrito e decidirá entre continuar, substituir ou suspender, e como vocês estimarão causalmente o dano líquido de cada alternativa sem reiniciar o orçamento de erro?

<details><summary>Raciocínio do Juiz (resumo devolvido pela API)</summary>

**Avalio a cobertura das fontes**
**Confiro citações e estruturo a análise**
**Ajusto citações e cenários**

</details>
