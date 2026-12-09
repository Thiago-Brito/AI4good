// Edição slide a slide da apresentação pronta, no celular (como o editor do PC: refazer com instrução, editar
// texto, mover, excluir, desfazer). Toda edição recompila o deck com o compilador e gera um PowerPoint novo; se o
// resultado for inválido, a edição é recusada e a versão anterior continua.
import {buildAlto, renderPptx, type AltoDeck, type AltoSlide, type Diagnostic, type Facts, type SlideKind} from '@slidedsl/core';
import {resolveImages, type ImageSource} from './images.js';
import {clauseHeads, condense, cutClause, factWeight, jsonToSlide, knownWords, numberTokens, shortTitle, tidyTitle, writeSlide, type GenerationResult, type PlanSlide, type SlideContext} from './generate.js';
import {chartFromTable, pickTable, tablesFromDocument} from './chart.js';
import {collectDocument} from './sources.js';
import {splitSentences, literalClaim} from './sentences.js';
import type {DocumentText} from './documents.js';
import {Recorder} from './usage.js';
import {checkCancelled, type TextModel} from './types.js';
import {withPrefix} from './prefixCache.js';
import {chooseSlideVersion, trackSlideVersions} from './slideVersions.js';

export class EditError extends Error {
  constructor(message: string, readonly diagnostics: Diagnostic[] = []) { super(message); }
}

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

/** Recompila deck + roteiro novos; devolve um resultado novo (o anterior fica intacto para o desfazer). */
export async function rebuild(result: GenerationResult, slides: AltoSlide[], plans = result.outline.slides,
    theme = result.deck.theme): Promise<GenerationResult> {
  const deck = {...result.deck, slides, theme};
  const built = buildAlto(deck, result.facts, result.images.info);
  const errors = built.diagnostics.filter(d => d.severity === 'ERRO');
  if (!built.ir || errors.length) {
    throw new EditError(`Edição recusada: ${errors.slice(0, 3).map(d => `${d.code} ${d.message}`).join('; ') || 'apresentação inválida'}.`, errors);
  }
  // Avisos de slide montado pelo compilador acompanham o slide (mesmo objeto) para a nova posição.
  const fallback = result.diagnostics.filter(d => d.code === 'F001')
    .map(d => ({...d, slide: slides.indexOf(result.deck.slides[(d.slide ?? 0) - 1]) + 1})).filter(d => d.slide > 0);
  return {...result, deck, ir: built.ir, pptx: await renderPptx(built.ir, {images: result.images.data}), outline: {...result.outline, slides: plans},
    diagnostics: [...built.diagnostics, ...fallback]};
}

/** Estado para o histórico de versões (history.ts): o mesmo resultado sem os bytes do .pptx, que é refeito ao
 * voltar. Com 30 estados e fotos, guardar um .pptx por estado ocuparia memória demais no celular. */
export function lightVersion(result: GenerationResult): GenerationResult {
  return {...result, pptx: new ArrayBuffer(0)};
}

/** Volta a um estado do histórico: o deck já foi validado quando era o atual; só o .pptx é gerado de novo. */
export async function restoreVersion(state: GenerationResult): Promise<GenerationResult> {
  return {...state, pptx: await renderPptx(state.ir, {images: state.images.data})};
}

/** Versões por slide depois de uma edição que levou `before` a `after` (regra em slideVersions.ts). */
export function withSlideVersions(before: GenerationResult, after: GenerationResult): GenerationResult {
  const view = (r: GenerationResult) => ({slides: r.deck.slides, plans: r.outline.slides, previews: r.ir.slides});
  return {...after, slideVersions: trackSlideVersions(before.slideVersions, view(before), view(after))};
}

/** Carrossel de versões: troca o slide `index` pela versão `version` (índice na lista). As outras versões continuam
 * guardadas e uma edição nova parte da escolhida. Não passa por withSlideVersions: nada entra na lista. */
export async function applySlideVersion(result: GenerationResult, index: number, version: number): Promise<GenerationResult> {
  const entry = result.slideVersions?.[index], chosen = entry?.items[version];
  if (!entry || !chosen) throw new EditError('Este slide não tem essa versão.');
  if (entry.current === version) throw new EditError('Essa já é a versão em uso.');
  const slides = [...result.deck.slides], plans = [...result.outline.slides];
  slides[index] = chosen.slide; plans[index] = chosen.plan;
  const rebuilt = await rebuild(result, slides, plans);
  return {...rebuilt, slideVersions: chooseSlideVersion(result.slideVersions!, index, version, rebuilt.ir.slides[index])};
}

export const THEMES: NonNullable<AltoDeck['theme']>[] = ['claro', 'escuro', 'editorial', 'vibrante', 'natural', 'noturno'];

/** Mensagem quando o estilo não comporta o texto de um slide (A010 do compilador), em vez do diagnóstico técnico.
 * A mesma frase do PC (estilo_recusado em src/slidedsl/alto_edit.py). null se a recusa foi por outro motivo. */
export function themeRefused(theme: string, diagnostics: Diagnostic[]): string | null {
  const layout = diagnostics.find(d => d.code === 'A010' && d.severity === 'ERRO' && d.slide);
  return layout ? `O estilo ${theme} não comporta o texto do slide ${layout.slide}. Escolha outro estilo ou encurte esse slide.` : null;
}

/** Estilo da apresentação (como "Trocar estilo" do editor do PC). */
export async function setTheme(result: GenerationResult, theme: NonNullable<AltoDeck['theme']>): Promise<GenerationResult> {
  if (!THEMES.includes(theme)) throw new EditError('Estilo desconhecido.');
  try {
    return await rebuild(result, result.deck.slides, result.outline.slides, theme);
  } catch (e) {
    // Teste de 09/12/2026: a tela mostrava "Edição recusada: A010 ..." ao trocar para editorial/natural.
    const message = e instanceof EditError ? themeRefused(theme, e.diagnostics) : null;
    if (message) throw new EditError(message, (e as EditError).diagnostics);
    throw e;
  }
}

/** Remove a foto do slide (fica o layout de cartões, como "Remover foto" do PC). */
export function removePhoto(result: GenerationResult, index: number): Promise<GenerationResult> {
  const slides = [...result.deck.slides];
  if (!slides[index]?.image_file) throw new EditError('Este slide não tem foto.');
  // A busca fica: imagem exige arquivo ou buscar (A002). Foto do aparelho não tem busca: o título serve de busca.
  slides[index] = slides[index].kind === 'capa' ? {...slides[index], image_file: null}
    : {...slides[index], image_file: null, image_query: slides[index].image_query || slides[index].title || 'foto'};
  return rebuild(result, slides);
}

