// GPT com a chave do usuário (src/pipeline/openai.ts), só com fetch simulado: nenhuma chamada real é feita.
import test from 'node:test';
import assert from 'node:assert/strict';
import {openAIModel, testOpenAIKey, strictSchema, fitToSchema, keyHint, plausibleKey, cleanKey, redactKey, OpenAIError,
  OPENAI_URL, DEFAULT_OPENAI_MODEL} from '../outputs/tests/pipeline/openai.js';
import {generate} from '../outputs/tests/pipeline/generate.js';
import {redoSlide} from '../outputs/tests/pipeline/edit.js';
import {prompts, schemaWithFacts} from '../outputs/tests/pipeline/contracts.js';
import {Recorder} from '../outputs/tests/pipeline/usage.js';
import {testData} from '../outputs/tests/pipeline/testData.js';

const KEY = 'sk-test-0000000000000000000000000000FAKE';  // chave falsa, só para o teste
const item = (rotulo, detalhe) => ({rotulo, detalhe});
/** Conteúdo que o "GPT" devolve, pelo esquema e pelo pedido recebidos. */
function answer(body, titles = {}) {
  const schema = body.response_format.json_schema.schema, user = body.messages[1].content;
  if (schema.properties.slides) {
    const n = schema.properties.slides.minItems;
    return {titulo: 'Horta na escola', slides: Array.from({length: n}, (_, i) => ({
      tipo: i === 0 ? 'capa' : i === n - 1 ? 'conclusao' : 'topicos', mensagem: `Mensagem do slide ${i + 1}`, objetivo: 'Objetivo do slide'}))};
  }
  const i = Number(user.match(/Escreva o slide (\d+)/)[1]), kind = user.match(/\(tipo (\w+)\)/)[1];
  // O modo estrito obriga todo campo: os opcionais vêm vazios.
  if (kind === 'capa') return {titulo: 'Horta na escola', subtitulo: 'Como a turma cuida dos canteiros.', autor: '', notas: ''};
  return {titulo: titles[i] ?? (kind === 'conclusao' ? 'Comece pelo canteiro' : `A turma cuida do canteiro ${i}`),
    itens: [item(`Canteiro ${i}a`, `Os alunos do slide ${i} regam o canteiro todas as manhãs antes da aula.`),
      item(`Canteiro ${i}b`, `A turma do slide ${i} colhe as hortaliças e leva para a merenda da escola.`)], fontes: [], notas: 'Notas.'};
}
/** fetch simulado da OpenAI: guarda os pedidos; `reply` pode trocar a resposta de cada chamada. */
function fakeFetch(reply = () => null, titles = {}) {
  const requests = [];
  const fetch = async (url, init) => {
    const body = init.body ? JSON.parse(init.body) : null;
    requests.push({url, method: init.method, headers: init.headers, body});
    const custom = await reply({url, init, body, n: requests.length});
    if (custom) return {ok: custom.status < 400, status: custom.status, json: async () => custom.json};
    if (init.method === 'GET') return {ok: true, status: 200, json: async () => ({id: url.split('/').pop()})};
    return {ok: true, status: 200, json: async () => ({model: body.model, usage: {prompt_tokens: 120, completion_tokens: 40, completion_tokens_details: {reasoning_tokens: 8}},
      choices: [{finish_reason: 'stop', message: {content: JSON.stringify(answer(body, titles))}}]})};
  };
  return {fetch, requests};
}
const topicos = () => schemaWithFacts(prompts.slide_schemas.topicos.without_facts, []);

test('a chave só aparece pelos 4 últimos caracteres; espaços colados saem', () => {
  assert.equal(cleanKey(` ${KEY}\n`), KEY);
  assert.equal(keyHint(KEY), '••••FAKE'); assert.equal(keyHint(''), ''); assert.ok(!keyHint(KEY).includes(KEY.slice(0, 10)));
  assert.ok(plausibleKey(` ${KEY} `)); assert.ok(!plausibleKey('minha senha')); assert.ok(!plausibleKey('sk-curta'));
  assert.equal(redactKey(`erro com ${KEY} no meio`, KEY), 'erro com sk-… no meio');
});

