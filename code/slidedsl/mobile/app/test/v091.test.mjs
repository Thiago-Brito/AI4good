// Melhorias da 0.9.1 (outputs/feira/teste_slidedsl/PASSO_A_PASSO.md, seção 11), lado do celular. O PC tem os mesmos
// casos em tests/test_v091.py; as fixtures v091_*.json são lidas pelos dois lados.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {buildAlto, chartHighlight} from '@slidedsl/core';

const fixture = name => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), 'utf8'));

// ---- 4. Destaque do gráfico ----
const barColors = (title, unit, values) => {
  const deck = {title: 'T', slides: [{kind: 'capa', title: 'Capa de teste'}, {kind: 'grafico', title, unit, bars: values.map((value, k) => ({label: `v${k}`, value}))}]};
  const bars = buildAlto(deck).ir.slides[1].elements.filter(e => e.id.includes('_barra_'));
  assert.equal(bars.length, values.length);
  return bars.map(e => e.color);
};
test('destaque do gráfico: os mesmos casos do PC', () => {
  const cases = fixture('v091_destaque.json');
  assert.ok(cases.length >= 15);
  for (const c of cases) assert.equal(chartHighlight(c.titulo, c.unidade, c.valores), c.destaque, c.titulo);
});
test('gráfico de tempo destaca a menor barra; vendas, a maior; sem direção conhecida, nenhuma', () => {
  // "Tempo para gerar 5 slides no emulador" (segundos: 1628, 341, 248) destacava 1628, o pior tempo (09/12/2026).
  let c = barColors('Tempo para gerar 5 slides no emulador', 'segundos', [1628, 341, 248]);
  assert.ok(c[0] === c[1] && c[1] !== c[2]);
  c = barColors('Vendas por mês', null, [1300, 2100, 1800]);
  assert.ok(c[0] === c[2] && c[0] !== c[1]);
  c = barColors('Alunos por turma', null, [32, 28, 35]);
  assert.equal(new Set(c).size, 1);
});

// ---- 5. Telas: tipo da mensagem e rótulo do modelo ----
import {errorStatus, status, NO_STATUS, STATUS_COLORS} from '../outputs/tests/pipeline/status.js';
import {models, modelLabel, usedModelLabel} from '../outputs/tests/models.js';

test('mensagem de estado: informação é neutra, sucesso é verde e só erro é vermelho', () => {
  assert.deepEqual(status('Documento selecionado: horta.md'), {text: 'Documento selecionado: horta.md', kind: 'info'});
  assert.deepEqual(status('Edição desfeita.', 'success'), {text: 'Edição desfeita.', kind: 'success'});
  assert.deepEqual(errorStatus(new Error('Baixe o modelo na tela Modelo antes de gerar.')), {text: 'Baixe o modelo na tela Modelo antes de gerar.', kind: 'error'});
  assert.deepEqual(errorStatus('falhou'), {text: 'falhou', kind: 'error'});
  assert.deepEqual(NO_STATUS, {text: '', kind: 'info'});
  assert.equal(STATUS_COLORS.error, '#B42318');
  assert.equal(new Set(Object.values(STATUS_COLORS)).size, 3);
  // Vermelho (canal R dominante) só no erro.
  const red = c => parseInt(c.slice(1, 3), 16) > 2 * Math.max(parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16));
  assert.deepEqual(Object.entries(STATUS_COLORS).filter(([, c]) => red(c)).map(([k]) => k), ['error']);
});
test('rótulo do modelo: "· importar .gguf" some depois de importado, também nas apresentações já salvas', () => {
  const lora = models.find(m => m.id === 'qwen3-0.6b-slidedsl');
  assert.equal(modelLabel(lora, false), 'Qwen3 0.6B SlideDSL (LoRA) · importar .gguf');
  assert.equal(modelLabel(lora, true), 'Qwen3 0.6B SlideDSL (LoRA)');
  assert.equal(usedModelLabel('Qwen3 0.6B SlideDSL (LoRA) · importar .gguf'), 'Qwen3 0.6B SlideDSL (LoRA)');
  // Os outros rótulos não mudam.
  for (const m of models.filter(x => x.url)) { assert.equal(modelLabel(m, true), m.label); assert.equal(modelLabel(m, false), m.label); }
  assert.equal(usedModelLabel('GPT (OpenAI) · gpt-5-mini'), 'GPT (OpenAI) · gpt-5-mini');
});

