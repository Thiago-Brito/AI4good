import {StatusBar} from 'expo-status-bar';
import {useEffect, useRef, useState} from 'react';
import {AppState, ScrollView, Text, View} from 'react-native';
import * as Device from 'expo-device';
import {ExpoSpeechRecognitionModule} from 'expo-speech-recognition';
import RequestScreen from './src/screens/RequestScreen';
import ModelScreen from './src/screens/ModelScreen';
import ResultScreen from './src/screens/ResultScreen';
import {Button, styles} from './src/ui';
import {models, suggestedModel, modelAllowed, modelLabel} from './src/models';
import {errorStatus, NO_STATUS, status, STATUS_COLORS, type Status, type StatusKind} from './src/pipeline/status';
import {ensureVerified, isDownloaded, isVerified, modelUri} from './src/storage/models';
import {ModelKeeper} from './src/pipeline/modelKeeper';
import {exportTestData, GOOGLE_SLIDES_HINT, PPTX_MIME, savePptx, shareFile, storePptx} from './src/storage/exports';
import {benchmark, loadModel, type LocalModel} from './src/llm/llamaRn';
import {benchmarkCall, generate, GenerationError, type GenerationResult, type Progress} from './src/pipeline/generate';
import {applySlideVersion, changePhoto, deleteSlide, editTexts, editWithDocument, insertPhotoSlide, lightVersion, moveSlide, NEEDS_MODEL, redoSlide, removePhoto, restoreVersion, setOwnPhoto, setTheme, withSlideVersions, type EditKind, type OwnPhoto} from './src/pipeline/edit';
import {newPresentationId, presentationMeta, type SavedMeta} from './src/pipeline/library';
import {deletePresentation, listPresentations, openPresentation, renamePresentation, savedPptx, savePresentation} from './src/storage/library';
import LibraryScreen from './src/screens/LibraryScreen';
import {noVersions, pushVersion, redoVersion, undoVersion, versionLabel, type Versions} from './src/pipeline/history';
import {pickPhoto, type PhotoOrigin} from './src/storage/photos';
import type {ImageSource} from './src/pipeline/images';

