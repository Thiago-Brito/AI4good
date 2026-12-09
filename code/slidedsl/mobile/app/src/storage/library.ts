// "Minhas apresentações" no aparelho: uma pasta por apresentação em <documentos>/apresentacoes/<id>/ com
// resumo.json (o que a lista mostra), estado.json (deck, versões dos slides e histórico; formato em
// pipeline/library.ts) e apresentacao.pptx (a versão atual, para compartilhar sem abrir).
import * as FS from 'expo-file-system/legacy';
import type {GenerationResult} from '../pipeline/generate';
import type {Versions} from '../pipeline/history';
import {packPresentation, renamedMeta, sortPresentations, unpackPresentation, type SavedMeta} from '../pipeline/library';

const root = () => `${FS.documentDirectory}apresentacoes/`;
const folder = (id: string) => {
  if (!/^[a-z0-9]{6,20}$/.test(id)) throw Error('Apresentação desconhecida.');
  return `${root()}${id}/`;
};
export const savedPptx = (id: string) => `${folder(id)}apresentacao.pptx`;

export async function listPresentations(): Promise<SavedMeta[]> {
  const info = await FS.getInfoAsync(root());
  if (!info.exists) return [];
  const metas: SavedMeta[] = [];
  for (const id of await FS.readDirectoryAsync(root())) {
    try { metas.push(JSON.parse(await FS.readAsStringAsync(`${root()}${id}/resumo.json`)) as SavedMeta); }
    catch { /* pasta incompleta (gravação interrompida): fica fora da lista */ }
  }
  return sortPresentations(metas);
}

/** Grava o estado atual (e o .pptx dele, copiado de `pptxUri`). O resumo é escrito por último: sem ele a pasta
 * não aparece na lista. */
export async function savePresentation(meta: SavedMeta, result: GenerationResult, versions: Versions<GenerationResult>, pptxUri: string): Promise<void> {
  const dir = folder(meta.id);
  await FS.makeDirectoryAsync(dir, {intermediates: true});
  await FS.writeAsStringAsync(`${dir}estado.json`, JSON.stringify(packPresentation(meta, result, versions)));
  await FS.deleteAsync(savedPptx(meta.id), {idempotent: true});
  await FS.copyAsync({from: pptxUri, to: savedPptx(meta.id)});
  await FS.writeAsStringAsync(`${dir}resumo.json`, JSON.stringify(meta));
}

export async function openPresentation(id: string) {
  return unpackPresentation(JSON.parse(await FS.readAsStringAsync(`${folder(id)}estado.json`)));
}

export async function renamePresentation(meta: SavedMeta, name: string): Promise<SavedMeta> {
  const next = renamedMeta(meta, name);
  await FS.writeAsStringAsync(`${folder(meta.id)}resumo.json`, JSON.stringify(next));
  return next;
}

export async function deletePresentation(id: string): Promise<void> {
  await FS.deleteAsync(folder(id), {idempotent: true});
}
