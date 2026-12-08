// Ajustes de velocidade do modelo no aparelho (plano da feira, etapa 3.3 e 3.5). Nada aqui muda o padrão do app:
// um ajuste só vale depois de medido NESTE aparelho pelo "Teste de velocidade" da tela Modelo, se ganhar do padrão
// por pelo menos 5%, e com a chave "Usar o ajuste do teste" ligada pelo usuário. O contexto fica em 4096.

/** Parâmetros do initLlama (llama.rn 0.13) que o teste compara. Vazio = como o app sempre carregou. */
export interface Tuning {n_threads?: number; flash_attn?: boolean; kv_q8?: boolean; n_batch?: number; gpu?: boolean}
export interface Variant {id: string; label: string; tuning: Tuning}
export const VARIANTS: Variant[] = [
  {id: 'padrao', label: 'Padrão do app', tuning: {}},
  {id: 'threads4', label: '4 threads', tuning: {n_threads: 4}},
  {id: 'threads6', label: '6 threads', tuning: {n_threads: 6}},
  {id: 'flash', label: 'Flash attention', tuning: {flash_attn: true}},
  {id: 'kv_q8', label: 'Flash attention + cache KV em 8 bits', tuning: {flash_attn: true, kv_q8: true}},
  {id: 'batch512', label: 'Lote de 512', tuning: {n_batch: 512}},
  {id: 'gpu', label: 'GPU', tuning: {gpu: true}},
];

/** Parâmetros do initLlama para um modelo e um ajuste. `gpu` da tela (chave "GPU experimental") também liga a GPU. */
export function initParams(path: string, gpu: boolean, tuning: Tuning = {}) {
  return {
    model: path, n_ctx: 4096, n_batch: tuning.n_batch ?? 256, n_gpu_layers: gpu || tuning.gpu ? 99 : 0, use_mmap: true,
    ...(tuning.n_threads ? {n_threads: tuning.n_threads} : {}),
    ...(tuning.flash_attn ? {flash_attn_type: 'on' as const} : {}),
    ...(tuning.kv_q8 ? {cache_type_k: 'q8_0' as const, cache_type_v: 'q8_0' as const} : {}),
  };
}

/** Uma linha do teste: carga, leitura do prompt e escrita, em tokens por segundo; `error` se a variante falhou. */
export interface BenchRow {id: string; load_ms: number; prompt_tps: number; write_tps: number; error?: string}

// Uma chamada típica de slide no modo gramática: médias da geração de 5 slides no emulador em 08/12/2026
// (8 chamadas, 12.432 tokens lidos e 1.838 escritos).
export const CALL_PROMPT_TOKENS = 1550, CALL_OUTPUT_TOKENS = 230;
/** Segundos de uma chamada típica com as velocidades medidas. */
export function callSeconds(row: Pick<BenchRow, 'prompt_tps' | 'write_tps'>): number {
  if (!(row.prompt_tps > 0) || !(row.write_tps > 0)) return Infinity;
  return CALL_PROMPT_TOKENS / row.prompt_tps + CALL_OUTPUT_TOKENS / row.write_tps;
}

export const MIN_GAIN = 0.05;
/** A variante que fica: a mais rápida numa chamada típica, se ganhar do padrão por pelo menos 5%; senão o padrão.
 * Entre variantes a menos de 5 pontos da melhor, fica a primeira da lista (a mais simples): no emulador, em
 * 08/12/2026, 6 threads ganhou de 4 threads por 0,3 ponto, diferença menor que o ruído de uma medição só. */
export function bestVariant(rows: BenchRow[]): {id: string; gain: number} {
  const base = rows.find(r => r.id === 'padrao' && !r.error);
  if (!base) return {id: 'padrao', gain: 0};
  const baseline = callSeconds(base);
  const gains = VARIANTS.filter(v => v.id !== 'padrao').flatMap(v => {
    const row = rows.find(r => r.id === v.id && !r.error);
    return row ? [{id: v.id, gain: 1 - callSeconds(row) / baseline}] : [];
  }).filter(g => g.gain >= MIN_GAIN);
  if (!gains.length) return {id: 'padrao', gain: 0};
  const top = Math.max(...gains.map(g => g.gain));
  return gains.find(g => g.gain >= top - MIN_GAIN)!;
}

/** Última geração concluída neste aparelho com um modelo e um ajuste: é dela que sai a estimativa de tempo.
 * (O teste de velocidade não serve para isso: escreve sem gramática e com prompt curto. No emulador, em 08/12/2026,
 * a conta pelo teste dava 5 min para uma geração que levou muito mais; por isso a estimativa usa o tempo real.) */
export interface RunTime {slides: number; seconds: number; calls: number; at: string}
export const runKey = (model: string, variant: string) => `${model}|${variant}`;
/** Segundos estimados para `slides` slides, proporcional à última geração; null se ainda não houve nenhuma. */
export function estimateSeconds(run: RunTime | undefined, slides: number): number | null {
  if (!run || !(run.slides > 0) || !(run.seconds > 0)) return null;
  return Math.round(run.seconds * slides / run.slides);
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds)) return 'sem medição';
  if (seconds < 90) return `${Math.round(seconds)} s`;
  return `${Math.round(seconds / 60)} min`;
}

/** Modo feira: o modelo mais rápido que estiver no aparelho (LoRA 0.6B, depois o 0.6B) e no máximo 5 slides. */
export const FAIR_MODELS = ['qwen3-0.6b-slidedsl', 'qwen3-0.6b'], FAIR_SLIDES = 5;
export function fairModel(downloaded: Record<string, boolean>): string | null {
  return FAIR_MODELS.find(id => downloaded[id]) ?? null;
}