/** Troca a foto por uma nova busca (precisa de internet), como "Trocar foto" do PC. */
export async function changePhoto(result: GenerationResult, index: number, query: string, source: ImageSource,
    signal?: AbortSignal): Promise<GenerationResult> {
  const slide = result.deck.slides[index];
  if (!slide || slide.kind !== 'imagem') throw new EditError('Só slides de imagem têm foto.');
  if (!query.trim()) throw new EditError('Escreva o que a foto deve mostrar (de preferência em inglês).');
  const probe = {...result.deck, slides: result.deck.slides.map((s, i) => (i === index ? {...s, image_file: null, image_query: query.trim()} : {...s, kind: 'secao' as const, image_query: null}))};
  const found = await resolveImages(probe, source, signal);
  const file = probe.slides[index].image_file;
  if (!file) throw new EditError(`Nenhuma foto livre encontrada para "${query.trim()}".`);
  // Nome novo para não colidir com a foto anterior (o desfazer volta a ela).
  const name = `foto_${index + 1}_${Date.now().toString(36)}.${file.split('.').pop()}`;
  const images = {info: {...result.images.info, [name]: found.info[file]}, data: {...result.images.data, [name]: found.data[file]},
    log: [...result.images.log, ...found.log]};
  const slides = result.deck.slides.map((s, i) => (i === index ? {...s, image_file: name, image_query: query.trim()} : s));
  return rebuild({...result, images}, slides);
}

/** Foto do próprio aparelho (galeria ou câmera), já reduzida e reescrita em JPEG/PNG (sem EXIF) pela tela. */
export interface OwnPhoto {base64: string; mime: 'image/jpeg' | 'image/png'; width: number; height: number}
/** Lado maior da foto embutida e teto do arquivo: o .pptx não deve crescer mais de ~5 MB por foto. */
export const MAX_PHOTO_SIDE = 1600, MAX_PHOTO_BYTES = 5 * 1024 * 1024;

/** Tamanho para reduzir a foto antes de embutir (lado maior ≤ 1600 px); null se ela já cabe. */
export function photoResize(width: number, height: number, max = MAX_PHOTO_SIDE): {width: number; height: number} | null {
  const side = Math.max(width, height);
  if (!(side > max)) return null;
  const k = max / side;
  return {width: Math.max(1, Math.round(width * k)), height: Math.max(1, Math.round(height * k))};
}

/** Confere a foto e a registra em `images` com nome novo (o desfazer volta à anterior) e crédito de foto própria. */
function addOwnPhoto(result: GenerationResult, photo: OwnPhoto, n: number): {images: GenerationResult['images']; name: string} {
  const data = (photo?.base64 ?? '').replace(/\s+/g, '');
  const magic = photo?.mime === 'image/jpeg' ? '/9j/' : photo?.mime === 'image/png' ? 'iVBORw0KGgo' : null;
  if (!magic || !data.startsWith(magic)) throw new EditError('A foto precisa ser JPEG ou PNG.');
  if (!(photo.width > 0 && photo.height > 0)) throw new EditError('Foto sem dimensões.');
  if (Math.max(photo.width, photo.height) > MAX_PHOTO_SIDE) throw new EditError(`Foto grande demais: reduza o lado maior para até ${MAX_PHOTO_SIDE} px.`);
  if (data.length * 3 / 4 > MAX_PHOTO_BYTES) throw new EditError('Foto grande demais: o arquivo passa de 5 MB mesmo reduzido.');
  let name = '';
  for (let k = 0; !name || name in result.images.data; k++) {
    name = `foto_usuario_${n}_${(Date.now() + k).toString(36)}.${photo.mime === 'image/png' ? 'png' : 'jpg'}`;
  }
  // Mesmo formato de metadata de resolveImages (images.ts): o compilador escreve "autor · licença" no slide e a
  // atribuição nas notas.
  const info = {width: Math.round(photo.width), height: Math.round(photo.height),
    metadata: {author: 'Foto do usuário', license: 'Própria', attribution: 'Foto do usuário', page: '', license_url: ''}};
  return {name, images: {info: {...result.images.info, [name]: info},
    data: {...result.images.data, [name]: `data:${photo.mime};base64,${data}`}, log: result.images.log}};
}

const PHOTO_TEXT = 70;  // limite de detalhe/legenda no slide de imagem (kind_rules.imagem)
/** Itens que o slide já tem, de qualquer tipo, no formato do slide de imagem. */
function photoItems(slide: AltoSlide): {rotulo: string; detalhe?: string}[] {
  const all = [...(slide.items ?? []).map(i => ({label: i.label, detail: i.detail})),
    ...(slide.sides ?? []).flatMap(side => side.items.map(i => ({label: i.label, detail: i.detail}))),
    ...(slide.milestones ?? []).map(m => ({label: `${m.date} · ${m.label}`, detail: m.detail})),
    ...(slide.values ?? []).map(v => ({label: v.value, detail: v.label})),
    ...(slide.bars ?? []).map(b => ({label: b.label, detail: `${String(b.value).replace('.', ',')}${slide.unit ? ` ${slide.unit}` : ''}`}))];
  return all.filter(i => i.label?.trim()).map(i => {
    // Detalhe longo: fica até a última oração completa que cabe; sem oração que caiba, o item fica só com o rótulo
    // (antes era cortado na palavra: "…como cozinhar ou organizar"). Mesma regra de photo_candidates (alto_edit.py).
    const detail = cutClause(i.detail, PHOTO_TEXT);
    return detail ? {rotulo: shortTitle(i.label, 48), detalhe: detail} : {rotulo: shortTitle(i.label, 48)};
  });
}

/** Põe uma foto do aparelho no slide `index`. Slide de imagem: troca a foto e mantém o texto. Outro tipo: vira
 * slide de imagem com o título e os primeiros itens/legenda que couberem; o compilador valida cada tentativa e, se
 * nenhuma couber, a edição é recusada. */
export async function setOwnPhoto(result: GenerationResult, index: number, photo: OwnPhoto): Promise<GenerationResult> {
  const current = result.deck.slides[index];
  if (!current) throw new EditError('Slide fora da apresentação.');
  const {images, name} = addOwnPhoto(result, photo, index + 1);
  const withPhoto = {...result, images};
  const put = (slide: AltoSlide) => result.deck.slides.map((s, i) => (i === index ? slide : s));
  if (current.kind === 'imagem') return rebuild(withPhoto, put({...current, image_file: name, image_query: null}));
  // Capa: a foto entra na própria capa, que mantém título e subtítulo, como no PC (ajustar_alto). Antes a capa virava
  // slide de imagem e perdia o subtítulo (emulador, 09/12/2026). Se a capa com foto não couber, segue o caminho abaixo.
  if (current.kind === 'capa') {
    try { return await rebuild(withPhoto, put({...current, image_file: name})); } catch (e) { if (!(e instanceof EditError)) throw e; }
  }
  const title = current.title?.trim() || current.text?.trim() || result.outline.slides[index]?.mensagem || 'Foto';
  const items = photoItems(current);
  // A legenda só aparece se a foto for removida depois; os itens ficam ao lado da foto.
  const caption = [current.caption, current.subtitle, current.text]
    .map(t => t?.trim()).find(t => t && Array.from(t).length <= PHOTO_TEXT) ?? '';
  const base = {legenda: caption, fontes: current.sources ?? [], notas: current.notes ?? ''};
  // Da versão mais completa à mais simples; fica a primeira que o compilador aceita.
  const tries = [
    {...base, titulo: title, itens: items.slice(0, 3)}, {...base, titulo: title, itens: items.slice(0, 2)},
    {...base, titulo: title, itens: items.slice(0, 2).map(i => ({rotulo: i.rotulo}))}, {...base, titulo: title, itens: []},
    {...base, titulo: shortTitle(title, 32), itens: []}];
  const plans = result.outline.slides.map((p, i) => (i === index ? {...p, tipo: 'imagem' as const} : p));
  let last: unknown;
  for (const data of tries) {
    const slide = {...jsonToSlide('imagem', data), image_file: name, image_query: null};
    try { return await rebuild(withPhoto, put(slide), plans); } catch (e) { if (!(e instanceof EditError)) throw e; last = e; }
  }
  throw last;
}

