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
