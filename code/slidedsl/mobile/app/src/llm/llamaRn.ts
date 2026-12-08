import {initLlama, type LlamaContext} from 'llama.rn';
import type {TextModel, Usage} from '../pipeline/types';
import {checkCancelled} from '../pipeline/types';
import {initParams, VARIANTS, type BenchRow, type Tuning} from '../pipeline/tuning';
export interface LocalModel extends TextModel {release(): Promise<void>}
/** `tuning`: ajuste medido neste aparelho pelo teste de velocidade (tela Modelo); vazio = padrão de sempre. */
export async function loadModel(path: string, gpu = false, onProgress?: (n: number) => void, tuning: Tuning = {}): Promise<LocalModel> {
  const context: LlamaContext = await initLlama(initParams(path, gpu, tuning), onProgress);
  return {
    async complete({system, user, schema, grammar, signal}) {
      checkCancelled(signal);
      const abort = () => { void context.stopCompletion().catch(() => {}); };
      signal?.addEventListener('abort', abort, {once: true});
      try {
        const messages = [{role: 'system', content: system}, {role: 'user', content: `${user}\n/no_think`}];
        const response_format = {type: 'json_schema' as const, json_schema: {strict: true, schema}};
        const formatted = await context.getFormattedChat(messages, undefined,
          {jinja: true, enable_thinking: false});
        checkCancelled(signal);
        const tokens = await context.tokenize(formatted.prompt);
        const available = 4096 - tokens.tokens.length - 32;
        if (available < 512) throw Error('Pedido e fontes excedem o contexto de 4096 tokens. Encurte o pedido ou o texto da fonte.');
        checkCancelled(signal);
        // Passar `prompt` (já formatado com o raciocínio desligado) e não `messages`: com
        // messages+jinja o formato de chat do Qwen3 monta uma gramática que admite um bloco
        // <think> antes do JSON. Sem messages, o llama.rn envia `json_schema` ao llama.cpp,
        // que o converte em gramática estrita desde o primeiro token (teste no emulador, 23/11/2026).
        // Modo gramática: a GBNF do slide em SlideDSL Alto restringe desde o primeiro token, como o
        // JSON Schema convertido (o llama.rn dá prioridade a `grammar` quando ambos existem).
        const result = await context.completion({
          prompt: formatted.prompt, ...(grammar ? {grammar} : {response_format}),
          n_predict: Math.min(1400, available), temperature: 0.2, seed: 42,
        });
        // Preserve observed usage even for cancellation or truncated output; Recorder checks JSON.
        const usage: Usage = {input_tokens: result.tokens_evaluated ?? null,
          output_tokens: result.tokens_predicted ?? null,
          prefill_ms: result.timings?.prompt_ms ?? null, decode_ms: result.timings?.predicted_ms ?? null,
          timings: result.timings ? {...result.timings} : undefined};
        return {text: result.context_full || result.truncated || result.interrupted ? '' : (result.content || result.text), usage};
      } finally { signal?.removeEventListener('abort', abort); }
    },
    release: () => context.release(),
  };
}

// Texto fixo do teste de velocidade: ~300 tokens lidos e 48 escritos, sem gramática, mesma semente.
const BENCH_PROMPT = `<|im_start|>system\nVocê escreve slides curtos em português.<|im_end|>\n<|im_start|>user\n${
  'A energia solar residencial usa painéis no telhado para gerar eletricidade durante o dia. O inversor converte a corrente contínua em alternada. A conta de luz cai quando a casa consome o que gera. '.repeat(6)
}\nEscreva três tópicos curtos sobre o texto. /no_think<|im_end|>\n<|im_start|>assistant\n`;
/** Teste de velocidade: carrega o modelo com cada ajuste, lê o mesmo texto e escreve 48 tokens. Uma variante que
 * falha (GPU sem suporte, por exemplo) fica com `error` e o teste continua. Nenhum outro modelo pode estar carregado. */
export async function benchmark(path: string, onProgress: (message: string) => void, variants = VARIANTS): Promise<BenchRow[]> {
  const rows: BenchRow[] = [];
  for (const [k, variant] of variants.entries()) {
    onProgress(`Medindo ${k + 1}/${variants.length}: ${variant.label}`);
    let context: LlamaContext | null = null;
    try {
      const start = Date.now();
      context = await initLlama(initParams(path, false, variant.tuning));
      const load_ms = Date.now() - start;
      const result = await context.completion({prompt: BENCH_PROMPT, n_predict: 48, temperature: 0, seed: 42});
      rows.push({id: variant.id, load_ms, prompt_tps: result.timings?.prompt_per_second ?? 0, write_tps: result.timings?.predicted_per_second ?? 0});
    } catch (e) {
      rows.push({id: variant.id, load_ms: 0, prompt_tps: 0, write_tps: 0, error: e instanceof Error ? e.message : String(e)});
    } finally { await context?.release().catch(() => {}); }
  }
  return rows;
}