/** Cria um slide de imagem com a foto depois do slide `after` (−1 = no começo); o roteiro ganha o plano dele. */
export function insertPhotoSlide(result: GenerationResult, after: number, photo: OwnPhoto, title: string): Promise<GenerationResult> {
  const n = result.deck.slides.length;
  if (!Number.isInteger(after) || after < -1 || after >= n) throw new EditError('Posição fora da apresentação.');
  const text = title.trim();
  if (!text) throw new EditError('Escreva um título para o slide da foto.');
  const {images, name} = addOwnPhoto(result, photo, after + 2);
  const slide = {...jsonToSlide('imagem', {titulo: text, legenda: '', itens: [], fontes: [], notas: ''}), image_file: name, image_query: null};
  const plan: PlanSlide = {tipo: 'imagem', mensagem: text, objetivo: 'Mostrar a foto.', fatos: []};
  const slides = [...result.deck.slides], plans = [...result.outline.slides];
  slides.splice(after + 1, 0, slide); plans.splice(after + 1, 0, plan);
  return rebuild({...result, images}, slides, plans);
}

export function moveSlide(result: GenerationResult, from: number, to: number): Promise<GenerationResult> {
  const n = result.deck.slides.length;
  if (from < 0 || from >= n || to < 0 || to >= n) throw new EditError('Posição fora da apresentação.');
  const slides = [...result.deck.slides], plans = [...result.outline.slides];
  slides.splice(to, 0, ...slides.splice(from, 1));
  plans.splice(to, 0, ...plans.splice(from, 1));
  return rebuild(result, slides, plans);
}

export function deleteSlide(result: GenerationResult, index: number): Promise<GenerationResult> {
  if (result.deck.slides.length <= 2) throw new EditError('A apresentação precisa de pelo menos 2 slides.');
  return rebuild(result, result.deck.slides.filter((_, i) => i !== index), result.outline.slides.filter((_, i) => i !== index));
}

/** Campos de texto editáveis à mão, com caminho ("title", "items.0.detail", "sides.1.items.0.label"...). */
export function editableFields(slide: AltoSlide): {path: string; label: string; value: string; multiline: boolean}[] {
  const out: {path: string; label: string; value: string; multiline: boolean}[] = [];
  const add = (path: string, label: string, value: unknown, multiline = false) => {
    if (typeof value === 'string') out.push({path, label, value, multiline});
  };
  add('title', 'Título', slide.title); add('subtitle', 'Subtítulo', slide.subtitle); add('text', 'Texto', slide.text, true);
  add('caption', 'Legenda', slide.caption);
  (slide.items ?? []).forEach((it, k) => { add(`items.${k}.label`, `Item ${k + 1}`, it.label); add(`items.${k}.detail`, `Detalhe ${k + 1}`, it.detail, true); });
  (slide.sides ?? []).forEach((side, s) => {
    add(`sides.${s}.name`, `Lado ${s + 1}`, side.name);
    side.items.forEach((it, k) => { add(`sides.${s}.items.${k}.label`, `Lado ${s + 1} · item ${k + 1}`, it.label); add(`sides.${s}.items.${k}.detail`, `Lado ${s + 1} · detalhe ${k + 1}`, it.detail, true); });
  });
  (slide.values ?? []).forEach((v, k) => { add(`values.${k}.value`, `Valor ${k + 1}`, v.value); add(`values.${k}.label`, `Legenda do valor ${k + 1}`, v.label); });
  (slide.milestones ?? []).forEach((m, k) => { add(`milestones.${k}.date`, `Data ${k + 1}`, m.date); add(`milestones.${k}.label`, `Marco ${k + 1}`, m.label); add(`milestones.${k}.detail`, `Detalhe do marco ${k + 1}`, m.detail, true); });
  add('notes', 'Notas do apresentador', slide.notes, true);
  return out;
}

/** Aplica textos editados à mão ({caminho: texto}) no slide index. Campo vazio opcional vira null. */
export function editTexts(result: GenerationResult, index: number, changes: Record<string, string>): Promise<GenerationResult> {
  const slides = [...result.deck.slides], slide = clone(slides[index]) as unknown as Record<string, any>;
  for (const [path, value] of Object.entries(changes)) {
    const keys = path.split('.'), last = keys.pop()!;
    let target = slide;
    for (const k of keys) target = target?.[k];
    if (!target || !(last in target)) throw new EditError(`Campo ${path} não existe neste slide.`);
    const text = value.trim();
    target[last] = text || (['title', 'label', 'name', 'value', 'date'].includes(last) ? target[last] : null);
  }
  slides[index] = slide as unknown as AltoSlide;
  return rebuild(result, slides);
}

/** Texto visível do slide, uma linha por campo (para o prompt e para saber se a IA mudou algo). */
export function visibleText(slide: AltoSlide): string {
  const lines = [slide.title, slide.subtitle, slide.text, slide.caption, slide.unit,
    ...(slide.items ?? []).map(i => `- ${i.label}: ${i.detail ?? ''}`),
    ...(slide.sides ?? []).flatMap(side => [`[${side.name}]`, ...side.items.map(i => `- ${i.label}: ${i.detail ?? ''}`)]),
    ...(slide.values ?? []).map(v => `- ${v.value}: ${v.label}`),
    ...(slide.milestones ?? []).map(m => `- ${m.date} ${m.label}: ${m.detail ?? ''}`),
    ...(slide.bars ?? []).map(b => `- ${b.label}: ${b.value}`)];
  return lines.filter(Boolean).join('\n');
}