test('esquema estrito sai do mesmo esquema do slide que vira gramática no modelo local', () => {
  const schema = topicos(), before = JSON.stringify(schema), strict = strictSchema(schema);
  assert.equal(JSON.stringify(schema), before, 'o esquema original não muda');
  const objects = [];
  JSON.stringify(strict, (k, v) => { if (v && v.type === 'object') objects.push(v); return v; });
  assert.ok(objects.length >= 2);
  for (const o of objects) { assert.equal(o.additionalProperties, false); assert.deepEqual(o.required, Object.keys(o.properties)); }
  assert.ok(!JSON.stringify(strict).includes('maxLength') && !JSON.stringify(strict).includes('minLength'));
  assert.deepEqual(Object.keys(strict.properties), Object.keys(schema.properties), 'mesmos campos');
  assert.equal(strict.properties.itens.maxItems, schema.properties.itens.maxItems, 'limites de lista ficam');
});

test('a chamada usa response_format json_schema estrito, devolve o texto ajustado ao esquema e o uso', async () => {
  const {fetch, requests} = fakeFetch(({body}) => body && ({status: 200, json: {usage: {prompt_tokens: 300, completion_tokens: 90},
    choices: [{finish_reason: 'stop', message: {content: JSON.stringify({titulo: 'T'.repeat(500), subtitulo: '',
      itens: [item('Rega diária', 'Cada turma rega um canteiro.'), item('Colheita', 'As hortaliças vão para a merenda.')], fontes: [], notas: ''})}}]}}));
  const model = openAIModel({apiKey: ` ${KEY}\n`, model: 'gpt-teste', fetch});
  const schema = topicos();
  const out = await model.complete({system: 'sistema', user: 'pedido', schema});
  const [request] = requests;
  assert.equal(request.url, `${OPENAI_URL}/chat/completions`); assert.equal(request.method, 'POST');
  assert.equal(request.headers.Authorization, `Bearer ${KEY}`);
  assert.equal(request.body.model, 'gpt-teste'); assert.equal(request.body.store, false);
  assert.deepEqual(request.body.messages, [{role: 'system', content: 'sistema'}, {role: 'user', content: 'pedido'}]);
  assert.equal(request.body.response_format.type, 'json_schema');
  assert.equal(request.body.response_format.json_schema.strict, true);
  assert.deepEqual(request.body.response_format.json_schema.schema, strictSchema(schema));
  const data = JSON.parse(out.text);
  assert.equal(Array.from(data.titulo).length, schema.properties.titulo.maxLength, 'texto acima do máximo é cortado');
  assert.equal(data.itens.length, 2);
  assert.deepEqual({in: out.usage.input_tokens, out: out.usage.output_tokens}, {in: 300, out: 90});
  assert.ok(!JSON.stringify(out).includes(KEY));
});

test('campo opcional que veio vazio só porque o modo estrito exige todo campo é tratado como ausente', () => {
  const schema = {type: 'object', required: ['titulo'], properties: {titulo: {type: 'string', minLength: 3, maxLength: 10},
    autor: {type: 'string', minLength: 1}, notas: {type: 'string'}, itens: {type: 'array', minItems: 2, maxItems: 3, items: {type: 'string'}}}};
  assert.deepEqual(fitToSchema({titulo: 'Um título comprido', autor: '', notas: '', itens: []}, schema), {titulo: 'Um título ', notas: ''});
  assert.deepEqual(fitToSchema({titulo: '', autor: 'Ana', itens: ['a', 'b', 'c', 'd']}, schema), {titulo: '', autor: 'Ana', itens: ['a', 'b', 'c']},
    'campo obrigatório vazio fica (a conferência do pipeline acusa)');
});

