// Defeitos de edição achados no teste real de 09/12/2026 (outputs/feira/noite/edicao), lado do celular: slide
// idêntico, gráfico sem números, "deixa mais curto", estilo que não comporta o texto e detalhe da foto.
// O PC tem os mesmos casos em tests/test_feira_edicao_noite.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import {generate, cutClause, tightenSchema} from '../outputs/tests/pipeline/generate.js';
import {redoSlide, setTheme, setOwnPhoto, shortenSlide, themeRefused, tidyDetails, visibleText, wantsShorter, hasNumberFact, EditError,
  SAME_SLIDE, NEEDS_NUMBERS, ALREADY_SHORT} from '../outputs/tests/pipeline/edit.js';

const usage = {input_tokens: 10, output_tokens: 5, prefill_ms: 1, decode_ms: 1};
const item = (rotulo, detalhe) => ({rotulo, detalhe});
const LONG = [item('Escopo definido', 'A equipe confere as tarefas antes de iniciar o trabalho, divide cada parte entre as pessoas e anota os prazos.'),
  item('Revisão frequente', 'Cada entrega recebe uma revisão antes da apresentação, feita por outra pessoa da equipe em poucos minutos.')];
const SHORT = [item('Escopo definido', 'A equipe confere as tarefas antes de começar.'), item('Revisão frequente', 'Cada entrega é revista antes de apresentar.')];
const topics = (itens, titulo = 'A equipe confere cada entrega') => ({titulo, itens, fontes: [], notas: 'Notas.'});
/** Modelo simulado: o roteiro tem capa, tópicos e conclusão; `slide3` (lista de respostas, a última se repete) responde
 * aos pedidos de escrita do slide 3 depois da geração. */
function mock(slide3 = []) {
  const inputs = [], edits = [];
  return {inputs, edits, async complete(input) {
    inputs.push(input);
    if (input.schema.properties.slides) {
      const n = input.schema.properties.slides.minItems;
      return {text: JSON.stringify({titulo: 'Trabalho organizado', slides: Array.from({length: n}, (_, i) => ({
        tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : 'topicos', mensagem: `Mensagem ${i + 1}`, objetivo: 'Objetivo'}))}), usage};
    }
    const i = Number(input.user.match(/Escreva o slide (\d+)/)[1]), kind = input.user.match(/\(tipo (\w+)\)/)[1];
    if (kind === 'capa') return {text: JSON.stringify({titulo: 'Planejar ajuda a equipe', subtitulo: 'Decisões locais para organizar o trabalho.', autor: '', notas: ''}), usage};
    if (i === 3 && input.user.includes('Pedido do usuário')) {
      edits.push(input);
      return {text: JSON.stringify(slide3[Math.min(edits.length, slide3.length) - 1]), usage};
    }
    return {text: JSON.stringify(topics(i === 3 ? LONG : SHORT, kind === 'conclusao' ? 'Escolha a próxima atividade' : `A equipe confere a entrega ${i}`)), usage};
  }};
}
const made = model => generate({model, request: 'Explique como organizar o trabalho em equipe.', slides: 5, source: {mode: 'none'}});
const chars = slide => Array.from(visibleText(slide)).length;
/** Tentativas de escrita (sem contar o reparo que writeSlide faz depois de cada uma). */
const tries = model => model.edits.filter(e => !e.user.includes('Resposta anterior:'));

test('slide idêntico: a mensagem é a mesma do PC', async () => {
  const model = mock([topics(LONG, 'A equipe confere a entrega 3')]);
  const r = await made(model);
  await assert.rejects(redoSlide(r, 2, 'use um tom mais formal', model), e => e instanceof EditError && e.message === SAME_SLIDE);
  assert.equal(SAME_SLIDE, 'A IA devolveu o mesmo slide; tente um pedido mais específico.');
  assert.equal(tries(model).length, 2, '1 tentativa e 1 nova tentativa');
  assert.match(tries(model)[1].user, /repetiu a versão atual/);
});