// Mensagens iguais às do PC (src/slidedsl/alto_edit.py).
export const SAME_SLIDE = 'A IA devolveu o mesmo slide; tente um pedido mais específico.';
export const NEEDS_NUMBERS = 'Para virar gráfico preciso de números: use um documento ou uma planilha (CSV).';
export const ALREADY_SHORT = 'Este slide já está curto; não consegui encurtar mais.';
const NUMERIC_KINDS = new Set<string>(['grafico', 'numeros']);
// Pedido de tamanho ("deixa mais curto", "resuma", "menos texto"): o resultado é conferido (teste real de 09/12/2026:
// o 0.6B devolveu o slide mais longo, 300→458 caracteres, e o 4B do PC encurtou 4%). "curto" sozinho não basta: "fale
// de reuniões curtas" é assunto, não tamanho. Mesma expressão em alto_edit.py.
export const SHORTER = /\b(?:mais|bem|tao|muito) curt[oa]s?\b|\b(?:deix|fica|fique|torn)\w* (?:\w+ ){0,3}curt[oa]s?\b|resum|encurt|menos texto|enxug|reduz/;
const SHORTER_GOAL = 0.9;  // "mais curto" = no máximo 90% dos caracteres visíveis do slide atual
// "muda o título para algo mais curto" pede outro título, não o slide inteiro mais curto.
const SHORTER_PART = ['titulo', 'rotulo', 'legenda'];
export const wantsShorter = (instruction: string) => { const text = plainText(instruction); return SHORTER.test(text) && !SHORTER_PART.some(w => text.includes(w)); };
// Pedido de menos itens ("menos itens", "só 3", "no máximo 3 etapas", "tire um", "remova o último item"). Só com ele o
// "mais curto" tira um item; sem ele, os textos de cada item são encurtados e os itens ficam (0.9.1: antes o "mais
// curto" em slide com 3 ou mais itens sempre tirava um, e as 4 etapas viravam 3). Mesma expressão em alto_edit.py.
const ITEM_WORDS = '(?:itens|item|topicos|topico|etapas|etapa|passos|passo|pontos|ponto|marcos|marco|cartoes|cartao)';
const COUNT_WORDS: Record<string, number> = {um: 1, uma: 1, dois: 2, duas: 2, tres: 3, quatro: 4, cinco: 5};
const FEWER = new RegExp(String.raw`\bmenos ${ITEM_WORDS}\b|\b(?:so|somente|apenas|no maximo) (\d|dois|duas|tres|quatro|cinco)(?: ${ITEM_WORDS}\b|(?=$|[,.;!?]))|\b(?:tir|remov|exclu|apag|cort)\w* (?:(?:um|uma|o ultimo|a ultima|\d|dois|duas) ${ITEM_WORDS}\b|(?:um|uma|o ultimo|a ultima)$)`);
export const wantsFewerItems = (instruction: string) => FEWER.test(plainText(instruction).replace(/[.!?]+$/, ''));
/** "só 3", "no máximo 3 etapas": quantos itens o pedido quer (null se não diz). */
export const askedItemCount = (instruction: string): number | null => {
  const word = plainText(instruction).match(FEWER)?.[1];
  return word ? COUNT_WORDS[word] ?? Number(word) : null;
};
/** "deixe o título curto", "encurte o título": pedido de título mais curto (o resto do slide fica). */
export const wantsShorterTitle = (instruction: string) => { const text = plainText(instruction); return SHORTER.test(text) && text.includes('titulo'); };
// Pedido só de título novo ("mude o título", "título mais chamativo", "troque o título para algo sobre X"): a IA escreve
// outro título (até TITLE_EDIT_MAX caracteres) e o resto do slide fica (0.9.1: antes o 0.6B devolvia o mesmo título e
// reescrevia os itens). Não vale com "sem mudar o título"/"mantenha o título" nem quando o pedido tem outro alvo antes
// do título ou depois de "e"/vírgula ("mude o título e encurte os itens"): aí o slide é refeito como antes. Mesma
// expressão em alto_edit.py; casos em test/fixtures/v091_titulo.json.
const TITLE_OTHER = String.raw`\b(?:${ITEM_WORDS}|detalhes?|textos?|subtitulo|notas?|fotos?|imagem|imagens|rotulos?|legendas?|slide inteiro|resto)\b`;
const TITLE_KEEP = /\b(?:sem|nao|nunca|mantenha|mantem|manter|mantendo|mantenho|preserve|preservar|mesmo)\b(?: \w+){0,3}? titulos?\b/;
export const TITLE_EDIT_MAX = 60;
export const wantsTitleChange = (instruction: string) => {
  const text = plainText(instruction).replace(/\s+/g, ' '), at = text.search(/\btitulos?\b/);
  if (at < 0 || TITLE_KEEP.test(text)) return false;
  const other = new RegExp(TITLE_OTHER), rest = text.slice(at).match(/(?:,| e | tambem | alem )(.*)$/)?.[1] ?? '';
  return !other.test(text.slice(0, at)) && !other.test(rest);
};
/** Fatos no prompt ao refazer um slide com pedido (a geração usa 3; 4 em etapas). */
export const EDIT_FACTS = 4;
const REQUEST_STOP = new Set(['para', 'como', 'mais', 'este', 'esta', 'esse', 'essa', 'slide', 'slides', 'sobre', 'cada', 'escreva', 'escrever', 'faca', 'fazer', 'deixe', 'deixa',
  'coloque', 'ponha', 'use', 'usar', 'texto', 'titulo', 'item', 'itens', 'topico', 'topicos', 'etapa', 'etapas', 'quatro', 'tres', 'cinco', 'ordem', 'certa', 'certo', 'curto', 'curta']);
const stemsOf = (text: string) => new Set((plainText(text).match(/[a-z0-9]{4,}/g) ?? []).filter(w => !REQUEST_STOP.has(w)).map(w => w.slice(0, 5)));
/** Fatos para refazer um slide com pedido de conteúdo ("escreva quatro etapas: o modelo escreve, a gramática limita, o
 * compilador gera o pptx e o verificador confere"): os fatos do roteiro e, do resto do documento, os que têm 3 ou mais
 * palavras do pedido. Ficam os `limit` com mais palavras do pedido (os do roteiro têm preferência), na ordem do
 * documento. Antes o prompt levava só os 3 primeiros fatos do roteiro e o passo pedido não tinha fato (09/12/2026). */
export function requestFacts(instruction: string, planned: string[], facts: Facts, limit = EDIT_FACTS): string[] {
  const order = Object.keys(facts), wanted = stemsOf(instruction);
  const known = planned.filter(id => id in facts);
  if (!wanted.size) return known;
  // Pedido que enumera 3 ou mais partes ("o modelo escreve, a gramática limita, o compilador gera o pptx e o
  // verificador confere"): um fato por parte, o que tem mais palavras dela, na ordem do pedido. Antes a parte com uma
  // palavra só no fato ("verificador") ficava sem fato e o detalhe literal apagava o item (emulador, 0.9.1: 3 etapas).
  const parts = plainText(instruction).split(/[.,;:]| e /).map(stemsOf).filter(part => part.size > 0 && part.size <= 4);
  if (parts.length >= 3) {
    const picked: string[] = [];
    for (const part of parts) {
      const rows = order.filter(id => !picked.includes(id)).map(id => { const own = stemsOf(String(facts[id].claim ?? '')); return {id, hits: [...part].filter(w => own.has(w)).length}; });
      const best = rows.reduce((a, b) => b.hits > a.hits ? b : a, {id: '', hits: 0});
      if (best.hits) picked.push(best.id);
    }
    if (picked.length >= 3) { const first = picked.slice(0, Math.max(limit, 1)); return [...first, ...known.filter(id => !first.includes(id))]; }
  }
  const score = (id: string) => { const own = stemsOf(String(facts[id].claim ?? '')); return [...wanted].filter(w => own.has(w)).length; };
  const rows = order.map(id => ({id, score: score(id), planned: known.includes(id)})).filter(r => r.planned || r.score >= 3);
  const rank = (r: {score: number; planned: boolean}) => r.score + (r.planned ? 2 : 0);
  const chosen = rows.sort((a, b) => rank(b) - rank(a) || order.indexOf(a.id) - order.indexOf(b.id)).slice(0, Math.max(limit, 1)).map(r => r.id);
  // Só fatos do roteiro: a ordem do roteiro fica (resultados na frente); com fato de fora, a ordem do documento.
  const position = chosen.every(id => known.includes(id)) ? known : order;
  const first = chosen.sort((a, b) => position.indexOf(a) - position.indexOf(b));
  // Os demais fatos do roteiro continuam no plano (o detalhe literal pode usá-los), depois dos escolhidos.
  return [...first, ...known.filter(id => !first.includes(id))];
}
/** Há algum fato com número (para um slide de números ou gráfico não sair com valores inventados)? */
export const hasNumberFact = (facts: Facts) => Object.values(facts).some(f => numberTokens(`${String(f.claim ?? '')} ${String(f.quote ?? '')} ${String(f.value ?? '')}`).size > 0);
const size = (slide: AltoSlide) => Array.from(visibleText(slide)).length;

