// Qualidade do conteúdo na geração (testes da noite de 09/12/2026), com modelo simulado.
// As mesmas regras existem no PC: tests/test_qualidade_feira.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import {generate, tidyTitle, tidyOutline, completeNotes, outlineLeak, fixOutlineLeaks, requestMessage, dropRepeats, literalizeDetails, dedupeOutlineMessages,
  OUTLINE_MESSAGE_MAX} from '../outputs/tests/pipeline/generate.js';
import {prompts, schemaWithFacts} from '../outputs/tests/pipeline/contracts.js';
import {stripFactIds, cleanNotes, cleanVisible} from '../outputs/tests/pipeline/editorial.js';
import {splitSentences} from '../outputs/tests/pipeline/sentences.js';

const usage = {input_tokens: 100, output_tokens: 50, prefill_ms: 20, decode_ms: 30, timings: {prompt_ms: 20, predicted_ms: 30}};
const q = s => JSON.stringify(s);
function toAlto(kind, d) {
  const lines = [`${kind} {`, `  titulo ${q(d.titulo)}`];
  if (kind === 'capa') lines.push(`  subtitulo ${q(d.subtitulo ?? '')}`, `  autor ""`);
  for (const i of d.itens ?? []) lines.push(`  item ${q(i.rotulo)} ${q(i.detalhe)}`);
  for (const l of d.lados ?? []) lines.push(`  lado ${q(l.nome)} {`, ...l.itens.map(i => `    item ${q(i.rotulo)} ${q(i.detalhe)}`), '  }');
  lines.push(`  notas ${q(d.notas ?? '')}`, '}');
  return lines.join('\n');
}
const item = (rotulo, detalhe) => ({rotulo, detalhe});
const ITENS = [item('Grito do Ipiranga', 'Dom Pedro declarou a separação de Portugal às margens do riacho.'),
  item('Reconhecimento externo', 'Outros países aceitaram o novo império nos anos seguintes.'),
  item('Primeira constituição', 'O imperador outorgou a carta que organizou o novo Estado.')];
/** Modelo simulado: `outline(o)` altera o roteiro; `slide(i, tipo)` devolve o conteúdo do slide (ou nada, para o padrão). */
class Mock {
  constructor({outline, slide} = {}) { Object.assign(this, {outline, slide}); this.inputs = []; }
  async complete(input) {
    this.inputs.push(input);
    if (input.schema.properties.slides) {
      const n = input.schema.properties.slides.minItems;
      const o = {titulo: 'A Independência do Brasil', slides: Array.from({length: n}, (_, i) => ({
        tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : i % 2 ? 'topicos' : 'etapas',
        mensagem: `O país se separou de Portugal, parte ${i + 1}`, objetivo: 'Como o país se separou de Portugal?'}))};
      this.outline?.(o);
      return {text: JSON.stringify(o), usage};
    }
    const i = Number(input.user.match(/Escreva o slide (\d+)/)[1]), kind = input.user.match(/\(tipo (\w+)\)/)[1];
    const d = this.slide?.(i, kind) ?? (kind === 'capa' ? {titulo: 'O Brasil se separou de Portugal', subtitulo: 'Como foi a separação', notas: 'Abra pelo contexto.'}
      : {titulo: `O país ganhou um governo próprio ${i}`, itens: ITENS.map(it => item(`${it.rotulo} ${i}`, `${it.detalhe.slice(0, -1)} ${i}.`)), fontes: [], notas: 'Explique cada passo.'});
    return {text: input.grammar ? toAlto(kind, d) : JSON.stringify({autor: '', fontes: [], ...d}), usage};
  }
}
const base = (model, extra = {}) => ({model, request: 'A Independência do Brasil', slides: 5, source: {mode: 'none'}, ...extra});
const feira = (model, extra = {}) => base(model, {slideMode: 'gramatica_limites', fast: true, ...extra});
const semAviso = s => (s.notes ?? '').replace('conteúdo sem fontes\n', '');

