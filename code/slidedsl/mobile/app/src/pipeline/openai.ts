// GPT com a chave do usuário (plano da feira, etapa 6.4): a geração e as edições usam a OpenAI em vez do modelo
// local. A saída é estruturada (`response_format` com `json_schema` estrito) a partir do mesmo esquema por slide que
// no modelo local vira gramática; por isso o pipeline roda no modo JSON (`slideMode: 'json'`, `extractMode: 'json'`).
// Porte de src/slidedsl/models/openai_model.py (strict_schema, fit_to_schema e o corpo do pedido).
// Sem dependência de React Native: a tela entrega o `fetch` e a chave lida do armazenamento seguro.
// A chave nunca entra em mensagem de erro, em registro de chamada nem nos dados de teste: os erros são montados só
// com o código HTTP (o corpo do erro da OpenAI pode repetir parte da chave e não é usado).
import {FatalModelError, type JsonSchema, type TextModel, type Usage} from './types.js';

export const OPENAI_URL = 'https://api.openai.com/v1';
/** Modelo sugerido no campo "Modelo" (texto livre). O mesmo padrão vale no servidor do PC (user_config.py). */
export const DEFAULT_OPENAI_MODEL = 'gpt-5.4-mini';
export const OPENAI_OUTPUT_TOKENS = 2048;
export const BACK_TO_LOCAL = 'Você pode voltar ao modelo local.';

export type OpenAIProblem = 'chave' | 'rede' | 'modelo' | 'cota' | 'pedido' | 'resposta';
/** Problemas que não adianta repetir na chamada seguinte: a geração para em vez de montar slides pelo compilador. */
const FATAL: OpenAIProblem[] = ['chave', 'rede', 'modelo', 'cota'];
export class OpenAIError extends FatalModelError {
  constructor(readonly problem: OpenAIProblem, message: string) { super(message, FATAL.includes(problem)); }
}

export type Fetch = (url: string, init: {method: string; headers: Record<string, string>; body?: string; signal?: AbortSignal}) =>
  Promise<{ok: boolean; status: number; json(): Promise<unknown>}>;

/** Chave sem espaços e quebras de linha (colar do navegador costuma trazer). */
export function cleanKey(key: string): string { return key.replace(/\s+/g, ''); }
/** Formato plausível de chave da OpenAI; a prova real é o botão "Testar chave". */
export function plausibleKey(key: string): boolean { return /^sk-[A-Za-z0-9_-]{20,300}$/.test(cleanKey(key)); }
/** O que a tela mostra de uma chave salva: só os 4 últimos caracteres. */
export function keyHint(key: string): string {
  const clean = cleanKey(key);
  return clean.length >= 8 ? `••••${clean.slice(-4)}` : clean ? '••••' : '';
}
/** Tira de um texto qualquer ocorrência da chave (defesa extra para mensagens que vêm de fora). */
export function redactKey(text: string, key: string): string {
  const clean = cleanKey(key);
  return clean.length >= 8 ? text.split(clean).join('sk-…') : text;
}

/** Porte de strict_schema: todo objeto fecha as propriedades e exige todas; comprimentos de texto saem (não são
 * aceitos no modo estrito) e continuam sendo conferidos no aparelho. O esquema original não é alterado. */
export function strictSchema(schema: JsonSchema): JsonSchema {
  const result = JSON.parse(JSON.stringify(schema)) as JsonSchema;
  const visit = (node: unknown): void => {
    if (Array.isArray(node)) { node.forEach(visit); return; }
    if (!node || typeof node !== 'object') return;
    const n = node as Record<string, unknown>;
    if (n.type === 'object') { n.additionalProperties = false; n.required = Object.keys((n.properties ?? {}) as object); }
    if (n.type === 'array' && n.items === undefined) n.items = {type: 'string'};
    delete n.minLength; delete n.maxLength;
    Object.values(n).forEach(visit);
  };
  visit(result);
  return result;
}

/** Porte de fit_to_schema: corta textos e listas acima do máximo (o modo estrito não leva maxLength). Além disso,
 * o modo estrito obriga o modelo a escrever todo campo: um campo opcional que veio vazio e não poderia ser vazio
 * ("autor": "") é tratado como ausente. Mínimos e enums continuam exigidos pela conferência do pipeline. */
