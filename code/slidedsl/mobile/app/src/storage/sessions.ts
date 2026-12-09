// Arquivos do prefixo do prompt (src/pipeline/prefixCache.ts), na pasta do app: files/prefixos/.
import * as FS from 'expo-file-system/legacy';
import type {PrefixFiles} from '../pipeline/prefixCache';
const dir = () => `${FS.documentDirectory}prefixos/`;
export const prefixFiles: PrefixFiles = {
  path: name => `${dir()}${name}`,
  async list() {
    await FS.makeDirectoryAsync(dir(), {intermediates: true});
    const names = (await FS.readDirectoryAsync(dir())).filter(n => n.endsWith('.session'));
    return Promise.all(names.map(async name => {
      const info = await FS.getInfoAsync(dir() + name);
      return {name, mtime: info.exists ? info.modificationTime : 0};
    }));
  },
  remove: name => FS.deleteAsync(dir() + name, {idempotent: true}),
  freeBytes: () => FS.getFreeDiskStorageAsync(),
};
/** Apaga todos os prefixos guardados (ao apagar um modelo ou desligar o modo feira). */
export async function clearPrefixes(): Promise<void> { await FS.deleteAsync(dir(), {idempotent: true}); }
