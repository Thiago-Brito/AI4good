// Prefixo do prompt em disco (modo feira): nomes, limpeza e o adaptador do llama.rn com fronteiras simuladas.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import ts from 'typescript';
import {checkCancelled} from '../outputs/tests/pipeline/types.js';
import * as cache from '../outputs/tests/pipeline/prefixCache.js';
const {systemPrefix, prefixName, prefixesToDrop, withPrefix, USER_MARK} = cache;
const SYSTEM = `<|im_start|>system\n${'instrução '.repeat(100)}<|im_end|>\n`;
const prompt = (user, system = SYSTEM) => `${system}${USER_MARK}${user}<|im_end|>\n<|im_start|>assistant\n`;

test('prefixo: vai até o começo da mensagem do usuário e ignora instruções curtas', () => {
  assert.equal(systemPrefix(prompt('pedido A')), SYSTEM + USER_MARK);
  assert.equal(systemPrefix(prompt('pedido A')), systemPrefix(prompt('pedido B')));
  assert.equal(systemPrefix(prompt('x', '<|im_start|>system\ncurta<|im_end|>\n')), null);
  assert.equal(systemPrefix('sem marcador'), null);
});
test('prefixo: o nome muda com o modelo e com as instruções; sobram os arquivos mais recentes', () => {
  const head = SYSTEM + USER_MARK;
  assert.equal(prefixName('m-1', head), prefixName('m-1', head));
  assert.notEqual(prefixName('m-1', head), prefixName('m-2', head));
  assert.notEqual(prefixName('m-1', head), prefixName('m-1', head.replace('instrução', 'instrucao')));
  assert.match(prefixName('m-1', head), /^prefixo-[0-9a-f]{16}-\d+\.session$/);
  assert.deepEqual(prefixesToDrop([{name: 'a', mtime: 1}, {name: 'b', mtime: 3}, {name: 'c', mtime: 2}], 2), ['a']);
});
test('withPrefix pede o reuso em toda chamada', async () => {
  const seen = [];
  await withPrefix({complete: async input => { seen.push(input.reusePrefix); return {text: '', usage: {}}; }}).complete({system: '', user: '', schema: {}});
  assert.deepEqual(seen, [true]);
});

async function adapter({free = 2 * 1024 ** 3, loadFails = false} = {}) {
  const source = await fs.readFile('src/llm/llamaRn.ts', 'utf8');
  const {outputText} = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}});
  const log = [], disk = new Map();
  let clock = 0, user = 'pedido', system = SYSTEM;
  const context = {
    getFormattedChat: async messages => ({prompt: prompt(messages[1].content, messages[0].content)}),
    tokenize: async () => ({tokens: Array(100).fill(1)}),
    completion: async params => { log.push(['completion', params.n_predict, params.prompt.length]);
      return {content: 'ok', tokens_evaluated: 100, tokens_predicted: 5, timings: {prompt_ms: 40, predicted_ms: 50}}; },
    saveSession: async path => { log.push(['save', path]); disk.set(path.split('/').pop(), ++clock); return 77; },
    loadSession: async path => { log.push(['load', path]); if (loadFails) throw Error('arquivo de outra versão'); return {tokens_loaded: 77, prompt: ''}; },
    stopCompletion: async () => {}, release: async () => {},
  };
  const files = {path: name => `/dados/prefixos/${name}`, list: async () => [...disk].map(([name, mtime]) => ({name, mtime})),
    remove: async name => { log.push(['remove', name]); disk.delete(name); }, freeBytes: async () => free};
  const module = {exports: {}};
  new Function('require', 'module', 'exports', outputText)(name => ({'llama.rn': {initLlama: async () => context},
    '../pipeline/types': {checkCancelled}, '../pipeline/tuning': {initParams: () => ({}), VARIANTS: []}, '../pipeline/prefixCache': cache})[name], module, module.exports);
  const model = await module.exports.loadModel('m.gguf', false, undefined, {}, {files, model: 'm-1'});
  return {model, log, disk, files};
}
const call = (system, reusePrefix = true) => ({system, user: 'pedido', schema: {}, reusePrefix});

test('adaptador: na 1ª vez lê as instruções e salva; a leitura à parte entra no tempo de leitura', async () => {
  const {model, log, disk} = await adapter();
  const first = await model.complete(call(SYSTEM));
  assert.deepEqual(log.map(l => l[0]), ['completion', 'save', 'completion']);
  assert.equal(log[0][1], 0);  // só lê o prefixo, não escreve
  assert.equal(log[0][2], (SYSTEM + USER_MARK).length);
  assert.equal(disk.size, 1);
  assert.ok(first.usage.prefill_ms >= 40); assert.equal(first.usage.prefill_ms, 40 + first.usage.timings.prefix_read_ms); assert.equal(first.usage.timings.prefix_tokens, 77);
  // Mesmas instruções na chamada seguinte: o llama.rn já reaproveita sozinho; nada de arquivo.
  await model.complete(call(SYSTEM));
  assert.deepEqual(log.map(l => l[0]), ['completion', 'save', 'completion', 'completion']);
});
test('adaptador: ao trocar de instruções carrega o arquivo já salvo, sem ler de novo', async () => {
  const {model, log} = await adapter(), other = SYSTEM.replace('instrução', 'roteiro');
  await model.complete(call(SYSTEM)); await model.complete(call(other));
  log.length = 0;
  const again = await model.complete(call(SYSTEM));
  assert.deepEqual(log.map(l => l[0]), ['load', 'completion']);
  assert.equal(again.usage.prefill_ms, 40); assert.ok(again.usage.timings.prefix_load_ms >= 0);
});
test('adaptador: sem reusePrefix, sem espaço ou com arquivo ruim, a chamada segue normalmente', async () => {
  const plain = await adapter();
  await plain.model.complete(call(SYSTEM, false));
  assert.deepEqual(plain.log.map(l => l[0]), ['completion']);
  const full = await adapter({free: 100 * 1024 ** 2});
  assert.equal((await full.model.complete(call(SYSTEM))).text, 'ok');
  assert.deepEqual(full.log.map(l => l[0]), ['completion']);
  const bad = await adapter({loadFails: true}), other = SYSTEM.replace('instrução', 'roteiro');
  await bad.model.complete(call(SYSTEM)); await bad.model.complete(call(other));
  bad.log.length = 0;
  assert.equal((await bad.model.complete(call(SYSTEM))).text, 'ok');
  // Arquivo que não carrega é apagado e refeito.
  assert.deepEqual(bad.log.map(l => l[0]), ['load', 'remove', 'completion', 'save', 'completion']);
});
test('adaptador: guarda no máximo 4 prefixos (o mais antigo sai)', async () => {
  const {model, disk, log} = await adapter();
  for (const word of ['um', 'dois', 'tres', 'quatro', 'cinco']) await model.complete(call(SYSTEM.replace('instrução', word)));
  assert.equal(disk.size, 4);
  assert.equal(log.filter(l => l[0] === 'remove').length, 1);
});
