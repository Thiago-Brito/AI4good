import {useEffect, useRef, useState} from 'react';
import {Switch, Text, TextInput, View} from 'react-native';
import * as Device from 'expo-device';
import * as DocumentPicker from 'expo-document-picker';
import {models, modelAllowed, modelLabel, suggestedModel, type ModelSpec} from '../models';
import {errorStatus, NO_STATUS, status, STATUS_COLORS, type Status, type StatusKind} from '../pipeline/status';
import {deleteModel, importModel, isDownloaded, ModelDownload} from '../storage/models';
import {clearPrefixes} from '../storage/sessions';
import {DEFAULT_OPENAI_MODEL} from '../pipeline/openai';
import {callSeconds, FAIR_SLIDES, formatDuration, VARIANTS, type BenchRow, type RunTime} from '../pipeline/tuning';
import {Button, styles} from '../ui';
/** GPT com a chave do usuário (etapa 6.4): o que a tela Modelo mostra e pede ao App. A chave em si nunca chega aqui
 * depois de salva: só os 4 últimos caracteres (`keyHint`). */
export interface OpenAIPanel {
  enabled: boolean; model: string; keyHint: string;
  setEnabled: (on: boolean) => void; setModel: (model: string) => void;
  /** Salva a chave colada no armazenamento seguro; devolve a mensagem para a tela. */
  saveKey: (key: string) => Promise<string>; removeKey: () => Promise<string>;
  /** "Testar chave": consulta o modelo na conta, sem gerar texto. */
  test: () => Promise<{ok: boolean; message: string}>;
}
function OpenAICard({openai, locked}: {openai: OpenAIPanel; locked: boolean}) {
  const [draft, setDraft] = useState(''), [note, setNote] = useState<Status>(NO_STATUS), [working, setWorking] = useState(false);
  // O resultado da ação aparece em verde; a falha, em vermelho (antes os dois saíam no mesmo aviso amarelo).
  const run = async (action: () => Promise<string | Status>) => {
    setWorking(true); setNote(NO_STATUS);
    try { const done = await action(); setNote(typeof done === 'string' ? status(done, 'success') : done); } catch (e) { setNote(errorStatus(e)); } finally { setWorking(false); }
  };
  return <View style={styles.card}>
    <Text style={styles.label}>GPT com a sua chave (OpenAI)</Text>
    <View style={styles.row}><Switch accessibilityLabel="Usar o GPT (OpenAI) em vez do modelo local" value={openai.enabled} onValueChange={openai.setEnabled} disabled={locked || working || !openai.keyHint}/>
      <Text style={[styles.text, {flex: 1}]}>Usar o GPT (OpenAI) em vez do modelo local{openai.keyHint ? '' : ' (salve uma chave antes)'}</Text></View>
    <Text style={styles.text}>{openai.keyHint ? `Chave salva neste aparelho: ${openai.keyHint}` : 'Nenhuma chave salva.'}</Text>
    <TextInput accessibilityLabel="Chave da OpenAI" style={styles.input} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="off" importantForAutofill="no"
      placeholder="Cole aqui a chave da OpenAI (sk-…)" value={draft} onChangeText={setDraft} editable={!locked && !working}/>
    <View style={styles.row}>
      <Button disabled={locked || working || !draft.trim()} onPress={() => void run(async () => { const message = await openai.saveKey(draft); setDraft(''); return message; })}>Salvar chave</Button>
      <Button secondary disabled={locked || working || !openai.keyHint} onPress={() => void run(openai.removeKey)}>Apagar chave</Button>
    </View>
    <Text style={styles.text}>Modelo do GPT</Text>
    <TextInput accessibilityLabel="Modelo do GPT" style={styles.input} autoCapitalize="none" autoCorrect={false} maxLength={80}
      placeholder={DEFAULT_OPENAI_MODEL} value={openai.model} onChangeText={openai.setModel} editable={!locked && !working}/>
    <Button secondary disabled={locked || working || !openai.keyHint} onPress={() => void run(async () => { const tested = await openai.test(); return status(tested.message, tested.ok ? 'success' : 'error'); })}>Testar chave</Button>
    {note.text ? <Text accessibilityLiveRegion="polite" style={[styles.status, {color: STATUS_COLORS[note.kind]}]}>{note.text}</Text> : null}
    <Text style={styles.text}>A chave fica só neste aparelho, no armazenamento seguro do sistema, e não entra nos dados de teste. Com o GPT ligado, a geração e as edições com IA usam a OpenAI: o pedido, os fatos e os trechos do documento são enviados a ela, precisa de internet e consome créditos da sua conta. Sem internet ou com a chave recusada, o app avisa e oferece voltar ao modelo local.</Text>
  </View>;
}
export default function ModelScreen({openai, selected, onSelect, gpu, setGpu, grammarSlides, setGrammarSlides, photos, setPhotos, tuned, setTuned, runDefault, runTuned, fair, setFair, bench, benchAt, best, estimate, slides, locked, onBenchmark}: {
  openai: OpenAIPanel;
  /** Modo feira e teste de velocidade deste aparelho (plano da feira, etapa 3). */
  tuned: boolean; setTuned: (v: boolean) => void; runDefault?: RunTime; runTuned?: RunTime;
  fair: boolean; setFair: (v: boolean) => void; bench: BenchRow[] | null; benchAt: string | null; best: {id: string; gain: number};
  estimate: string | null; slides: number; locked: boolean; onBenchmark: () => void; selected: ModelSpec; onSelect: (m: ModelSpec) => void; gpu: boolean; setGpu: (v: boolean) => void; grammarSlides: boolean; setGrammarSlides: (v: boolean) => void; photos: boolean; setPhotos: (v: boolean) => void}) {
  const [wifi, setWifi] = useState(true), [busy, setBusy] = useState(false);
  const [ready, setReady] = useState<Record<string, boolean>>({}), [shown, setShown] = useState<Status>(NO_STATUS);
  const setMessage = (text: string, kind: StatusKind = 'info') => setShown(status(text, kind));
  const setError = (e: unknown) => setShown(errorStatus(e));
  const [fraction, setFraction] = useState(0);
  const downloader = useRef(new ModelDownload()).current;
  const active = useRef(false);
  const refresh = async () => setReady(Object.fromEntries(await Promise.all(models.map(async m => [m.id, await isDownloaded(m)]))));
  useEffect(() => { void refresh().catch(setError); return () => { void downloader.pause().catch(() => {}); }; }, [downloader]);
  async function download() {
    if (active.current) return;
    active.current = true; setBusy(true); setMessage('Preparando download');
    try {
      if (!modelAllowed(selected, Device.totalMemory)) throw Error('Qwen3 4B exige pelo menos 12 GB de RAM total informada.');
      await downloader.start(selected, wifi, (n, text) => {setFraction(n); setMessage(text);});
      await refresh();
      if (await isDownloaded(selected)) setMessage('Modelo baixado e pronto para uso.', 'success');
    } catch (e) {setError(e);}
    finally {active.current = false; setBusy(false);}
  }
  async function importFile() {
    if (active.current) return;
    active.current = true; setBusy(true); setMessage('Escolha o arquivo .gguf');
    try {
      if (!modelAllowed(selected, Device.totalMemory)) throw Error('Qwen3 4B exige pelo menos 12 GB de RAM total informada.');
      const picked = await DocumentPicker.getDocumentAsync({type: '*/*', copyToCacheDirectory: false, multiple: false});
      if (picked.canceled || !picked.assets?.length) { setMessage('Importação cancelada.'); return; }
      const asset = picked.assets[0];
      await importModel(selected, asset.uri, asset.size, text => setMessage(text));
      await refresh();
      if (await isDownloaded(selected)) setMessage('Modelo importado e pronto para uso.', 'success');
    } catch (e) {setError(e);}
    finally {active.current = false; setBusy(false);}
  }
  return <>
    <OpenAICard openai={openai} locked={locked || busy}/>
    <Text style={styles.heading}>Modelo no aparelho{openai.enabled ? ' (em uso só se o GPT for desligado)' : ''}</Text>
    <Text style={styles.text}>RAM: {Device.totalMemory ? `${(Device.totalMemory / 1024 ** 3).toFixed(1)} GB` : 'não informada'}. Sugestão: {suggestedModel(Device.totalMemory).label}.</Text>
    {models.map(m => <View key={m.id} style={styles.card}>
      <Button secondary={selected.id !== m.id} disabled={busy || !modelAllowed(m, Device.totalMemory)} onPress={() => onSelect(m)}>{modelLabel(m, !!ready[m.id])}</Button>
      <Text style={styles.text}>Q4_K_M · {(m.bytes / 1e9).toFixed(2)} GB · {ready[m.id] ? 'baixado' : 'não baixado'}</Text>
      <Text style={{fontSize: 11, color: '#475467'}} selectable>{m.url || `Arquivo Qwen3-0.6B-SlideDSL-LoRA-Q4_K_M.gguf (${ready[m.id] ? 'importado' : 'importar'})`}</Text>
      <Text style={{fontSize: 11, color: '#475467'}} selectable>SHA-256: {m.sha256}</Text>
    </View>)}
    <View style={styles.card}>
      <View style={styles.row}><Switch accessibilityLabel="Modo feira" value={fair} onValueChange={setFair} disabled={busy || locked}/><Text style={styles.label}>Modo feira (mais rápido)</Text></View>
      <Text style={styles.text}>Usa o Qwen3 0.6B SlideDSL (LoRA) se estiver no aparelho (senão o Qwen3 0.6B) e no máximo {FAIR_SLIDES} slides. A qualidade do texto é a do modelo leve.</Text>
      <Text style={styles.text}>{estimate ? `Estimativa para ${slides} slides com ${modelLabel(selected, !!ready[selected.id])}: ${estimate}, pela última geração feita neste aparelho com este modelo (documentos longos e reparos aumentam).`
        : 'Sem estimativa: ainda não houve uma geração com este modelo neste aparelho. A primeira geração mede o tempo.'}</Text>
    </View>
    <View style={styles.card}>
      <Text style={styles.label}>Teste de velocidade</Text>
      <Button secondary disabled={busy || locked || !ready[selected.id]} onPress={onBenchmark}>Medir velocidade neste aparelho</Button>
      <Text style={styles.text}>O teste carrega o modelo selecionado {VARIANTS.length} vezes (padrão, threads, flash attention, cache em 8 bits, lote de 512 e GPU) e, em cada uma, faz a mesma chamada de slide da geração, com a gramática, até 48 tokens. Leva vários minutos.</Text>
      {bench ? <>
        <Text style={styles.label}>Teste de {benchAt ? benchAt.slice(0, 16).replace('T', ' ') : ''} (UTC) · {modelLabel(selected, !!ready[selected.id])}</Text>
        {bench.map(row => <Text key={row.id} style={{fontSize: 13, color: '#344054'}} selectable>
          {row.id === best.id ? '● ' : '○ '}{VARIANTS.find(v => v.id === row.id)?.label ?? row.id}: {row.error ? `falhou (${row.error.slice(0, 60)})`
            : `carga ${(row.load_ms / 1000).toFixed(1)} s · leitura ${row.prompt_tps.toFixed(1)} tok/s · escrita ${row.write_tps.toFixed(1)} tok/s · chamada típica ${callSeconds(row).toFixed(0)} s`}
        </Text>)}
        <View style={styles.row}><Switch accessibilityLabel="Usar o ajuste do teste" value={tuned && best.id !== 'padrao'} onValueChange={setTuned} disabled={busy || locked || best.id === 'padrao'}/>
          <Text style={styles.text}>Usar o ajuste do teste{best.id === 'padrao' ? ' (nenhum ganhou do padrão por 5% ou mais)' : `: ${VARIANTS.find(v => v.id === best.id)?.label}`}</Text></View>
        <Text style={styles.text}>Desligado por padrão: o teste é curto e pode não valer para uma geração inteira. Compare o tempo real: {runDefault ? `com o padrão, ${runDefault.slides} slides em ${formatDuration(runDefault.seconds)}` : 'com o padrão, ainda sem geração'}; {runTuned ? `com o ajuste, ${runTuned.slides} slides em ${formatDuration(runTuned.seconds)}` : 'com o ajuste, ainda sem geração'}.</Text>
      </> : null}
    </View>
    <View style={styles.row}><Switch accessibilityLabel="Baixar somente por Wi-Fi" value={wifi} onValueChange={setWifi} disabled={busy}/><Text style={styles.text}>Baixar somente por Wi-Fi</Text></View>
    <View style={styles.row}><Switch accessibilityLabel="Usar GPU" value={gpu} onValueChange={setGpu} disabled={busy}/><Text style={styles.text}>GPU experimental (padrão: desligada)</Text></View>
    <View style={styles.row}><Switch accessibilityLabel="Escrever slides em SlideDSL Alto" value={grammarSlides || !!selected.grammarOnly} onValueChange={setGrammarSlides} disabled={busy || !!selected.grammarOnly}/><Text style={styles.text}>Gramática: slides em SlideDSL Alto e leitura do documento por frases numeradas (padrão; desligue para JSON){selected.grammarOnly ? '. Sempre ligada no modelo LoRA, que foi treinado neste modo.' : ''}</Text></View>
    <View style={styles.row}><Switch accessibilityLabel="Fotos da internet" value={photos} onValueChange={setPhotos} disabled={busy}/><Text style={styles.text}>Fotos da internet: o roteiro pode ter slides com foto livre (Openverse/NASA, com crédito). Precisa de internet durante a geração.</Text></View>
    <Text style={styles.text}>O download pausa ao sair desta tela, ir para segundo plano ou perder a rede permitida. Toque em baixar/retomar para continuar. A conferência SHA-256 ocorre antes do uso.</Text>
    <Button disabled={busy || !selected.url || !modelAllowed(selected, Device.totalMemory)} onPress={() => void download()}>{selected.url ? 'Baixar / retomar selecionado' : 'Este modelo só por importação'}</Button>
    <Button secondary disabled={busy || !modelAllowed(selected, Device.totalMemory)} onPress={() => void importFile()}>Importar arquivo .gguf do aparelho</Button>
    {busy ? <Button secondary onPress={() => {void downloader.pause().then(() => setMessage('Download pausado; pronto para retomar.')).catch(setError);}}>Pausar download</Button> : null}
    <Button secondary disabled={busy} onPress={() => {void deleteModel(selected).then(clearPrefixes).then(refresh).then(() => setMessage('Modelo e download parcial apagados.', 'success')).catch(setError);}}>Apagar selecionado</Button>
    <Text accessibilityLiveRegion="polite" style={[styles.status, {color: STATUS_COLORS[shown.kind]}]}>{shown.text}{busy ? ` · ${Math.round(fraction * 100)}%` : ''}</Text>
  </>;
}