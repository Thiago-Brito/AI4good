// Mantém o modelo carregado entre a geração e as edições (plano da feira, etapa 3.1). Antes, o app liberava o modelo
// ao fim da geração e o carregava de novo a cada "Refazer com IA". Sem dependência de React Native: a tela liga o
// AppState e os temporizadores.
export interface Releasable {release(): Promise<void>}
export interface KeeperTimers {set: (run: () => void, ms: number) => unknown; clear: (id: unknown) => void}
export const IDLE_RELEASE_MS = 5 * 60_000;

export class ModelKeeper<M extends Releasable> {
  private current: {key: string; model: M} | null = null;
  private loading: {key: string; promise: Promise<M>} | null = null;
  private users = 0;
  private timer: unknown = null;
  private releaseWhenFree = false;
  /** Quantas vezes o modelo foi carregado de fato (para medir e testar o reuso). */
  loads = 0;
  constructor(private readonly load: (key: string, onProgress?: (n: number) => void) => Promise<M>,
    private readonly idleMs = IDLE_RELEASE_MS,
    private readonly timers: KeeperTimers = {set: (run, ms) => setTimeout(run, ms), clear: id => clearTimeout(id as ReturnType<typeof setTimeout>)}) {}

  /** Chave do modelo carregado (ou em carga), ou null. */
  get loadedKey(): string | null { return this.loading?.key ?? this.current?.key ?? null; }
  get inUse(): boolean { return this.users > 0; }

  /** Carga, troca e liberação em fila: nunca há dois modelos na memória nem duas cargas ao mesmo tempo. */
  private queue: Promise<unknown> = Promise.resolve();
  private enqueue<T>(run: () => Promise<T>): Promise<T> {
    const next = this.queue.then(run, run);
    this.queue = next.catch(() => {});
    return next;
  }
  private async drop(): Promise<void> {
    const held = this.current;
    this.current = null;
    if (held) await held.model.release();
  }
  private obtain(key: string, onProgress?: (n: number) => void): Promise<M> {
    this.stopTimer();
    if (this.current?.key === key && !this.loading) { onProgress?.(100); return Promise.resolve(this.current.model); }
    if (this.loading?.key === key) return this.loading.promise;
    const entry = {key, promise: this.enqueue(async () => {
      await this.drop();  // trocar de chave libera o anterior antes de carregar
      const model = await this.load(key, onProgress);
      this.loads++;
      this.current = {key, model};
      return model;
    })};
    this.loading = entry;
    const clear = () => { if (this.loading === entry) this.loading = null; };
    entry.promise.then(clear, clear);
    return entry.promise;
  }

  /** Devolve o modelo da chave: o já carregado, o que está carregando (pré-carga) ou um novo. */
  async acquire(key: string, onProgress?: (n: number) => void): Promise<M> {
    if (this.users > 0 && this.loadedKey !== key) throw Error('O modelo está em uso; aguarde a operação atual terminar.');
    return this.obtain(key, onProgress);
  }

  /** Usa o modelo numa operação (geração, refazer): enquanto ela roda, o modelo não é liberado por tempo ocioso nem
   * por ida ao segundo plano; ao terminar, começa a contar o tempo ocioso. */
  async use<T>(key: string, run: (model: M) => Promise<T>, onProgress?: (n: number) => void): Promise<T> {
    if (this.users > 0 && this.loadedKey !== key) throw Error('O modelo está em uso; aguarde a operação atual terminar.');
    this.users++;
    try { return await run(await this.obtain(key, onProgress)); }
    finally {
      this.users--;
      if (this.users === 0) {
        if (this.releaseWhenFree) { this.releaseWhenFree = false; await this.release().catch(() => {}); }
        else this.startTimer();
      }
    }
  }

  /** Pré-carga (tela de pedido): carrega sem bloquear e sem propagar erro; a geração tenta de novo se falhar. */
  preload(key: string): void {
    if (this.users > 0 || this.loadedKey === key) return;
    void this.obtain(key).then(() => { if (this.users === 0) this.startTimer(); }).catch(() => {});
  }

  /** App em segundo plano ou troca de modelo: libera já, ou assim que a operação em curso terminar. */
  async releaseSoon(): Promise<void> {
    if (this.users > 0) { this.releaseWhenFree = true; return; }
    await this.release();
  }

  async release(): Promise<void> {
    this.stopTimer();
    await this.enqueue(() => this.drop());
  }

  private stopTimer() { if (this.timer !== null) { this.timers.clear(this.timer); this.timer = null; } }
  private startTimer() {
    this.stopTimer();
    if (!this.current) return;
    this.timer = this.timers.set(() => { this.timer = null; if (this.users === 0) void this.release().catch(() => {}); }, this.idleMs);
  }
}