// Palavras em que o corte na palavra inteira também não pode terminar ("…organiza os objetos antes"); igual em alto_edit.py.
const SOFT_END = new Set(['antes', 'depois', 'como', 'mais', 'menos', 'quando', 'onde', 'porque', 'pois', 'mas', 'muito', 'cada',
  'seu', 'sua', 'seus', 'suas', 'são', 'foi', 'ser', 'está', 'tem', 'pode',
  'a', 'o', 'as', 'os', 'um', 'uma', 'de', 'do', 'da', 'dos', 'das', 'em', 'no', 'na', 'nos', 'nas', 'para', 'por', 'pelo', 'pela',
  'com', 'sem', 'e', 'ou', 'que', 'se', 'ao', 'aos', 'à', 'às', 'é', 'sobre', 'entre', 'até', 'sob']);
/** Último recurso do encurtamento: corte na palavra inteira, sem terminar em preposição, artigo ou advérbio solto. */
function wordCut(detail: string, max: number): string {
  const words = shortTitle(detail, max).replace(/\.$/, '').split(' ');
  while (words.length > 3 && SOFT_END.has(words[words.length - 1].toLowerCase().replace(/[,;:]$/, ''))) words.pop();
  const short = words.join(' ').replace(/[,;:]$/, '');
  return detail.endsWith('.') ? `${short}.` : short;
}

/** Detalhe que a gramática fechou no limite apertado do pedido de "mais curto" ("…ações coletivas, como"): sem ponto
 * final, perde a vírgula e a palavra solta do fim. Detalhe que termina em ponto fica como está. */
const OPEN_END = new Set(['a', 'o', 'as', 'os', 'um', 'uma', 'de', 'do', 'da', 'dos', 'das', 'em', 'no', 'na', 'nos', 'nas', 'para', 'por', 'pelo',
  'pela', 'com', 'sem', 'e', 'ou', 'que', 'se', 'ao', 'aos', 'à', 'às', 'sobre', 'entre', 'até', 'sob', 'como', 'mas', 'porque', 'pois', 'quando', 'onde']);
