// Modelo carregado entre a geração e as edições (src/pipeline/modelKeeper.ts).
import test from 'node:test';
import assert from 'node:assert/strict';
import {ModelKeeper, IDLE_RELEASE_MS} from '../outputs/tests/pipeline/modelKeeper.js';

function setup(idleMs = IDLE_RELEASE_MS) {
  const log = [], pending = [];
  const timers = {set: (run, ms) => { const t = {run, ms}; pending.push(t); return t; }, clear: t => { pending.splice(pending.indexOf(t), 1); }};
  const keeper = new ModelKeeper(async key => { log.push(`load ${key}`); return {key, release: async () => { log.push(`release ${key}`); }}; }, idleMs, timers);
  return {keeper, log, pending};
}

test('geração e duas edições usam o mesmo modelo: 1 carga em vez de 3', async () => {
  const {keeper, log} = setup();
  const a = await keeper.use('0.6b|cpu', async m => m);
  const b = await keeper.use('0.6b|cpu', async m => m);
  const c = await keeper.use('0.6b|cpu', async m => m);
  assert.equal(a, b); assert.equal(b, c);
  assert.deepEqual(log, ['load 0.6b|cpu']); assert.equal(keeper.loads, 1);
});

test('trocar de modelo (ou de GPU) libera o anterior antes de carregar o novo', async () => {
  const {keeper, log} = setup();
  await keeper.use('0.6b|cpu', async () => {});
  await keeper.use('1.7b|cpu', async () => {});
  assert.deepEqual(log, ['load 0.6b|cpu', 'release 0.6b|cpu', 'load 1.7b|cpu']);
  assert.equal(keeper.loadedKey, '1.7b|cpu');
});

test('5 minutos sem uso liberam o modelo; usar de novo cancela a contagem', async () => {
  const {keeper, log, pending} = setup();
  await keeper.use('m', async () => { assert.equal(pending.length, 0, 'sem contagem durante o uso'); });
  assert.equal(pending.length, 1); assert.equal(pending[0].ms, 5 * 60_000);
  await keeper.use('m', async () => {});
  assert.equal(pending.length, 1, 'contagem reiniciada, não acumulada');
  pending[0].run(); await new Promise(r => setTimeout(r, 0));
  assert.deepEqual(log, ['load m', 'release m']); assert.equal(keeper.loadedKey, null);
  await keeper.use('m', async () => {});
  assert.equal(keeper.loads, 2);
});

test('segundo plano: libera já se ocioso; durante uma geração, só quando ela terminar', async () => {
  const {keeper, log} = setup();
  await keeper.use('m', async () => {});
  await keeper.releaseSoon();
  assert.deepEqual(log, ['load m', 'release m']);
  await keeper.use('m', async () => { await keeper.releaseSoon(); assert.equal(log.at(-1), 'load m', 'não libera no meio'); });
  assert.equal(log.at(-1), 'release m'); assert.equal(keeper.loadedKey, null);
});

test('pré-carga: a geração espera a carga em curso em vez de carregar de novo; erro de carga não fica preso', async () => {
  let resolve, fail = false;
  const log = [];
  const keeper = new ModelKeeper(async key => {
    log.push(`load ${key}`);
    if (fail) throw Error('sem memória');
    await new Promise(r => { resolve = r; });
    return {release: async () => { log.push('release'); }};
  }, 1000, {set: () => 1, clear: () => {}});
  keeper.preload('m');
  const using = keeper.use('m', async m => m);
  await new Promise(r => setTimeout(r, 0));
  resolve(); await using;
  assert.deepEqual(log, ['load m']);
  await keeper.release();
  fail = true;
  keeper.preload('x'); await new Promise(r => setTimeout(r, 0));
  await assert.rejects(keeper.use('x', async () => {}), /sem memória/);
  assert.equal(keeper.loadedKey, null); assert.equal(keeper.inUse, false);
});

test('trocar de modelo durante o uso é recusado', async () => {
  const {keeper} = setup();
  await keeper.use('a', async () => { await assert.rejects(keeper.acquire('b'), /em uso/); });
});
