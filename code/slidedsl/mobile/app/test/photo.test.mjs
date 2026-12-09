// Foto do próprio aparelho num slide (src/pipeline/edit.ts): setOwnPhoto, insertPhotoSlide e redução.
import test from 'node:test';
import assert from 'node:assert/strict';
import JSZip from 'jszip';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {setOwnPhoto, insertPhotoSlide, removePhoto, photoResize, EditError, MAX_PHOTO_SIDE} from '../outputs/tests/pipeline/edit.js';
import {base64} from '../outputs/tests/pipeline/images.js';

const usage = {input_tokens: 1, output_tokens: 1, prefill_ms: 1, decode_ms: 1};
const model = {async complete(input) {
  if (input.schema.properties.slides) {
    const n = input.schema.properties.slides.minItems;
    return {text: JSON.stringify({titulo: 'Horta na escola', slides: Array.from({length: n}, (_, i) => ({
      tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : 'topicos', mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))}), usage};
  }
  const kind = input.user.match(/\(tipo (\w+)\)/)[1], i = Number(input.user.match(/Escreva o slide (\d+)/)[1]);
  const items = [{rotulo: `Canteiro ${i}a`, detalhe: `Os alunos do slide ${i} regam o canteiro todas as manhãs antes da aula.`},
    {rotulo: `Canteiro ${i}b`, detalhe: `A turma do slide ${i} colhe as hortaliças e leva para a merenda da escola.`}];
  return {text: JSON.stringify(kind === 'capa' ? {titulo: 'Horta na escola', subtitulo: 'Como a turma cuida dos canteiros.', autor: '', notas: ''}
    : {titulo: kind === 'conclusao' ? 'Comece pelo canteiro' : `A turma cuida do canteiro ${i}`, itens: items, fontes: [], notas: 'Notas.'}), usage};
}};
const made = () => generate({model, request: 'Explique a horta da escola.', slides: 5, source: {mode: 'none'}});
/** JPEG mínimo (só o começo do arquivo importa para a conferência) com `extra` bytes. */
function jpeg(width, height, extra = 64) {
  const bytes = new Uint8Array(4 + extra); bytes.set([0xff, 0xd8, 0xff, 0xe0]);
  return {base64: base64(bytes), mime: 'image/jpeg', width, height};
}

test('foto em slide de tópicos: vira slide de imagem válido, com título, itens que cabem e crédito de foto própria', async () => {
  const r = await made();
  const out = await setOwnPhoto(r, 1, jpeg(1600, 1200));
  const slide = out.deck.slides[1];
  assert.equal(slide.kind, 'imagem'); assert.equal(slide.title, r.deck.slides[1].title);
  assert.match(slide.image_file, /^foto_usuario_2_.+\.jpg$/); assert.equal(slide.image_query, null);
  assert.ok(slide.items.length >= 1 && slide.items.every(i => !i.detail || i.detail.length <= 70));
  assert.equal(out.outline.slides[1].tipo, 'imagem');
  assert.ok(!out.diagnostics.some(d => d.severity === 'ERRO'));
  assert.deepEqual(out.images.info[slide.image_file].metadata.author, 'Foto do usuário');
  const texts = out.ir.slides[1].elements.filter(e => e.type === 'text').map(e => e.text);
  assert.ok(texts.includes('Foto do usuário · Própria'), 'crédito no slide');
  assert.ok(out.ir.slides[1].elements.some(e => e.type === 'image' && e.file === slide.image_file));
  const zip = await JSZip.loadAsync(out.pptx);
  assert.ok(Object.keys(zip.files).some(f => /^ppt\/media\/.+/.test(f)), 'foto dentro do .pptx');
  // Desfazer = voltar ao resultado anterior, que fica intacto.
  assert.equal(r.deck.slides[1].kind, 'topicos'); assert.deepEqual(r.images.info, {}); assert.equal(r.outline.slides[1].tipo, 'topicos');
});

test('foto em slide de imagem: troca só a foto e mantém legenda e itens; remover depois continua válido', async () => {
  const r = await made();
  const first = await setOwnPhoto(r, 2, jpeg(1200, 900));
  const withCaption = {...first, deck: {...first.deck, slides: first.deck.slides.map((s, i) => (i === 2 ? {...s, caption: 'Canteiro da turma B'} : s))}};
  const second = await setOwnPhoto(withCaption, 2, {width: 1000, height: 1000, mime: 'image/png', base64: base64(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13]))});
  const a = withCaption.deck.slides[2], b = second.deck.slides[2];
  assert.equal(b.caption, 'Canteiro da turma B'); assert.deepEqual(b.items, a.items); assert.equal(b.title, a.title);
  assert.notEqual(b.image_file, a.image_file); assert.match(b.image_file, /\.png$/);
  assert.ok(second.images.data[a.image_file], 'a foto anterior fica para o desfazer');
  const removed = await removePhoto(second, 2);
  assert.equal(removed.deck.slides[2].image_file, null);
});