// ---- 1. "Mais curto" mantém os itens; 2. condensação da frase do documento sem IA ----
import {clauseHeads, condense, entityWords, generate, literalizeDetails, numberTokens, DETAIL_TARGET} from '../outputs/tests/pipeline/generate.js';
import {askedItemCount, redoSlide, shortenSlide, visibleText, wantsFewerItems} from '../outputs/tests/pipeline/edit.js';

const usage = {input_tokens: 10, output_tokens: 5, prefill_ms: 1, decode_ms: 1};
const size = t => Array.from(t).length;

test('condensar a frase: os mesmos casos do PC; nunca corta no meio da oração e mantém números e nomes', () => {
  const cases = fixture('v091_condensar.json');
  assert.ok(cases.length >= 80);
  for (const c of cases) {
    assert.deepEqual(clauseHeads(c.frase, c.estrito), c.comecos, c.frase);
    const out = condense(c.frase, c.limite, c.estrito);
    assert.equal(out, c.saida, `${c.limite} ${c.frase}`);
    if (!out || out === c.frase.trim()) continue;
    assert.ok(size(out) <= c.limite);
    if (c.estrito) for (const name of entityWords(out)) assert.ok(entityWords(c.frase).has(name), c.frase);
  }
  const text = 'O carrossel guarda até 10 versões de cada slide (as mais antigas saem), porque a memória do celular é pequena.';
  assert.equal(condense(text, 80), 'O carrossel guarda até 10 versões de cada slide.');
  assert.equal(condense(text, 200), text);
  // Parêntese com número ou nome próprio fica; enumeração e aposto antes do verbo não são ponto de corte.
  assert.equal(condense('A internet é uma rede de redes (ver RFC 791) que liga bilhões de aparelhos, quando há sinal.', 80),
    'A internet é uma rede de redes (ver RFC 791) que liga bilhões de aparelhos.');
  assert.equal(condense('Em junho a horta já tinha 9 canteiros e produziu 48 kg de alface, couve e tomate para a merenda.', 80), '');
  assert.equal(condense('O sono, um processo ativo do cérebro, consolida a memória e regula o humor dos adolescentes.', 80), '');
  // O número da frase tem de ficar: sem oração completa com ele, nada de corte.
  assert.equal(condense('A horta da escola começou em março de 2026 com 4 canteiros, e hoje tem 32 alunos do sexto ano.', 70), '');
  assert.ok([...numberTokens('2026 4 32')].length === 3);
});

