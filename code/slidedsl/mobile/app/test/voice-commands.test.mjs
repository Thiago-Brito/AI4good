// Comando de voz por slide: frase → ação, sem IA. O editor do PC usa o mesmo arquivo (tests/test_feira_voz.py
// confere a igualdade), então estes casos valem nas duas plataformas.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {parseVoiceCommand, planVoiceAction} from '../outputs/tests/pipeline/voiceCommands.js';
import {allowedKinds} from '../outputs/tests/pipeline/edit.js';

const cases = JSON.parse(fs.readFileSync('test/fixtures/feira_voz.json', 'utf8'));

test('frases da feira: cada fala vira a ação esperada (slide 3 de 5)', () => {
  assert.ok(cases.length >= 40);
  for (const c of cases) {
    const action = parseVoiceCommand(c.fala);
    assert.deepEqual(action, c.acao, c.fala);
    if (!action) continue;
    const plan = planVoiceAction(action, 2, 5);
    if (c.erro) { assert.equal(plan.ok, false, c.fala); assert.equal(plan.message, c.erro, c.fala); continue; }
    assert.equal(plan.ok, true, c.fala);
    if (c.pergunta) assert.equal(plan.question, c.pergunta, c.fala);
    if ('destino' in c) assert.equal(plan.target, c.destino, c.fala);
  }
});

test('nas pontas: subir o primeiro e descer o último são recusados com explicação', () => {
  assert.deepEqual(planVoiceAction({type: 'move', to: 'up'}, 0, 5), {ok: false, message: 'O slide 1 já está no começo.'});
  assert.deepEqual(planVoiceAction({type: 'move', to: 'down'}, 4, 5), {ok: false, message: 'O slide 5 já está no fim.'});
  assert.deepEqual(planVoiceAction({type: 'move', to: 'first'}, 0, 5), {ok: false, message: 'O slide 1 já está na posição 1.'});
});

test('frase livre vira "refazer com a IA" e o tipo sai da regra da etapa 2', () => {
  const chart = parseVoiceCommand('transforma em gráfico');
  assert.deepEqual(allowedKinds(chart.instruction, 'topicos'), ['grafico']);
  const shorter = parseVoiceCommand('deixa mais curto');
  assert.deepEqual(allowedKinds(shorter.instruction, 'topicos'), ['topicos']);
});

test('caixa de edição com foto anexada: o texto vai para a IA com a foto; sem texto, só a foto entra', async () => {
  const {parseEditRequest} = await import('../outputs/tests/pipeline/voiceCommands.js');
  assert.deepEqual(parseEditRequest('sobe', false), {type: 'move', to: 'up'}, 'sem anexo vale o interpretador de comandos');
  const redo = parseEditRequest('explique esta foto em duas frases.', true);
  assert.deepEqual(redo, {type: 'redo', instruction: 'Explique esta foto em duas frases', photo: true});
  assert.deepEqual(planVoiceAction(redo, 2, 5), {ok: true, question: 'Refazer o slide 3 com a IA e colocar a foto anexada: “Explique esta foto em duas frases”?'});
  // Com anexo, nem um texto que parece comando deixa de ir para a IA.
  assert.equal(parseEditRequest('sobe', true).type, 'redo');
  const only = parseEditRequest('   ', true);
  assert.deepEqual(only, {type: 'photo', origin: 'attached'});
  assert.deepEqual(planVoiceAction(only, 2, 5), {ok: true, question: 'Colocar a foto anexada no slide 3?'});
  assert.equal(parseEditRequest('   ', false), null);
});