test('virar gráfico ou números sem fato com número é recusado antes de chamar o modelo', async () => {
  const model = mock([topics(SHORT)]);
  const r = await made(model);
  assert.equal(hasNumberFact(r.facts), false);
  const before = model.inputs.length;
  for (const ask of ['faça virar um gráfico', 'transforme em números']) {
    await assert.rejects(redoSlide(r, 2, ask, model), e => e instanceof EditError && e.message === NEEDS_NUMBERS);
  }
  assert.equal(NEEDS_NUMBERS, 'Para virar gráfico preciso de números: use um documento ou uma planilha (CSV).');
  assert.equal(model.inputs.length, before, 'nenhuma chamada ao modelo');
  assert.equal(hasNumberFact({F1: {claim: 'A horta fica no pátio.', quote: 'A horta fica no pátio.'}}), false);
  assert.equal(hasNumberFact({F1: {claim: 'A turma colheu 12 kg.', quote: 'A turma colheu 12 kg de alface.'}}), true);
});

test('pedido de tamanho é reconhecido', () => {
  for (const ask of ['deixa mais curto', 'Deixe mais curta', 'resuma', 'encurta isso', 'menos texto', 'enxugue', 'reduza o texto']) assert.ok(wantsShorter(ask), ask);
  for (const ask of ['deixa curto', 'deixe o texto bem curto', 'fique mais curta']) assert.ok(wantsShorter(ask), ask);
  for (const ask of ['explique para crianças', 'use um tom mais formal', 'acrescente um exemplo', 'fale de reuniões curtas',
    'muda o título para algo mais curto', 'deixe os rótulos mais curtos']) assert.ok(!wantsShorter(ask), ask);
});

test('cutClause corta na oração completa ou devolve vazio (mesmos casos do PC)', () => {
  const text = 'Os alunos aprendem a cuidar das plantas, a dividir tarefas do dia a dia como cozinhar ou organizar a casa.';
  assert.equal(cutClause(text, 70), 'Os alunos aprendem a cuidar das plantas.');
  assert.equal(cutClause('Os alunos medem o crescimento das plantas com régua e unidades de medida todos os dias.', 70), '');
  assert.equal(cutClause('Frase curta.', 70), 'Frase curta.');
  assert.equal(cutClause('A primeira frase cabe inteira. A segunda frase é longa demais para caber no limite dado aqui.', 60), 'A primeira frase cabe inteira.');
  assert.equal(cutClause('Sim, e o resto da frase é longo demais para caber no limite que foi dado aqui.', 40), '', 'oração de 1 palavra não serve');
  assert.equal(cutClause(null, 70), '');
});

