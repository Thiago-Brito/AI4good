import {useRef, useState} from 'react';
import {Image, ScrollView, Text, TextInput, View} from 'react-native';
import type {Slide} from '@slidedsl/core';
import type {GenerationResult} from '../pipeline/generate';
import {DOCUMENT_KINDS, editableFields, THEMES, type EditKind, type OwnPhoto} from '../pipeline/edit';
import {slideVersionLabel} from '../pipeline/slideVersions';
import {parseEditRequest, planVoiceAction, type VoiceAction} from '../pipeline/voiceCommands';
import VoiceInput from '../VoiceInput';
import {Button, styles} from '../ui';
/** Ações de edição; App aplica, recompila, salva o .pptx e empilha a versão anterior no histórico (até 30 estados). */
export interface SlideEditor {
  busy: boolean; canUndo: boolean; undo: () => void;
  /** Avança para a versão desfeita (botão "Refazer"); uma edição nova depois de desfazer descarta esse ramo. */
  canRedo: boolean; redoVersion: () => void;
  /** "Versão 3 de 5". */
  version: string;
  /** Carrossel de versões do slide: põe em uso a versão `version` (índice); as outras continuam guardadas. */
  applySlideVersion: (index: number, version: number) => void;
  move: (from: number, to: number) => void; remove: (index: number) => void;
  editTexts: (index: number, changes: Record<string, string>) => void;
  /** Refaz o slide com a IA; com `photo`, a foto anexada ao pedido entra no slide refeito. */
  redo: (index: number, instruction: string, photo?: OwnPhoto) => void;
  /** Abre a galeria ou a câmera para anexar uma foto ao pedido (null se o usuário desistir). */
  pickPhoto: (origin: 'gallery' | 'camera') => Promise<OwnPhoto | null>;
  /** Coloca no slide uma foto já escolhida (anexo sem texto). */
  putPhoto: (index: number, photo: OwnPhoto) => void;
  setTheme: (theme: (typeof THEMES)[number]) => void;
  removePhoto: (index: number) => void; changePhoto: (index: number, query: string) => void;
  /** Foto do aparelho (galeria ou câmera) no slide; slide que não é de imagem vira slide de imagem. */
  ownPhoto: (index: number, origin: 'gallery' | 'camera') => void;
  /** Slide novo de imagem, com a foto do aparelho, depois do slide `after`. */
  newPhotoSlide: (after: number, origin: 'gallery' | 'camera', title: string) => void;
  /** Usa um documento (escolhido agora, ou o que foi compartilhado com o app) para reescrever o slide ou inserir um
   * novo depois dele. Sem `kind`, o tipo sai da instrução. */
  useDocument: (index: number, instruction: string, kind: EditKind | undefined, insert: boolean) => void;
  /** Nome do documento compartilhado por outro app que espera um slide (ou null). */
  sharedDocument: string | null;
}
const KIND_LABELS: Record<string, string> = {topicos: 'tópicos', numeros: 'números', grafico: 'gráfico', comparacao: 'comparação',
  etapas: 'etapas', linha_do_tempo: 'linha do tempo'};
