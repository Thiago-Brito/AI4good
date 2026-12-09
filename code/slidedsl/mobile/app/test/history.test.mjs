// Voltar e avançar versões (src/pipeline/history.ts) e a restauração de um estado guardado sem o .pptx (edit.ts).
import test from 'node:test';
import assert from 'node:assert/strict';
import {HISTORY_LIMIT, noVersions, pushVersion, undoVersion, redoVersion, versionLabel} from '../outputs/tests/pipeline/history.js';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {lightVersion, restoreVersion, setTheme, moveSlide, editTexts} from '../outputs/tests/pipeline/edit.js';

test('desfazer e refazer andam pelos estados; edição nova depois de desfazer descarta o ramo à frente', () => {
  let v = noVersions(), now = 'A';
  assert.equal(undoVersion(v, now), null); assert.equal(redoVersion(v, now), null);
  for (const next of ['B', 'C', 'D']) { v = pushVersion(v, now); now = next; }
  assert.equal(versionLabel(v), 'Versão 4 de 4');
  let step = undoVersion(v, now); v = step.versions; now = step.state;
  step = undoVersion(v, now); v = step.versions; now = step.state;
  assert.equal(now, 'B'); assert.deepEqual(v, {past: ['A'], future: ['D', 'C']}); assert.equal(versionLabel(v), 'Versão 2 de 4');
  step = redoVersion(v, now); v = step.versions; now = step.state;
  assert.equal(now, 'C'); assert.deepEqual(v, {past: ['A', 'B'], future: ['D']});
  v = pushVersion(v, now); now = 'E';  // edição nova: D some
  assert.deepEqual(v, {past: ['A', 'B', 'C'], future: []});
  assert.equal(redoVersion(v, now), null);
});

test('limite de 30 estados, contando o atual: os mais antigos saem', () => {
  let v = noVersions(), now = 0;
  for (let k = 1; k <= 50; k++) { v = pushVersion(v, now); now = k; }
  assert.equal(HISTORY_LIMIT, 30);
  assert.equal(v.past.length, 29); assert.equal(v.past[0], 21); assert.equal(v.past.at(-1), 49);
  let undone = 0;
  for (let step = undoVersion(v, now); step; step = undoVersion(v, now)) { v = step.versions; now = step.state; undone++; }
  assert.equal(undone, 29); assert.equal(now, 21); assert.equal(v.future.length, 29);
});

const usage = {input_tokens: 1, output_tokens: 1, prefill_ms: 1, decode_ms: 1};
const model = {async complete(input) {
  if (input.schema.properties.slides) {
    const n = input.schema.properties.slides.minItems;
    return {text: JSON.stringify({titulo: 'Horta na escola', slides: Array.from({length: n}, (_, i) => ({
      tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : 'topicos', mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))}), usage};
  }
  const kind = input.user.match(/\(tipo (\w+)\)/)[1], i = Number(input.user.match(/Escreva o slide (\d+)/)[1]);
  return {text: JSON.stringify(kind === 'capa' ? {titulo: 'Horta na escola', subtitulo: 'Como a turma cuida dos canteiros.', autor: '', notas: ''}
    : {titulo: kind === 'conclusao' ? 'Comece pelo canteiro' : `A turma cuida do canteiro ${i}`, itens: [
      {rotulo: `Canteiro ${i}a`, detalhe: `Os alunos do slide ${i} regam o canteiro todas as manhãs antes da aula.`},
      {rotulo: `Canteiro ${i}b`, detalhe: `A turma do slide ${i} colhe as hortaliças e leva para a merenda da escola.`}], fontes: [], notas: 'Notas.'}), usage};
}};

test('estilo, mover e texto empilham estados da apresentação inteira; o estado guardado vai sem o .pptx e é refeito ao voltar', async () => {
  const original = await generate({model, request: 'Explique a horta da escola.', slides: 5, source: {mode: 'none'}});
  let v = noVersions(), now = original;
  const edit = async change => { const next = await change(now); v = pushVersion(v, lightVersion(now)); now = next; };
  await edit(r => setTheme(r, 'escuro'));
  await edit(r => moveSlide(r, 1, 2));
  await edit(r => editTexts(r, 1, {title: 'Título trocado à mão'}));
  assert.ok(v.past.every(s => s.pptx.byteLength === 0), 'estados guardados não levam o .pptx');
  // Desfaz as três edições: volta à apresentação original, com o .pptx refeito.
  for (let k = 0; k < 3; k++) { const step = undoVersion(v, lightVersion(now)); v = step.versions; now = await restoreVersion(step.state); }
  assert.deepEqual(now.deck, original.deck); assert.equal(now.deck.theme ?? 'claro', 'claro');
  assert.ok(now.pptx.byteLength > 1000);
  assert.deepEqual(new Uint8Array(now.pptx).slice(0, 2), new Uint8Array([0x50, 0x4b]), 'é um .pptx (zip)');
  // Refaz duas: estilo escuro e slides trocados, sem o título editado.
  for (let k = 0; k < 2; k++) { const step = redoVersion(v, lightVersion(now)); v = step.versions; now = await restoreVersion(step.state); }
  assert.equal(now.deck.theme, 'escuro'); assert.equal(now.deck.slides[2].title, original.deck.slides[1].title);
  assert.notEqual(now.deck.slides[1].title, 'Título trocado à mão');
  assert.equal(versionLabel(v), 'Versão 3 de 4');
});