export function fitToSchema(value: unknown, schema: JsonSchema | undefined): unknown {
  if (!schema || typeof schema !== 'object') return value;
  if (typeof value === 'string' && typeof schema.maxLength === 'number') {
    const chars = Array.from(value);
    return chars.length > schema.maxLength ? chars.slice(0, schema.maxLength).join('') : value;
  }
  if (Array.isArray(value)) {
    const items = value.map(item => fitToSchema(item, schema.items as JsonSchema | undefined));
    return typeof schema.maxItems === 'number' ? items.slice(0, schema.maxItems) : items;
  }
  if (value && typeof value === 'object') {
    const props = (schema.properties ?? {}) as Record<string, JsonSchema>, required = (schema.required ?? []) as string[];
    const out: Record<string, unknown> = {};
    for (const [key, raw] of Object.entries(value as Record<string, unknown>)) {
      const sub = props[key], fitted = fitToSchema(raw, sub);
      const emptyText = fitted === '' && Number(sub?.minLength ?? 0) >= 1;
      const emptyList = Array.isArray(fitted) && !fitted.length && Number(sub?.minItems ?? 0) >= 1;
      if (!required.includes(key) && (emptyText || emptyList)) continue;
      out[key] = fitted;
    }
    return out;
  }
  return value;
}

function httpProblem(status: number, model: string, code: string): OpenAIError {
  if (status === 401) return new OpenAIError('chave', `A OpenAI recusou a chave (HTTP 401): chave inválida ou revogada. Confira a chave na tela Modelo. ${BACK_TO_LOCAL}`);
  if (status === 403) return new OpenAIError('chave', `A chave não tem permissão para este pedido (HTTP 403): confira o projeto e o modelo na conta da OpenAI. ${BACK_TO_LOCAL}`);
  if (status === 404) return new OpenAIError('modelo', `O modelo “${model}” não existe ou a chave não tem acesso a ele (HTTP 404). Troque o modelo na tela Modelo. ${BACK_TO_LOCAL}`);
  if (status === 429) return new OpenAIError('cota', `A OpenAI recusou por limite de uso ou falta de crédito (HTTP 429). ${BACK_TO_LOCAL}`);
  if (status >= 500) return new OpenAIError('rede', `A OpenAI está fora do ar ou sobrecarregada (HTTP ${status}). Tente de novo em instantes. ${BACK_TO_LOCAL}`);
  return new OpenAIError('pedido', `A OpenAI recusou o pedido (HTTP ${status}${code ? `, ${code}` : ''}). Confira o nome do modelo.`);
}
/** Só identificadores curtos do erro ("unsupported_value", "temperature"); a mensagem da OpenAI não é usada. */
function errorCode(body: unknown): {code: string; param: string} {
  const error = (body as {error?: {code?: unknown; param?: unknown}} | null)?.error;
  const safe = (v: unknown) => (typeof v === 'string' && /^[a-z0-9_.-]{1,40}$/i.test(v) ? v : '');
  return {code: safe(error?.code), param: safe(error?.param)};
}

export interface OpenAIOptions {
  apiKey: string; model: string; fetch: Fetch;
  maxOutputTokens?: number;
  /** Tempo máximo de cada chamada (padrão: 120 s). */
  timeoutMs?: number;
}

async function call(options: OpenAIOptions, method: 'GET' | 'POST', path: string, body: unknown, signal?: AbortSignal): Promise<unknown> {
  const key = cleanKey(options.apiKey), model = options.model.trim();
  if (!key) throw new OpenAIError('chave', 'Cole a chave da OpenAI na tela Modelo antes de usar o GPT.');
  if (!model) throw new OpenAIError('modelo', 'Escreva o nome do modelo do GPT na tela Modelo.');
  if (signal?.aborted) throw new Error('Operação cancelada.');
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, {once: true});
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, options.timeoutMs ?? 120_000);
  try {
    let response: Awaited<ReturnType<Fetch>>;
    try {
      response = await options.fetch(`${OPENAI_URL}${path}`, {method, signal: controller.signal,
        headers: {Authorization: `Bearer ${key}`, ...(body === undefined ? {} : {'Content-Type': 'application/json'})},
        ...(body === undefined ? {} : {body: JSON.stringify(body)})});
    } catch {
      if (signal?.aborted) throw new Error('Operação cancelada.');
      // O erro original do fetch não é repassado: só o que aconteceu, sem dados do pedido.
      throw new OpenAIError('rede', timedOut ? `A OpenAI não respondeu a tempo. Confira a internet e tente de novo. ${BACK_TO_LOCAL}`
        : `Sem conexão com a OpenAI: confira a internet do aparelho. ${BACK_TO_LOCAL}`);
    }
    let data: unknown = null;
    try { data = await response.json(); } catch { data = null; }
    if (!response.ok) {
      const {code, param} = errorCode(data);
      const problem = httpProblem(response.status, model, [code, param].filter(Boolean).join(': '));
      throw Object.assign(problem, {param});
    }
    if (data === null) throw new OpenAIError('resposta', 'A OpenAI devolveu uma resposta que não é JSON.');
    return data;
  } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
}