export function tidyDetails(slide: AltoSlide | null): AltoSlide | null {
  for (const holder of slide ? [...(slide.items ?? []), ...(slide.sides ?? []).flatMap(side => side.items), ...(slide.milestones ?? [])] : []) {
    const detail = (holder.detail ?? '').trim();
    if (!detail || /[.!?…"”)]$/.test(detail)) continue;
    const words = detail.split(/\s+/);
    while (words.length > 3 && OPEN_END.has(words[words.length - 1].toLowerCase().replace(/[,;:]$/, ''))) words.pop();
    holder.detail = words.join(' ').replace(/[,;:]$/, '');
  }
  return slide;
}

/** Encurtamento sem IA até o texto visível ter no máximo `goal` caracteres. Primeiro os textos de cada item: o detalhe
 * fica na oração completa mais longa que cabe em 60% dele (sem ela, na oração completa mais curta) e o rótulo com mais
 * de 32 caracteres, na oração que cabe em 60%. Só se ainda não couber sai o último item (com 3 ou mais; 4 no ciclo) e,
 * por fim, os detalhes são cortados na palavra inteira. `fewer` (o pedido fala em menos itens): o último item sai
 * logo. Mesma regra de encurtar_slide (alto_edit.py). */
export function shortenSlide(slide: AltoSlide, goal: number, fewer = false): AltoSlide {
  const out = clone(slide);
  const holders: {label?: string; detail?: string | null}[] = [...(out.items ?? []), ...(out.sides ?? []).flatMap(side => side.items), ...(out.milestones ?? [])];
  const limit = (text: string, floor = 40) => Math.max(floor, Math.floor(Array.from(text).length * 0.6));
  const length = (text: string) => Array.from(text).length;
  const droppable = () => (out.items?.length ?? 0) >= (out.cycle ? 4 : 3);
  if (fewer && droppable()) holders.splice(holders.indexOf(out.items!.pop()!), 1);
  const cut = new Set<object>();
  for (const holder of holders) {
    const detail = (holder.detail ?? '').trim();
    if (!detail) continue;
    const short = condense(detail, limit(detail), false)
      || clauseHeads(detail, false).filter(h => length(h) < length(detail)).sort((a, b) => length(a) - length(b))[0] || '';
    if (short && length(short) < length(detail)) { holder.detail = short; cut.add(holder); }
  }
  if (size(out) > goal) for (const holder of holders) {
    const label = (holder.label ?? '').trim();
    const short = length(label) > 32 ? condense(label, limit(label, 24), false).replace(/\.$/, '') : '';
    if (short) holder.label = short;
  }
  if (size(out) > goal && !fewer && droppable()) holders.splice(holders.indexOf(out.items!.pop()!), 1);
  if (size(out) > goal) for (const holder of holders) {
    const detail = (holder.detail ?? '').trim();
    if (cut.has(holder) || length(detail) <= 40) continue;
    const dot = /[.!?]$/.test(detail) ? '.' : '';
    const head = clauseHeads(detail, false, true).map(h => (/[.!?]$/.test(h) ? h : h + dot)).filter(h => length(h) <= limit(detail)).sort((a, b) => length(b) - length(a))[0];
    holder.detail = head || wordCut(detail, limit(detail));
  }
  return out;
}

/** Refaz o slide index com a IA (mesmo prompt, gramática e conferências da geração), seguindo a instrução.
 * `photo` (etapa 6 da feira): foto anexada ao pedido; a IA reescreve o slide e a foto entra no slide resultante pelo
 * mesmo caminho de setOwnPhoto. Sem foto, nada muda. */
export async function redoSlide(result: GenerationResult, index: number, instruction: string, model: TextModel,
    options: {signal?: AbortSignal; onProgress?: (stage: string) => void; photo?: OwnPhoto} = {}): Promise<GenerationResult> {
  const slides = result.deck.slides, plan = result.outline.slides[index], current = slides[index];
  if (!plan || !current) throw new EditError('Slide fora da apresentação.');
  if (options.photo) addOwnPhoto(result, options.photo, index + 1);  // foto inválida: recusa antes de chamar a IA
  const currentKind: EditKind = current.cycle ? 'ciclo' : current.kind;
  // O tipo atual fica, salvo pedido explícito de outro ("transforme em comparação"): a mesma regra do PC.
  // Números e gráfico só com números de verdade: sem fato com número, o pedido de virar gráfico é recusado antes de
  // chamar o modelo (teste real de 09/12/2026: 2 chamadas e "A IA não conseguiu"; no PC, barras inventadas).
  const numbered = hasNumberFact(result.facts);
  const kinds = allowedKinds(instruction, currentKind).filter(k => numbered || !NUMERIC_KINDS.has(k) || k === currentKind);
  if (!kinds.length) throw new EditError(NEEDS_NUMBERS);
  // Fatos do slide para este pedido: os do roteiro e os do documento que o pedido cita (até 4, na ordem do documento).
  const plan2 = {...plan, tipo: kinds[0], fatos: requestFacts(instruction, plan.fatos ?? [], result.facts)};
  const shorter = plan2.tipo === currentKind && wantsShorter(instruction);
  const fewer = plan2.tipo === currentKind && wantsFewerItems(instruction);
  const titleLength = Array.from(current.title ?? '').length;
  const shorterTitle = plan2.tipo === currentKind && wantsShorterTitle(instruction) && titleLength > 30;
  // Pedido só de título novo (0.9.1): a IA escreve o título e o resto do slide fica.
  const titleChange = plan2.tipo === currentKind && titleLength > 0 && !shorter && !fewer && !wantsShorterTitle(instruction) && wantsTitleChange(instruction);
  // Até 2 tentativas de 2 chamadas: a 2ª só se a 1ª devolver o mesmo texto (o 0.6B copiava a versão atual) ou, em
  // pedido de "mais curto", não encurtar.
  const ids = Object.keys(result.facts), recorder = new Recorder(result.fast ? withPrefix(model) : model, 4, options.signal);
  const ctx: SlideContext = {request: result.request, deck: result.deck, facts: result.facts, ids,
    mode: ids.length ? 'with_facts' : 'without_facts', slideMode: result.slideMode, recorder, repairTruncated: false, factCount: EDIT_FACTS,
    summary: result.outline.slides.map((s, i) => `${i + 1}. ${s.tipo}: ${s.mensagem}`).join('\n'),
    progress: stage => options.onProgress?.(stage), before: slides.slice(0, index), after: slides.slice(index + 1),
    n: slides.length, signal: options.signal, literalDetails: result.literalDetails, fast: result.fast};
  const text = visibleText(current), length = Array.from(text).length;
  // Itens desta chamada. Pedido de menos itens ("só 3", "tire um"): um a menos (ou o número pedido), com 3 ou mais.
  // "Mais curto" sem esse pedido: exatamente os itens atuais (0.9.1; antes a gramática impunha um item a menos).
  const count = current.items?.length ?? 0, canDrop = count >= (current.cycle ? 4 : 3);
  const fewerItems = fewer && canDrop ? Math.max(2, Math.min(count - 1, askedItemCount(instruction) ?? count - 1)) : 0;
  if (fewerItems) ctx.limits = {maxItems: fewerItems};
  if (shorter) {
    // Detalhe de até 60% do maior atual.
    const longest = Math.max(0, ...[...(current.items ?? []), ...(current.sides ?? []).flatMap(side => side.items), ...(current.milestones ?? [])]
      .map(i => Array.from(i.detail ?? '').length));
    ctx.limits = {maxItems: fewerItems || count || undefined, minItems: fewerItems ? undefined : count || undefined, maxDetail: longest ? Math.max(50, Math.round(longest * 0.6)) : undefined};
  }
  // "Deixe o título curto": o título desta chamada cabe em até 60% do atual (mínimo 24); a gramática impõe o limite.
  // Antes o 0.6B devolvia o mesmo título (teste de 09/12/2026, capa com 62 caracteres).
  if (shorterTitle) ctx.limits = {...ctx.limits, maxTitle: Math.max(24, Math.round(titleLength * 0.6))};
  if (titleChange) ctx.limits = {...ctx.limits, maxTitle: Math.max(TITLE_EDIT_MAX, titleLength)};
  const ask = instruction.trim()
    ? `Pedido do usuário para este slide: ${instruction.trim()}. Reescreva o slide atendendo ao pedido.${shorterTitle ? ` O título novo tem no máximo ${ctx.limits!.maxTitle} caracteres.` : ''}`
    : 'Reescreva este slide com outra redação, mais clara.';
  // Só o título da versão atual: com o texto inteiro no prompt, o 0.6B e o 1.7B o copiavam e ignoravam o pedido
  // (teste real pela API do PC, 24/11/2026). O slide é escrito de novo a partir do roteiro e do pedido.
  // Em pedido de "mais curto" o texto atual vai inteiro, com o tamanho: os limites acima impedem a cópia.
  const base = titleChange
    ? `\nO título atual deste slide é "${current.title}" e não pode ser repetido.\nPedido do usuário: ${instruction.trim()}.\nEscreva o slide com um título NOVO, diferente do atual, que atenda ao pedido (até ${ctx.limits!.maxTitle} caracteres).`
    : shorter
    ? `\nO slide atual tem ${length} caracteres:\n${text}\n${ask}\nEscreva o mesmo slide com menos texto: mantenha as ideias e use uma frase curta em cada detalhe${ctx.limits?.maxDetail ? ` (até ${ctx.limits.maxDetail} caracteres)` : ''}.`
    : `\nO slide atual tem o título "${current.title ?? ''}". Escreva uma versão NOVA deste slide, com frases diferentes.\n${ask}`;
  const changed = (slide: AltoSlide) => (slide.cycle ? 'ciclo' : slide.kind) !== currentKind;
  let {accepted, diagnostics} = await writeSlide(ctx, plan2, index, base), retried = false;
  if (shorter) tidyDetails(accepted);
  const sameTitle = (slide: AltoSlide | null | undefined) => !!slide && (slide.title ?? '').trim().toLowerCase().replace(/[.!?]+$/, '') === (current.title ?? '').trim().toLowerCase().replace(/[.!?]+$/, '');
  if (titleChange && (!accepted || sameTitle(accepted))) {
    // O 0.6B repetia o título atual: 1 nova tentativa; se repetir, o aviso de "mesmo slide".
    retried = true;
    // Na nova tentativa o roteiro e a mensagem deixam de trazer o título atual (o modelo o copiava de lá).
    const other = {...ctx, summary: result.outline.slides.map((s, i) => `${i + 1}. ${s.tipo}: ${i === index ? '(título novo)' : s.mensagem}`).join('\n')};
    const second = await writeSlide(other, {...plan2, mensagem: `Título novo para este slide. ${instruction.trim()}`}, index,
      `${base}\nSua resposta anterior repetiu o título "${current.title}". Escreva outro título, com outras palavras.`);
    if (second.accepted) ({accepted, diagnostics} = second);
    if (accepted && sameTitle(accepted)) throw new EditError(SAME_SLIDE);
  } else if (accepted && !changed(accepted) && visibleText(accepted) === text) {
    retried = true;
    ({accepted, diagnostics} = await writeSlide(ctx, plan2, index,
      `${base}\nSua resposta anterior repetiu a versão atual sem mudanças. Escreva frases novas.`));
    if (accepted && visibleText(accepted) === text && !shorter) throw new EditError(SAME_SLIDE);
    if (shorter) tidyDetails(accepted);
  }
  if (shorter) {
    const goal = Math.floor(length * SHORTER_GOAL);
    if ((!accepted || size(accepted) > goal) && !retried) {
      const second = await writeSlide(ctx, plan2, index, `${base}\nSua resposta anterior ${accepted ? `ficou com ${size(accepted)} caracteres` : 'não coube no slide'}. Escreva de novo, bem mais curto.`);
      tidyDetails(second.accepted);
      if (second.accepted && (!accepted || size(second.accepted) < size(accepted))) ({accepted, diagnostics} = second);
    }
    // Os itens ficam, salvo pedido de menos itens: a versão da IA que perdeu um item (o detalhe sem fato sai em
    // literalizeDetails) não serve.
    const complete = (slide: AltoSlide) => !!fewerItems || (slide.items?.length ?? 0) >= count;
    if (!accepted || size(accepted) > goal || !complete(accepted)) {
      // A IA não encurtou: o compilador encurta (parte da versão da IA só se ela não ficou mais longa).
      const cut = shortenSlide(accepted && size(accepted) <= length && complete(accepted) ? accepted : current, goal, !!fewerItems);
      if (size(cut) >= length) throw new EditError(ALREADY_SHORT);
      accepted = cut;
    }
  }
  const calls = [...result.calls, ...recorder.calls];
  // Gráfico/números recusado pelo A007 (número fora dos fatos): a mesma mensagem do pedido sem números.
  if (!accepted && NUMERIC_KINDS.has(plan2.tipo) && diagnostics.some(d => d.code === 'A007')) throw new EditError(NEEDS_NUMBERS, diagnostics);
  if (!accepted) throw new EditError('A IA não conseguiu refazer o slide; a versão anterior foi mantida.', diagnostics);
  // Slide de imagem: a foto já baixada continua (a busca nova não é refeita aqui).
  if (current.image_file && accepted.kind === current.kind && (accepted.kind === 'imagem' || accepted.kind === 'capa')) { accepted.image_file = current.image_file; accepted.image_query = current.image_query; }
  // Pedido só de título mais curto: fica o título novo no slide atual (o resto do slide não foi pedido).
  if ((shorterTitle || titleChange) && accepted.title) {
    // A gramática fecha o título no limite, às vezes no meio da palavra ("…projeto de TCC que g", 09/12/2026): a
    // última palavra que não existe no título atual, no pedido nem nos fatos sai, e o título termina numa frase completa.
    const max = ctx.limits!.maxTitle!, words = accepted.title.trim().split(/\s+/);
    const known = knownWords([current.title ?? '', instruction, result.request, plan.mensagem, ...Object.values(result.facts).map(f => String(f.claim ?? ''))]);
    const key = (w: string) => w.toLowerCase().normalize('NFKD').replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]/gu, '');
    const size = Array.from(accepted.title).length, last = key(words[words.length - 1]);
    if (words.length > 2 && !known.has(last) && (size >= max - 1 || (size >= max - 8 && last.length <= 2))) words.pop();
    const title = tidyTitle(words.join(' '), max) ?? words.join(' ');
    if (title === current.title) throw new EditError(SAME_SLIDE);
    accepted = {...clone(current), title};
  }
  const plans = result.outline.slides.map((p, i) => (i === index ? {...p, tipo: plan2.tipo} : p));
  const rebuilt = {...await rebuild(result, slides.map((s, i) => (i === index ? accepted : s)), plans), calls};
  return options.photo ? setOwnPhoto(rebuilt, index, options.photo) : rebuilt;
}