/** Busca e download de fotos livres (Openverse/NASA) pelo fetch do aparelho. */
const photoSource: ImageSource = {
  fetchJson: async (url, signal) => {
    const response = await fetch(url, {signal, headers: {'Accept': 'application/json'}});
    if (!response.ok) throw Error(`HTTP ${response.status}`);
    return response.json();
  },
  fetchBytes: async (url, signal) => {
    const response = await fetch(url, {signal});
    if (!response.ok) throw Error(`HTTP ${response.status}`);
    return new Uint8Array(await response.arrayBuffer());
  },
};
import type {SourceChoice, DocumentUsage} from './src/pipeline/sources';
import {deleteDocument, onIncomingDocument, pendingDocument, pickDocument, readDocument} from './src/storage/documents';
import {documentKind, documentMetadata, type DocumentFile, type DocumentText} from './src/pipeline/documents';
import type {CallRecord} from './src/pipeline/types';
import {testData} from './src/pipeline/testData';
import {bestVariant, estimateSeconds, fairModel, FAIR_MODELS, FAIR_SLIDES, formatDuration, runKey, VARIANTS, type BenchRow, type RunTime} from './src/pipeline/tuning';
import {readSettings, writeSettings} from './src/storage/settings';
import {deviceSnapshot} from './src/device';
import {prefixFiles} from './src/storage/sessions';
import {cleanKey, DEFAULT_OPENAI_MODEL, keyHint, OpenAIError, openAIModel, plausibleKey, testOpenAIKey, type Fetch} from './src/pipeline/openai';
import {deleteOpenAIKey, readOpenAIKey, saveOpenAIKey} from './src/storage/secrets';
import type {OpenAIPanel} from './src/screens/ModelScreen';
import type {TextModel} from './src/pipeline/types';
/** Rede do aparelho para a OpenAI (GPT com a chave do usuário). */
const netFetch: Fetch = (url, init) => fetch(url, init);
export default function App() {
  const [screen, setScreen] = useState<'request' | 'model' | 'progress' | 'result' | 'library'>('request');
  const [request, setRequest] = useState(''), [slides, setSlides] = useState(5);
  const [source, setSource] = useState<SourceChoice>({mode: 'none'});
  const [selected, setSelected] = useState(suggestedModel(Device.totalMemory)), [gpu, setGpu] = useState(false);
  // Escrita dos slides: SlideDSL Alto sob gramática com os limites do compilador (padrão desde 0.4.0, pela
  // bancada de 24/11: −69% de slides montados pelo compilador e −11% de tempo projetado) ou JSON Schema.
  const [grammarSlides, setGrammarSlides] = useState(true);
  const [photos, setPhotos] = useState(false);
  const [busy, setBusy] = useState(false), [shown, setShown] = useState<Status>(NO_STATUS);
  // Mensagem de estado com tipo: informação (neutra), sucesso (verde) ou erro (vermelho). Antes tudo saía em vermelho.
  const setMessage = (text: string, kind: StatusKind = 'info') => setShown(status(text, kind));
  const setError = (e: unknown) => setShown(errorStatus(e));
  // O modelo selecionado já está no aparelho? Aí o rótulo não diz mais "· importar .gguf". Conferido ao trocar de
  // modelo e ao mudar de tela (o download ou a importação acontecem na tela Modelo).
  const [onDevice, setOnDevice] = useState(false);
  useEffect(() => {
    let current = true;
    void isDownloaded(selected).then(ready => { if (current) setOnDevice(ready); }).catch(() => {});
    return () => { current = false; };
  }, [selected, screen]);
  const [progress, setProgress] = useState<Progress>({stage: '', total: slides});
  const [result, setResult] = useState<GenerationResult | null>(null), [file, setFile] = useState('');
  // Histórico de versões da apresentação aberta (etapa 6.3): até 30 estados, sem o .pptx (refeito ao voltar).
  const [versions, setVersions] = useState<Versions<GenerationResult>>(noVersions());
  // "Minhas apresentações" (etapa 6, item 3b): cada apresentação gerada fica salva no aparelho e é regravada a cada
  // edição, com as versões dos slides e o histórico. `savedMeta` é o resumo da que está aberta (null = não salva).
  const [library, setLibrary] = useState<SavedMeta[]>([]), savedMeta = useRef<SavedMeta | null>(null);
  const refreshLibrary = () => listPresentations().then(setLibrary).catch(() => {});
  useEffect(() => { void refreshLibrary(); }, []);
  /** Grava o estado atual na biblioteca. Falha de disco vira aviso; a apresentação aberta continua valendo. */
  async function persist(state: GenerationResult, history: Versions<GenerationResult>, pptxUri: string, model?: string) {
    try {
      const id = savedMeta.current?.id ?? newPresentationId();
      const meta = presentationMeta(id, state, history, model ?? savedMeta.current?.model ?? '', savedMeta.current ?? undefined);
      await savePresentation(meta, lightVersion(state), history, pptxUri);
      savedMeta.current = meta; void refreshLibrary();
    } catch (e) { setMessage(`Não foi possível salvar em Minhas apresentações: ${e instanceof Error ? e.message : String(e)}`, 'error'); }
  }
  const [data, setData] = useState<ReturnType<typeof testData> | null>(null);
  const [calls, setCalls] = useState(0);
  const active = useRef<AbortController | null>(null);
  // Modelo carregado entre a geração e as edições (etapa 3.1 da feira): liberado ao trocar de modelo, após 5 min sem
  // uso ou com o app mais de 1 min em segundo plano (galeria, câmera e compartilhar deixam o app em segundo plano por
  // alguns segundos; liberar na hora faria cada foto custar uma carga nova).
  const keeper = useRef(new ModelKeeper<LocalModel>((key, onProgress) => {
    const [id, device, variant] = key.split('|'), spec = models.find(m => m.id === id);
    if (!spec) throw Error('Modelo desconhecido.');
    return loadModel(modelUri(spec), device === 'gpu', onProgress, VARIANTS.find(v => v.id === variant)?.tuning,
      {files: prefixFiles, model: `${spec.id}-${spec.bytes}`});
  })).current;
  // Modo feira (etapa 3.5): modelo mais leve e até 5 slides. O ajuste do teste de velocidade é uma chave à parte,
  // desligada por padrão: no emulador (08/12/2026) o teste curto não previu o tempo de uma geração inteira.
  const [fair, setFairState] = useState(false), [tuned, setTunedState] = useState(false);
  const [bench, setBench] = useState<{model: string; rows: BenchRow[]; at: string} | null>(null);
  const benchRef = useRef(bench);
  benchRef.current = bench;
  // Tempo real da última geração por modelo e ajuste: a estimativa mostrada sai daqui.
  const [runs, setRuns] = useState<Record<string, RunTime>>({});
  const runsRef = useRef(runs);
  runsRef.current = runs;
  const fairRef = useRef(false), tunedRef = useRef(false);
  // GPT com a chave do usuário (etapa 6.4): quando ligado e com chave, a geração e as edições usam a OpenAI em vez
  // do modelo local. A chave vem do armazenamento seguro e só existe na memória do app; settings.json guarda só a
  // chave ligado/desligado e o nome do modelo.
  const [gpt, setGptState] = useState({enabled: false, model: DEFAULT_OPENAI_MODEL}), [gptKey, setGptKey] = useState('');
  const gptRef = useRef(gpt);
  // A última falha foi da OpenAI (chave, internet, cota): a tela oferece voltar ao modelo local.
  const [gptFailed, setGptFailed] = useState(false);
  const useGpt = gpt.enabled && !!gptKey, gptModel = gpt.model.trim() || DEFAULT_OPENAI_MODEL;
  const remote = (): TextModel => openAIModel({apiKey: gptKey, model: gptModel, fetch: netFetch});
  const saveSettings = () => writeSettings({gpt: gptRef.current, fair: fairRef.current, tuned: tunedRef.current, bench: benchRef.current ?? undefined, runs: runsRef.current}).catch(() => {});
  useEffect(() => {
    void readOpenAIKey().then(setGptKey);
    void readSettings().then(saved => {
      if (saved.gpt) { gptRef.current = {enabled: !!saved.gpt.enabled, model: saved.gpt.model || DEFAULT_OPENAI_MODEL}; setGptState(gptRef.current); }
      if (saved.bench) { benchRef.current = saved.bench; setBench(saved.bench); }
      if (saved.runs) { runsRef.current = saved.runs; setRuns(saved.runs); }
      if (saved.tuned) { tunedRef.current = true; setTunedState(true); }
      if (saved.fair) void setFair(true);
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const measured = bench && bench.model === selected.id ? bench.rows : null;
  const best = measured ? bestVariant(measured) : {id: 'padrao', gain: 0};
  const variant = tuned ? best.id : 'padrao';
  const setTuned = (on: boolean) => { tunedRef.current = on; setTunedState(on); void saveSettings(); };
  const estimated = estimateSeconds(runs[runKey(selected.id, variant)], slides);
  const estimate = estimated === null ? null : formatDuration(estimated);
  const modelKey = `${selected.id}|${gpu ? 'gpu' : 'cpu'}|${variant}`;
  const updateGpt = (next: {enabled: boolean; model: string}) => { gptRef.current = next; setGptState(next); setGptFailed(false); void saveSettings(); };
  const backToLocal = () => { updateGpt({...gptRef.current, enabled: false}); setMessage(`Modelo local em uso: ${modelLabel(selected, onDevice)}.`); };
  const openai: OpenAIPanel = {enabled: useGpt, model: gpt.model, keyHint: keyHint(gptKey),
    setEnabled: on => updateGpt({...gptRef.current, enabled: on}), setModel: model => updateGpt({...gptRef.current, model}),
    saveKey: async key => {
      if (!plausibleKey(key)) throw Error('Isso não parece uma chave da OpenAI (ela começa com “sk-”). Nada foi salvo.');
      await saveOpenAIKey(key); setGptKey(cleanKey(key)); setGptFailed(false);
      return 'Chave salva neste aparelho. Toque em “Testar chave” para conferir.';
    },
    removeKey: async () => { await deleteOpenAIKey(); setGptKey(''); updateGpt({...gptRef.current, enabled: false}); return 'Chave apagada deste aparelho.'; },
    test: () => testOpenAIKey({apiKey: gptKey, model: gptModel, fetch: netFetch})};
  /** Uma apresentação pode ser editada por um motor diferente do que a gerou: o GPT escreve em JSON (esquema
   * estrito) e o modelo LoRA só conhece a gramática. O modo original volta depois da edição. */
  const forEngine = (r: GenerationResult): GenerationResult => useGpt ? {...r, slideMode: 'json', literalDetails: false, fast: false}
    : selected.grammarOnly && r.slideMode === 'json' ? {...r, slideMode: 'gramatica_limites'} : r;
  const keepEngine = (original: GenerationResult, edited: GenerationResult): GenerationResult =>
    ({...edited, slideMode: original.slideMode, literalDetails: original.literalDetails, fast: original.fast});
  async function setFair(on: boolean) {
    if (on) {
      const ready = Object.fromEntries(await Promise.all(FAIR_MODELS.map(async id => [id, await isDownloaded(models.find(m => m.id === id)!)])));
      const id = fairModel(ready);
      if (!id) { setMessage('Modo feira: baixe o Qwen3 0.6B ou importe o Qwen3 0.6B SlideDSL (LoRA) antes.', 'error'); return; }
      setSelected(models.find(m => m.id === id)!); setSlides(n => Math.min(n, FAIR_SLIDES)); setGrammarSlides(true);
    }
    setFairState(on); fairRef.current = on;
    void saveSettings();
  }
  /** Teste de velocidade do modelo selecionado: libera o modelo carregado, mede cada ajuste e guarda o resultado. */
  async function runBenchmark() {
    if (busy) return;
    setBusy(true);
    try {
      if (!await isDownloaded(selected)) throw Error('Baixe ou importe o modelo selecionado antes de medir.');
      await ensureVerified(selected, () => setMessage('Conferindo SHA-256 do modelo'));
      await keeper.release();
      const rows = await benchmark(modelUri(selected), benchmarkCall(), stage => setMessage(stage));
      const next = {model: selected.id, rows, at: new Date().toISOString()};
      benchRef.current = next; setBench(next); await saveSettings();
      const winner = bestVariant(rows);
      setMessage(winner.id === 'padrao' ? 'Teste concluído: nenhum ajuste ganhou do padrão por 5% ou mais; o padrão fica.'
        : `Teste concluído: “${VARIANTS.find(v => v.id === winner.id)?.label}” foi ${Math.round(winner.gain * 100)}% mais rápido no teste. Para usar, ligue “Usar o ajuste do teste” e compare o tempo de uma geração.`, 'success');
    } catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  const loadStats = useRef({ms: 0, reused: false});
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null, left = 0;
    const subscription = AppState.addEventListener('change', state => {
      if (timer) { clearTimeout(timer); timer = null; }
      if (state === 'background') { left = Date.now(); timer = setTimeout(() => void keeper.releaseSoon().catch(() => {}), 60_000); }
      else if (state === 'active' && left && Date.now() - left > 60_000) void keeper.releaseSoon().catch(() => {});
      if (state === 'active') left = 0;
    });
    return () => { if (timer) clearTimeout(timer); subscription.remove(); void keeper.release().catch(() => {}); };
  }, [keeper]);
  // Trocar de modelo (ou de GPU) libera o anterior; na tela de pedido, o modelo já baixado e conferido é carregado
  // enquanto o usuário escreve (etapa 3.2).
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      if (keeper.loadedKey && keeper.loadedKey !== modelKey) await keeper.releaseSoon().catch(() => {});
      if (cancelled || useGpt || screen !== 'request' || busy || !modelAllowed(selected, Device.totalMemory)) return;
      if (await isVerified(selected) && !cancelled) keeper.preload(modelKey);
    })();
    return () => { cancelled = true; };
  }, [keeper, modelKey, screen, busy, selected, useGpt]);
  const queuedDocument = useRef<DocumentFile | null>(null);
  const [documentInfo, setDocumentInfo] = useState<DocumentUsage | null>(null);
  // Documento compartilhado por outro app com a tela de resultado aberta: espera o usuário escolher o slide.
  const [sharedDocument, setSharedDocument] = useState<DocumentFile | null>(null);
  const onResult = useRef(false);
  onResult.current = screen === 'result' && !!result;
  function acceptDocument(document: DocumentFile) {
    setSource({mode: 'document', document}); setDocumentInfo(null); setScreen('request');
    setMessage(`Documento selecionado: ${document.name}`);
  }
  useEffect(() => {
    let mounted = true;
    async function receive() {
      try {
        const document = await pendingDocument();
        if (!document) return;
        if (!mounted) {await deleteDocument(document); return;}
        if (active.current) {
          if (queuedDocument.current) await deleteDocument(queuedDocument.current);
          queuedDocument.current = document;
          setMessage(`Documento recebido: ${document.name}. Será selecionado ao encerrar a geração atual.`);
        } else if (onResult.current) {
          setSharedDocument(previous => { if (previous) void deleteDocument(previous).catch(() => {}); return document; });
          setMessage(`Documento recebido: ${document.name}. Usar neste slide? Abra “Usar documento” no slide desejado, ou vá em Pedido para criar outra apresentação com ele.`);
        } else acceptDocument(document);
      } catch (e) {if (mounted) setError(e);}
    }
    const subscription = onIncomingDocument(() => void receive());
    void receive();
    return () => {mounted = false; subscription.remove();};
  }, []);
  const documentUri = source.mode === 'document' ? source.document.uri : null;
  useEffect(() => {
    return () => {if (documentUri) void deleteDocument({uri: documentUri, name: '', mime: '', bytes: 0}).catch(() => {});};
  }, [documentUri]);
  async function act(action: () => Promise<unknown>) {
    try {await action();} catch (e) {setError(e);}
  }
  async function run() {
    if (active.current) return;
    const abort = new AbortController(); active.current = abort;
    setBusy(true); setMessage(''); setResult(null); setVersions(noVersions()); setFile(''); setData(null); setCalls(0); setDocumentInfo(null); setScreen('progress');
    setProgress({stage: 'Preparando modelo', total: slides});
    const started = Date.now();
    let records: CallRecord[] = [], status = 'failed', diagnostics: unknown = [], error = '';
    let snapshot: unknown = null;
    let documentData: unknown = source.mode === 'document' ? {name: source.document.name, type: documentKind(source.document.name, source.document.mime), bytes: source.document.bytes, mime: source.document.mime} : undefined;
    try {
      ExpoSpeechRecognitionModule.abort();
      snapshot = await deviceSnapshot();
      if (!useGpt) {
        if (!modelAllowed(selected, Device.totalMemory)) throw Error('O modelo 4B exige pelo menos 12 GB de RAM.');
        if (!await isDownloaded(selected)) throw Error('Baixe o modelo na tela Modelo antes de gerar.');
      }
      let document: DocumentText | undefined;
      if (source.mode === 'document') {
        setProgress({stage: 'Lendo documento', total: slides});
        document = await readDocument(source.document, abort.signal);
        const info = {...documentMetadata(document), chunks_used: 0, facts_used: 0, passages: [], max_extract_calls: 6, sections: []};
        documentData = info; setDocumentInfo(info);
      }
      // O GPT escreve em JSON com o esquema estrito de cada slide; o modelo local, em SlideDSL Alto sob gramática
      // (o LoRA só conhece o modo gramática).
      const grammar = !useGpt && (grammarSlides || !!selected.grammarOnly);
      const produce = (llm: TextModel) => generate({request, slides, source, model: llm, signal: abort.signal,
        slideMode: grammar ? 'gramatica_limites' : 'json',
        // Bancada de 24/11 (RESULTADOS_T6.md): frases numeradas reduzem a leitura do documento em 56%.
        extractMode: grammar ? 'frases' : 'json',
        // Modelos pequenos (0.6B, 1.7B; arquivo < 2 GB): detalhes = frases dos fatos (bancada de 26/11, docs/CELULAR_DOCUMENTO_26NOV.md).
        literalDetails: grammar && selected.bytes < 2e9,
        // Modo feira: reparo só com erro e notas curtas (medido no PC em 08/12/2026; docs/RESULTADOS_FEIRA.md).
        fast: !useGpt && fairRef.current,
        readDocument: async (file, signal) => document ?? readDocument(file, signal),
        onDocument: info => {documentData = info; setDocumentInfo(info);},
        images: photos ? photoSource : undefined,
        onProgress: setProgress, onCalls: c => {records = c; setCalls(c.length);},
        fetchJson: async (url, signal) => {
          const response = await fetch(url, {signal, headers: {'Accept': 'application/json'}});
          if (!response.ok) throw Error(`Wikipedia: HTTP ${response.status}.`);
          return response.json();
        }});
      let generated: GenerationResult;
      if (useGpt) {
        setProgress({stage: `Enviando o pedido ao GPT (${gptModel})`, total: slides});
        loadStats.current = {ms: 0, reused: false};
        generated = await produce(remote());
      } else {
        await ensureVerified(selected, () => setProgress({stage: 'Conferindo SHA-256 do modelo (só na primeira vez)', total: slides}));
        if (abort.signal.aborted) throw Error('Operação cancelada.');
        setProgress({stage: 'Carregando modelo', total: slides});
        const loadStart = Date.now(), loadsBefore = keeper.loads;
        generated = await keeper.use(modelKey, llm => {
          loadStats.current = {ms: Date.now() - loadStart, reused: keeper.loads === loadsBefore};
          return produce(llm);
        }, n => setProgress({stage: `Carregando modelo · ${Math.round(n)}%`, total: slides}));
      }
      if (abort.signal.aborted) throw Error('Operação cancelada.');
      const uri = await storePptx(generated.pptx);
      setResult(generated); setFile(uri); diagnostics = generated.diagnostics; status = 'success'; setScreen('result');
      savedMeta.current = null;
      await persist(generated, noVersions(), uri, useGpt ? `GPT (OpenAI) · ${gptModel}` : modelLabel(selected, true));
      // O tempo de uma geração pelo GPT não serve de estimativa para o modelo local.
      const next = useGpt ? runsRef.current : {...runsRef.current, [runKey(selected.id, variant)]: {slides: generated.deck.slides.length,
        seconds: Math.round((Date.now() - started) / 1000), calls: generated.calls.length, at: new Date().toISOString()}};
      runsRef.current = next; setRuns(next); void saveSettings();
    } catch (e) {
      status = abort.signal.aborted ? 'cancelled' : 'failed';
      error = e instanceof Error ? e.message : String(e);
      if (e instanceof GenerationError) diagnostics = e.diagnostics;
      if (e instanceof OpenAIError) setGptFailed(true);
      setMessage(error, 'error'); setScreen('request');
    } finally {
      const end = await deviceSnapshot();
      setData(testData({calls: records, device_start: snapshot, device_end: end,
        // Com o GPT, só o provedor e o nome do modelo: a chave nunca entra nos dados do teste.
        model: useGpt ? {id: 'openai', label: `GPT (OpenAI) · ${gptModel}`, provider: 'openai', model: gptModel}
          : {...selected, quantization: 'Q4_K_M', n_ctx: 4096, gpu, load_ms: loadStats.current.ms, already_loaded: loadStats.current.reused}, status,
        wall_ms: Date.now() - started, slides, diagnostics, error: error || undefined, source_mode: source.mode, document: documentData,
        slide_mode: !useGpt && (grammarSlides || selected.grammarOnly) ? 'gramatica_limites' : 'json', extract_mode: !useGpt && (grammarSlides || selected.grammarOnly) ? 'frases' : 'json'}));
      active.current = null; setBusy(false);
      if (queuedDocument.current) {const document = queuedDocument.current; queuedDocument.current = null; acceptDocument(document);}
    }
  }
  /** Aplica uma edição: recompila (em edit.ts), grava o novo .pptx e empilha a versão atual no histórico (o ramo
   * desfeito, se houver, é descartado).
   * `change` devolve null quando o usuário desiste (ex.: fecha a galeria sem escolher): nada muda. */
  async function applyEdit(change: (current: GenerationResult) => Promise<GenerationResult | null>, done: string, tracked = true) {
    if (!result || busy) return;
    setBusy(true); setMessage('');
    try {
      const started = Date.now(), changed = await change(result);
      if (!changed) return;
      // Versões por slide: o slide que mudou ganha uma versão (a anterior fica no carrossel). `tracked` falso =
      // a própria edição já acertou a lista (escolha de uma versão do carrossel).
      const next = tracked ? withSlideVersions(result, changed) : changed;
      // Chamadas à IA desta edição entram nos dados do teste exportados.
      const added = next.calls.slice(result.calls.length);
      if (added.length) setData(d => d ? {...d, edits: [...(d.edits ?? []), {done, wall_ms: Date.now() - started, calls: added}]} : d);
      const uri = await storePptx(next.pptx);
      const history = pushVersion(versions, lightVersion(result));
      setVersions(history); setResult(next); setFile(uri); setMessage(done, 'success');
      if (savedMeta.current) await persist(next, history, uri);
    } catch (e) {
      if (e instanceof OpenAIError) setGptFailed(true);
      setError(e);
    }
    finally {setBusy(false);}
  }
  /** Refazer com IA: usa o modelo que ficou carregado da geração (ou o carrega, se já foi liberado).
   * Com `photo` (foto anexada ao pedido), a foto entra no slide refeito. */
  async function redo(index: number, instruction: string, photo?: OwnPhoto) {
    await applyEdit(async current => {
      const options = {onProgress: (stage: string) => setMessage(stage), photo};
      // Com o GPT ligado, a edição também vai para a OpenAI (sem carregar o modelo local).
      if (useGpt) { setMessage(`Enviando o slide ${index + 1} ao GPT`); return keepEngine(current, await redoSlide(forEngine(current), index, instruction, remote(), options)); }
      if (!await isDownloaded(selected)) throw Error('Baixe o modelo na tela Modelo antes de refazer.');
      await ensureVerified(selected, () => setMessage('Conferindo SHA-256 do modelo'));
      if (keeper.loadedKey !== modelKey) setMessage(`Carregando modelo para refazer o slide ${index + 1}`);
      return keepEngine(current, await keeper.use(modelKey, llm => redoSlide(forEngine(current), index, instruction, llm, options)));
    }, photo ? `Slide ${index + 1} refeito, com a foto.` : `Slide ${index + 1} refeito.`);
  }
  /** Documento na edição: gráfico de tabela sai sem IA (e sem carregar o modelo); o resto usa o modelo carregado. */
  async function useDocument(index: number, instruction: string, kind: EditKind | undefined, insert: boolean) {
    await applyEdit(async current => {
      const file = sharedDocument ?? await pickDocument();
      if (!file) return null;
      try {
        setMessage(`Lendo ${file.name}`);
        const document = await readDocument(file);
        const options = {insert, kind, onProgress: (stage: string) => setMessage(stage)};
        try { return await editWithDocument(current, index, document, instruction, options); }
        catch (e) { if (!(e instanceof Error) || e.message !== NEEDS_MODEL) throw e; }
        if (useGpt) return keepEngine(current, await editWithDocument(forEngine(current), index, document, instruction, {...options, model: remote()}));
        if (!await isDownloaded(selected)) throw Error(NEEDS_MODEL);
        await ensureVerified(selected, () => setMessage('Conferindo SHA-256 do modelo'));
        if (keeper.loadedKey !== modelKey) setMessage('Carregando modelo para ler o documento');
        return keepEngine(current, await keeper.use(modelKey, llm => editWithDocument(forEngine(current), index, document, instruction, {...options, model: llm})));
      } finally {
        await deleteDocument(file).catch(() => {});
        if (file === sharedDocument) setSharedDocument(null);
      }
    }, insert ? `Slide ${index + 2} criado com o documento.` : `Slide ${index + 1} refeito com o documento.`);
  }
  /** Desfazer (back) ou refazer: troca o estado atual por um do histórico e gera o .pptx dele de novo. */
  async function stepVersion(back: boolean) {
    if (!result || busy) return;
    const moved = back ? undoVersion(versions, lightVersion(result)) : redoVersion(versions, lightVersion(result));
    if (!moved) return;
    setBusy(true); setMessage('');
    try {
      const restored = await restoreVersion(moved.state), uri = await storePptx(restored.pptx);
      setVersions(moved.versions); setResult(restored); setFile(uri); setMessage(back ? 'Edição desfeita.' : 'Edição refeita.', 'success');
      if (savedMeta.current) await persist(restored, moved.versions, uri);
    } catch (e) {setError(e);}
    finally {setBusy(false);}
  }
  /** Ações da aba "Minhas apresentações". Abrir refaz o .pptx do estado salvo e volta com o carrossel e o Desfazer. */
  const libraryAct = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setMessage('');
    try { await action(); } catch (e) { setError(e); }
    finally { setBusy(false); }
  };
  const libraryActions = {busy, currentId: result ? savedMeta.current?.id ?? null : null,
    open: (id: string) => void libraryAct(async () => {
      const saved = await openPresentation(id), restored = await restoreVersion(saved.result), uri = await storePptx(restored.pptx);
      savedMeta.current = saved.meta;
      setResult(restored); setVersions(saved.versions); setFile(uri); setData(null); setScreen('result');
      setMessage(`“${saved.meta.title}” aberta. As versões e o histórico continuam de onde pararam.`, 'success');
    }),
    share: (id: string) => void libraryAct(() => shareFile(savedPptx(id), PPTX_MIME)),
    rename: (meta: SavedMeta, name: string) => void libraryAct(async () => {
      const next = await renamePresentation(meta, name);
      if (savedMeta.current?.id === meta.id) savedMeta.current = {...savedMeta.current, title: next.title};
      await refreshLibrary();
    }),
    remove: (id: string) => void libraryAct(async () => {
      await deletePresentation(id);
      // A que está aberta continua na tela, mas deixa de ser salva.
      if (savedMeta.current?.id === id) savedMeta.current = null;
      await refreshLibrary(); setMessage('Apresentação apagada.', 'success');
    })};
  const editor = {busy, canUndo: versions.past.length > 0, canRedo: versions.future.length > 0, version: versionLabel(versions),
    sharedDocument: sharedDocument?.name ?? null,
    useDocument: (index: number, instruction: string, kind: EditKind | undefined, insert: boolean) => void useDocument(index, instruction, kind, insert),
    undo: () => void stepVersion(true), redoVersion: () => void stepVersion(false),
    applySlideVersion: (index: number, version: number) => void applyEdit(r => applySlideVersion(r, index, version), `Slide ${index + 1}: versão ${version + 1} em uso.`, false),
    move: (from: number, to: number) => void applyEdit(r => moveSlide(r, from, to), `Slide ${from + 1} movido para a posição ${to + 1}.`),
    remove: (index: number) => void applyEdit(r => deleteSlide(r, index), `Slide ${index + 1} excluído.`),
    editTexts: (index: number, changes: Record<string, string>) => void applyEdit(r => editTexts(r, index, changes), `Texto do slide ${index + 1} salvo.`),
    redo: (index: number, instruction: string, photo?: OwnPhoto) => void redo(index, instruction, photo),
    pickPhoto: async (origin: PhotoOrigin) => {
      try { return await pickPhoto(origin); } catch (e) { setError(e); return null; }
    },
    putPhoto: (index: number, photo: OwnPhoto) => void applyEdit(r => setOwnPhoto(r, index, photo), `Foto colocada no slide ${index + 1}.`),
    setTheme: (theme: Parameters<typeof setTheme>[1]) => void applyEdit(r => setTheme(r, theme), `Estilo ${theme} aplicado.`),
    ownPhoto: (index: number, origin: PhotoOrigin) => void applyEdit(async r => {
      const photo = await pickPhoto(origin);
      return photo ? setOwnPhoto(r, index, photo) : null;
    }, `Foto colocada no slide ${index + 1}.`),
    newPhotoSlide: (after: number, origin: PhotoOrigin, title: string) => void applyEdit(async r => {
      const photo = await pickPhoto(origin);
      return photo ? insertPhotoSlide(r, after, photo, title) : null;
    }, `Slide ${after + 2} criado com a foto.`),
    removePhoto: (index: number) => void applyEdit(r => removePhoto(r, index), `Foto do slide ${index + 1} removida.`),
    changePhoto: (index: number, query: string) => void applyEdit(r => changePhoto(r, index, query, photoSource), `Foto do slide ${index + 1} trocada.`)};
  return <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
    <Text style={styles.title}>SlideDSL</Text>
    <Text style={styles.text}>Apresentações editáveis geradas no próprio celular.</Text>
    <View style={styles.row}>
      <Button secondary={screen !== 'request'} disabled={busy} onPress={() => setScreen('request')}>Pedido</Button>
      <Button secondary={screen !== 'model'} disabled={busy} onPress={() => setScreen('model')}>Modelo</Button>
      {result ? <Button secondary={screen !== 'result'} disabled={busy} onPress={() => setScreen('result')}>Resultado</Button> : null}
      <Button secondary={screen !== 'library'} disabled={busy} onPress={() => {void refreshLibrary(); setScreen('library');}}>Minhas apresentações</Button>
    </View>
    {shown.text ? <Text accessibilityLiveRegion="polite" style={[styles.status, {color: STATUS_COLORS[shown.kind]}]}>{shown.text}</Text> : null}
    {gptFailed && useGpt ? <Button secondary disabled={busy} onPress={backToLocal}>Voltar ao modelo local</Button> : null}
    {screen === 'request' ? <><Text style={styles.text}>Selecionado: {useGpt ? `GPT (OpenAI) · ${gptModel}` : modelLabel(selected, onDevice)}{fair && !useGpt ? ` · modo feira${estimate ? ` · estimativa para ${slides} slides: ${estimate}` : ''}` : ''}</Text><RequestScreen request={request} setRequest={setRequest} slides={slides} setSlides={setSlides} source={source} setSource={setSource} onGenerate={() => void run()}/></> : null}
    {screen === 'model' ? <ModelScreen openai={openai} tuned={tuned} setTuned={setTuned} runDefault={runs[runKey(selected.id, 'padrao')]} runTuned={best.id === 'padrao' ? undefined : runs[runKey(selected.id, best.id)]}
      fair={fair} setFair={on => void setFair(on)} bench={measured} benchAt={bench?.model === selected.id ? bench.at : null}
      best={best} estimate={estimate} slides={slides} locked={busy} onBenchmark={() => void runBenchmark()} selected={selected} onSelect={setSelected} gpu={gpu} setGpu={setGpu} grammarSlides={grammarSlides} setGrammarSlides={setGrammarSlides} photos={photos} setPhotos={setPhotos}/> : null}
    {screen === 'progress' ? <>
      {/* Sem indicador animado: no emulador (08/12/2026) a animação contínua disputava CPU com o modelo durante toda a geração. */}
      <Text accessibilityLiveRegion="polite" style={styles.heading}>⏳ {progress.stage}</Text>
      {documentInfo ? <Text style={styles.text}>{documentInfo.name} · {documentInfo.type.toUpperCase()} · {documentInfo.pages === null ? 'sem paginação' : `${documentInfo.pages} páginas`} · {documentInfo.characters} caracteres · {documentInfo.chunks_used}/{documentInfo.chunks_total} trechos · {documentInfo.facts_used} fatos</Text> : null}
      <Text style={styles.text}>{progress.slide ? `Slide ${progress.slide}/${progress.total} · ` : ''}{calls} chamadas realizadas</Text>
      <Button secondary onPress={() => {active.current?.abort(); setProgress(p => ({...p, stage: 'Cancelando; aguardando liberação do modelo'}));}}>Cancelar</Button>
    </> : null}
    {screen === 'result' && result ? <ResultScreen result={result} file={file} editor={editor} onShare={() => void act(() => shareFile(file, PPTX_MIME))}
      // Sem login do Google no app: o .pptx vai pela folha de compartilhamento do sistema (Android e iOS).
      onGoogleSlides={() => void act(async () => {setMessage(GOOGLE_SLIDES_HINT); await shareFile(file, PPTX_MIME, 'Abrir no Google Slides');})}
      onSave={() => void act(async () => {if (await savePptx(file)) setMessage('PowerPoint salvo na pasta escolhida.', 'success');})}/> : null}
    {screen === 'library' ? <LibraryScreen items={library} actions={libraryActions}/> : null}
    {data ? <Button secondary disabled={busy} onPress={() => void act(() => exportTestData(data))}>Exportar dados do teste</Button> : null}
    <StatusBar style="dark"/>
  </ScrollView>;
}