test('prompts sem assunto copiável nem o marcador "F#"', () => {
  const text = JSON.stringify([prompts.outline_system, prompts.outline_system_imagens, prompts.content_system, prompts.kind_rules]);
  for (const term of ['icrosserv', 'onolito', 'plataforma', 'F#', 'loja online', 'imóvel']) assert.ok(!text.includes(term), term);
});

test('vazamento de exemplo do prompt no roteiro: mensagem trocada pela do pedido, sem nova chamada', async () => {
  const request = 'A Independência do Brasil';
  assert.ok(outlineLeak('Microsserviços são plataformas que atendem a qualquer pessoa', request));
  assert.ok(outlineLeak('A independência do Brasil começa com a criação de microsserviços', request));  // termo forte basta
  assert.ok(outlineLeak('A plataforma cresce 30% ao ano', 'vulcões'));  // termo comum, sem nada do pedido
  assert.ok(!outlineLeak('A plataforma de streaming explica a independência', request));  // tem palavra do pedido
  assert.ok(!outlineLeak('Microsserviços escalam por parte', 'Monolito ou microsserviços para uma startup'));
  assert.ok(!outlineLeak('Dom Pedro declarou a independência em 1822', request));
  assert.equal(requestMessage('vulcões.', 'topicos'), 'Vulcões: pontos principais');
  const fixed = fixOutlineLeaks({titulo: 'Microsserviços no Brasil', slides: [{tipo: 'capa', mensagem: 'A independência mudou o país', objetivo: 'x'},
    {tipo: 'comparacao', mensagem: 'Microsserviços em ambientes digitais', objetivo: 'y'}]}, request);
  assert.equal(fixed.titulo, request);
  assert.deepEqual(fixed.slides.map(s => s.mensagem), ['A independência mudou o país', 'A Independência do Brasil: dois lados']);
  const model = new Mock({outline: o => { o.slides[1].mensagem = 'Microsserviços são plataformas para qualquer pessoa'; o.slides[2].objetivo = 'Por que microsserviços importam?'; }});
  const result = await generate(base(model));
  assert.deepEqual(result.outline.slides.map(s => s.mensagem).slice(1, 3), ['A Independência do Brasil: pontos principais', 'A Independência do Brasil: como acontece']);
  assert.equal(result.calls.filter(c => c.stage === 'roteiro').length, 1);
  assert.ok(model.inputs.slice(1).every(x => !/icrosserv/.test(x.user)));
});

test('pedido de até 3 palavras, sem fatos: o roteiro recebe a linha de tema amplo', async () => {
  const curto = new Mock();
  await generate(base(curto, {request: 'vulcões'}));
  assert.ok(curto.inputs[0].user.includes(`Pedido: vulcões\n${prompts.short_request_hint}\nNúmero de slides: 5`));
  assert.match(prompts.short_request_hint, /não troque nem restrinja o tema/);
  const longo = new Mock();
  await generate(base(longo));
  assert.ok(!longo.inputs[0].user.includes(prompts.short_request_hint));
});

