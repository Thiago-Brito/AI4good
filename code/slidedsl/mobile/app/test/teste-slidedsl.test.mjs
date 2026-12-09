// Defeitos achados ao montar, slide a slide, a apresentação sobre o próprio SlideDSL (09/12/2026,
// outputs/feira/teste_slidedsl/PASSO_A_PASSO.md), lado do celular. O PC tem os mesmos casos em tests/test_teste_slidedsl.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import {generate, literalizeDetails, supportedNotes, tightenSchema} from '../outputs/tests/pipeline/generate.js';
import {stripFactIds} from '../outputs/tests/pipeline/editorial.js';
import {redoSlide, requestFacts, setOwnPhoto, removePhoto, wantsShorter, wantsShorterTitle, EDIT_FACTS} from '../outputs/tests/pipeline/edit.js';
import {tablesFromDocument, chartFromTable} from '../outputs/tests/pipeline/chart.js';
import {base64} from '../outputs/tests/pipeline/images.js';

const usage = {input_tokens: 10, output_tokens: 5, prefill_ms: 1, decode_ms: 1};
const FACTS = Object.fromEntries([
  'O modelo escreve o roteiro e depois cada slide na SlideDSL Alto, uma linguagem específica de domínio.',
  'Uma gramática livre de contexto limita o que o modelo pode escrever: a saída sempre tem o formato certo.',
  'O compilador transforma a SlideDSL Alto em uma representação intermediária e gera o arquivo .pptx.',
  'O verificador emite diagnósticos quando um texto não cabe ou um slide fica fraco.',
  'O app gera a apresentação no próprio celular, sem internet, a partir de texto, voz ou documento.',
  'No emulador de celular, gerar 5 slides levou 1.628 segundos na versão 0.8.0 e 341 segundos na versão 0.8.1.',
].map((claim, k) => [`F${k + 1}`, {claim, quote: claim, kind: 'definicao', value: '', author: '', relevance: 'alta', source_id: 'S1', source_title: 'slidedsl.md', url: 'documento:slidedsl.md'}]));

test('texto visível: ".pptx" não gruda na palavra anterior e palavra repetida ("reais e reais") fica uma vez', () => {
  assert.equal(stripFactIds('Gerar o .pptx', []), 'Gerar o .pptx');
  assert.equal(stripFactIds('O compilador gera o arquivo .pptx , sem erro .', []), 'O compilador gera o arquivo .pptx, sem erro.');
  assert.equal(stripFactIds('Gera apresentações com base em dados reais e reais.', []), 'Gera apresentações com base em dados reais.');
  assert.equal(stripFactIds('O texto fica claro ou claro para a turma', []), 'O texto fica claro para a turma');
  assert.equal(stripFactIds('A turma lê mais e mais a cada mês', []), 'A turma lê mais e mais a cada mês');
  assert.equal(stripFactIds('Pesquisa e pesquisadores trabalham juntos', []), 'Pesquisa e pesquisadores trabalham juntos');
});

test('gráfico de tabela com título próprio: o cabeçalho da coluna dos números vira a unidade', () => {
  const raw = '## Tempo para gerar 5 slides no emulador\n\n| Versão | Segundos |\n| --- | --- |\n| 0.8.0 | 1628 |\n| 0.8.1 | 341 |\n| 0.9.0 | 248 |\n';
  const [table] = tablesFromDocument({name: 'numeros.md', chunks: [], raw});
  assert.equal(table.unidade, 'segundos');
  const {data, fact} = chartFromTable(table, 'numeros.md', 'F9');
  assert.equal(data.unidade, 'segundos');
  assert.match(fact.claim, /0\.8\.0 1628 segundos; 0\.8\.1 341 segundos; 0\.9\.0 248 segundos\./);
});

