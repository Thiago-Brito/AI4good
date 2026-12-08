// Edição slide a slide da apresentação pronta, no celular (como o editor do PC: refazer com instrução, editar
// texto, mover, excluir, desfazer). Toda edição recompila o deck com o compilador e gera um PowerPoint novo; se o
// resultado for inválido, a edição é recusada e a versão anterior continua.
import {buildAlto, renderPptx, type AltoDeck, type AltoSlide, type Diagnostic} from '@slidedsl/core';
import {resolveImages, type ImageSource} from './images.js';
import {jsonToSlide, shortTitle, writeSlide, type GenerationResult, type PlanSlide, type SlideContext} from './generate.js';
import {Recorder} from './usage.js';
import type {TextModel} from './types.js';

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

export const THEMES: NonNullable<AltoDeck['theme']>[] = ['claro', 'escuro', 'editorial', 'vibrante', 'natural', 'noturno'];

/** Estilo da apresentação (como "Trocar estilo" do editor do PC). */
export function setTheme(result: GenerationResult, theme: NonNullable<AltoDeck['theme']>): Promise<GenerationResult> {
  if (!THEMES.includes(theme)) throw new EditError('Estilo desconhecido.');
  return rebuild(result, result.deck.slides, result.outline.slides, theme);
}

/** Remove a foto do slide (fica o layout de cartões, como "Remover foto" do PC). */
export function removePhoto(result: GenerationResult, index: number): Promise<GenerationResult> {
  const slides = [...result.deck.slides];
  if (!slides[index]?.image_file) throw new EditError('Este slide não tem foto.');
  // A busca fica: imagem exige arquivo ou buscar (A002). Foto do aparelho não tem busca: o título serve de busca.
  slides[index] = {...slides[index], image_file: null, image_query: slides[index].image_query || slides[index].title || 'foto'};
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
    const detail = i.detail?.trim() ? (Array.from(i.detail).length > PHOTO_TEXT ? shortTitle(i.detail, PHOTO_TEXT) : i.detail.trim()) : '';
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

/** Refaz o slide index com a IA (mesmo prompt, gramática e conferências da geração), seguindo a instrução. */
export async function redoSlide(result: GenerationResult, index: number, instruction: string, model: TextModel,
    options: {signal?: AbortSignal; onProgress?: (stage: string) => void} = {}): Promise<GenerationResult> {
  const slides = result.deck.slides, plan = result.outline.slides[index], current = slides[index];
  if (!plan || !current) throw new EditError('Slide fora da apresentação.');
  // Até 2 tentativas de 2 chamadas: a 2ª só se a 1ª devolver o mesmo texto (o 0.6B copiava a versão atual).
  const ids = Object.keys(result.facts), recorder = new Recorder(model, 4, options.signal);
  const ctx: SlideContext = {request: result.request, deck: result.deck, facts: result.facts, ids,
    mode: ids.length ? 'with_facts' : 'without_facts', slideMode: result.slideMode, recorder, repairTruncated: false,
    summary: result.outline.slides.map((s, i) => `${i + 1}. ${s.tipo}: ${s.mensagem}`).join('\n'),
    progress: stage => options.onProgress?.(stage), before: slides.slice(0, index), after: slides.slice(index + 1),
    n: slides.length, signal: options.signal, literalDetails: result.literalDetails};
  const text = visibleText(current);
  const ask = instruction.trim()
    ? `Pedido do usuário para este slide: ${instruction.trim()}. Reescreva o slide atendendo ao pedido.`
    : 'Reescreva este slide com outra redação, mais clara.';
  // Só o título da versão atual: com o texto inteiro no prompt, o 0.6B e o 1.7B o copiavam e ignoravam o pedido
  // (teste real pela API do PC, 24/11/2026). O slide é escrito de novo a partir do roteiro e do pedido.
  const base = `\nO slide atual tem o título "${current.title ?? ''}". Escreva uma versão NOVA deste slide, com frases diferentes.\n${ask}`;
  const plan2 = {...plan, tipo: current.cycle ? 'ciclo' as const : current.kind};
  let {accepted, diagnostics} = await writeSlide(ctx, plan2, index, base);
  if (accepted && visibleText(accepted) === text) {
    ({accepted, diagnostics} = await writeSlide(ctx, plan2, index,
      `${base}\nSua resposta anterior repetiu a versão atual sem mudanças. Escreva frases novas.`));
    if (accepted && visibleText(accepted) === text) {
      throw new EditError('A IA devolveu o mesmo slide; tente uma instrução mais específica (ex.: "use um exemplo do dia a dia").');
    }
  }
  const calls = [...result.calls, ...recorder.calls];
  if (!accepted) throw new EditError('A IA não conseguiu refazer o slide; a versão anterior foi mantida.', diagnostics);
  // Slide de imagem: a foto já baixada continua (a busca nova não é refeita aqui).
  if (current.image_file && accepted.kind === 'imagem') { accepted.image_file = current.image_file; accepted.image_query = current.image_query; }
  const rebuilt = await rebuild(result, slides.map((s, i) => (i === index ? accepted : s)));
  return {...rebuilt, calls};
}