test('"F#" e restos de citação saem do texto visível e das notas; a citação válida fica em fontes', () => {
  const cases = [
    ['O processo começa com a lei, conforme definido em F#.', [], 'O processo começa com a lei.'],
    ['A adoção cresce, como em ações de 2023 (F#)', [], 'A adoção cresce, como em ações de 2023'],
    ['Há atividade no Mar Sunda, conforme registros de F#.', [], 'Há atividade no Mar Sunda.'],
    ['A vacina protege, conforme evidenciado em F# (F1).', [], 'A vacina protege.'],
    ['F# indica que o sono reduz a ansiedade', [], 'O sono reduz a ansiedade'],
    ['Segundo o F#, o uso cresce.', [], 'O uso cresce.'],
    ['Reservas de água doce diminuem de forma contínua, conforme em.', ['F1'], 'Reservas de água doce diminuem de forma contínua.'],
    ['A observação permite ajustes nas plantas, conforme o, garantindo a produção.', ['F1'], 'A observação permite ajustes nas plantas, garantindo a produção.'],
    ['O uso cresceu 30% (F7).', ['F1'], 'O uso cresceu 30%.'],  // ID que não existe, em contexto de citação
    ['O uso cresceu, conforme F7.', [], 'O uso cresceu.'],
    ['Carro de F1 usa telemetria', [], 'Carro de F1 usa telemetria'],  // nome próprio fica
    ['A Fórmula 1 (F1) usa telemetria', [], 'A Fórmula 1 (F1) usa telemetria'],
    ['Ele chegou em segundo.', [], 'Ele chegou em segundo.'],
  ];
  for (const [text, ids, expected] of cases) assert.equal(stripFactIds(text, ids), expected, text);
  assert.equal(cleanNotes('O valor 9 é diretamente mencionado em F2. A expansão ocorreu entre março e junho.', ['F1', 'F2']), 'A expansão ocorreu entre março e junho.');
  assert.equal(cleanNotes('O fato F1 confirma a data inicial', ['F1']), 'O fato confirma a data inicial');
  const slide = {kind: 'topicos', title: 'A horta cresceu (F#)', sources: ['F2'], notes: 'Os 9 canteiros estão em F2. Fale da merenda.',
    items: [{label: 'Canteiros', detail: 'Eram 9 canteiros em junho, conforme F2.'}, {label: 'Produção', detail: 'Foram 48 kg de alimentos (F2).'}]};
  cleanVisible(slide, ['F2'], 'horta');
  assert.equal(slide.title, 'A horta cresceu'); assert.equal(slide.notes, 'Fale da merenda.');
  assert.deepEqual(slide.items.map(i => i.detail), ['Eram 9 canteiros em junho.', 'Foram 48 kg de alimentos.']);
  assert.deepEqual(slide.sources, ['F2']);
});

test('título que parou no meio da frase termina numa frase completa; título inteiro não muda', () => {
  const cases = [
    // perto do limite de 80 (a gramática fechou o texto): palavras soltas saem e corta na última pausa com metade do texto
    ['O ciclo da água é um processo natural que os alunos podem entender com base', 'O ciclo da água é um processo natural'],
    ['Inteligência artificial é mais do que máquinas; é o uso de dados e lógica para', 'Inteligência artificial é mais do que máquinas'],
    ['A internet é uma rede de comunicação global que conecta milhões de dispositivos', 'A internet é uma rede de comunicação global'],
    // pausa cedo demais (menos da metade): só as palavras soltas saem
    ['Microsserviços são plataformas que atendem a qualquer pessoa com acesso a', 'Microsserviços são plataformas que atendem a qualquer pessoa com acesso'],
    ['A vacinação é essencial para proteger a saúde coletiva em populações com risco', 'A vacinação é essencial para proteger a saúde coletiva em populações com risco'],
    // longe do limite: só a palavra solta do fim
    ['O sono é essencial para', 'O sono é essencial'],
    ['O sono é necessário para regulação do sistema nervoso e memória', 'O sono é necessário para regulação do sistema nervoso e memória'],
    ['Como um sistema de saúde pode usar inteligência artificial para prever doenças?', 'Como um sistema de saúde pode usar inteligência artificial para prever doenças?'],
    ['A equipe confere cada entrega', 'A equipe confere cada entrega'],
  ];
  for (const [title, expected] of cases) assert.equal(tidyTitle(title), expected, title);
  assert.equal(tidyTitle(null), null);
});