test('geração inteira e refazer um slide pelo GPT: tudo por saída estruturada, sem a chave em nenhum registro', async () => {
  const {fetch, requests} = fakeFetch(undefined, {});
  const model = openAIModel({apiKey: KEY, model: DEFAULT_OPENAI_MODEL, fetch});
  const result = await generate({model, request: 'Explique a horta da escola.', slides: 4, source: {mode: 'none'}, slideMode: 'json', extractMode: 'json'});
  assert.equal(result.deck.slides.length, 4); assert.equal(result.deck.slides[0].kind, 'capa');
  assert.equal(result.deck.slides[0].author ?? null, null, 'autor vazio do modo estrito não vira autor');
  assert.ok(requests.length >= 5 && requests.length <= 9, 'roteiro + 4 slides, cada um com no máximo 1 reparo');
  for (const r of requests) {
    assert.equal(r.url, `${OPENAI_URL}/chat/completions`);
    assert.equal(r.body.response_format.json_schema.strict, true);
    assert.equal(r.body.model, DEFAULT_OPENAI_MODEL);
  }
  assert.equal(result.calls.length, requests.length); assert.ok(result.calls.every(c => c.status === 'success' && c.input_tokens === 120 && c.reasoning_tokens === 8));
  // Refazer com IA: a edição também vai para a OpenAI.
  const edit = fakeFetch(undefined, {3: 'A horta rende merenda fresca'});
  const redone = await redoSlide(result, 2, 'fale da merenda', openAIModel({apiKey: KEY, model: DEFAULT_OPENAI_MODEL, fetch: edit.fetch}));
  assert.equal(redone.deck.slides[2].title, 'A horta rende merenda fresca'); assert.ok(edit.requests.length >= 1 && edit.requests.length <= 2);
  assert.match(edit.requests[0].body.messages[1].content, /Pedido do usuário para este slide: fale da merenda/);
  // Dados de teste exportados: sem a chave (nem inteira nem parte dela).
  const exported = JSON.stringify(testData({calls: redone.calls, device_start: null, device_end: null,
    model: {id: 'openai', label: 'GPT (OpenAI)', provider: 'openai', model: DEFAULT_OPENAI_MODEL}, status: 'success', wall_ms: 1, slides: 4,
    diagnostics: redone.diagnostics, source_mode: 'none', edits: [{done: 'Slide 3 refeito.', wall_ms: 1, calls: redone.calls.slice(result.calls.length)}]}));
  assert.ok(!exported.includes(KEY) && !exported.includes(KEY.slice(3, 20)) && !exported.includes('Bearer'));
});

test('chave inválida: mensagem clara, sem a chave, e a geração para em vez de montar slides pelo compilador', async () => {
  // A OpenAI repete parte da chave no corpo do erro 401: o corpo não pode ir para a mensagem.
  const unauthorized = {status: 401, json: {error: {message: `Incorrect API key provided: ${KEY}.`, code: 'invalid_api_key'}}};
  const first = fakeFetch(() => unauthorized);
  const error = await openAIModel({apiKey: KEY, model: 'gpt-teste', fetch: first.fetch}).complete({system: 's', user: 'u', schema: topicos()}).catch(e => e);
  assert.ok(error instanceof OpenAIError); assert.equal(error.problem, 'chave'); assert.equal(error.fatal, true);
  assert.match(error.message, /HTTP 401/); assert.match(error.message, /voltar ao modelo local/);
  assert.ok(!error.message.includes(KEY) && !error.message.includes('Incorrect'));
  // No meio da geração (3ª chamada): para tudo.
  const middle = fakeFetch(({n}) => (n >= 3 ? unauthorized : null));
  const records = [];
  const failed = await generate({model: openAIModel({apiKey: KEY, model: 'gpt-teste', fetch: middle.fetch}), request: 'Explique a horta da escola.',
    slides: 4, source: {mode: 'none'}, slideMode: 'json', onCalls: c => { records.splice(0, records.length, ...c); }}).catch(e => e);
  assert.ok(failed instanceof OpenAIError); assert.equal(middle.requests.length, 3, 'não tenta as chamadas seguintes');
  assert.equal(records.at(-1).status, 'failed'); assert.ok(!JSON.stringify(records).includes(KEY), 'o registro das chamadas não tem a chave');
});

test('sem internet, modelo inexistente, cota e pedido recusado: cada um com a sua mensagem, sempre sem a chave', async () => {
  const offline = async () => { throw new TypeError(`Network request failed (Authorization: Bearer ${KEY})`); };
  const net = await openAIModel({apiKey: KEY, model: 'gpt-teste', fetch: offline}).complete({system: 's', user: 'u', schema: topicos()}).catch(e => e);
  assert.equal(net.problem, 'rede'); assert.equal(net.fatal, true); assert.match(net.message, /Sem conexão com a OpenAI/); assert.ok(!net.message.includes(KEY));
  for (const [status, problem, text] of [[404, 'modelo', /não existe ou a chave não tem acesso/], [429, 'cota', /limite de uso ou falta de crédito/],
    [403, 'chave', /não tem permissão/], [503, 'rede', /fora do ar/], [400, 'pedido', /HTTP 400, invalid_value: model/]]) {
    const {fetch} = fakeFetch(() => ({status, json: {error: {message: `segredo ${KEY}`, code: 'invalid_value', param: 'model'}}}));
    const e = await openAIModel({apiKey: KEY, model: 'gpt-teste', fetch}).complete({system: 's', user: 'u', schema: topicos()}).catch(x => x);
    assert.equal(e.problem, problem, String(status)); assert.match(e.message, text); assert.ok(!e.message.includes(KEY));
  }
  // Cancelar durante a chamada: é cancelamento, não erro de rede.
  const controller = new AbortController();
  const hanging = (url, init) => new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(new Error('aborted'))));
  const pending = openAIModel({apiKey: KEY, model: 'gpt-teste', fetch: hanging}).complete({system: 's', user: 'u', schema: topicos(), signal: controller.signal});
  controller.abort();
  await assert.rejects(pending, /Operação cancelada/);
  // Demora além do limite: erro de rede com mensagem própria.
  const slow = await openAIModel({apiKey: KEY, model: 'gpt-teste', fetch: hanging, timeoutMs: 20}).complete({system: 's', user: 'u', schema: topicos()}).catch(e => e);
  assert.equal(slow.problem, 'rede'); assert.match(slow.message, /não respondeu a tempo/);
  // Sem chave ou sem modelo: nem chama a rede.
  const {fetch, requests} = fakeFetch();
  await assert.rejects(openAIModel({apiKey: '  ', model: 'gpt-teste', fetch}).complete({system: 's', user: 'u', schema: topicos()}), /Cole a chave da OpenAI/);
  assert.equal(requests.length, 0);
});