function SlideCard({result, slide, index, editor}: {result: GenerationResult; slide: Slide; index: number; editor: SlideEditor}) {
  const [mode, setMode] = useState<'view' | 'text' | 'photo' | 'doc'>('view'), [request, setRequest] = useState('');
  const [docInstruction, setDocInstruction] = useState(''), [docKind, setDocKind] = useState<EditKind | undefined>(undefined);
  const current = result.deck.slides[index], [photoQuery, setPhotoQuery] = useState(current.image_query ?? '');
  const fields = editableFields(result.deck.slides[index]), [draft, setDraft] = useState<Record<string, string>>({});
  const n = result.deck.slides.length, kind = result.deck.slides[index].kind;
  const versions = result.slideVersions?.[index];
  // Caixa única de edição deste slide (etapa 6 da feira): o pedido escrito ou falado passa primeiro por
  // voiceCommands.ts (comandos sem IA); o que não é comando vai para a IA. Nada é aplicado sem o toque em Confirmar.
  const [asked, setAsked] = useState<{text: string; action?: VoiceAction; question?: string; target?: number; problem?: string} | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  // A fala na caixa de edição é um pedido inteiro (substitui o campo); nos outros campos ela é acrescentada.
  const append = (current: string, spoken: string, max: number) => (current.trim() ? `${current.trim()} ${spoken}` : spoken).slice(0, max);
  // Foto anexada ao pedido (etapa 6): o texto vai para a IA e a foto entra no slide refeito.
  const [attached, setAttached] = useState<OwnPhoto | null>(null), [attaching, setAttaching] = useState(false);
  const attach = (origin: 'gallery' | 'camera') => { setAttaching(false); void editor.pickPhoto(origin).then(photo => { if (photo) setAttached(photo); }); };
  const submit = (text: string) => {
    const action = parseEditRequest(text, !!attached);
    if (!action) return;
    const plan = planVoiceAction(action, index, n);
    const problem = !plan.ok ? plan.message
      : action.type === 'text' && !fields.some(f => f.path === action.field) ? `Este slide não tem ${action.field === 'title' ? 'título' : 'subtítulo'}.`
      : action.type === 'delete' && n <= 2 ? 'A apresentação precisa ficar com pelo menos 2 slides.' : undefined;
    setAsked(problem ? {text, problem} : {text, action, question: plan.ok ? plan.question : '', target: plan.ok ? plan.target : undefined});
  };
  /** `ai`: o usuário preferiu mandar o texto para a IA em vez do comando entendido ("muda o título para algo mais curto"). */
  const apply = (ai = false) => {
    const action: VoiceAction | undefined = ai && asked ? {type: 'redo', instruction: asked.text} : asked?.action;
    setAsked(null);
    if (!action) return;
    const photo = attached;
    setRequest(''); setAttached(null);
    if (action.type === 'delete') editor.remove(index);
    else if (action.type === 'move') editor.move(index, asked!.target!);
    else if (action.type === 'text') editor.editTexts(index, {[action.field]: action.value});
    else if (action.type === 'photo') { if (action.origin !== 'attached') editor.ownPhoto(index, action.origin); else if (photo) editor.putPhoto(index, photo); }
    else if (action.type === 'photo_search') editor.changePhoto(index, action.query);
    else if (action.type === 'photo_remove') editor.removePhoto(index);
    else if (action.type === 'document') editor.useDocument(index, '', undefined, false);
    else editor.redo(index, action.instruction.slice(0, 300), action.photo && photo ? photo : undefined);
  };
  return <View style={styles.card}>
    <Text style={styles.label}>Slide {slide.number} · {kind}</Text>
    {versions && versions.items.length > 1
      ? <VersionCarousel key={`${versions.items.length}-${versions.current}`} number={slide.number} versions={versions} current={slide} dark={result.ir.theme !== 'claro'}
          images={result.images.data} busy={editor.busy} onUse={k => editor.applySlideVersion(index, k)}/>
      : <Thumbnail slide={slide} dark={result.ir.theme !== 'claro'} images={result.images.data}/>}
    <View style={styles.editBox}>
      <TextInput accessibilityLabel={`Edição do slide ${slide.number}`} style={styles.editInput} multiline maxLength={300} editable={!editor.busy}
        placeholder="Escreva ou fale a edição: “deixe mais curto”, “o título é…”, “sobe”" value={request} onChangeText={setRequest}/>
      <View style={[styles.row, {alignItems: 'center'}]}>
        <VoiceInput compact disabled={editor.busy} label="🎤 Falar" accessibilityLabel={`Falar a edição do slide ${slide.number}`}
          hint="Ouvindo… diga a edição deste slide (ex.: “sobe”, “o título é…”, “deixa mais curto”)."
          onFinalText={spoken => { const text = spoken.slice(0, 300); setRequest(text); submit(text); }}/>
        <Button secondary={!attaching} disabled={editor.busy} onPress={() => setAttaching(a => !a)}>📎 Anexar foto</Button>
        <Button disabled={editor.busy || (!request.trim() && !attached)} onPress={() => submit(request)}>Enviar</Button>
      </View>
      {attaching ? <View style={styles.row}>
        <Button secondary disabled={editor.busy} onPress={() => attach('gallery')}>Da galeria</Button>
        <Button secondary disabled={editor.busy} onPress={() => attach('camera')}>Tirar foto</Button>
      </View> : null}
      {attached ? <View style={[styles.row, {alignItems: 'center'}]}>
        <Image accessibilityLabel={`Foto anexada ao pedido do slide ${slide.number}`} source={{uri: `data:${attached.mime};base64,${attached.base64}`}} style={{width: 64, height: 48, borderRadius: 6}}/>
        <Text style={[styles.text, {flex: 1}]}>Foto anexada: a IA refaz o slide com o pedido e a foto entra nele. Sem texto, só a foto entra.</Text>
        <Button secondary disabled={editor.busy} onPress={() => setAttached(null)}>Tirar anexo</Button>
      </View> : null}
    </View>
    {asked ? <View accessibilityLabel={`Confirmar edição do slide ${slide.number}`} style={{gap: 8, padding: 10, borderWidth: 1, borderColor: '#1F3A68', borderRadius: 8}}>
      <Text style={styles.text}>{asked.text.trim() ? `Pedido: “${asked.text}”` : 'Pedido: só a foto anexada'}</Text>
      {asked.problem ? <Text style={styles.warning}>{asked.problem}</Text> : <Text style={styles.label}>{asked.question}</Text>}
      <View style={styles.row}>
        {asked.action ? <Button disabled={editor.busy} onPress={() => apply()}>Confirmar</Button> : null}
        {asked.action && asked.action.type !== 'redo' && asked.text.trim() ? <Button secondary disabled={editor.busy} onPress={() => apply(true)}>Pedir à IA</Button> : null}
        <Button secondary onPress={() => setAsked(null)}>{asked.action ? 'Cancelar' : 'Fechar'}</Button>
      </View>
    </View> : null}
    <Text style={styles.text}>Comandos como “sobe”, “apaga este slide”, “o título é…” ou “põe uma foto” são aplicados sem IA; qualquer outro pedido refaz este slide com a IA (1 chamada + 1 reparo). Sempre há confirmação.</Text>
    <View style={styles.row}>
      <Button secondary disabled={editor.busy || index === 0} onPress={() => editor.move(index, index - 1)}>↑</Button>
      <Button secondary disabled={editor.busy || index === n - 1} onPress={() => editor.move(index, index + 1)}>↓</Button>
      <Button secondary={mode !== 'text'} disabled={editor.busy} onPress={() => {setDraft({}); setMode(mode === 'text' ? 'view' : 'text');}}>Editar texto</Button>
      <Button secondary disabled={editor.busy || n <= 2} onPress={() => editor.remove(index)}>Excluir</Button>
      <Button secondary={mode !== 'photo'} disabled={editor.busy} onPress={() => setMode(mode === 'photo' ? 'view' : 'photo')}>Foto</Button>
      <Button secondary={mode !== 'doc'} disabled={editor.busy} onPress={() => setMode(mode === 'doc' ? 'view' : 'doc')}>Usar documento</Button>
    </View>
    {mode === 'doc' ? <>
      <TextInput accessibilityLabel={`O que fazer com o documento no slide ${slide.number}`} style={[styles.input, {minHeight: 80}]} multiline maxLength={300}
        placeholder="Ex.: resuma em tópicos; compare os dois planos; faça um gráfico das vendas" value={docInstruction} onChangeText={setDocInstruction}/>
      <VoiceInput compact label="🎤 Ditar" accessibilityLabel={`Ditar o pedido do documento do slide ${slide.number}`} hint="Ouvindo… diga o que fazer com o documento."
        onFinalText={t => setDocInstruction(c => append(c, t, 300))}/>
      <Text style={styles.text}>Tipo do slide</Text>
      <View style={styles.row}>
        <Button secondary={docKind !== undefined} disabled={editor.busy} onPress={() => setDocKind(undefined)}>automático</Button>
        {DOCUMENT_KINDS.map(k => <Button key={k} secondary={docKind !== k} disabled={editor.busy} onPress={() => setDocKind(k)}>{KIND_LABELS[k] ?? k}</Button>)}
      </View>
      <View style={styles.row}>
        <Button disabled={editor.busy} onPress={() => {editor.useDocument(index, docInstruction, docKind, false); setMode('view');}}>Substituir este slide</Button>
        <Button secondary disabled={editor.busy} onPress={() => {editor.useDocument(index, docInstruction, docKind, true); setMode('view');}}>Inserir depois</Button>
      </View>
      <Text style={styles.text}>{editor.sharedDocument ? `Usa o documento recebido: ${editor.sharedDocument}.` : 'Escolha um PDF, DOCX, TXT, MD ou CSV.'} No automático o tipo sai do pedido (sem pedido de tipo, fica o atual). Gráfico de tabela (CSV, tabela do documento) é montado sem IA; o resto lê o documento com o modelo.</Text>
    </> : null}
    {mode === 'photo' ? <>
      <View style={styles.row}>
        <Button disabled={editor.busy} onPress={() => {editor.ownPhoto(index, 'gallery'); setMode('view');}}>Da galeria</Button>
        <Button disabled={editor.busy} onPress={() => {editor.ownPhoto(index, 'camera'); setMode('view');}}>Tirar foto</Button>
      </View>
      <Text style={styles.text}>{kind === 'imagem' ? 'A foto do aparelho substitui a atual; o texto do slide fica.' : kind === 'capa' ? 'A foto entra na capa; o título e o subtítulo ficam.' : 'Este slide vira um slide de imagem: ficam o título e os itens que couberem ao lado da foto.'} A foto é reduzida e fica só no aparelho e no .pptx.</Text>
    </> : null}
    {mode === 'photo' && kind === 'imagem' ? <>
      <TextInput accessibilityLabel={`Busca da foto do slide ${slide.number}`} style={styles.input} maxLength={120}
        placeholder="O que a foto mostra, em inglês (ex.: solar panels roof)" value={photoQuery} onChangeText={setPhotoQuery}/>
      <View style={styles.row}>
        <Button secondary disabled={editor.busy || !photoQuery.trim()} onPress={() => {editor.changePhoto(index, photoQuery); setMode('view');}}>Buscar na internet</Button>
        <Button secondary disabled={editor.busy || !current.image_file} onPress={() => {editor.removePhoto(index); setMode('view');}}>Remover foto</Button>
      </View>
      <Text style={styles.text}>A busca traz foto livre do Openverse/NASA com crédito; precisa de internet.</Text>
    </> : null}
    {mode === 'text' ? <>
      {fields.map(f => <View key={f.path} style={{gap: 4}}>
        <Text style={styles.text}>{f.label}</Text>
        <TextInput accessibilityLabel={`${f.label} do slide ${slide.number}`} style={[styles.input, f.multiline && {minHeight: 80}]}
          multiline={f.multiline} value={draft[f.path] ?? f.value} onFocus={() => setFocused(f.path)} onChangeText={text => setDraft(d => ({...d, [f.path]: text}))}/>
      </View>)}
      <VoiceInput compact label="🎤 Ditar no campo" accessibilityLabel={`Ditar texto no campo selecionado do slide ${slide.number}`}
        hint={`Ouvindo… o texto entra em ${fields.find(f => f.path === focused)?.label ?? 'um campo: toque em um campo antes'}.`}
        onFinalText={t => { const f = fields.find(x => x.path === focused); if (f) setDraft(d => ({...d, [f.path]: append(d[f.path] ?? f.value, t, 2000)})); }}/>
      <Text style={styles.text}>Toque em um campo e depois em “Ditar no campo”: a fala é acrescentada ao fim do texto.</Text>
      <Button disabled={editor.busy || !Object.keys(draft).length} onPress={() => {editor.editTexts(index, draft); setMode('view');}}>Salvar texto</Button>
    </> : null}
  </View>;
}
/** Carrossel de versões do slide (etapa 6 da feira): deslize para os lados (ou use ‹ ›) para ver a prévia de cada
 * versão; "Usar esta versão" põe em uso a que está na tela, sem apagar as outras. Abre na versão em uso. */