test('detalhe literal: a frase do documento acima do alvo é condensada na oração completa; sem oração segura, fica inteira', () => {
  assert.equal(DETAIL_TARGET, 110);
  const claims = [
    'Modelos de linguagem pequenos erram muito quando escrevem um arquivo de slides direto: esquecem campos, estouram o espaço do slide e inventam formatos.',
    'Serviços grandes na nuvem resolvem isso, mas custam dinheiro, precisam de internet e recebem os dados do usuário.',
    'O SlideDSL combina a flexibilidade da IA com a precisão de uma linguagem formal, para que um modelo pequeno e local consiga criar apresentações estruturadas.',
    'No emulador de celular, gerar 5 slides levou 1.628 segundos na versão 0.8.0 e 341 segundos na versão 0.8.1, contra 248 segundos na versão 0.9.0.'];
  const facts = Object.fromEntries(claims.map((claim, k) => [`F${k + 1}`, {claim, quote: claim, kind: 'definicao'}]));
  const slide = {kind: 'topicos', title: 'O problema', items: [
    {label: 'Modelos pequenos erram', detail: 'Modelos de linguagem pequenos erram muito quando escrevem slides.'},
    {label: 'A nuvem custa', detail: 'Serviços grandes na nuvem custam dinheiro e precisam de internet.'},
    {label: 'O SlideDSL combina', detail: 'O SlideDSL combina a flexibilidade da IA com a precisão formal.'}], sources: ['F1', 'F2', 'F3']};
  const out = literalizeDetails(slide, 'topicos', ['F1', 'F2', 'F3'], facts);
  assert.equal(out.items[0].detail, 'Modelos de linguagem pequenos erram muito quando escrevem um arquivo de slides direto');
  assert.equal(out.items[1].detail, claims[1], 'enumeração: sem ponto de corte seguro, a frase fica inteira (113 ≤ 170)');
  assert.equal(out.items[2].detail, 'O SlideDSL combina a flexibilidade da IA com a precisão de uma linguagem formal');
  // Frase com números: todos ficam (aqui nenhuma oração completa tem os 5 números; a frase fica inteira).
  const numbers = {kind: 'topicos', title: 'Tempo', items: [{label: 'Mais rápido', detail: 'Gerar 5 slides levou 1.628 segundos na versão 0.8.0.'}, {label: 'Outro', detail: 'x'}], sources: ['F4']};
  assert.equal(literalizeDetails(numbers, 'topicos', ['F4'], facts).items[0].detail, claims[3]);
});

test('pedido de menos itens: os mesmos casos do PC', () => {
  const cases = fixture('v091_menos_itens.json');
  assert.ok(cases.length >= 20);
  for (const c of cases) { assert.equal(wantsFewerItems(c.pedido), c.menos, c.pedido); assert.equal(askedItemCount(c.pedido), c.quantos, c.pedido); }
  assert.equal(wantsFewerItems('encurte os detalhes mas mantenha as quatro etapas'), false);
});

test('encurtar sem IA: os mesmos casos do PC; primeiro os textos de cada item, o item só sai se pedido ou se não couber', () => {
  const cases = fixture('v091_encurtar.json');
  assert.ok(cases.length >= 8);
  const all = s => [...(s.items ?? []), ...(s.sides ?? []).flatMap(x => x.items)].map(i => ({label: i.label, detail: i.detail ?? null}));
  for (const c of cases) {
    const out = shortenSlide(c.slide, c.meta, c.menos);
    assert.deepEqual(all(out), c.itens, `${c.nome} ${c.menos}`);
    assert.equal(size(visibleText(out)), c.caracteres_depois);
  }
  const by = (nome, menos) => cases.find(c => c.nome === nome && c.menos === menos);
  assert.equal(by('etapas4', false).itens.length, 4);
  assert.equal(by('etapas4', true).itens.length, 3);
  assert.equal(by('topicos3', false).itens.length, 3);
  assert.equal(by('topicos3', true).itens.length, 2);
  assert.ok(by('etapas4', false).caracteres_depois <= by('etapas4', false).meta);
  assert.ok(by('topicos3', false).caracteres_depois <= by('topicos3', false).meta);
});

const STEPS = [['Escreve o roteiro', 'O modelo escreve o roteiro e depois cada slide na SlideDSL Alto'],
  ['Usa gramática limitada', 'Uma gramática livre de contexto limita o que o modelo pode escrever'],
  ['Transforma em .pptx', 'O compilador transforma a SlideDSL Alto em uma representação intermediária com a posição de cada elemento'],
  ['Verifica a precisão', 'O verificador emite diagnósticos quando um texto não cabe']];
