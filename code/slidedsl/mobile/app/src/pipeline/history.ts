// Voltar e avançar versões da apresentação inteira (plano da feira, etapa 6.3). Cada edição (texto, IA, estilo,
// foto, documento, voz, mover, excluir) empilha o estado anterior; "Desfazer" volta um estado e "Refazer" avança.
// Uma edição nova depois de desfazer descarta o ramo à frente. No máximo HISTORY_LIMIT estados, contando o atual.
// Sem dependência de React Native: a tela guarda o estado atual e chama estas funções. O servidor do PC segue a
// mesma regra em src/slidedsl/alto_jobs.py (`history`, `future`, ações "desfazer" e "avancar").
export const HISTORY_LIMIT = 30;

export interface Versions<T> {
  /** Estados anteriores ao atual, do mais antigo ao mais recente. */
  past: T[];
  /** Estados desfeitos, do mais distante ao mais próximo do atual (o próximo "Refazer" é o último). */
  future: T[];
}

export function noVersions<T>(): Versions<T> { return {past: [], future: []}; }

/** Edição nova: o estado que era o atual vai para o passado e o ramo à frente é descartado. */
export function pushVersion<T>(versions: Versions<T>, current: T, limit = HISTORY_LIMIT): Versions<T> {
  return {past: [...versions.past, current].slice(-(Math.max(2, limit) - 1)), future: []};
}

/** Desfazer: devolve o estado anterior e guarda o atual à frente. null se não há estado anterior. */
export function undoVersion<T>(versions: Versions<T>, current: T): {versions: Versions<T>; state: T} | null {
  if (!versions.past.length) return null;
  return {state: versions.past[versions.past.length - 1],
    versions: {past: versions.past.slice(0, -1), future: [...versions.future, current]}};
}

/** Refazer: devolve o estado desfeito mais próximo e guarda o atual no passado. null se não há estado à frente. */
export function redoVersion<T>(versions: Versions<T>, current: T): {versions: Versions<T>; state: T} | null {
  if (!versions.future.length) return null;
  return {state: versions.future[versions.future.length - 1],
    versions: {past: [...versions.past, current], future: versions.future.slice(0, -1)}};
}

/** "Versão 3 de 5": posição do estado atual e total de estados guardados. */
export function versionLabel<T>(versions: Versions<T>): string {
  return `Versão ${versions.past.length + 1} de ${versions.past.length + 1 + versions.future.length}`;
}