function VersionCarousel({number, versions, current, dark, images, busy, onUse}: {number: number; versions: NonNullable<NonNullable<GenerationResult['slideVersions']>[number]>;
    current: Slide; dark: boolean; images: Record<string, string>; busy: boolean; onUse: (version: number) => void}) {
  const [width, setWidth] = useState(0), [shown, setShown] = useState(versions.current), total = versions.items.length;
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const go = (k: number) => { const to = Math.max(0, Math.min(total - 1, k)); setShown(to); scroll.current?.scrollTo({x: to * width, animated: true}); };
  return <View accessibilityLabel={`Versões do slide ${number}`} onLayout={e => setWidth(e.nativeEvent.layout.width)}>
    {width ? <ScrollView ref={scroll} horizontal pagingEnabled showsHorizontalScrollIndicator={false} contentOffset={{x: versions.current * width, y: 0}}
      onContentSizeChange={() => scroll.current?.scrollTo({x: shown * width, animated: false})}
      onMomentumScrollEnd={e => setShown(Math.max(0, Math.min(total - 1, Math.round(e.nativeEvent.contentOffset.x / width))))}>
      {versions.items.map((item, k) => <View key={k} style={{width}}>
        {/* A versão em uso mostra o slide como está agora (número e estilo atuais). */}
        <Thumbnail slide={k === versions.current ? current : {...item.preview, number}} dark={dark} images={images}/>
      </View>)}
    </ScrollView> : null}
    <View style={[styles.row, {alignItems: 'center', marginTop: 6}]}>
      <Button secondary disabled={shown === 0} onPress={() => go(shown - 1)}>‹</Button>
      <Text accessibilityLabel={`Versão do slide ${number}`} accessibilityLiveRegion="polite" style={styles.text}>{slideVersionLabel(shown, total)}{shown === versions.current ? ' · em uso' : ''}</Text>
      <Button secondary disabled={shown === total - 1} onPress={() => go(shown + 1)}>›</Button>
      <Button disabled={busy || shown === versions.current} onPress={() => onUse(shown)}>Usar esta versão</Button>
    </View>
  </View>;
}
/** Miniatura com o fundo do tema e as fotos do slide, como no .pptx (render.ts do núcleo). */
export function Thumbnail({slide, dark, images}: {slide: Slide; dark: boolean; images: Record<string, string>}) {
  const [width, setWidth] = useState(280), scale = width / 1280;
  return <View accessibilityLabel={`Miniatura do slide ${slide.number}`} onLayout={e => setWidth(e.nativeEvent.layout.width)}
    style={{width: '100%', aspectRatio: 16 / 9, backgroundColor: dark ? '#14233D' : '#F6F8FC', overflow: 'hidden', borderWidth: 1, borderColor: '#CBD5E1'}}>
    {[...slide.elements].sort((a, b) => a.z - b.z).map(e => {
      const box = {position: 'absolute' as const, left: e.x * scale, top: e.y * scale, width: e.width * scale, height: e.height * scale};
      if (e.type === 'text') return <Text key={e.id} style={[box, {fontSize: (e.font_size ?? 12) * 96 / 72 * scale,
        color: e.color ?? '#14233D', fontWeight: e.bold ? '700' : '400', textAlign: e.align, padding: 2 * scale}]}>{e.text}</Text>;
      if (e.type === 'image' && e.file && images[e.file]) {
        const bleed = /^s\d+_imagem_\d+$/.test(e.id) && e.x === 664 && e.y === 0;
        return <Image key={e.id} accessibilityLabel={`Foto do slide ${slide.number}`} source={{uri: images[e.file]}} resizeMode={bleed ? 'cover' : 'contain'} style={box}/>;
      }
      if (e.type === 'arrow') return <Text key={e.id} style={[box, {color: e.color ?? '#14233D', fontSize: e.height * scale, textAlign: 'center'}]}>↓</Text>;
      return <View key={e.id} style={[box, {backgroundColor: e.color ?? '#CBD5E1', borderRadius: e.type === 'ellipse' ? 999 : e.rounded ? 4 : 0}]}/>;
    })}
  </View>;
}
/** Slide novo de imagem com foto do aparelho; entra antes da conclusão (ou no fim, se não houver conclusão). */
function NewPhotoSlide({result, editor}: {result: GenerationResult; editor: SlideEditor}) {
  const [title, setTitle] = useState(''), slides = result.deck.slides, n = slides.length;
  const after = slides[n - 1]?.kind === 'conclusao' ? n - 2 : n - 1;
  const add = (origin: 'gallery' | 'camera') => {editor.newPhotoSlide(after, origin, title); setTitle('');};
  return <View style={styles.card}>
    <Text style={styles.label}>Novo slide com foto</Text>
    <TextInput accessibilityLabel="Título do novo slide com foto" style={styles.input} maxLength={60}
      placeholder="Título do slide (ex.: Nossa equipe no laboratório)" value={title} onChangeText={setTitle}/>
    <View style={styles.row}>
      <Button disabled={editor.busy || !title.trim()} onPress={() => add('gallery')}>Da galeria</Button>
      <Button disabled={editor.busy || !title.trim()} onPress={() => add('camera')}>Tirar foto</Button>
    </View>
    <Text style={styles.text}>O slide entra {after === n - 1 ? 'no fim' : 'antes da conclusão'}; depois use ↑ e ↓ para mudar de lugar.</Text>
  </View>;
}
export default function ResultScreen({result, file, onSave, onShare, onGoogleSlides, editor}: {result: GenerationResult; file: string; onSave: () => void; onShare: () => void; onGoogleSlides: () => void; editor: SlideEditor}) {
  return <>
    <Text style={styles.heading}>{result.deck.title}</Text>
    <Text style={styles.text}>{result.ir.slides.length} slides · {result.calls.length} chamadas · {(result.wall_ms / 1000).toFixed(1)} s</Text>
    {result.source.warning ? <Text style={styles.warning}>{result.source.warning}</Text> : null}
    {result.source.source ? <Text style={styles.text} selectable>Fonte: {result.source.source.title}{'\n'}{result.source.source.url}</Text> : null}
    {result.source.document ? <Text style={styles.text}>{result.source.document.type.toUpperCase()} · {result.source.document.pages === null ? 'Paginação não disponível' : `${result.source.document.pages} páginas`} · {result.source.document.characters} caracteres · {result.source.document.chunks_used}/{result.source.document.chunks_total} trechos · {result.source.document.facts_used} fatos</Text> : null}
    <Text style={styles.text}>Prévia geométrica simples. Edite slide a slide; o PowerPoint é refeito a cada mudança.</Text>
    <Text style={styles.label}>Estilo</Text>
    <View style={styles.row}>{THEMES.map(t => <Button key={t} secondary={(result.deck.theme ?? 'claro') !== t} disabled={editor.busy} onPress={() => editor.setTheme(t)}>{t}</Button>)}</View>
    {editor.sharedDocument ? <Text style={styles.warning}>Documento recebido: {editor.sharedDocument}. Usar neste slide? Abra “Usar documento” no slide desejado.</Text> : null}
    <View style={[styles.row, {alignItems: 'center'}]}>
      <Button secondary disabled={editor.busy || !editor.canUndo} onPress={editor.undo}>↶ Desfazer</Button>
      <Button secondary disabled={editor.busy || !editor.canRedo} onPress={editor.redoVersion}>↷ Refazer</Button>
      <Text style={styles.text}>{editor.version}</Text>
    </View>
    {result.ir.slides.map((slide, index) => <SlideCard key={`${slide.number}-${result.deck.slides[index]?.title}`} result={result} slide={slide} index={index} editor={editor}/>)}
    <NewPhotoSlide result={result} editor={editor}/>
    <Button onPress={onSave}>Salvar .pptx em uma pasta</Button>
    <Button secondary onPress={onShare}>Compartilhar .pptx</Button>
    <Button secondary onPress={onGoogleSlides}>Abrir no Google Slides</Button>
    <Text style={{fontSize: 12, color: '#475467'}}>Abre a lista de aplicativos do aparelho com o .pptx: escolha Google Apresentações (ou o Drive). Não pede login no SlideDSL.</Text>
    <Text style={{fontSize: 12, color: '#475467'}} selectable>Arquivo local: {file}</Text>
    {result.diagnostics.filter(d => d.severity === 'AVISO').map((d, i) => <Text key={i} style={styles.warning}>{d.code} · slide {d.slide ?? '—'}: {d.message}</Text>)}
  </>;
}
