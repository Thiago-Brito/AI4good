// Limpeza do texto visível, igual à do PC (alto_generation.py strip_fact_ids/clean_notes/clean_visible e editorial.py
// proper_words/sentence_case/capitalize_visible). Não reescreve o conteúdo do modelo: só tira IDs de fatos
// ("conforme F2", "(F#)") e restos de citação, converte Title Case em caixa de frase e põe inicial maiúscula.
import type {AltoSlide} from '@slidedsl/core';

const isUpper = (c: string) => c !== c.toLowerCase() && c === c.toUpperCase();
const isLower = (c: string) => c !== c.toUpperCase() && c === c.toLowerCase();

const CITE = String.raw`(?:conforme|segundo|de acordo com|com base em|como (?:mostra|previsto|mostrado|destacado|indicado|visto) em|como em|ver|vide|fonte:?)`;
const PART = String.raw`(?:destacado|afirmado|citado|descrito|relatado|apontado|mostrado|indicado|evidenciado|definido|registrado|mencionado|documentado)`;
const IDS = String.raw`F\d+(?:\s*(?:e|,)\s*F\d+)*`;

/** "F#" e "F#1" são o marcador copiado do prompt ("…como em ações de 2023 (F#)", 0.6B, 09/12/2026): saem sempre, com ou
 * sem fatos. IDs reais (F1, F2…) só saem se existem no dossiê, para não apagar "F1" (Fórmula 1). */
function factRef(ids: Iterable<string>): string {
  const list = [...new Set([...ids].filter(i => /^F\d+$/.test(i)))].sort((a, b) => b.length - a.length);
  return String.raw`(?<![\w#])(?:F#\d*` + (list.length ? String.raw`|(?:${list.join('|')})\b` : '') + ')';
}
function factRefPattern(ids: Iterable<string>): RegExp {
  const ref = factRef(ids);
  return new RegExp(String.raw`\s*[,;(]?\s*(?:\b` + CITE + String.raw`\s+(?:(?:o|a|os|as)\s+)?(?:(?:registros?|dados|fatos?)\s+(?:de|do|da|em)\s+)?)?` +
    String.raw`(?:${PART}\s+(?:em|no|na)\s+)?` +
    String.raw`${ref}(?:\s*(?:e|,)\s*${ref})*\)?` +
    String.raw`(?:\s*\(${IDS}\))?`, 'gi');  // "conforme evidenciado em F# (F1)"
}
// ID que não existe no dossiê só sai em contexto de citação: entre parênteses no fim da oração ou depois de "conforme".
const UNKNOWN_REF = new RegExp(String.raw`\s*\(\s*${IDS}\s*\)(?=\s*(?:[.,;:!?]|$))|\s*,?\s*\b(?:conforme|de acordo com)\s+(?:${PART}\s+(?:em|no|na)\s+)?(?:o\s+fato\s+)?${IDS}\b`, 'gi');
// Expressão de citação que ficou pendurada: "…de forma contínua, conforme em." (4B) e "…nas plantas, conforme o, garantindo" (0.6B).
const DANGLING = new RegExp(String.raw`\s*,?\s*\b(?:(?:conforme|de acordo com|com base em)(?:\s+${PART})?(?:\s+(?:o|a|os|as|em|no|na|nos|nas|de|do|da))?` +
  String.raw`(?:\s+fatos?(?:\s+fornecidos?)?)?|segundo\s+(?:o|a|os|as)(?:\s+fatos?)?)\s*(?=[.,;:!?)]|$)`, 'gi');
const REF_SAYS = String.raw`\s+(?:indica|indicam|mostra|mostram|afirma|diz|confirma|aponta|revela)\s+que\s+`;

/** Remove menções a IDs de fatos do dossiê ("conforme F3") e restos de citação do texto visível e das notas, como
 * strip_fact_ids do PC. Só IDs existentes, para não apagar "F1" (Fórmula 1); "F#" sai sempre. */
