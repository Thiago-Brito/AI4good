// Preferências que valem entre aberturas do app: modo feira, o teste de velocidade deste aparelho e o uso do GPT.
// A chave da OpenAI NÃO fica aqui: vai para o armazenamento seguro (src/storage/secrets.ts).
import * as FS from 'expo-file-system/legacy';
import type {BenchRow, RunTime} from '../pipeline/tuning';
export interface Settings {gpt?: {enabled: boolean; model: string}; fair?: boolean; tuned?: boolean; bench?: {model: string; rows: BenchRow[]; at: string}; runs?: Record<string, RunTime>}
const uri = () => `${FS.documentDirectory}settings.json`;
export async function readSettings(): Promise<Settings> {
  try { return JSON.parse(await FS.readAsStringAsync(uri())) as Settings; } catch { return {}; }
}
export async function writeSettings(settings: Settings): Promise<void> {
  await FS.writeAsStringAsync(uri(), JSON.stringify(settings));
}