test('roteiro: mensagem limitada no schema, cortada no limite perde a palavra partida e vira frase completa', async () => {
  const schema = schemaWithFacts(prompts.outline_schemas['5'].without_facts, []);
  schema.properties.slides.items.properties.mensagem.maxLength = OUTLINE_MESSAGE_MAX;
  const cut = 'A água está mudando: ela evapora, condensa, precipita, infiltra, transpira e volta ao estado líquido, mas o ciclo é'.slice(0, OUTLINE_MESSAGE_MAX);
  assert.equal(cut.length, OUTLINE_MESSAGE_MAX);
  const out = tidyOutline({titulo: 'Água', slides: [{tipo: 'capa', mensagem: cut, objetivo: 'Por que o ciclo muda?'},
    {tipo: 'topicos', mensagem: 'O ciclo tem cinco etapas', objetivo: 'Quais são as etapas?'}]}, schema, 'O ciclo da água');
  assert.equal(out.slides[0].mensagem, 'A água está mudando: ela evapora, condensa, precipita, infiltra, transpira');
  assert.equal(out.slides[1].mensagem, 'O ciclo tem cinco etapas');
  const model = new Mock();
  await generate(base(model));
  assert.equal(model.inputs[0].schema.properties.slides.items.properties.mensagem.maxLength, OUTLINE_MESSAGE_MAX);
  assert.equal(prompts.outline_schemas['5'].without_facts.properties.slides.items.properties.mensagem.maxLength, 160);  // o contrato exportado não muda
});

test('slide: título pendurado do modelo é aparado na geração', async () => {
  const model = new Mock({slide: (i, kind) => i === 2 ? {titulo: 'O Brasil passou a ter um governo próprio que organizou todo o país com base', itens: ITENS, notas: 'Explique.'} : null});
  const result = await generate(feira(model));
  // "base" não está no pedido nem no roteiro: a palavra cortada e o "com" pendurado saem, e sobra uma frase completa.
  assert.equal(result.deck.slides[1].title, 'O Brasil passou a ter um governo próprio que organizou todo o país');
});

test('roteiro com a mesma mensagem em vários slides: a repetida ganha um ângulo do pedido, sem nova chamada', async () => {
  const same = 'A internet é uma rede de comunicação global';
  const out = dedupeOutlineMessages({titulo: 'Internet', slides: ['capa', 'topicos', 'topicos', 'comparacao', 'conclusao'].map(tipo => ({tipo, mensagem: same, objetivo: 'x'}))}, 'Como funciona a internet');
  assert.deepEqual(out.slides.map(s => s.mensagem), [same, 'Como funciona a internet: o que é', 'Como funciona a internet: exemplos',
    'Como funciona a internet: por que importa', 'Como funciona a internet: o que levar daqui']);  // "como funciona" já está no pedido
  const distinct = {titulo: 'x', slides: [{tipo: 'capa', mensagem: 'Um', objetivo: 'x'}, {tipo: 'conclusao', mensagem: 'Dois', objetivo: 'y'}]};
  assert.deepEqual(dedupeOutlineMessages(distinct, 'pedido').slides, distinct.slides);
  const model = new Mock({outline: o => o.slides.forEach(s => { s.mensagem = same; })});
  const result = await generate(feira(model, {request: 'vulcões'}));
  assert.deepEqual(result.outline.slides.map(s => s.mensagem), [same, 'Vulcões: o que é', 'Vulcões: como funciona', 'Vulcões: exemplos', 'Vulcões: o que levar daqui']);
  assert.equal(result.calls.length, 6);
});