test('notas: frase com número que não está nos fatos citados sai; as outras ficam', () => {
  const notes = 'O app gera 5 slides no emulador. O teste usou relatórios de 2022 com 1000 participantes. Fale devagar.';
  assert.equal(supportedNotes(notes, ['F6'], FACTS), 'O app gera 5 slides no emulador. Fale devagar.');
  assert.equal(supportedNotes('Em 2022 havia 1000 participantes.', ['F6'], FACTS), '');
  assert.equal(supportedNotes('A versão 0.8.1 levou 341 segundos.', ['F6'], FACTS), 'A versão 0.8.1 levou 341 segundos.');
  assert.equal(supportedNotes('Sem números aqui.', [], FACTS), 'Sem números aqui.');
});

test('pedido de conteúdo ao refazer: os fatos que o pedido cita entram no prompt (até 4), com os do roteiro', () => {
  const ask = 'escreva quatro etapas na ordem certa. o modelo escreve, a gramatica limita, o compilador gera o pptx e o verificador confere';
  assert.equal(EDIT_FACTS, 4);
  assert.deepEqual(requestFacts(ask, ['F1', 'F2', 'F3', 'F4'], FACTS), ['F1', 'F2', 'F3', 'F4']);
  // Fato de fora do roteiro com 3 palavras do pedido entra; o do roteiro sem relação com o pedido vai para o fim.
  assert.deepEqual(requestFacts('fale do compilador que transforma e gera o arquivo', ['F5', 'F6'], FACTS).slice(0, 3), ['F3', 'F5', 'F6']);
  // Pedido sem palavra de conteúdo: o roteiro fica como está.
  assert.deepEqual(requestFacts('deixa mais curto', ['F6', 'F5'], FACTS), ['F6', 'F5']);
  // Pedido que enumera as partes: um fato por parte, na ordem do pedido, mesmo quando a parte só tem uma palavra do fato
  // ("verificador") e o roteiro traz outros fatos. No emulador (0.9.1) o roteiro tinha 2 fatos, o do verificador ficava
  // de fora e o 4º item era apagado pelo detalhe literal: 3 etapas em vez de 4.
  assert.deepEqual(requestFacts(ask, ['F5', 'F3'], FACTS), ['F1', 'F2', 'F3', 'F4', 'F5']);
  assert.deepEqual(requestFacts('Escreva quatro etapas na ordem certa. o verificador confere, o compilador gera o pptx, a gramatica limita e o modelo escreve', ['F5'], FACTS).slice(0, 4), ['F4', 'F3', 'F2', 'F1']);
  // Duas partes só: vale a regra antiga (fato de fora precisa de 3 palavras do pedido).
  assert.deepEqual(requestFacts('fale do verificador, com calma', ['F5', 'F6'], FACTS), ['F5', 'F6']);
});

