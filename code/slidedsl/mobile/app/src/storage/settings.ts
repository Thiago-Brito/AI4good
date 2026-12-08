// Preferências que valem entre aberturas do app: modo feira e o teste de velocidade deste aparelho.
import * as FS from 'expo-file-system/legacy';
import type {BenchRow} from '../pipeline/tuning';
export interface Settings {fair?: boolean; bench?: {model: string; rows: BenchRow[]; at: string}}
const uri = () => `${FS.documentDirectory}settings.json`;
export async function readSettings(): Promise<Settings> {
  try { return JSON.parse(await FS.readAsStringAsync(uri())) as Settings; } catch { return {}; }
}
export async function writeSettings(settings: Settings): Promise<void> {
  await FS.writeAsStringAsync(uri(), JSON.stringify(settings));
}
