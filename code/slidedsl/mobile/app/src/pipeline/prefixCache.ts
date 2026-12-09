// Prefixo do prompt guardado em disco (modo feira). As instruções do sistema são a maior parte de cada prompt e são
// iguais em todas as gerações: ~700 tokens no roteiro e ~1.000 na escrita dos slides. O llama.rn só reaproveita o
// começo comum com a chamada anterior, então o roteiro e o slide 1 liam tudo de novo a cada geração. Aqui o estado
// do modelo depois de ler as instruções é salvo uma vez (saveSession) e recarregado nas gerações seguintes.
// Sem dependência de React Native: a tela entrega os arquivos (src/storage/sessions.ts).
import type {TextModel} from './types.js';

/** Início da mensagem do usuário no formato de conversa do Qwen3; o que vem antes é igual entre os pedidos. */
export const USER_MARK = '<|im_start|>user\n';
/** Abaixo disso não compensa guardar (cada token salvo ocupa ~110 kB no 0.6B). */
export const MIN_PREFIX_CHARS = 800;
/** Um arquivo por conjunto de instruções (roteiro, slide, leitura de documento); os mais antigos saem. */
export const MAX_PREFIX_FILES = 4;
export const MIN_FREE_BYTES = 1024 ** 3;

export interface PrefixFiles {
  /** Caminho que o llama.rn abre. */
  path(name: string): string;
  list(): Promise<{name: string; mtime: number}[]>;
  remove(name: string): Promise<void>;
  freeBytes(): Promise<number>;
}
export interface PrefixStore {files: PrefixFiles; /** Identifica o arquivo do modelo (id + tamanho). */ model: string}

/** Parte fixa do prompt formatado: tudo até o começo da mensagem do usuário. null se não há ou é curta demais. */
export function systemPrefix(prompt: string): string | null {
  const at = prompt.indexOf(USER_MARK);
  if (at < 0) return null;
  const head = prompt.slice(0, at + USER_MARK.length);
  return head.length >= MIN_PREFIX_CHARS ? head : null;
}
function fnv1a(text: string, seed: number): string {
  let h = seed >>> 0;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(16).padStart(8, '0');
}
/** Nome do arquivo: muda quando muda o modelo ou qualquer letra das instruções. */
export function prefixName(model: string, prefix: string): string {
  const text = `${model}\n${prefix}`;
  return `prefixo-${fnv1a(text, 0x811c9dc5)}${fnv1a(text, 0x01234567)}-${prefix.length}.session`;
}
/** Arquivos a apagar para sobrarem no máximo `keep` (os mais recentes ficam). */
export function prefixesToDrop(files: {name: string; mtime: number}[], keep = MAX_PREFIX_FILES): string[] {
  return [...files].sort((a, b) => b.mtime - a.mtime).slice(keep).map(f => f.name);
}
/** O mesmo modelo, pedindo o reuso das instruções em toda chamada (geração e edições do modo feira). */
export function withPrefix(model: TextModel): TextModel {
  return {complete: input => model.complete({...input, reusePrefix: true})};
}
