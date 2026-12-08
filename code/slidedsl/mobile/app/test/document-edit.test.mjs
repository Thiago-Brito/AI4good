// Usar um documento na edição (src/pipeline/edit.ts editWithDocument, src/pipeline/chart.ts): o tipo sai da
// instrução; gráfico com tabela sai sem IA; os casos de tipo e de tabela são os mesmos do PC (pytest lê os mesmos JSON).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {extractBytes} from '../outputs/tests/pipeline/documents.js';
import {allowedKinds, editWithDocument, numericFacts, EditError, NO_NUMBERS} from '../outputs/tests/pipeline/edit.js';
import {parseCell, pickTable, tablesFromDocument} from '../outputs/tests/pipeline/chart.js';

const usage = {input_tokens: 10, output_tokens: 5, prefill_ms: 1, decode_ms: 1};
const utf8 = text => new TextEncoder().encode(text);
const doc = (name, text) => extractBytes({uri: name, name, bytes: utf8(text).length, mime: ''}, utf8(text));
const sentencesOf = text => text.split(/\n+/).flatMap(l => l.split(/(?<=[.!?])\s+/)).map(s => s.trim()).filter(s => s.length > 20 && !s.startsWith('#'));
/** Modelo simulado: roteiro, leitura do documento (JSON com trecho literal) e slide do tipo pedido com os fatos dados. */
function mock(overrides = {}) {
  const inputs = [];
  return {inputs, async complete(input) {
    inputs.push(input);
    const p = input.schema.properties;
    if (p.slides) {
      const n = p.slides.minItems;
      return {text: JSON.stringify({titulo: 'Clínica do bairro', slides: Array.from({length: n}, (_, i) => ({
        tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : 'topicos', mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))}), usage};
    }
    if (p.fatos) {
      const text = input.user.split('TRECHO:\n')[1] ?? '';
      return {text: JSON.stringify({fatos: sentencesOf(text).slice(0, 4).map(s => ({afirmacao: s, tipo: /\d/.test(s) ? 'numero' : 'definicao',
        valor: '', trecho: s, autor: '', relevancia: 'alta'}))}), usage};
    }
    const kind = input.user.match(/\(tipo (\w+)\)/)[1], i = Number(input.user.match(/Escreva o slide (\d+)/)[1]);
    if (overrides[kind]) return {text: JSON.stringify(overrides[kind](input)), usage};
    const ids = p.fontes?.items?.enum ?? [];
    const factsJson = JSON.parse(input.user.match(/Fatos para este slide:\n(\{.*\})/)?.[1] ?? '{}');
    const claims = Object.values(factsJson).map(f => f.claim);
    const items = (claims.length >= 2 ? claims : [`A equipe do slide ${i} atende os moradores pela manhã.`, `O posto do slide ${i} abre também aos sábados.`])
      .slice(0, 3).map((c, k) => ({rotulo: `Ponto ${i}${'abc'[k]}`, detalhe: c.slice(0, 160)}));
    const data = kind === 'capa' ? {titulo: 'Clínica do bairro', subtitulo: 'Como o posto atende os moradores.', autor: '', notas: ''}
      : kind === 'comparacao' ? {titulo: 'Compare os dois planos', lados: [{nome: 'Plano básico', itens: items.slice(0, 1)}, {nome: 'Plano completo', itens: items.slice(1, 2)}], fontes: Object.keys(factsJson).slice(0, 2), notas: ''}
      : {titulo: kind === 'conclusao' ? 'Procure o posto do bairro' : `O posto organiza o atendimento ${i}`, itens: items, fontes: Object.keys(factsJson).filter(id => ids.includes(id)).slice(0, 3), notas: 'Notas.'};
    return {text: JSON.stringify(data), usage};
  }};
}
const made = () => generate({model: mock(), request: 'Explique o atendimento da clínica do bairro.', slides: 5, source: {mode: 'none'}});
const noModel = {complete: async () => { throw Error('a IA não deveria ser chamada'); }};

const MD = `# Clínica do bairro

## Atendimento

A clínica do bairro atende os moradores de segunda a sábado, sempre pela manhã.
A equipe de enfermagem faz a triagem de cada paciente antes da consulta médica.

## Planos

O plano básico cobre as consultas com clínico geral e os exames simples de sangue.
O plano completo inclui também as consultas com especialistas e os exames de imagem.
`;

test('tipo do slide: os mesmos casos do PC (feira_tipos.json)', () => {
  for (const c of JSON.parse(fs.readFileSync('test/fixtures/feira_tipos.json', 'utf8'))) {
    assert.deepEqual(allowedKinds(c.instrucao, c.atual), c.esperado, c.instrucao);
  }
});

test('tabelas: os mesmos casos do PC (feira_tabelas.json), com número brasileiro, 6,5 e 20 mil', () => {
  const cases = JSON.parse(fs.readFileSync('test/fixtures/feira_tabelas.json', 'utf8'));
  assert.ok(cases.length >= 9);
  for (const c of cases) {
    const found = tablesFromDocument({name: c.nome, chunks: [], raw: c.texto});
    assert.deepEqual(found.map(({titulo, unidade, barras, total, linhas}) => ({titulo, unidade, barras, total, linhas})), c.candidatos, c.nome);
    const pick = pickTable(found, c.instrucao);
    assert.equal(pick ? found.indexOf(pick) : null, c.escolhido, c.nome);
  }
  assert.deepEqual(parseCell('1.300'), {value: 1300, unit: ''}); assert.deepEqual(parseCell('6,5'), {value: 6.5, unit: ''});
  assert.deepEqual(parseCell('20 mil'), {value: 20000, unit: ''}); assert.deepEqual(parseCell('R$ 1.300,50'), {value: 1300.5, unit: 'R$'});
  assert.deepEqual(parseCell('35%'), {value: 35, unit: '%'}); assert.equal(parseCell('em 2022 foram 1.300'), null);
  assert.equal(parseCell('2022 foram 1.300 casos'), null);
  const byInstruction = tablesFromDocument({name: 'r.md', chunks: [], raw: cases.find(c => c.nome === 'relatorio.md').texto});
  assert.equal(pickTable(byInstruction, 'gráfico do custo de cada unidade').titulo, 'Custo por unidade');
});

test('.md pedindo tópicos: sai topicos (não gráfico), com fatos novos do documento citados', async () => {
  const r = await made(), model = mock();
  const out = await editWithDocument(r, 2, await doc('clinica.md', MD), 'Resuma em tópicos', {model});
  const slide = out.deck.slides[2];
  assert.equal(slide.kind, 'topicos');
  const added = Object.keys(out.facts);
  assert.ok(added.length >= 2 && added.every(id => /^F\d+$/.test(id)));
  assert.ok(slide.sources.length && slide.sources.every(id => added.includes(id)));
  assert.equal(out.facts[added[0]].source_title, 'clinica.md');
  assert.ok(model.inputs.filter(i => i.schema.properties.fatos).length <= 2, 'no máximo 2 leituras');
  assert.match(model.inputs.at(-1).user, /Este slide usa o documento "clinica.md"/);
  assert.match(model.inputs.at(-1).user, /Pedido do usuário para este slide: Resuma em tópicos/);
  assert.equal(out.calls.length, r.calls.length + model.inputs.length);
  assert.equal(out.outline.slides[2].tipo, 'topicos'); assert.equal(out.deck.slides.length, 5);
  assert.deepEqual(r.facts, {}, 'o anterior fica intacto para o desfazer');
});

test('CSV pedindo gráfico: barras direto da tabela, sem chamar a IA, com o fato citado e sem A007', async () => {
  const r = await made();
  const csv = await doc('vendas.csv', 'mês,vendas\njaneiro,1300\nfevereiro,1800\nmarço,2100\n');
  assert.equal(csv.kind, 'csv');
  const out = await editWithDocument(r, 1, csv, 'faça um gráfico das vendas por mês', {model: noModel});
  const slide = out.deck.slides[1];
  assert.equal(slide.kind, 'grafico'); assert.equal(slide.title, 'Vendas por mês');
  assert.deepEqual(slide.bars, [{label: 'janeiro', value: 1300}, {label: 'fevereiro', value: 1800}, {label: 'março', value: 2100}]);
  assert.deepEqual(slide.sources, ['F1']); assert.match(out.facts.F1.quote, /janeiro,1300/);
  assert.ok(!out.diagnostics.some(d => ['A007', 'A008', 'A012'].includes(d.code) && d.slide === 2), 'números sustentados pelo fato');
  assert.equal(out.calls.length, r.calls.length);
  const texts = out.ir.slides[1].elements.filter(e => e.type === 'text').map(e => e.text).join(' | ');
  assert.match(texts, /vendas\.csv/, 'o rodapé mostra o nome do arquivo');
  // Sem modelo nenhum também funciona, e o seletor de tipo vale sem instrução.
  const byKind = await editWithDocument(r, 1, csv, '', {kind: 'grafico'});
  assert.equal(byKind.deck.slides[1].kind, 'grafico');
});

test('.txt com frases numéricas pedindo gráfico: sem leitura pela IA; ela só monta as barras, com números dos fatos', async () => {
  const r = await made();
  const txt = await doc('casos.txt', 'Em 2022 foram 1.300 casos registrados na cidade. Em 2023 foram 1.800 casos registrados na cidade.\nEm 2024 foram 2.100 casos registrados na cidade. A equipe atribui o aumento às chuvas do verão.');
  assert.equal(numericFacts(txt, 'casos').length, 3);
  const model = mock({grafico: () => ({titulo: 'Os casos cresceram em 2023', unidade: 'casos', barras: [{rotulo: '2022', valor: 1300}, {rotulo: '2023', valor: 1800}, {rotulo: '2024', valor: 2100}], fontes: ['F1', 'F2', 'F3'], notas: ''})});
  const out = await editWithDocument(r, 2, txt, 'transforme em gráfico dos casos por ano', {model});
  assert.equal(out.deck.slides[2].kind, 'grafico'); assert.equal(out.deck.slides[2].bars.length, 3);
  assert.ok(model.inputs.length <= 2 && model.inputs.every(i => !i.schema.properties.fatos), 'só a chamada do slide (e no máximo 1 reparo)');
  assert.match(out.facts.F1.quote, /1\.300 casos/);
  // Número que não está no documento: o A007 bloqueia e a edição é recusada com a mensagem amigável.
  const invented = mock({grafico: () => ({titulo: 'Os casos cresceram em 2023', unidade: 'casos', barras: [{rotulo: '2022', valor: 1300}, {rotulo: '2023', valor: 9999}], fontes: ['F1', 'F2'], notas: ''})});
  await assert.rejects(editWithDocument(r, 2, txt, 'transforme em gráfico', {model: invented}), e => e instanceof EditError && e.message === NO_NUMBERS);
});

test('pedido de comparação vira comparacao; o seletor de tipo sobrepõe a regra', async () => {
  const r = await made(), document = await doc('clinica.md', MD);
  const compared = await editWithDocument(r, 1, document, 'compare os dois planos', {model: mock()});
  assert.equal(compared.deck.slides[1].kind, 'comparacao'); assert.equal(compared.deck.slides[1].sides.length, 2);
  const forced = await editWithDocument(r, 1, document, 'compare os dois planos', {model: mock(), kind: 'topicos'});
  assert.equal(forced.deck.slides[1].kind, 'topicos');
});

test('documento sem números pedindo gráfico: erro amigável, sem chamar a IA', async () => {
  const r = await made(), model = mock();
  await assert.rejects(editWithDocument(r, 1, await doc('clinica.md', MD), 'faça um gráfico', {model}),
    e => e instanceof EditError && e.message === 'Não achei números comparáveis nesse documento.');
  assert.equal(model.inputs.length, 0);
});

test('inserir depois: deck e roteiro ganham 1; sem modelo, o caminho da IA avisa', async () => {
  const r = await made(), document = await doc('clinica.md', MD);
  const out = await editWithDocument(r, 1, document, '', {model: mock(), insert: true});
  assert.equal(out.deck.slides.length, 6); assert.equal(out.outline.slides.length, 6);
  assert.equal(out.deck.slides[2].kind, 'topicos'); assert.equal(out.deck.slides[1], r.deck.slides[1]); assert.equal(out.deck.slides[3], r.deck.slides[2]);
  assert.match(out.outline.slides[2].mensagem, /clinica\.md/);
  await assert.rejects(editWithDocument(r, 1, document, 'resuma em tópicos'), /modelo/);
  await assert.rejects(editWithDocument(r, 9, document, ''), /fora da apresentação/);
});