test('"deixa mais curto": limites apertados na chamada, texto atual no pedido e conferência do tamanho', async () => {
  const longer = topics(LONG.map(i => item(i.rotulo, `${i.detalhe} E ainda mais texto aqui.`)), 'A equipe confere a entrega 3');
  const model = mock([longer]);
  const r = await made(model);
  const current = r.deck.slides[2], before = chars(current);
  const redone = await redoSlide(r, 2, 'deixa mais curto', model);
  assert.equal(tries(model).length, 2, '1 tentativa e 1 nova tentativa, sem terceira');
  assert.ok(model.edits.length <= 4, 'no máximo 4 chamadas (cada tentativa pode ter 1 reparo)');
  const first = model.edits[0];
  assert.ok(first.user.includes(`O slide atual tem ${before} caracteres:\n${visibleText(current)}`), 'o texto atual vai no pedido');
  assert.match(first.user, /Pedido do usuário para este slide: deixa mais curto/);
  const longest = Math.max(...current.items.map(i => i.detail.length));
  assert.equal(first.schema.properties.itens.maxItems, 2, 'no máximo os itens atuais');
  assert.equal(first.schema.properties.itens.items.properties.detalhe.maxLength, Math.round(longest * 0.6));
  assert.match(tries(model)[1].user, /bem mais curto/);
  // A IA não encurtou nas duas vezes: o compilador encurta, mantendo os rótulos e cortando na oração completa.
  const slide = redone.deck.slides[2];
  assert.ok(chars(slide) <= before * 0.9, `${before} → ${chars(slide)}`);
  assert.deepEqual(slide.items.map(i => i.label), ['Escopo definido', 'Revisão frequente']);
  assert.deepEqual(slide.items.map(i => i.detail), ['A equipe confere as tarefas antes de iniciar o trabalho.', 'Cada entrega recebe uma revisão antes da apresentação.']);
  assert.equal(redone.deck.slides[1], r.deck.slides[1], 'os outros slides não mudam');
  assert.equal(redone.calls.length, r.calls.length + model.edits.length);

  // A IA encurtou de verdade: fica a versão dela, com 1 chamada.
  const good = mock([topics(SHORT, 'A equipe confere a entrega 3')]);
  const done = await redoSlide(await made(good), 2, 'deixe mais curto', good);
  assert.equal(tries(good).length, 1);
  assert.equal(done.deck.slides[2].items[0].detail, SHORT[0].detalhe);

  // Pedido de tamanho que devolve o mesmo slide: em vez de "devolveu o mesmo slide", o compilador encurta.
  const same = mock([topics(LONG, 'A equipe confere a entrega 3')]);
  const cut = await redoSlide(await made(same), 2, 'resuma', same);
  assert.equal(tries(same).length, 2);
  assert.ok(chars(cut.deck.slides[2]) <= before * 0.9);
});

test('encurtar sem IA: tira o último item com 3 ou mais, corta na palavra sem preposição solta e avisa se não há o que cortar', async () => {
  const three = {kind: 'topicos', title: 'O compilador organiza a apresentação', items: [
    {label: 'Linguagem formal', detail: 'A gramática limita as estruturas aceitas pelo sistema.'},
    {label: 'Cena explícita', detail: 'O compilador organiza os objetos antes da exportação.'},
    {label: 'Texto medido', detail: 'Cada texto é medido antes de o slide ser montado.'}]};
  const cut = shortenSlide(three, Math.floor(chars(three) * 0.9));
  assert.deepEqual(cut.items.map(i => i.label), ['Linguagem formal', 'Cena explícita']);
  assert.equal(three.items.length, 3, 'o slide original não é alterado');
  const two = {...three, items: three.items.slice(0, 2)};
  // Os mesmos textos de tests/test_feira_edicao_noite.py: o resultado é o do PC.
  assert.deepEqual(shortenSlide(two, Math.floor(chars(two) * 0.9)).items.map(i => i.detail),
    ['A gramática limita as estruturas aceitas.', 'O compilador organiza os objetos.']);
  const model = mock([{titulo: 'Planejar ajuda a equipe', subtitulo: '', autor: '', notas: ''}]);
  const r = await made(model);
  const bare = {...r, deck: {...r.deck, slides: r.deck.slides.map((s, i) => (i === 2 ? {...s, items: s.items.map(it => ({...it, detail: 'Curto.'}))} : s))}};
  await assert.rejects(redoSlide(bare, 2, 'deixa mais curto', mock([topics([item('Escopo definido', 'Curto.'), item('Revisão frequente', 'Curto.')], 'A equipe confere a entrega 3')])),
    e => e instanceof EditError && e.message === ALREADY_SHORT);
});

test('detalhe fechado pela gramática no limite apertado perde a vírgula e a palavra solta do fim', () => {
  const slide = {kind: 'topicos', title: 'Aprendizado com colaboração', items: [
    {label: 'Aulas em grupo', detail: 'O ensino é baseado em ações coletivas, como'},
    {label: 'Ideias da turma', detail: 'O grupo cresce com comunicação e'},
    {label: 'Frase completa', detail: 'Cada aluno aprende como.'},
    {label: 'Sem ponto', detail: 'Cada aluno aprende mais'}]};
  assert.deepEqual(tidyDetails(slide).items.map(i => i.detail),
    ['O ensino é baseado em ações coletivas', 'O grupo cresce com comunicação', 'Cada aluno aprende como.', 'Cada aluno aprende mais']);
  assert.equal(tidyDetails(null), null);
});