// ---- Tipo do slide pela instrução (porte de allowed_kinds/KIND_WORDS de src/slidedsl/alto_edit.py) ----
// Medido no PC em 23/11/2026: com todos os tipos liberados, o Qwen3 4B trocava 8 de 9 slides editados por `secao`.
// Por isso o tipo só muda quando é pedido. Os mesmos casos valem nos dois lados (test/fixtures/feira_tipos.json).
export type EditKind = SlideKind | 'ciclo';
export const KIND_WORDS: [EditKind, string[]][] = [
  ['comparacao', ['comparacao', 'comparar', 'compare', 'comparativo', 'versus']],
  ['etapas', ['etapas', 'passo a passo', 'passos']],
  ['ciclo', ['ciclo', 'circulo', 'que se repete']],
  ['linha_do_tempo', ['linha do tempo', 'cronologia', 'cronologico']],
  ['numeros', ['numeros', 'estatisticas', 'indicadores']],
  ['citacao', ['citacao', 'frase de destaque']],
  ['grafico', ['grafico']],
  ['imagem', ['imagem', 'foto']],
  ['topicos', ['topicos']],
  ['secao', ['secao', 'divisoria']],
  ['capa', ['capa']],
  ['conclusao', ['conclusao']],
];
export const CHANGE_VERBS = ['transform', 'vire', 'virar', 'mude', 'mudar', 'converta', 'converter', 'troque',
  'trocar', 'refaca como', 'faca como', 'em forma de', 'use o tipo', 'como um slide de',
  // Pedidos de quem manda um documento ("faça um gráfico das vendas", "resuma em tópicos"), acrescentados nos dois lados.
  'faca um', 'faca uma', 'monte um', 'monte uma', 'crie um', 'crie uma', 'gere um', 'gere uma', 'resuma em', 'em um grafico',
  'em grafico', 'em topicos', 'em etapas', 'em numeros'];
const plainText = (text: string) => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');

/** Tipos que a edição pode produzir: o atual, salvo pedido explícito de outro tipo. */
export function allowedKinds(instruction: string, current: EditKind): EditKind[] {
  const text = plainText(instruction);
  const wantsChange = CHANGE_VERBS.some(v => text.includes(v));
  const requested = KIND_WORDS.filter(([kind, words]) => words.some(w => text.includes(w)) && (wantsChange || kind === 'comparacao'))
    .map(([kind]) => kind);
  return requested.length ? requested : [current];
}

/** Tipos que a tela oferece no seletor "Tipo" ao usar um documento (automático = regra acima). */
export const DOCUMENT_KINDS: EditKind[] = ['topicos', 'numeros', 'grafico', 'comparacao', 'etapas', 'linha_do_tempo'];

const nextFactId = (facts: Facts, extra: Facts = {}) => {
  const used = [...Object.keys(facts), ...Object.keys(extra)].map(id => Number(id.match(/^F(\d+)$/)?.[1] ?? 0));
  return `F${Math.max(0, ...used) + 1}`;
};
const overlap = (a: string, b: string) => {
  const words = (t: string) => new Set(plainText(t).match(/[a-z0-9]{3,}/g) ?? []);
  const wb = words(b);
  return [...words(a)].filter(w => wb.has(w)).length;
};

/** Frases do documento que têm número, como fatos (sem IA): a citação é a própria frase. As que mais combinam com a
 * instrução vêm primeiro. */
