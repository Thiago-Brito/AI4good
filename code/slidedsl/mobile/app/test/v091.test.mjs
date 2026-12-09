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
