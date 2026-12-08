// Ajustes de velocidade (src/pipeline/tuning.ts): só fica o que ganhar do padrão por 5% ou mais, medido no aparelho.
import test from 'node:test';
import assert from 'node:assert/strict';
import {bestVariant, callSeconds, estimateSeconds, fairModel, formatDuration, initParams, VARIANTS} from '../outputs/tests/pipeline/tuning.js';

const row = (id, prompt_tps, write_tps, extra = {}) => ({id, load_ms: 2000, prompt_tps, write_tps, ...extra});

test('sem medição ou sem ganho de 5%, o padrão fica', () => {
  assert.deepEqual(bestVariant([]), {id: 'padrao', gain: 0});
  assert.deepEqual(bestVariant([row('padrao', 100, 10), row('flash', 102, 10.2), row('threads6', 90, 9)]), {id: 'padrao', gain: 0});
  assert.deepEqual(bestVariant([row('flash', 200, 20)]), {id: 'padrao', gain: 0}, 'sem a linha do padrão não há comparação');
});

test('fica a variante mais rápida numa chamada típica; variante que falhou não concorre', () => {
  const best = bestVariant([row('padrao', 100, 10), row('flash', 120, 12), row('threads6', 150, 15), row('gpu', 0, 0, {error: 'sem GPU'})]);
  assert.equal(best.id, 'threads6'); assert.ok(Math.abs(best.gain - (1 - 100 / 150)) < 1e-9);
  assert.equal(callSeconds(row('x', 100, 10)), 700 / 100 + 220 / 10);
  assert.equal(callSeconds(row('x', 0, 0)), Infinity);
});

test('estimativa: roteiro + slides + 1 reparo a cada 3 slides, mais a carga', () => {
  assert.equal(estimateSeconds(row('padrao', 100, 10), 5), Math.round(2 + (1 + 5 + 2) * 29));
  assert.equal(formatDuration(45), '45 s'); assert.equal(formatDuration(234), '4 min'); assert.equal(formatDuration(Infinity), 'sem medição');
});

test('parâmetros: o padrão é o de sempre; o contexto não muda em nenhuma variante', () => {
  assert.deepEqual(initParams('m.gguf', false), {model: 'm.gguf', n_ctx: 4096, n_batch: 256, n_gpu_layers: 0, use_mmap: true});
  assert.equal(initParams('m.gguf', true).n_gpu_layers, 99);
  for (const v of VARIANTS) assert.equal(initParams('m.gguf', false, v.tuning).n_ctx, 4096, v.id);
  assert.deepEqual(VARIANTS[0], {id: 'padrao', label: 'Padrão do app', tuning: {}});
});

test('modo feira: LoRA 0.6B se estiver no aparelho, senão o 0.6B, senão nada', () => {
  assert.equal(fairModel({'qwen3-0.6b-slidedsl': true, 'qwen3-0.6b': true}), 'qwen3-0.6b-slidedsl');
  assert.equal(fairModel({'qwen3-0.6b': true}), 'qwen3-0.6b');
  assert.equal(fairModel({'qwen3-1.7b': true}), null);
});