export function stripFactIds(text: string | null | undefined, ids: Iterable<string>): string | null | undefined {
  if (!text) return text;
  const idList = [...ids];
  // "F# indica que o sono…" → "O sono…"
  let cleaned = text.replace(new RegExp(String.raw`(?:^|(?<=[.!?]\s))${factRef(idList)}${REF_SAYS}`, 'gi'), '');
  // "O fato F1 confirma que o sono é essencial." → "O sono é essencial." (0.6B, 09/12/2026). "O fato F1" só pode ser
  // citação do dossiê, então vale também para ID que não existe (pedido sem fatos).
  cleaned = cleaned.replace(new RegExp(String.raw`(?:^|(?<=[.!?]\s))os?\s+fatos?\s+${IDS}${REF_SAYS}([\p{L}\p{N}])`, 'giu'), (_m, c: string) => c.toUpperCase());
  cleaned = cleaned.replace(factRefPattern(idList), '').replace(UNKNOWN_REF, '').replace(DANGLING, '');
  // O espaço antes da pontuação sai, menos quando ela começa uma palavra: "Gerar o .pptx" virava "Gerar o.pptx" (09/12/2026).
  cleaned = cleaned.replace(/\(\s*\)/g, '').replace(/\s+([.,;:!?])(?![\p{L}\p{N}])/gu, '$1').replace(/,([.;:!?])/g, '$1').replace(/\s{2,}/g, ' ').trim();
  // Palavra repetida pelo modelo pequeno ("…com base em dados reais e reais.", emulador, 09/12/2026) fica uma vez só.
  cleaned = cleaned.replace(/(?<![\p{L}\p{N}])(?!(?:mais|menos|pouco)\s)(\p{L}{3,}) (?:e|ou) \1(?![\p{L}\p{N}])/giu, '$1');
  cleaned = cleaned.replace(/^[,;:.]\s*/, '');  // "Segundo F3, o uso..." → "o uso..."
  if (cleaned && isLower(cleaned[0]) && isUpper(text[0])) cleaned = cleaned[0].toUpperCase() + cleaned.slice(1);
  return cleaned || text;
}

/** Notas do apresentador sem conversa sobre os IDs, como clean_notes do PC: a frase que cita um fato pelo ID ("O fato
 * F1 confirma a data inicial", 09/12/2026) sai inteira se sobrar outra frase; o resto passa por stripFactIds. */
export function cleanNotes(notes: string | null | undefined, ids: Iterable<string>): string | null | undefined {
  if (!notes) return notes;
  const idList = [...ids], meta = new RegExp(factRef(idList), 'i');
  const kept = notes.trim().split(/(?<=[.!?…])\s+/).filter(p => !meta.test(p));
  return stripFactIds(kept.length ? kept.join(' ') : notes, idList);
}

/** Palavras com maiúscula no meio da frase: evidência de nome próprio. */
export function properWords(text: string | null | undefined): Set<string> {
  const found = new Set<string>();
  for (const sentence of (text ?? '').split(/[.!?:]\s+|\n+/)) {
    for (const w of (sentence.match(/[\p{L}\p{N}_-]+/gu) ?? []).slice(1)) if (isUpper(w[0])) found.add(w.toLowerCase());
  }
  return found;
}

// Letras soltas que são artigo/conjunção/preposição; outras ("C", "R") podem ser nomes e ficam.
const SINGLE_LOWER = new Set(['A', 'O', 'E', 'À', 'É']);

/** Title Case → caixa de frase; preserva siglas, grafias mistas (GitHub) e nomes próprios atestados. */
export function sentenceCase(text: string | null | undefined, keep: Iterable<string> = []): string | null | undefined {
  const words = (text ?? '').split(/\s+/).filter(Boolean);
  const long = words.filter(w => [...w].length > 3), caps = long.filter(w => isUpper(w[0]));
  if (long.length < 2 || caps.length / long.length <= 0.7) return text;
  const kept = new Set([...keep].map(k => k.toLowerCase()));
  return words.map((w, k) => k === 0 || (!SINGLE_LOWER.has(w) && w === w.toUpperCase() && w !== w.toLowerCase()) ||
    kept.has(w.replace(/^[.,:;]+|[.,:;]+$/g, '').toLowerCase()) || [...w.slice(1)].some(isUpper) ? w : w.toLowerCase()).join(' ');
}

export function capitalizeFirst<T extends string | null | undefined>(text: T): T {
  return (text && isLower(text[0]) ? text[0].toUpperCase() + text.slice(1) : text) as T;
}

/** Aplica, nesta ordem, o que o PC aplica a cada slide aceito do modelo. */
export function cleanVisible(slide: AltoSlide, ids: Iterable<string>, request: string): AltoSlide {
  const idList = [...ids], s = (t: string | null | undefined) => stripFactIds(t, idList) ?? null;
  const c = (t: string | null | undefined) => capitalizeFirst(s(t));
  const items = [...(slide.items ?? []), ...(slide.sides ?? []).flatMap(side => side.items)];
  slide.title = c(slide.title); slide.subtitle = c(slide.subtitle); slide.caption = c(slide.caption); slide.unit = s(slide.unit);
  for (const it of items) { it.label = c(it.label) ?? ''; it.detail = c(it.detail); }
  for (const v of slide.values ?? []) v.label = s(v.label) ?? '';
  for (const m of slide.milestones ?? []) { m.label = c(m.label) ?? ''; m.detail = c(m.detail); }
  slide.notes = cleanNotes(slide.notes, idList) ?? null;
  const keep = properWords(request);
  if (slide.title) slide.title = sentenceCase(slide.title, keep) ?? slide.title;
  for (const side of slide.sides ?? []) side.name = sentenceCase(capitalizeFirst(side.name), keep) ?? side.name;
  return slide;
}
