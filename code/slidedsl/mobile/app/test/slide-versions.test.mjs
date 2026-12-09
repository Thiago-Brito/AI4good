// Versões por slide (src/pipeline/slideVersions.ts) e o carrossel "Usar esta versão" (edit.ts), junto do
// desfazer/refazer da apresentação inteira (history.ts). Mesma regra de tests/test_feira_versoes_slide.py no PC.
import test from 'node:test';
import assert from 'node:assert/strict';
import {SLIDE_VERSION_LIMIT, trackSlideVersions, chooseSlideVersion, slideVersionLabel} from '../outputs/tests/pipeline/slideVersions.js';
import {noVersions, pushVersion, undoVersion, redoVersion} from '../outputs/tests/pipeline/history.js';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {applySlideVersion, deleteSlide, editTexts, lightVersion, moveSlide, restoreVersion, setTheme, withSlideVersions} from '../outputs/tests/pipeline/edit.js';

const deck = names => ({slides: names.map(n => ({title: n})), plans: names.map(n => `plano ${n}`), previews: names.map(n => `prévia ${n}`)});
const titles = entry => entry.items.map(i => i.slide.title);

test('slide alterado ganha uma versão no fim; mover, excluir e inserir só realinham a lista', () => {
  let v = trackSlideVersions(undefined, deck(['A', 'B', 'C']), deck(['A', 'B2', 'C']));
  assert.deepEqual(v.map(e => e && titles(e)), [null, ['B', 'B2'], null]);
  assert.equal(v[1].current, 1); assert.deepEqual(v[1].items[0], {slide: {title: 'B'}, plan: 'plano B', preview: 'prévia B'});
  v = trackSlideVersions(v, deck(['A', 'B2', 'C']), deck(['A', 'B3', 'C']));
  assert.deepEqual(titles(v[1]), ['B', 'B2', 'B3']); assert.equal(v[1].current, 2);
  assert.deepEqual(trackSlideVersions(v, deck(['A', 'B3', 'C']), deck(['A', 'B3', 'C'])), v, 'sem mudança nos slides (ex.: estilo), nada entra');
  const moved = trackSlideVersions(v, deck(['A', 'B3', 'C']), deck(['A', 'C', 'B3']));
  assert.deepEqual(moved.map(e => e && titles(e)), [null, null, ['B', 'B2', 'B3']]);
  const removed = trackSlideVersions(moved, deck(['A', 'C', 'B3']), deck(['C', 'B3']));
  assert.deepEqual(removed.map(e => !!e), [false, true]);
  const inserted = trackSlideVersions(removed, deck(['C', 'B3']), deck(['C', 'Novo', 'B3']));
  assert.deepEqual(inserted.map(e => !!e), [false, false, true]);
  assert.deepEqual(trackSlideVersions(inserted, deck(['C', 'Novo', 'B3']), deck(['C', 'Novo'])).map(e => !!e), [false, false]);
});