test('tightenSchema aperta itens e detalhes sem passar do mínimo do tipo', () => {
  const schema = {type: 'object', properties: {itens: {type: 'array', minItems: 2, maxItems: 5, items: {type: 'object', properties: {
    rotulo: {type: 'string', maxLength: 48}, detalhe: {type: 'string', maxLength: 170}}}}}};
  const tight = tightenSchema(schema, {maxItems: 1, maxDetail: 60});
  assert.equal(tight.properties.itens.maxItems, 2);
  assert.equal(tight.properties.itens.items.properties.detalhe.maxLength, 60);
  assert.equal(tight.properties.itens.items.properties.rotulo.maxLength, 48);
  assert.equal(schema.properties.itens.maxItems, 5, 'o schema original fica intacto');
});

test('estilo que não comporta o texto: mensagem clara com o número do slide, igual à do PC', async () => {
  const diagnostics = [{code: 'A010', severity: 'ERRO', slide: 3, message: 'Texto não cabe no layout.'}];
  assert.equal(themeRefused('editorial', diagnostics), 'O estilo editorial não comporta o texto do slide 3. Escolha outro estilo ou encurte esse slide.');
  assert.equal(themeRefused('editorial', [{code: 'A005', severity: 'ERRO', slide: 3, message: 'x'}]), null);
  const r = await made(mock());
  // Detalhes no limite (170) em 5 itens: algum estilo não comporta; a recusa não mostra "A010".
  const heavy = 'A equipe confere as tarefas antes de iniciar o trabalho e divide cada parte entre as pessoas, anotando os prazos e os responsáveis de cada entrega em um quadro visível';
  const items = ['Escopo definido', 'Revisão frequente', 'Prazos anotados', 'Tarefas divididas', 'Quadro visível'].map(label => ({label, detail: heavy}));
  const full = {...r, deck: {...r.deck, slides: r.deck.slides.map((s, i) => (i === 2 ? {...s, items} : s))}};
  let refused = 0;
  for (const theme of ['claro', 'escuro', 'editorial', 'vibrante', 'natural', 'noturno']) {
    try { await setTheme(full, theme); } catch (e) {
      refused++;
      assert.ok(e instanceof EditError);
      assert.equal(e.message, `O estilo ${theme} não comporta o texto do slide 3. Escolha outro estilo ou encurte esse slide.`);
      assert.ok(e.diagnostics.some(d => d.code === 'A010'));
    }
  }
  assert.ok(refused > 0, 'o deck de teste precisa ser recusado em ao menos um estilo');
  await assert.rejects(setTheme(r, 'inexistente'), /Estilo desconhecido/);
});

test('foto: o detalhe do item não termina no meio da frase (corta na oração ou fica só o rótulo)', async () => {
  const r = await made(mock());
  const items = [
    {label: 'Tarefas da casa', detail: 'Os alunos aprendem a cuidar das plantas, a dividir tarefas do dia a dia como cozinhar ou organizar a casa.'},
    {label: 'Medidas na horta', detail: 'Os alunos medem o crescimento das plantas com régua e unidades de medida todos os dias.'}];
  const deck = {...r, deck: {...r.deck, slides: r.deck.slides.map((s, i) => (i === 2 ? {...s, items} : s))}};
  const jpeg = {base64: `/9j/${'A'.repeat(400)}`, mime: 'image/jpeg', width: 800, height: 600};
  const slide = (await setOwnPhoto(deck, 2, jpeg)).deck.slides[2];
  assert.equal(slide.kind, 'imagem');
  assert.equal(slide.items[0].detail, 'Os alunos aprendem a cuidar das plantas.');
  assert.equal(slide.items[1].label, 'Medidas na horta');
  assert.ok(!slide.items[1].detail, 'sem oração que caiba em 70 caracteres, o item fica só com o rótulo');
});