/** Modelo de texto da OpenAI com a interface do pipeline (a mesma do llama.rn). `grammar` é ignorada: a restrição
 * é o esquema JSON estrito; quem chama deve usar o modo JSON do pipeline. */
export function openAIModel(options: OpenAIOptions): TextModel {
  let plainTemperature = false;  // modelo que só aceita a temperatura padrão: as chamadas seguintes já vão sem ela
  return {
    async complete({system, user, schema, grammar, signal, maxTokens}) {
      if (grammar) throw new OpenAIError('pedido', 'O GPT escreve em JSON: use o modo JSON do pipeline (sem gramática).');
      const body = (withTemperature: boolean) => ({
        model: options.model.trim(), ...(withTemperature ? {temperature: 0.2} : {}),
        max_completion_tokens: Math.min(maxTokens ?? Infinity, options.maxOutputTokens ?? OPENAI_OUTPUT_TOKENS),
        messages: [{role: 'system', content: system}, {role: 'user', content: user}], store: false,
        response_format: {type: 'json_schema', json_schema: {name: 'slidedsl', strict: true, schema: strictSchema(schema)}}});
      const started = Date.now();
      let data: any;
      try { data = await call(options, 'POST', '/chat/completions', body(!plainTemperature), signal); }
      catch (e) {
        // Alguns modelos só aceitam a temperatura padrão: repete uma vez sem o parâmetro.
        if (!(e instanceof OpenAIError) || e.problem !== 'pedido' || (e as {param?: string}).param !== 'temperature' || plainTemperature) throw e;
        plainTemperature = true;
        data = await call(options, 'POST', '/chat/completions', body(false), signal);
      }
      const details = data?.usage?.completion_tokens_details, reasoning = details?.reasoning_tokens;
      const usage: Usage = {input_tokens: typeof data?.usage?.prompt_tokens === 'number' ? data.usage.prompt_tokens : null,
        output_tokens: typeof data?.usage?.completion_tokens === 'number' ? data.usage.completion_tokens : null,
        prefill_ms: null, decode_ms: null, ...(typeof reasoning === 'number' ? {reasoning_tokens: reasoning} : {}),
        timings: {server_total_ms: Date.now() - started}};
      const choice = data?.choices?.[0];
      // Recusa, corte e resposta fora do formato: erro que o pipeline trata como slide inválido (pede o reparo); o
      // uso informado pela OpenAI acompanha o erro e fica no registro da chamada.
      const fail = (message: string) => Object.assign(new OpenAIError('resposta', message), {usage});
      if (!choice || typeof choice.message !== 'object') throw fail('A OpenAI não devolveu texto.');
      if (choice.message.refusal) throw fail('O GPT recusou o pedido; revise o conteúdo solicitado.');
      if (choice.finish_reason !== 'stop') throw fail('Resposta do GPT cortada no limite de saída.');
      if (typeof choice.message.content !== 'string') throw fail('A OpenAI não devolveu texto.');
      let text: string = choice.message.content;
      try { text = JSON.stringify(fitToSchema(JSON.parse(text), schema)); } catch { /* JSON inválido: o pipeline acusa */ }
      return {text, usage};
    },
  };
}

/** Botão "Testar chave": consulta o modelo no catálogo da conta (não gera texto, não gasta créditos). */
export async function testOpenAIKey(options: OpenAIOptions, signal?: AbortSignal): Promise<{ok: boolean; message: string}> {
  try {
    const data = await call({...options, timeoutMs: options.timeoutMs ?? 20_000}, 'GET', `/models/${encodeURIComponent(options.model.trim())}`, undefined, signal) as {id?: unknown};
    return {ok: true, message: `Chave válida: o modelo “${typeof data?.id === 'string' ? data.id : options.model.trim()}” está acessível. A geração ainda depende de crédito na conta.`};
  } catch (e) {
    return {ok: false, message: redactKey(e instanceof Error ? e.message : String(e), options.apiKey)};
  }
}