test('novo slide com foto: deck e roteiro ganham 1, na posição pedida', async () => {
  const r = await made();
  const out = await insertPhotoSlide(r, 2, jpeg(1600, 900), 'Nossa horta em março');
  assert.equal(out.deck.slides.length, 6); assert.equal(out.outline.slides.length, 6); assert.equal(out.ir.slides.length, 6);
  assert.equal(out.deck.slides[3].kind, 'imagem'); assert.equal(out.deck.slides[3].title, 'Nossa horta em março');
  assert.deepEqual(out.outline.slides[3], {tipo: 'imagem', mensagem: 'Nossa horta em março', objetivo: 'Mostrar a foto.', fatos: []});
  assert.equal(out.deck.slides[4], r.deck.slides[3]);
  assert.equal(r.deck.slides.length, 5, 'o anterior fica intacto para o desfazer');
  await assert.rejects(async () => insertPhotoSlide(r, 2, jpeg(800, 600), '  '), /título/);
  await assert.rejects(async () => insertPhotoSlide(r, 9, jpeg(800, 600), 'Foto'), EditError);
});

test('foto grande: a tela reduz para 1600 px; sem redução, ou com mais de 5 MB, é recusada', async () => {
  assert.deepEqual(photoResize(4000, 3000), {width: 1600, height: 1200});
  assert.deepEqual(photoResize(3000, 4000), {width: 1200, height: 1600});
  assert.equal(photoResize(1600, 900), null); assert.equal(MAX_PHOTO_SIDE, 1600);
  const r = await made();
  await assert.rejects(setOwnPhoto(r, 1, jpeg(4000, 3000)), /grande demais/);
  await assert.rejects(setOwnPhoto(r, 1, jpeg(1600, 1200, 5 * 1024 * 1024 + 10)), /5 MB/);
  await assert.rejects(setOwnPhoto(r, 1, {base64: 'R0lGODlh', mime: 'image/gif', width: 10, height: 10}), /JPEG ou PNG/);
  await assert.rejects(setOwnPhoto(r, 1, {base64: 'AAAA', mime: 'image/jpeg', width: 10, height: 10}), /JPEG ou PNG/);
});

test('foto na capa e na conclusão: o compilador decide; se recusar, nada muda', async () => {
  const r = await made();
  for (const index of [0, 4]) {
    try {
      const out = await setOwnPhoto(r, index, jpeg(1600, 1200));
      // A capa continua capa, com a foto (como no PC); a conclusão vira slide de imagem.
      assert.equal(out.deck.slides[index].kind, index === 0 ? 'capa' : 'imagem'); assert.ok(!out.diagnostics.some(d => d.severity === 'ERRO'));
    } catch (e) { assert.ok(e instanceof EditError); }
  }
  assert.equal(r.deck.slides[0].kind, 'capa');
});

test('refazer com foto anexada: a IA reescreve o slide e a foto entra no resultado; sem foto, nada muda', async () => {
  const {redoSlide} = await import('../outputs/tests/pipeline/edit.js');
  const r = await made();
  const calls = [];
  const redoModel = {async complete(input) {
    calls.push(input);
    return {text: JSON.stringify({titulo: 'A horta rende merenda fresca', itens: [
      {rotulo: 'Colheita semanal', detalhe: 'As hortaliças colhidas vão para a merenda da escola toda sexta.'},
      {rotulo: 'Rega diária', detalhe: 'Cada turma rega um canteiro antes da primeira aula.'}], fontes: [], notas: 'Notas.'}), usage};
  }};
  const plain = await redoSlide(r, 2, 'fale da merenda', redoModel);
  assert.equal(plain.deck.slides[2].kind, 'topicos'); assert.equal(plain.deck.slides[2].image_file ?? null, null);
  const before = calls.length;
  const out = await redoSlide(r, 2, 'fale da merenda', redoModel, {photo: jpeg(1600, 1200)});
  const slide = out.deck.slides[2];
  assert.equal(slide.kind, 'imagem'); assert.equal(slide.title, 'A horta rende merenda fresca', 'título escrito pela IA');
  assert.match(slide.image_file, /^foto_usuario_3_.+\.jpg$/);
  assert.equal(out.outline.slides[2].tipo, 'imagem');
  assert.equal(out.calls.length, r.calls.length + (calls.length - before), 'as chamadas da IA ficam registradas');
  assert.ok(!out.diagnostics.some(d => d.severity === 'ERRO'));
  // Foto inválida: recusa antes de gastar uma chamada à IA.
  const spent = calls.length;
  await assert.rejects(redoSlide(r, 2, 'fale da merenda', redoModel, {photo: {base64: 'AAAA', mime: 'image/jpeg', width: 10, height: 10}}), EditError);
  assert.equal(calls.length, spent);
});