test('recusa e resposta cortada: erro que pede reparo (não é fatal) e o uso informado fica no registro', async () => {
  const {fetch} = fakeFetch(({n}) => ({status: 200, json: {usage: {prompt_tokens: 50, completion_tokens: 7},
    choices: [n === 1 ? {finish_reason: 'stop', message: {content: null, refusal: 'não posso'}} : {finish_reason: 'length', message: {content: '{"titulo": "Cort'}}]}}));
  const recorder = new Recorder(openAIModel({apiKey: KEY, model: 'gpt-teste', fetch}), 4);
  const refused = await recorder.json('slide', 's', 'u', topicos(), 2).catch(e => e);
  assert.ok(refused instanceof OpenAIError); assert.equal(refused.fatal, false); assert.match(refused.message, /recusou o pedido/);
  const cut = await recorder.json('slide', 's', 'u', topicos(), 2, 1).catch(e => e);
  assert.match(cut.message, /cortada no limite de saída/);
  assert.deepEqual(recorder.calls.map(c => [c.status, c.input_tokens, c.output_tokens]), [['failed', 50, 7], ['failed', 50, 7]]);
});

test('modelo que só aceita a temperatura padrão: repete uma vez sem o parâmetro e segue sem ele', async () => {
  const {fetch, requests} = fakeFetch(({body}) => (body && 'temperature' in body
    ? {status: 400, json: {error: {message: 'Unsupported value', code: 'unsupported_value', param: 'temperature'}}} : null));
  const model = openAIModel({apiKey: KEY, model: 'gpt-teste', fetch});
  const user = 'Escreva o slide 2 (tipo topicos).';
  assert.ok(JSON.parse((await model.complete({system: 's', user, schema: topicos()})).text).titulo);
  await model.complete({system: 's', user, schema: topicos()});
  assert.deepEqual(requests.map(r => 'temperature' in r.body), [true, false, false]);
});

test('“Testar chave”: consulta o modelo no catálogo, sem gerar texto', async () => {
  const good = fakeFetch();
  const ok = await testOpenAIKey({apiKey: KEY, model: 'gpt-teste', fetch: good.fetch});
  assert.equal(ok.ok, true); assert.match(ok.message, /Chave válida: o modelo “gpt-teste” está acessível/);
  assert.deepEqual(good.requests.map(r => [r.method, r.url]), [['GET', `${OPENAI_URL}/models/gpt-teste`]]);
  assert.equal(good.requests[0].headers.Authorization, `Bearer ${KEY}`);
  const bad = await testOpenAIKey({apiKey: KEY, model: 'gpt-teste', fetch: fakeFetch(() => ({status: 401, json: {error: {message: KEY}}})).fetch});
  assert.equal(bad.ok, false); assert.match(bad.message, /chave inválida ou revogada/); assert.ok(!bad.message.includes(KEY));
  const missing = await testOpenAIKey({apiKey: KEY, model: 'gpt-nao-existe', fetch: fakeFetch(() => ({status: 404, json: {}})).fetch});
  assert.equal(missing.ok, false); assert.match(missing.message, /“gpt-nao-existe” não existe/);
  const offline = await testOpenAIKey({apiKey: KEY, model: 'gpt-teste', fetch: async () => { throw new Error('offline'); }});
  assert.equal(offline.ok, false); assert.match(offline.message, /Sem conexão com a OpenAI/);
});