/** Apresentação de 4 slides sem fatos; o slide 3 é o de 4 etapas do teste do SlideDSL. `onEdit` responde aos pedidos de edição. */
async function deckWithSteps(onEdit) {
  const inputs = [];
  const model = {inputs, async complete(input) {
    inputs.push(input);
    if (input.schema.properties.slides) {
      return {text: JSON.stringify({titulo: 'SlideDSL', slides: ['capa', 'topicos', 'etapas', 'conclusao'].map((tipo, i) => ({tipo, mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))}), usage};
    }
    const kind = input.user.match(/\(tipo (\w+)\)/)[1], i = Number(input.user.match(/Escreva o slide (\d+)/)[1]);
    if (input.user.includes('Pedido do usuário') && onEdit) return {text: JSON.stringify(onEdit(input, kind)), usage};
    if (kind === 'capa') return {text: JSON.stringify({titulo: 'SlideDSL: slides feitos por IA no seu aparelho', subtitulo: 'Um modelo pequeno escreve e o compilador confere.', autor: '', notas: ''}), usage};
    if (kind === 'etapas') return {text: JSON.stringify({titulo: 'Como funciona, em 4 passos', itens: STEPS.map(([rotulo, detalhe]) => ({rotulo, detalhe})), fontes: [], notas: 'Notas.'}), usage};
    const items = [{rotulo: `Ponto ${i}a`, detalhe: `O slide ${i} explica a primeira parte do projeto com calma.`}, {rotulo: `Ponto ${i}b`, detalhe: `O slide ${i} explica a segunda parte do projeto com calma.`}];
    return {text: JSON.stringify({titulo: kind === 'conclusao' ? 'Experimente o SlideDSL hoje' : `O projeto explica a parte ${i}`, itens: items, fontes: [], notas: 'Notas.'}), usage};
  }};
  const result = await generate({model, request: 'Apresente o SlideDSL.', slides: 4, source: {mode: 'none'}});
  assert.equal(result.deck.slides[2].items.length, 4);
  return {model, result};
}

test('"mais curto" em slide com 4 etapas: a chamada pede as 4, e a versão da IA com 3 não serve; "só 3 etapas" tira uma', async () => {
  const three = {titulo: 'Como funciona', itens: STEPS.slice(0, 3).map(([rotulo]) => ({rotulo, detalhe: 'Passo curto.'})), fontes: [], notas: ''};
  const {model, result} = await deckWithSteps(() => three);
  const before = result.deck.slides[2], length = size(visibleText(before));
  const out = await redoSlide(result, 2, 'deixa mais curto', model);
  const sent = model.inputs.at(-1).schema.properties.itens;
  assert.deepEqual([sent.minItems, sent.maxItems], [4, 4], 'a chamada pede exatamente os 4 itens atuais');
  const after = out.deck.slides[2];
  assert.deepEqual(after.items.map(i => i.label), STEPS.map(s => s[0]), 'as 4 etapas ficam');
  assert.ok(size(visibleText(after)) <= Math.floor(length * 0.9));
  assert.equal(after.items[3].detail, 'O verificador emite diagnósticos');
  assert.deepEqual(out.deck.slides.filter((_, i) => i !== 2), result.deck.slides.filter((_, i) => i !== 2));
  // O mesmo com "mantenha as quatro etapas".
  const kept = await redoSlide(result, 2, 'encurte os detalhes mas mantenha as quatro etapas', model);
  assert.equal(kept.deck.slides[2].items.length, 4);
  // Pedido de menos itens: a chamada aceita no máximo 3 e a versão da IA com 3 fica.
  const fewer = await redoSlide(result, 2, 'deixa mais curto, só 3 etapas', model);
  const limit = model.inputs.at(-1).schema.properties.itens;
  assert.equal(limit.maxItems, 3);
  assert.equal(fewer.deck.slides[2].items.length, 3);
  assert.equal(fewer.deck.slides[2].items[0].detail, 'Passo curto.');
  // "tire um item" (sem "mais curto"): a chamada também aceita no máximo 3.
  await redoSlide(result, 2, 'tire um item', model);
  assert.equal(model.inputs.at(-1).schema.properties.itens.maxItems, 3);
});

test('"mais curto" quando a IA já devolve os 4 itens mais curtos: a versão da IA fica', async () => {
  const four = {titulo: 'Como funciona, em 4 passos', itens: STEPS.map(([rotulo], k) => ({rotulo, detalhe: `Passo ${k + 1} curto e claro.`})), fontes: [], notas: ''};
  const {model, result} = await deckWithSteps(() => four);
  const out = await redoSlide(result, 2, 'deixa mais curto', model);
  assert.deepEqual(out.deck.slides[2].items.map(i => i.detail), STEPS.map((_, k) => `Passo ${k + 1} curto e claro.`));
});

// ---- 6. Título pela IA ----
import {wantsTitleChange, SAME_SLIDE, TITLE_EDIT_MAX} from '../outputs/tests/pipeline/edit.js';

test('pedido só de título: os mesmos casos do PC', () => {
  const cases = fixture('v091_titulo.json');
  assert.ok(cases.length >= 20);
  for (const c of cases) assert.equal(wantsTitleChange(c.pedido), c.titulo, c.pedido);
});

test('"mude o título": fica o título novo da IA e o resto do slide atual; título repetido tenta de novo e depois avisa', async () => {
  const answer = titulo => ({titulo, itens: ['Teste o app', 'Teste o editor'].map(rotulo => ({rotulo: `${rotulo} novo`, detalhe: `A IA escreveu outra frase sobre ${rotulo.toLowerCase()}.`})), fontes: [], notas: 'Outras notas.'});
  let answers = [answer('Faça seus slides no celular agora')];
  const {model, result} = await deckWithSteps(() => answers.length > 1 ? answers.shift() : answers[0]);
  const before = result.deck.slides[3], calls = () => model.inputs.length;
  let start = calls();
  const out = await redoSlide(result, 3, 'título mais chamativo', model);
  assert.equal(calls() - start, 1);
  assert.equal(out.deck.slides[3].title, 'Faça seus slides no celular agora');
  assert.deepEqual(out.deck.slides[3].items, before.items, 'os itens do slide atual ficam');
  assert.equal(out.deck.slides[3].notes, before.notes);
  assert.deepEqual(out.deck.slides.filter((_, i) => i !== 3), result.deck.slides.filter((_, i) => i !== 3));
  const sent = model.inputs.at(-1);
  assert.equal(sent.schema.properties.titulo.maxLength, TITLE_EDIT_MAX, 'limite de caracteres do campo');
  assert.match(sent.user, /título NOVO, diferente do atual/);
  // A IA repete o título na 1ª chamada e muda na 2ª: fica o da 2ª.
  answers = [answer(before.title), answer('Venha testar o SlideDSL na feira')];
  start = calls();
  const second = await redoSlide(result, 3, 'mude o título', model);
  assert.equal(calls() - start, 2);
  assert.equal(second.deck.slides[3].title, 'Venha testar o SlideDSL na feira');
  assert.deepEqual(second.deck.slides[3].items, before.items);
  assert.doesNotMatch(model.inputs.at(-1).user.split('Títulos já escritos')[0], new RegExp(`Mensagem: .*${result.outline.slides[3].mensagem}`), 'a nova tentativa não traz a mensagem antiga');
  // A IA repete o título duas vezes: aviso, sem trocar nada.
  answers = [answer(before.title)];
  start = calls();
  await assert.rejects(() => redoSlide(result, 3, 'mude o título', model), e => e.message === SAME_SLIDE);
  assert.equal(calls() - start, 2);
  // Pedido sem "título": o slide é refeito inteiro, como antes (o título da IA também entra).
  answers = [answer('Experimente o SlideDSL hoje')];
  const whole = await redoSlide(result, 3, 'escreva de outro jeito', model);
  assert.equal(whole.deck.slides[3].items[0].label, 'Teste o app novo');
  // "mantenha o título": não é pedido de título novo.
  const kept = await redoSlide(result, 3, 'escreva de outro jeito mas mantenha o mesmo título', model);
  assert.equal(kept.deck.slides[3].items[0].label, 'Teste o app novo');
});
