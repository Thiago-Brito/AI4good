import {useState} from 'react';
import {Text, TextInput, View} from 'react-native';
import {presentationDate, type SavedMeta} from '../pipeline/library';
import {usedModelLabel} from '../models';
import {Button, styles} from '../ui';
import {Thumbnail} from './ResultScreen';

export interface LibraryActions {
  busy: boolean;
  /** Apresentação aberta agora na aba Resultado (ou null). */
  currentId: string | null;
  open: (id: string) => void; share: (id: string) => void;
  rename: (meta: SavedMeta, name: string) => void; remove: (id: string) => void;
}
/** Aba "Minhas apresentações" (etapa 6 da feira, item 3b): tudo o que foi gerado neste aparelho, da mais recente para
 * a mais antiga. Abrir volta à edição com o carrossel de versões e o Desfazer; apagar pede confirmação. */
export default function LibraryScreen({items, actions}: {items: SavedMeta[]; actions: LibraryActions}) {
  const [renaming, setRenaming] = useState<{id: string; name: string} | null>(null), [deleting, setDeleting] = useState<string | null>(null);
  return <>
    <Text style={styles.heading}>Minhas apresentações</Text>
    <Text style={styles.text}>{items.length ? 'Cada apresentação gerada fica salva neste aparelho, com as versões dos slides e o histórico.'
      : 'Nenhuma apresentação salva ainda. Cada apresentação gerada fica guardada aqui, neste aparelho.'}</Text>
    {items.map(item => <View key={item.id} style={styles.card} accessibilityLabel={`Apresentação ${item.title}`}>
      <Thumbnail slide={item.preview} dark={item.dark} images={{}}/>
      <Text style={styles.label}>{item.title}{item.id === actions.currentId ? ' · aberta' : ''}</Text>
      <Text style={styles.text}>{presentationDate(item.updatedAt)} · {item.slides} slides · {usedModelLabel(item.model)}{item.versions > 1 ? ` · ${item.versions} versões` : ''}</Text>
      {renaming?.id === item.id ? <>
        <TextInput accessibilityLabel={`Novo nome de ${item.title}`} style={styles.input} maxLength={120} value={renaming.name}
          onChangeText={name => setRenaming({id: item.id, name})}/>
        <View style={styles.row}>
          <Button disabled={actions.busy || !renaming.name.trim()} onPress={() => {actions.rename(item, renaming.name); setRenaming(null);}}>Salvar nome</Button>
          <Button secondary onPress={() => setRenaming(null)}>Cancelar</Button>
        </View>
      </> : deleting === item.id ? <>
        <Text style={styles.warning}>Apagar “{item.title}” e todas as versões? Não dá para desfazer.</Text>
        <View style={styles.row}>
          <Button disabled={actions.busy} onPress={() => {actions.remove(item.id); setDeleting(null);}}>Apagar de vez</Button>
          <Button secondary onPress={() => setDeleting(null)}>Cancelar</Button>
        </View>
      </> : <View style={styles.row}>
        <Button disabled={actions.busy || item.id === actions.currentId} onPress={() => actions.open(item.id)}>Abrir</Button>
        <Button secondary disabled={actions.busy} onPress={() => actions.share(item.id)}>Compartilhar .pptx</Button>
        <Button secondary disabled={actions.busy} onPress={() => setRenaming({id: item.id, name: item.title})}>Renomear</Button>
        <Button secondary disabled={actions.busy} onPress={() => setDeleting(item.id)}>Apagar</Button>
      </View>}
    </View>)}
  </>;
}