test('modo feira: notas até a última frase completa; sem frase completa, o objetivo do roteiro; pedido de 1 frase curta', async () => {
  assert.equal(completeNotes('O processo foi gradual. Houve influência de ide'), 'O processo foi gradual.');
  assert.equal(completeNotes('Compare monolito vs. microsserviço em cada caso, sem pontua'), '');
  assert.equal(completeNotes('Frase completa.'), 'Frase completa.');
  assert.equal(completeNotes(''), '');
  assert.equal(cleanNotes('O fato F1 confirma que o sono é essencial para o crescimento.', []), 'O sono é essencial para o crescimento.');
  const model = new Mock({slide: (i, kind) => i === 2 ? {titulo: 'O país ganhou um governo próprio', itens: ITENS, notas: 'A separação foi negociada com Portugal. O processo foi gradual, com influências de ide'}
    : i === 3 ? {titulo: 'A separação teve etapas claras', itens: ITENS.map(it => item(`${it.rotulo} depois`, `${it.detalhe} Depois.`)), notas: 'os microsserviços atendem a qualquer pessoa com internet, independentemente do dispositivo usado'} : null});
  const result = await generate(feira(model));
  assert.equal(semAviso(result.deck.slides[1]), 'A separação foi negociada com Portugal.');
  assert.equal(semAviso(result.deck.slides[2]), 'Como o país se separou de Portugal?');
  for (const s of result.deck.slides) assert.match(semAviso(s), /[.!?]$/);
  const slideCalls = model.inputs.filter(x => /Escreva o slide/.test(x.user));
  assert.ok(slideCalls.every(x => /Em notas, escreva 1 frase curta e completa/.test(x.user)));
  // Modo feira: sem o bloco "Itens já escritos" (o 0.6B copiava os rótulos da lista); no modo normal ele continua.
  assert.ok(slideCalls.every(x => !/Itens já escritos/.test(x.user)));
  // Fora do modo feira o pedido não muda e as notas do modelo ficam como vieram.
  const normal = new Mock({slide: model.slide});
  const full = await generate(base(normal, {slideMode: 'gramatica_limites'}));
  assert.ok(normal.inputs.every(x => !/1 frase curta/.test(x.user)));
  assert.ok(normal.inputs.some(x => /Itens já escritos em outros slides/.test(x.user)));
  assert.match(semAviso(full.deck.slides[1]), /influências de ide$/);
});

test('repetição: item com rótulo de outro slide sai se sobram 2; detalhe repetido no slide some, também nos lados e na conclusão', async () => {
  const anterior = {kind: 'topicos', title: 'x', items: [{label: 'Conhecimento do bairro', detail: 'A vizinhança indica o melhor ponto.'}, {label: 'Acesso à comunidade', detail: 'O ponto fica perto da praça.'}]};
  const slide = {kind: 'etapas', title: 'y', items: [{label: 'Conhecimento do bairro', detail: 'Outro texto sobre o bairro.'}, {label: 'Montar o cardápio', detail: 'Defina cinco lanches.'},
    {label: 'Comprar equipamentos', detail: 'Chapa e geladeira primeiro.'}]};
  assert.deepEqual(dropRepeats(slide, [anterior]).items.map(i => i.label), ['Montar o cardápio', 'Comprar equipamentos']);
  // Só sobrariam menos de 2: tira o que dá e mantém o mínimo.
  const todos = {kind: 'etapas', title: 'y', items: [{label: 'Conhecimento do bairro', detail: 'a'}, {label: 'Acesso à comunidade', detail: 'b'}, {label: 'Novo item', detail: 'c'}]};
  assert.deepEqual(dropRepeats(todos, [anterior]).items.map(i => i.label), ['Conhecimento do bairro', 'Novo item']);
  // Conclusão com 3 itens e o mesmo detalhe: um sai, o outro fica só com o rótulo.
  const d = 'A fotossíntese é natural e sustentável, com eficiência natural em ambientes naturais';
  const conclusao = {kind: 'conclusao', title: 'z', items: [{label: 'Plantar árvores', detail: d}, {label: 'Cuidar do solo', detail: d}, {label: 'Economizar água', detail: d}]};
  assert.deepEqual(dropRepeats(conclusao, []).items, [{label: 'Plantar árvores', detail: d}, {label: 'Cuidar do solo', detail: null}]);
  // Lados da comparação: o item repetido sai do lado que tem outro; o lado com um item só fica com o rótulo.
  const cmp = {kind: 'comparacao', title: 'w', sides: [{name: 'Natural', items: [{label: 'Luz do sol', detail: 'Usa a energia da luz do sol.'}]},
    {name: 'Artificial', items: [{label: 'Lâmpada', detail: 'Usa a energia da luz do sol.'}]}]};
  assert.deepEqual(dropRepeats(cmp, []).sides[1].items, [{label: 'Lâmpada', detail: null}]);
  const igual = {kind: 'topicos', title: 'x', items: [{label: 'Um', detail: 'Primeiro texto do slide.'}, {label: 'Dois', detail: 'Segundo texto do slide.'}]};
  assert.equal(dropRepeats(igual, [anterior]), igual);  // nada repetido: o mesmo objeto
  // Na geração: o slide 3 repete um rótulo do slide 2 e tem 3 itens → fica com 2, sem nova chamada.
  const model = new Mock({slide: (i, kind) => i === 3 ? {titulo: 'A separação teve etapas claras', itens: [item('Grito do Ipiranga 2', 'Texto novo sobre o grito.'),
    item('Acordo com Portugal', 'O tratado foi assinado depois.'), item('Coroação do imperador', 'A cerimônia ocorreu no Rio.')], notas: 'Explique.'} : null});
  const result = await generate(feira(model));
  assert.deepEqual(result.deck.slides[2].items.map(i => i.label), ['Acordo com Portugal', 'Coroação do imperador']);
  assert.equal(result.calls.length, 6);
});

