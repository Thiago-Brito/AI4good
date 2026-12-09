import {initLlama, type LlamaContext} from 'llama.rn';
import type {TextModel, Usage} from '../pipeline/types';
import {checkCancelled} from '../pipeline/types';
import {initParams, VARIANTS, type BenchRow, type Tuning} from '../pipeline/tuning';
import {prefixesToDrop, prefixName, systemPrefix, MIN_FREE_BYTES, type PrefixStore} from '../pipeline/prefixCache';
export interface LocalModel extends TextModel {release(): Promise<void>}
/** `tuning`: ajuste medido neste aparelho pelo teste de velocidade (tela Modelo); vazio = padrão de sempre.
 * `store`: onde guardar as instruções já lidas (modo feira); só vale nas chamadas com `reusePrefix`. */
export async function loadModel(path: string, gpu = false, onProgress?: (n: number) => void, tuning: Tuning = {},
    store?: PrefixStore): Promise<LocalModel> {
  const context: LlamaContext = await initLlama(initParams(path, gpu, tuning), onProgress);
  // Instruções que estão no começo do contexto (as da última chamada): se as da próxima forem outras, o llama.rn
  // leria tudo de novo; com o arquivo do prefixo, recarrega o estado já lido.
  let held: string | null = null;
  /** Deixa `head` lido no contexto: carrega o arquivo ou, na primeira vez, lê e salva. Falha aqui nunca impede a chamada. */
  async function restorePrefix(head: string): Promise<Record<string, number>> {
    if (!store) return {};
    const name = prefixName(store.model, head), file = store.files.path(name), start = Date.now();
    try {
      if ((await store.files.list()).some(f => f.name === name)) {
        try { const loaded = await context.loadSession(file); return {prefix_load_ms: Date.now() - start, prefix_tokens: loaded.tokens_loaded}; }
        catch { await store.files.remove(name); }
      }
      if (await store.files.freeBytes() < MIN_FREE_BYTES) return {};
      const read = await context.completion({prompt: head, n_predict: 0});
      if (read.interrupted || read.context_full) return {};  // cancelado no meio: não salva estado pela metade
      const saved = Date.now(), tokens = await context.saveSession(file);
      for (const old of prefixesToDrop((await store.files.list()).filter(f => f.name !== name), 3)) await store.files.remove(old);
      // Com n_predict 0 o llama.rn devolve prompt_ms 0 (emulador, 08/12/2026): o tempo da leitura é o do relógio.
      return {prefix_read_ms: saved - start, prefix_save_ms: Date.now() - saved, prefix_tokens: tokens};
    } catch { return {}; }
  }
  return {
    async complete({system, user, schema, grammar, signal, maxTokens, reusePrefix}) {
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
        const head = systemPrefix(formatted.prompt);
        const prefix = reusePrefix && head && head !== held ? await restorePrefix(head) : {};
        held = head;
        checkCancelled(signal);
        const result = await context.completion({
          prompt: formatted.prompt, ...(grammar ? {grammar} : {response_format}),
          n_predict: Math.min(maxTokens ?? 1400, available), temperature: 0.2, seed: 42,
        });
        // Preserve observed usage even for cancellation or truncated output; Recorder checks JSON.
        const usage: Usage = {input_tokens: result.tokens_evaluated ?? null,
          output_tokens: result.tokens_predicted ?? null,
          // A leitura das instruções feita à parte (1ª vez) conta como leitura; a carga do arquivo fica em timings.
          prefill_ms: result.timings?.prompt_ms == null ? null : result.timings.prompt_ms + (prefix.prefix_read_ms ?? 0),
          decode_ms: result.timings?.predicted_ms ?? null,
          timings: result.timings ? {...result.timings, ...prefix} : undefined};
        return {text: result.context_full || result.truncated || result.interrupted ? '' : (result.content || result.text), usage};
      } finally { signal?.removeEventListener('abort', abort); }
    },
    release: () => context.release(),
  };
}

/** Teste de velocidade: carrega o modelo com cada ajuste e faz a MESMA chamada de slide da geração (`call`, de
 * benchmarkCall: sistema, formato e gramática reais), escrevendo até 48 tokens. Uma variante que falha (GPU sem
 * suporte, por exemplo) fica com `error` e o teste continua. Nenhum outro modelo pode estar carregado. */
export async function benchmark(path: string, call: {system: string; user: string; schema: Record<string, unknown>; grammar: string},
    onProgress: (message: string) => void, variants = VARIANTS): Promise<BenchRow[]> {
  const rows: BenchRow[] = [];
  for (const [k, variant] of variants.entries()) {
    onProgress(`Medindo ${k + 1}/${variants.length}: ${variant.label}`);
    let model: LocalModel | null = null;
    try {
      const start = Date.now();
      model = await loadModel(path, false, undefined, variant.tuning);
      const load_ms = Date.now() - start;
      const {usage} = await model.complete({...call, maxTokens: 48});
      rows.push({id: variant.id, load_ms, prompt_tps: usage.timings?.prompt_per_second ?? 0, write_tps: usage.timings?.predicted_per_second ?? 0});
    } catch (e) {
      rows.push({id: variant.id, load_ms: 0, prompt_tps: 0, write_tps: 0, error: e instanceof Error ? e.message : String(e)});
    } finally { await model?.release().catch(() => {}); }
  }
  return rows;
}
