// Chave da OpenAI do usuário (GPT com a sua chave, etapa 6.4 da feira). Fica no armazenamento seguro do sistema
// pelo expo-secure-store: Keystore no Android e Keychain no iOS. Não vai para settings.json, para os dados de teste
// exportados nem para backup (o plugin do expo-secure-store exclui o arquivo dos backups do Android).
import * as SecureStore from 'expo-secure-store';
import {cleanKey} from '../pipeline/openai';
const NAME = 'openai_api_key';
/** Só neste aparelho e com ele desbloqueado (iOS); no Android a opção é ignorada. */
const OPTIONS: SecureStore.SecureStoreOptions = {keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY};
export async function readOpenAIKey(): Promise<string> {
  try { return (await SecureStore.getItemAsync(NAME, OPTIONS)) ?? ''; } catch { return ''; }
}
export async function saveOpenAIKey(key: string): Promise<void> {
  await SecureStore.setItemAsync(NAME, cleanKey(key), OPTIONS);
}
export async function deleteOpenAIKey(): Promise<void> {
  await SecureStore.deleteItemAsync(NAME, OPTIONS);
}