/** Apresentação de 5 slides com fatos (como a gerada com documento): capa, tópicos, etapas, tópicos, conclusão. */
async function withFacts(onEdit) {
  const inputs = [];
  const model = {inputs, async complete(input) {
    inputs.push(input);
    if (input.schema.properties.slides) {
      const n = input.schema.properties.slides.minItems;
      return {text: JSON.stringify({titulo: 'SlideDSL', slides: Array.from({length: n}, (_, i) => ({
        tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : i === 2 ? 'etapas' : 'topicos', mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))}), usage};
    }
    const kind = input.user.match(/\(tipo (\w+)\)/)[1], i = Number(input.user.match(/Escreva o slide (\d+)/)[1]);
    if (input.user.includes('Pedido do usuário') && onEdit) return {text: JSON.stringify(onEdit(input, kind)), usage};
    if (kind === 'capa') return {text: JSON.stringify({titulo: 'O SlideDSL é um projeto de TCC que gera apresentações de slides', subtitulo: 'Um modelo pequeno escreve e o compilador confere.', autor: '', notas: ''}), usage};
    const items = [{rotulo: `Ponto ${i}a`, detalhe: `O slide ${i} explica a primeira parte do projeto com calma.`}, {rotulo: `Ponto ${i}b`, detalhe: `O slide ${i} explica a segunda parte do projeto com calma.`}];
    return {text: JSON.stringify({titulo: kind === 'conclusao' ? 'Teste o app hoje' : `O projeto explica a parte ${i}`, itens: items, fontes: [], notas: 'Notas.'}), usage};
  }};
  const r = await generate({model, request: 'Apresente o SlideDSL.', slides: 5, source: {mode: 'none'}});
  const plans = r.outline.slides.map((p, i) => (i === 2 ? {...p, fatos: ['F1', 'F2', 'F3', 'F4']} : p));
  return {model, result: {...r, facts: FACTS, outline: {...r.outline, slides: plans}}};
}

test('refazer etapas com pedido de 4 passos: o prompt leva os 4 fatos do roteiro, e não só os 3 primeiros', async () => {
  const {model, result} = await withFacts(() => ({titulo: 'Como o SlideDSL funciona', itens: [
    {rotulo: 'O modelo escreve', detalhe: 'O modelo escreve o roteiro e depois cada slide na SlideDSL Alto.'},
    {rotulo: 'A gramática limita', detalhe: 'Uma gramática livre de contexto limita o que o modelo pode escrever.'},
    {rotulo: 'O compilador gera', detalhe: 'O compilador transforma a SlideDSL Alto e gera o arquivo .pptx.'},
    {rotulo: 'O verificador confere', detalhe: 'O verificador emite diagnósticos quando um texto não cabe.'}], fontes: ['F1', 'F2', 'F3', 'F4'], notas: 'Quatro passos.'}));
  const out = await redoSlide(result, 2, 'escreva quatro etapas na ordem certa. o modelo escreve, a gramatica limita, o compilador gera o pptx e o verificador confere', model);
  const block = JSON.parse(model.inputs.at(-1).user.match(/Fatos para este slide:\n(\{.*\})/)[1]);
  assert.deepEqual(Object.keys(block), ['F1', 'F2', 'F3', 'F4']);
  assert.deepEqual(out.deck.slides[2].items.map(i => i.label), ['O modelo escreve', 'A gramática limita', 'O compilador gera', 'O verificador confere']);
  assert.equal(out.deck.slides[2].items[2].detail, 'O compilador transforma a SlideDSL Alto e gera o arquivo .pptx.');
  assert.deepEqual(out.outline.slides[2].fatos, ['F1', 'F2', 'F3', 'F4'], 'o roteiro guardado não muda');
});

test('"deixe o título curto": o título tem limite na chamada e só o título do slide muda', async () => {
  assert.equal(wantsShorterTitle('deixe o titulo curto e direto para a feira'), true);
  assert.equal(wantsShorterTitle('encurte o título'), true);
  assert.equal(wantsShorterTitle('deixa mais curto'), false);
  assert.equal(wantsShorter('deixe o titulo curto e direto para a feira'), false, 'não é pedido de slide inteiro mais curto');
  assert.equal(tightenSchema({type: 'object', properties: {titulo: {type: 'string', maxLength: 80}}}, {maxTitle: 37}).properties.titulo.maxLength, 37);
  const {model, result} = await withFacts(() => ({titulo: 'SlideDSL: slides feitos por IA local', subtitulo: 'Outro subtítulo que a IA escreveu sem ninguém pedir.', autor: '', notas: 'Outras notas.'}));
  const before = result.deck.slides[0];
  assert.equal(Array.from(before.title).length, 63);
  const out = await redoSlide(result, 0, 'deixe o titulo curto e direto para a feira', model);
  const sent = model.inputs.at(-1);
  assert.equal(sent.schema.properties.titulo.maxLength, 38, '60% de 63');
  assert.match(sent.user, /O título novo tem no máximo 38 caracteres\./);
  assert.deepEqual(out.deck.slides[0], {...before, title: 'SlideDSL: slides feitos por IA local'});
  assert.deepEqual(out.deck.slides.slice(1), result.deck.slides.slice(1));
  // Título fechado pela gramática no meio da palavra: sai a palavra cortada e a palavra solta do fim.
  const cut = await withFacts(() => ({titulo: 'O SlideDSL é um projeto de TCC que g', subtitulo: 'Um modelo pequeno escreve.', autor: '', notas: ''}));
  const out2 = await redoSlide(cut.result, 0, 'deixe o titulo curto e direto para a feira', cut.model);
  assert.equal(out2.deck.slides[0].title, 'O SlideDSL é um projeto de TCC');
});

test('"mais curto" com detalhes literais: a frase do documento também respeita o limite do pedido', () => {
  const slide = {kind: 'topicos', title: 'Como funciona', items: [
    {label: 'O modelo escreve', detail: 'O modelo escreve o roteiro e cada slide na linguagem SlideDSL Alto.'},
    {label: 'A gramática limita', detail: 'A gramática livre de contexto limita o que o modelo pode escrever no formato.'}], sources: ['F1', 'F2']};
  const full = literalizeDetails(slide, 'topicos', ['F1', 'F2'], FACTS);
  assert.equal(full.items[0].detail, FACTS.F1.claim);
  const short = literalizeDetails(slide, 'topicos', ['F1', 'F2'], FACTS, 70);
  assert.equal(short.items[0].detail, 'O modelo escreve o roteiro e depois cada slide na SlideDSL Alto');
  assert.equal(short.items[1].detail, 'Uma gramática livre de contexto limita o que o modelo pode escrever');
  assert.ok(short.items.every(i => Array.from(i.detail).length <= 70));
  // Sem oração completa que caiba no limite do pedido, fica o detalhe normal (nada de "…livre de contexto limita").
  assert.equal(literalizeDetails(slide, 'topicos', ['F1', 'F2'], FACTS, 50).items[1].detail, FACTS.F2.claim);
  // Corte normal (sem pedido de "mais curto") que cairia logo antes de "que": fica a oração completa anterior.
  const facts = {F1: {...FACTS.F1, claim: 'O verificador emite diagnósticos quando um texto não cabe, um número não tem fato que o sustente ou um slide fica fraco.'}};
  const four = {kind: 'etapas', title: 'Como funciona', items: [1, 2, 3].map(k => ({label: `Passo ${k}`})).concat([{label: 'O verificador confere', detail: 'O verificador emite diagnósticos quando um texto não cabe no slide.'}]), sources: ['F1']};
  assert.equal(literalizeDetails(four, 'etapas', ['F1'], facts).items[3].detail, 'O verificador emite diagnósticos quando um texto não cabe');
});

test('foto na capa: continua capa, com título e subtítulo; tirar a foto devolve a capa de antes', async () => {
  const {result} = await withFacts();
  const bytes = new Uint8Array(68); bytes.set([0xff, 0xd8, 0xff, 0xe0]);
  const out = await setOwnPhoto(result, 0, {base64: base64(bytes), mime: 'image/jpeg', width: 1600, height: 1200});
  const cover = out.deck.slides[0];
  assert.equal(cover.kind, 'capa'); assert.equal(cover.subtitle, result.deck.slides[0].subtitle); assert.equal(cover.title, result.deck.slides[0].title);
  assert.match(cover.image_file, /^foto_usuario_1_.+\.jpg$/);
  assert.equal(out.outline.slides[0].tipo, 'capa');
  assert.ok(!out.diagnostics.some(d => d.severity === 'ERRO'));
  assert.ok(out.ir.slides[0].elements.some(e => e.type === 'image' || e.kind === 'image' || e.image), 'a foto está na capa compilada');
  const back = await removePhoto(out, 0);
  assert.deepEqual(back.deck.slides[0], {...result.deck.slides[0], image_file: null});
});