export function numericFacts(doc: DocumentText, instruction: string, limit = 6): Facts[string][] {
  const seen = new Set<string>(), rows: {fact: Facts[string]; score: number; order: number}[] = [];
  for (const chunk of doc.chunks) for (const sentence of splitSentences(chunk.text)) {
    const tokens = numberTokens(sentence);
    if (!tokens.size || seen.has(sentence)) continue;
    seen.add(sentence);
    rows.push({order: rows.length, score: overlap(instruction, `${chunk.heading} ${sentence}`) * 2 + Math.min(tokens.size, 4),
      fact: {claim: literalClaim(sentence), quote: sentence, kind: 'numero', value: '', author: '', relevance: 'alta',
        source_id: `S${chunk.passage}`, source_title: doc.name, url: `documento:${doc.name}#trecho-${chunk.passage}`}});
  }
  return rows.sort((a, b) => b.score - a.score || a.order - b.order).slice(0, limit).sort((a, b) => a.order - b.order).map(r => r.fact);
}

export interface DocumentEditOptions {
  /** true: insere um slide novo depois do slide `index`; false (padrão): substitui o slide `index`. */
  insert?: boolean;
  /** Tipo escolhido na tela; sem ele, vale allowedKinds(instrução, tipo atual). */
  kind?: EditKind;
  model?: TextModel; signal?: AbortSignal; onProgress?: (stage: string) => void;
  /** Leituras do documento com a IA (1 chamada cada). Um slide usa até 3 fatos: 2 leituras bastam. */
  maxReads?: number;
}
export const NO_NUMBERS = 'Não achei números comparáveis nesse documento.';
/** O pedido precisa da IA e nenhum modelo foi passado (gráfico de tabela não precisa). */
export const NEEDS_MODEL = 'Baixe e selecione um modelo na tela Modelo para usar este documento.';

/** Usa um documento para escrever um slide (substituir o slide `index` ou inserir depois dele). O tipo sai da
 * instrução ("faça um gráfico", "compare", "resuma em tópicos") ou do seletor. Gráfico com tabela no documento é
 * montado sem IA; o resto lê o documento como na geração e escreve o slide com writeSlide, só com os fatos novos,
 * que entram em result.facts (o A007 e a citação valem). */
export async function editWithDocument(result: GenerationResult, index: number, doc: DocumentText, instruction: string,
    options: DocumentEditOptions = {}): Promise<GenerationResult> {
  const slides = result.deck.slides, current = slides[index];
  if (!current) throw new EditError('Slide fora da apresentação.');
  const insert = !!options.insert, at = insert ? index + 1 : index;
  const ask = instruction.trim();
  if (ask.length > 300) throw new EditError('Escreva uma instrução de até 300 caracteres.');
  const base: EditKind = insert ? 'topicos' : current.cycle ? 'ciclo' : current.kind;
  // Capa, divisória e imagem não mostram o conteúdo de um documento: sem pedido de tipo, o documento vira tópicos.
  const fallback: EditKind = ['capa', 'secao', 'imagem', 'citacao'].includes(base) ? 'topicos' : base;
  const kind = options.kind ?? allowedKinds(ask, fallback)[0];
  const place = (slide: AltoSlide, plan: PlanSlide) => {
    const next = [...slides], plans = [...result.outline.slides];
    if (insert) { next.splice(at, 0, slide); plans.splice(at, 0, plan); } else { next[at] = slide; plans[at] = plan; }
    return {next, plans};
  };
  const message = ask || `Pontos principais de ${doc.name}`;
  // Atalho sem IA: gráfico a partir de uma tabela do documento.
  if (kind === 'grafico') {
    const table = pickTable(tablesFromDocument(doc), ask);
    if (table) {
      const id = nextFactId(result.facts), {data, fact} = chartFromTable(table, doc.name, id);
      const {next, plans} = place(jsonToSlide('grafico', data), {tipo: 'grafico', mensagem: message, objetivo: `Mostrar os números de ${doc.name}.`, fatos: [id]});
      return rebuild({...result, facts: {...result.facts, [id]: fact}}, next, plans);
    }
  }
  const numeric = kind === 'grafico' || kind === 'numeros';
  // Frases com número de um documento sem números: nem adianta carregar o modelo.
  const numbered = kind === 'grafico' ? numericFacts(doc, ask) : [];
  if (kind === 'grafico' && numbered.length < 2 && new Set(numbered.flatMap(f => [...numberTokens(String(f.quote))])).size < 2) throw new EditError(NO_NUMBERS);
  if (!options.model) throw new EditError(NEEDS_MODEL);
  const recorder = new Recorder(result.fast ? withPrefix(options.model) : options.model, (options.maxReads ?? 2) + 4, options.signal);
  let found: Facts[string][] = numbered;  // gráfico sem tabela: as frases com número são os fatos; a IA só monta as barras
  if (kind !== 'grafico') {
    const collected = await collectDocument(doc, ask || `Apresente os pontos principais do documento ${doc.name}`, recorder, options.signal,
      options.onProgress, undefined, result.slideMode === 'json' ? 'json' : 'frases', options.maxReads ?? 2);
    found = Object.values(collected.facts);
    if (numeric) found = found.filter(f => numberTokens(`${String(f.claim ?? '')} ${String(f.quote ?? '')}`).size);
    if (!found.length) throw new EditError(numeric ? NO_NUMBERS : 'Não achei no documento fatos para este pedido.');
  }
  checkCancelled(options.signal);
  const added: Facts = {};
  for (const fact of found) added[nextFactId(result.facts, added)] = fact;
  const facts = {...result.facts, ...added}, ids = Object.keys(added);
  // O slide é escrito com os 3 primeiros fatos da lista: resultados e números na frente, depois a ordem do documento.
  const ranked = [...ids].sort((a, b) => factWeight(added[b]) - factWeight(added[a]) || ids.indexOf(a) - ids.indexOf(b));
  const plan: PlanSlide = {tipo: kind, mensagem: message, objetivo: `Usar o documento ${doc.name} neste slide.`, fatos: (numeric ? ranked : ids).slice(0, 6)};
  const before = slides.slice(0, at), after = slides.slice(insert ? at : at + 1);
  const outline = insert ? [...result.outline.slides.slice(0, at), plan, ...result.outline.slides.slice(at)]
    : result.outline.slides.map((p, i) => (i === at ? plan : p));
  const ctx: SlideContext = {request: result.request, deck: result.deck, facts, ids, mode: 'with_facts', slideMode: result.slideMode,
    recorder, repairTruncated: false, summary: outline.map((s, i) => `${i + 1}. ${s.tipo}: ${s.mensagem}`).join('\n'),
    progress: stage => options.onProgress?.(stage), before, after, n: before.length + after.length + 1, signal: options.signal,
    literalDetails: result.literalDetails, fast: result.fast};
  const extra = `\nEste slide usa o documento "${doc.name}". Use somente os fatos deste slide.${ask ? `\nPedido do usuário para este slide: ${ask}` : ''}`;
  const {accepted, diagnostics} = await writeSlide(ctx, plan, at, extra);
  if (!accepted) {
    throw new EditError(kind === 'grafico' ? NO_NUMBERS : 'A IA não conseguiu escrever o slide com esse documento; a versão anterior foi mantida.', diagnostics);
  }
  const {next, plans} = place(accepted, plan);
  const rebuilt = await rebuild({...result, facts}, next, plans);
  return {...rebuilt, calls: [...result.calls, ...recorder.calls]};
}
