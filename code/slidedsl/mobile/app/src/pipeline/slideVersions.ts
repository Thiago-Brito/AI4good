// Versões por slide (plano da feira, etapa 6): quando um slide é editado (IA, comando, voz, foto ou documento), a
// versão anterior não some. Cada slide guarda as suas versões (até SLIDE_VERSION_LIMIT) e a tela mostra um carrossel
// com "Usar esta versão". A lista fica dentro do resultado (`slideVersions`, alinhada com os slides), então o
// Desfazer/Refazer da apresentação inteira (history.ts) a leva junto: trocar a versão de um slide é mais um estado
// do histórico. Mover, excluir e inserir slides só realinham a lista. Sem dependência de React Native. O servidor do
// PC segue a mesma regra em src/slidedsl/slide_versions.py.
export const SLIDE_VERSION_LIMIT = 10;

/** Uma versão de um slide: o slide, o plano dele no roteiro e a prévia (slide compilado) para o carrossel. */
export interface SlideVersion<S, P, V> {slide: S; plan: P; preview: V}
export interface SlideVersions<S, P, V> {
  /** Da mais antiga à mais nova. */
  items: SlideVersion<S, P, V>[];
  /** Índice da versão em uso em `items`. */
  current: number;
}
/** Uma entrada por slide; null = slide nunca editado. */
export type DeckVersions<S, P, V> = (SlideVersions<S, P, V> | null)[];
/** O que a regra precisa de um estado da apresentação: slides, planos e prévias, alinhados. */
export interface VersionedDeck<S, P, V> {slides: S[]; plans: P[]; previews: V[]}

const firstDifference = (a: string[], b: string[]) => {
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  return i;
};

/** Versões depois de uma edição que levou `before` a `after`: slide alterado ganha uma versão no fim da lista (a
 * anterior continua lá); mover, excluir e inserir só realinham; slide novo começa sem versões. */
export function trackSlideVersions<S, P, V>(previous: DeckVersions<S, P, V> | undefined, before: VersionedDeck<S, P, V>,
    after: VersionedDeck<S, P, V>, limit = SLIDE_VERSION_LIMIT): DeckVersions<S, P, V> {
  const old = before.slides.map(s => JSON.stringify(s)), now = after.slides.map(s => JSON.stringify(s));
  const versions: DeckVersions<S, P, V> = old.map((_, i) => previous?.[i] ?? null);
  if (now.length === old.length - 1) { const gone = firstDifference(old, now); return versions.filter((_, i) => i !== gone); }
  if (now.length === old.length + 1) { const at = firstDifference(old, now); return [...versions.slice(0, at), null, ...versions.slice(at)]; }
  if (now.length !== old.length) return now.map(() => null);
  if (now.every((text, i) => text === old[i])) return versions;
  if ([...now].sort().join('\n') === [...old].sort().join('\n')) {  // só a ordem mudou: cada slide leva as suas versões
    const pool = new Map<string, number[]>();
    old.forEach((text, i) => pool.set(text, [...(pool.get(text) ?? []), i]));
    return now.map(text => versions[pool.get(text)!.shift()!]);
  }
  return now.map((text, i) => {
    if (text === old[i]) return versions[i];
    const base = versions[i] ?? {items: [{slide: before.slides[i], plan: before.plans[i], preview: before.previews[i]}], current: 0};
    const all = [...base.items, {slide: after.slides[i], plan: after.plans[i], preview: after.previews[i]}];
    // No limite, a primeira versão (a original do slide) fica sempre: saem as mais antigas depois dela.
    const extra = all.length - Math.max(2, limit), items = extra > 0 ? [all[0], ...all.slice(1 + extra)] : all;
    return {items, current: items.length - 1};
  });
}

/** Marca a versão `version` (índice) do slide `index` como a atual; as outras continuam na lista. */
export function chooseSlideVersion<S, P, V>(versions: DeckVersions<S, P, V>, index: number, version: number, preview: V): DeckVersions<S, P, V> {
  return versions.map((entry, i) => (i !== index || !entry ? entry
    : {current: version, items: entry.items.map((item, k) => (k === version ? {...item, preview} : item))}));
}

/** "Versão 2 de 3" do carrossel de um slide. */
export function slideVersionLabel(position: number, total: number): string {
  return `Versão ${position + 1} de ${total}`;
}
