// "Minhas apresentações" (src/pipeline/library.ts): o formato salvo leva o deck, as versões dos slides e o histórico.
import test from 'node:test';
import assert from 'node:assert/strict';
import {LIBRARY_FORMAT, newPresentationId, packPresentation, presentationDate, presentationMeta, renamedMeta, sortPresentations,
  unpackPresentation} from '../outputs/tests/pipeline/library.js';
import {noVersions, pushVersion, undoVersion} from '../outputs/tests/pipeline/history.js';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {applySlideVersion, editTexts, lightVersion, restoreVersion, setOwnPhoto, setTheme, withSlideVersions} from '../outputs/tests/pipeline/edit.js';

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
// PNG 1x1 válido.
const photo = {base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', mime: 'image/png', width: 1, height: 1};

test('salvar e abrir: o resultado, as versões dos slides e o histórico voltam iguais; dá para continuar editando', async () => {
  const original = await generate({model, request: 'Explique a horta da escola.', slides: 5, source: {mode: 'none'}});
  let v = noVersions(), now = original;
  const edit = async (change, tracked = true) => { const changed = await change(now); v = pushVersion(v, lightVersion(now)); now = tracked ? withSlideVersions(now, changed) : changed; };
  await edit(r => editTexts(r, 1, {title: 'Segunda versão do slide'}));
  await edit(r => setOwnPhoto(r, 2, photo));
  await edit(r => setTheme(r, 'escuro'));
  const step = undoVersion(v, lightVersion(now)); v = step.versions; now = await restoreVersion(step.state);  // 1 estado à frente

  const created = new Date('2026-12-08T22:00:00Z');
  const meta = presentationMeta('abc123xyz', now, v, 'Qwen3 0.6B SlideDSL (LoRA)', undefined, created);
  assert.deepEqual({...meta, preview: null}, {id: 'abc123xyz', title: 'Horta na escola', createdAt: created.toISOString(), updatedAt: created.toISOString(),
    slides: 5, model: 'Qwen3 0.6B SlideDSL (LoRA)', preview: null, dark: false, versions: 4});
  assert.equal(meta.preview.number, 1);

  const text = JSON.stringify(packPresentation(meta, now, v));
  const saved = JSON.parse(text);
  assert.equal(saved.format, LIBRARY_FORMAT);
  // A foto (base64) é gravada uma vez só, não em cada estado do histórico.
  assert.equal(text.split(photo.base64).length - 1, 1);
  assert.ok(!('pptx' in saved.current) && saved.past.every(s => !('pptx' in s)));

  const opened = unpackPresentation(saved);
  assert.deepEqual(opened.meta, meta);
  assert.deepEqual(opened.result.deck, now.deck); assert.deepEqual(opened.result.slideVersions, now.slideVersions);
  assert.equal(opened.versions.past.length, 2); assert.equal(opened.versions.future.length, 1);
  assert.equal(opened.result.pptx.byteLength, 0);
  let again = await restoreVersion(opened.result);
  assert.deepEqual(new Uint8Array(again.pptx).slice(0, 2), new Uint8Array([0x50, 0x4b]));
  assert.ok(again.pptx.byteLength > 1000);
  // Continua editando: o carrossel do slide 2 e o desfazer funcionam na apresentação aberta.
  assert.equal(again.slideVersions[1].items.length, 2);
  again = await applySlideVersion(again, 1, 0);
  assert.equal(again.deck.slides[1].title, original.deck.slides[1].title);
  const back = undoVersion(opened.versions, lightVersion(again));
  assert.ok(!(await restoreVersion(back.state)).deck.slides[2].image_file, 'desfazer volta ao estado sem a foto');

  // Regravar depois de editar mantém o nome dado pelo usuário, a data de criação e o modelo que gerou.
  const renamed = renamedMeta(meta, '  Plano B:   horta  ');
  assert.equal(renamed.title, 'Plano B: horta');
  assert.throws(() => renamedMeta(meta, '   '), /Escreva um nome/);
  const later = presentationMeta(meta.id, again, opened.versions, 'outro modelo', renamed, new Date('2026-12-09T08:00:00Z'));
  assert.equal(later.title, 'Plano B: horta'); assert.equal(later.createdAt, meta.createdAt); assert.equal(later.model, meta.model);
  assert.equal(later.updatedAt, '2026-12-09T08:00:00.000Z');
});

test('lista da mais recente para a mais antiga; arquivo estranho é recusado; id serve de nome de pasta', () => {
  const m = (id, updatedAt) => ({id, updatedAt});
  assert.deepEqual(sortPresentations([m('a', '2026-12-01T10:00:00.000Z'), m('b', '2026-12-09T10:00:00.000Z'), m('c', '2026-12-05T10:00:00.000Z')]).map(x => x.id), ['b', 'c', 'a']);
  assert.throws(() => unpackPresentation({format: 99}), /não pôde ser lida/);
  assert.throws(() => unpackPresentation(null), /não pôde ser lida/);
  assert.match(newPresentationId(), /^[a-z0-9]{6,20}$/);
  assert.notEqual(newPresentationId(1, 0.1), newPresentationId(1, 0.9));
  assert.match(presentationDate('2026-12-08T22:10:00'), /^08\/12\/2026 22:10$/);
});
