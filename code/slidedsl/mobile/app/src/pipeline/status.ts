// Mensagem de estado das telas (0.9.1). Antes toda mensagem aparecia em vermelho, o estilo de erro, mesmo quando era
// informação ("Documento selecionado: …") ou sucesso ("Edição desfeita."). Vermelho fica só para erro.
export type StatusKind = 'info' | 'success' | 'error';
export interface Status {text: string; kind: StatusKind}
export const NO_STATUS: Status = {text: '', kind: 'info'};
/** Cor do texto por tipo: neutro (informação, andamento), verde (deu certo) e vermelho (erro). */
export const STATUS_COLORS: Record<StatusKind, string> = {info: '#344054', success: '#067647', error: '#B42318'};
export const status = (text: string, kind: StatusKind = 'info'): Status => ({text, kind});
/** Erro capturado → mensagem de erro (o texto do Error, ou o valor como texto). */
export const errorStatus = (e: unknown): Status => ({text: e instanceof Error ? e.message : String(e), kind: 'error'});