test('escolher uma versão antiga não apaga as outras; edição nova parte dela e entra no fim; limite de 10', () => {
  let names = ['A', 'B'], v;
  for (const next of ['B2', 'B3']) { v = trackSlideVersions(v, deck(names), deck(['A', next])); names = ['A', next]; }
  v = chooseSlideVersion(v, 1, 0, 'prévia nova de B');
  assert.equal(v[1].current, 0); assert.deepEqual(titles(v[1]), ['B', 'B2', 'B3']); assert.equal(v[1].items[0].preview, 'prévia nova de B');
  v = trackSlideVersions(v, deck(['A', 'B']), deck(['A', 'B4']));
  assert.deepEqual(titles(v[1]), ['B', 'B2', 'B3', 'B4']); assert.equal(v[1].current, 3);
  names = ['A', 'B4'];
  for (let k = 5; k <= 15; k++) { v = trackSlideVersions(v, deck(names), deck(['A', `B${k}`])); names = ['A', `B${k}`]; }
  assert.equal(SLIDE_VERSION_LIMIT, 10);
  assert.equal(v[1].items.length, 10); assert.equal(v[1].current, 9);
  // No limite a original (B) fica sempre; sai a segunda mais antiga.
  assert.deepEqual(titles(v[1]), ['B', 'B7', 'B8', 'B9', 'B10', 'B11', 'B12', 'B13', 'B14', 'B15']);
  assert.equal(slideVersionLabel(1, 3), 'Versão 2 de 3');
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


test('no app: edições de um slide enchem o carrossel; "Usar esta versão" é um estado do desfazer; estilo e ordem não criam versão', async () => {
  const original = await generate({model, request: 'Explique a horta da escola.', slides: 5, source: {mode: 'none'}});
  assert.equal(original.slideVersions, undefined);
  let v = noVersions(), now = original;
  // Como applyEdit do App: a edição é aplicada, as versões por slide são atualizadas e o estado anterior é empilhado.
  const edit = async (change, tracked = true) => { const changed = await change(now); v = pushVersion(v, lightVersion(now)); now = tracked ? withSlideVersions(now, changed) : changed; };
  const first = original.deck.slides[1].title;
  await edit(r => editTexts(r, 1, {title: 'Segunda versão do slide'}));
  await edit(r => editTexts(r, 1, {title: 'Terceira versão do slide'}));
  let entry = now.slideVersions[1];
  assert.deepEqual(titles(entry), [first, 'Segunda versão do slide', 'Terceira versão do slide']); assert.equal(entry.current, 2);
  assert.deepEqual(now.slideVersions.map(e => !!e), [false, true, false, false, false]);
  assert.equal(entry.items[0].preview.number, 2); assert.ok(entry.items[0].preview.elements.length > 0, 'cada versão leva a prévia');

  await edit(r => applySlideVersion(r, 1, 0), false);
  assert.equal(now.deck.slides[1].title, first); assert.deepEqual(now.outline.slides[1], original.outline.slides[1]);
  entry = now.slideVersions[1];
  assert.equal(entry.current, 0); assert.equal(entry.items.length, 3);
  assert.ok(now.pptx.byteLength > 1000);
  await assert.rejects(async () => applySlideVersion(now, 1, 0), /já é a versão em uso/);
  await assert.rejects(async () => applySlideVersion(now, 1, 7), /não tem essa versão/);
  await assert.rejects(async () => applySlideVersion(now, 0, 0), /não tem essa versão/);

  // Desfazer da apresentação inteira volta a troca de versão (e as versões vão junto); refazer a repete.
  let step = undoVersion(v, lightVersion(now)); v = step.versions; now = await restoreVersion(step.state);
  assert.equal(now.deck.slides[1].title, 'Terceira versão do slide'); assert.equal(now.slideVersions[1].current, 2);
  step = redoVersion(v, lightVersion(now)); v = step.versions; now = await restoreVersion(step.state);
  assert.equal(now.deck.slides[1].title, first); assert.equal(now.slideVersions[1].current, 0);

  // Edição nova parte da versão escolhida e entra no fim da lista.
  await edit(r => editTexts(r, 1, {title: 'Quarta versão do slide'}));
  assert.deepEqual(titles(now.slideVersions[1]), [first, 'Segunda versão do slide', 'Terceira versão do slide', 'Quarta versão do slide']);
  assert.equal(now.slideVersions[1].current, 3);

  // Estilo, ordem e exclusão ficam só no desfazer da apresentação; as versões acompanham o slide.
  await edit(r => setTheme(r, 'escuro'));
  assert.deepEqual(now.slideVersions.map(e => e?.items.length ?? 0), [0, 4, 0, 0, 0]);
  await edit(r => moveSlide(r, 1, 2));
  assert.deepEqual(now.slideVersions.map(e => e?.items.length ?? 0), [0, 0, 4, 0, 0]);
  await edit(r => deleteSlide(r, 1));
  assert.deepEqual(now.slideVersions.map(e => e?.items.length ?? 0), [0, 4, 0, 0]);
  // A versão antiga continua utilizável depois de mover e trocar o estilo.
  await edit(r => applySlideVersion(r, 1, 1), false);
  assert.equal(now.deck.slides[1].title, 'Segunda versão do slide'); assert.equal(now.deck.theme, 'escuro');
});
