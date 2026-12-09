// "Minhas apresentações" (plano da feira, etapa 6, item 3b): formato em que cada apresentação gerada fica salva no
// aparelho, com o deck, as versões por slide (slideVersions.ts) e o histórico de desfazer/refazer (history.ts).
// É um formato só: abrir uma apresentação antiga devolve o resultado, o carrossel e o Desfazer como estavam.
// Sem dependência de React Native: a gravação em disco fica em storage/library.ts. No PC, o servidor guarda o
// equivalente em outputs/criar/<id>/job.json e lista por GET /api/criar.
import type {Slide} from '@slidedsl/core';
import type {GenerationResult} from './generate.js';
import type {Versions} from './history.js';

export const LIBRARY_FORMAT = 1;

/** O que a lista mostra de cada apresentação: título, datas, número de slides, prévia do 1º slide e modelo. */
export interface SavedMeta {
  id: string; title: string; createdAt: string; updatedAt: string; slides: number; model: string;
  /** Slide 1 compilado, para a miniatura (as fotos não vão no resumo). */
  preview: Slide; dark: boolean;
  /** Estados no histórico da apresentação, contando o atual. */
  versions: number;
}
type Stored = Omit<GenerationResult, 'pptx' | 'images'> & {images: Omit<GenerationResult['images'], 'data'>};
export interface SavedPresentation {
  format: typeof LIBRARY_FORMAT; meta: SavedMeta;
  /** Fotos de todos os estados, uma vez só (cada estado as referencia pelo nome do arquivo). */
  images: Record<string, string>;
  current: Stored; past: Stored[]; future: Stored[];
}

export function newPresentationId(now = Date.now(), random = Math.random()): string {
  return `${now.toString(36)}${Math.floor(random * 46656).toString(36).padStart(3, '0')}`;
}

/** Resumo para a lista. `previous` mantém o nome dado pelo usuário e a data de criação. */
export function presentationMeta(id: string, result: GenerationResult, versions: Versions<GenerationResult>, model: string,
    previous?: SavedMeta, now = new Date()): SavedMeta {
  return {id, title: previous?.title ?? (result.deck.title?.trim() || result.request.trim().slice(0, 80) || 'Apresentação'),
    createdAt: previous?.createdAt ?? now.toISOString(), updatedAt: now.toISOString(), slides: result.deck.slides.length,
    model: previous?.model ?? model, preview: result.ir.slides[0], dark: result.ir.theme !== 'claro',
    versions: versions.past.length + 1 + versions.future.length};
}

/** Junta tudo num objeto que vira JSON: os estados vão sem o .pptx (refeito ao abrir) e sem os bytes das fotos. */
export function packPresentation(meta: SavedMeta, result: GenerationResult, versions: Versions<GenerationResult>): SavedPresentation {
  const images: Record<string, string> = {};
  const strip = (state: GenerationResult): Stored => {
    Object.assign(images, state.images.data);
    const {pptx: _pptx, images: {data: _data, ...rest}, ...other} = state;
    return {...other, images: rest};
  };
  return {format: LIBRARY_FORMAT, meta, current: strip(result), past: versions.past.map(strip), future: versions.future.map(strip), images};
}

/** Volta ao resultado e ao histórico. O .pptx vem vazio: quem abre o refaz com restoreVersion (edit.ts). */
export function unpackPresentation(saved: SavedPresentation): {meta: SavedMeta; result: GenerationResult; versions: Versions<GenerationResult>} {
  if (!saved || saved.format !== LIBRARY_FORMAT || !saved.current?.deck?.slides?.length || !saved.current.ir?.slides?.length) {
    throw Error('Esta apresentação salva não pôde ser lida.');
  }
  const fill = (state: Stored): GenerationResult => ({...state, pptx: new ArrayBuffer(0), images: {...state.images, data: saved.images ?? {}}});
  return {meta: saved.meta, result: fill(saved.current), versions: {past: (saved.past ?? []).map(fill), future: (saved.future ?? []).map(fill)}};
}

/** Lista da mais recente para a mais antiga. */
export function sortPresentations(list: SavedMeta[]): SavedMeta[] {
  return [...list].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

/** Nome novo dado pelo usuário (espaços aparados, até 120 caracteres); vazio é recusado. */
export function renamedMeta(meta: SavedMeta, name: string): SavedMeta {
  const title = name.replace(/\s+/g, ' ').trim().slice(0, 120);
  if (!title) throw Error('Escreva um nome para a apresentação.');
  return {...meta, title};
}

/** "08/12/2026 22:10" no fuso do aparelho. */
export function presentationDate(iso: string): string {
  const d = new Date(iso), two = (n: number) => String(n).padStart(2, '0');
  return Number.isNaN(d.getTime()) ? iso : `${two(d.getDate())}/${two(d.getMonth() + 1)}/${d.getFullYear()} ${two(d.getHours())}:${two(d.getMinutes())}`;
}