test('documento: cabeçalho de fonte e título de site não viram frases candidatas', () => {
  const text = ['Fonte 5: Ciclo da água está imprevisível e El Niño agrava crise, diz ONU | G1',
    'Fonte 2: Água no mundo - Agência Nacional de Águas e Saneamento Básico (ANA)',
    'Ciclo da água: importância, etapas e resumo das principais fases - Mundo Educação',
    '- Estima-se que 97,5% da água existente no mundo é salgada.',
    '- A água evapora do solo - inclusive de lagos e rios - e sobe para a atmosfera.'].join('\n');
  assert.deepEqual(splitSentences(text), ['Estima-se que 97,5% da água existente no mundo é salgada.',
    'A água evapora do solo - inclusive de lagos e rios - e sobe para a atmosfera.']);
});

test('detalhe literal: 2 palavras comuns não bastam; 3 palavras de conteúdo ou 1 número em comum, sim', () => {
  const facts = {F1: {claim: 'A horta da escola começou em março de 2026 com 4 canteiros e 32 alunos do sexto ano.', quote: 'q'},
    F2: {claim: 'Em junho a horta já tinha 9 canteiros e produziu 48 kg de alface, couve e tomate para a merenda.', quote: 'q'}};
  const slide = {kind: 'etapas', title: 'x', sources: [], items: [
    {label: 'Rega canteiros duas vezes por dia', detail: 'A escola rega canteiros duas vezes por dia para garantir fertilidade e saúde das plantas.'},
    {label: 'Mede plantas com régua', detail: 'A escola usa régua para medir a altura das plantas.'}]};
  assert.equal(literalizeDetails(slide, 'etapas', ['F1', 'F2'], facts), slide);  // "escola" e "canteiros" não bastam
  const numero = {...slide, items: [{label: 'Colheita', detail: 'Foram 48 kg colhidos.'}, slide.items[1]]};
  assert.equal(literalizeDetails(numero, 'etapas', ['F1', 'F2'], facts).items[0].detail, facts.F2.claim);  // 1 número em comum
  const palavras = {...slide, items: [{label: 'Início', detail: 'A horta da escola começou com alunos do sexto ano.'}, slide.items[1]]};
  assert.equal(literalizeDetails(palavras, 'etapas', ['F1', 'F2'], facts).items[0].detail, facts.F1.claim);  // 3+ palavras de conteúdo
});
