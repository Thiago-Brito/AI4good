// Tabela de um documento → slide de gráfico, sem IA (plano da feira, etapa 2, item 4). Vale só quando o slide pedido
// é um gráfico e o documento tem uma tabela: CSV, tabela Markdown, colunas separadas por ";" ou tabulação, ou linhas
// "rótulo: número". O Python equivalente é src/slidedsl/tabelas.py; os dois leem os mesmos casos de
// test/fixtures/feira_tabelas.json.
import type {DocumentText} from './documents.js';

export interface ChartBar {label: string; value: number}
/** `linhas`: linhas originais usadas (viram a citação do fato); `total`: linhas de dados da tabela (as barras param em 7). */
export interface ChartCandidate {titulo: string; unidade: string; barras: ChartBar[]; linhas: string[]; total: number; palavras: string}
export const MAX_BARS = 7, BAR_LABEL = 24;

/** Número de uma célula no formato brasileiro, com o critério de numberTokens (generate.ts): "1.300" → 1300,
 * "6,5" → 6.5, "20 mil" → 20000. A unidade é o que sobra ("%", "R$", "casos"). Célula com outro texto não é número. */
export function parseCell(text: string): {value: number; unit: string} | null {
  const t = text.trim().replace(/^"(.*)"$/, '$1').trim();
  const m = t.match(/^(R\$|US\$|\$|€)?\s*(\d+(?:[.,]\d+)*)\s*(mil\b)?\s*(.*)$/i);
  if (!m) return null;
  const rest = m[4].trim();
  if (/\d/.test(rest) || Array.from(rest).length > 20 || rest.split(/\s+/).length > 3) return null;
  let raw = m[2];
  if (/^\d{1,3}([.,]\d{3})+$/.test(raw)) raw = raw.replace(/[.,]/g, '');
  else if (raw.includes('.') && raw.includes(',')) {
    const decimal = raw.lastIndexOf(',') > raw.lastIndexOf('.') ? ',' : '.';
    raw = raw.split(decimal === ',' ? '.' : ',').join('').replace(',', '.');
  } else raw = raw.replace(',', '.');
  let value = Number(raw);
  if (!Number.isFinite(value)) return null;
  if (m[3]) value = Math.round(value * 1000);
  return {value, unit: [m[1] ?? '', rest].filter(Boolean).join(' ')};
}

const plain = (text: string) => text.toLowerCase().normalize('NFKD').replace(/\p{M}/gu, '');
const words = (text: string) => plain(text).match(/[a-z0-9]{3,}/g) ?? [];

/** Células de uma linha para o separador dado; vírgula e ponto e vírgula respeitam aspas ("1.300,50"). */
function splitRow(line: string, sep: string): string[] {
  if (sep === '|') return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
  if (sep === ':') {
    const m = line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '').match(/^(.{1,60}?)\s*(?::|=|\s[—–-]\s)\s*(\S.*)$/);
    return m ? [m[1].trim(), m[2].trim()] : [line];
  }
  const out: string[] = [];
  let cell = '', quoted = false;
  for (const ch of line) {
    if (ch === '"') quoted = !quoted;
    else if (ch === sep && !quoted) { out.push(cell.trim()); cell = ''; }
    else cell += ch;
  }
  out.push(cell.trim());
  return out;
}

function shorten(label: string, max: number): string {
  const text = label.trim().replace(/\s+/g, ' ');
  if (Array.from(text).length <= max) return text;
  let out = '';
  for (const word of text.split(' ')) { const next = out ? `${out} ${word}` : word; if (Array.from(next).length > max) break; out = next; }
  return out || Array.from(text).slice(0, max).join('');
}

/** Tabelas do documento como candidatos a gráfico: uma por coluna numérica, com 2 a 7 barras da mesma unidade. */
export function tablesFromDocument(doc: Pick<DocumentText, 'chunks' | 'name'> & {raw?: string}): ChartCandidate[] {
  const text = doc.raw ?? doc.chunks.map(c => (c.heading ? `# ${c.heading}\n` : '') + c.text).join('\n\n');
  const lines = text.replace(/\r\n?/g, '\n').split('\n');
  const found: ChartCandidate[] = [], seen = new Set<string>();
  let heading = '';
  for (let start = 0; start < lines.length;) {
    const first = lines[start].trim();
    const h = first.match(/^#{1,6}\s+(.+)/);
    if (h) { heading = h[1].trim(); start++; continue; }
    if (!first) { start++; continue; }
    // Para cada separador, as linhas seguidas a partir daqui com o mesmo número de colunas (≥ 2). Vale o primeiro
    // separador que dá uma coluna numérica: "a: 1,5" é rótulo e número, não um CSV de duas colunas.
    let next = start + 1;
    for (const sep of ['|', ';', '	', ':', ',']) {
      const rows: string[][] = [];
      let end = start, columns = 0;
      for (; end < lines.length && lines[end].trim(); end++) {
        if (/^#{1,6}\s/.test(lines[end].trim())) break;
        if (sep === '|' && /^[\s|:-]+$/.test(lines[end]) && lines[end].includes('-')) continue;  // |---|---|
        const cells = splitRow(lines[end], sep);
        if (cells.length < 2 || (columns && cells.length !== columns)) break;
        columns = cells.length; rows.push(cells);
      }
      if (rows.length < 2) continue;
      const before = start > 0 ? lines[start - 1].trim() : '';
      const caption = before && !/^#/.test(before) && Array.from(before).length <= 80 ? before.replace(/[:.]$/, '') : '';
      const source = lines.slice(start, end).filter(l => l.trim() && !(/^[\s|:-]+$/.test(l) && l.includes('-')));
      const made: ChartCandidate[] = [];
      for (let col = 1; col < columns; col++) {
        // Cabeçalho: primeira linha cuja célula desta coluna não é número.
        const header = parseCell(rows[0][col]) ? null : rows[0];
        const data = header ? rows.slice(1) : rows, parsed = data.map(r => parseCell(r[col]));
        if (data.length < 2 || parsed.some(p => !p) || data.some(r => !r[0].trim())) continue;
        const units = new Set(parsed.map(p => plain(p!.unit)));
        if (units.size > 1) continue;
        const headerUnit = header?.[col].match(/\(([^)]{1,20})\)\s*$/)?.[1] ?? '';
        let unidade = parsed[0]!.unit || headerUnit;
        const column = header ? header[col].replace(/\s*\([^)]*\)\s*$/, '').trim() : '';
        const table = heading || caption;
        const title = table ? (columns > 2 && column ? `${table}: ${column}` : table)
          : column ? (header![0].trim() ? `${column} por ${header![0].trim().toLowerCase()}` : column) : '';
        const titulo = title.charAt(0).toUpperCase() + title.slice(1);
        // Tabela de 2 colunas com título próprio (seção ou legenda): o cabeçalho da coluna dos números é a unidade
        // ("| Versão | Segundos |" → segundos). Antes o gráfico saía sem unidade (teste de 09/12/2026). Não vale quando
        // o cabeçalho só repete o título ("Vendas da horta" / "Vendas").
        const inTitle = new Set<string>(words(title));
        if (!unidade && table && columns === 2 && column && ![...words(column)].every(w => inTitle.has(w))) {
          unidade = /^\p{Lu}[\p{Ll}\s]+$/u.test(column) ? column.toLowerCase() : column;
        }
        const kept = header ? [source[0], ...source.slice(1, 1 + MAX_BARS)] : source.slice(0, MAX_BARS);
        const barras = data.slice(0, MAX_BARS).map((r, k) => ({label: shorten(r[0], BAR_LABEL), value: parsed[k]!.value}));
        const key = JSON.stringify([titulo, barras]);
        if (seen.has(key)) continue;
        seen.add(key);
        made.push({titulo, unidade, barras, linhas: kept, total: data.length,
          palavras: [table, caption, column, header?.[0] ?? '', unidade, ...data.map(r => r[0])].join(' ')});
      }
      if (made.length) { found.push(...made); next = end; break; }
    }
    start = next;
  }
  return found;
}

/** A tabela com mais palavras em comum com a instrução (título, colunas e rótulos); no empate, a primeira do documento. */
export function pickTable(candidates: ChartCandidate[], instruction: string): ChartCandidate | null {
  if (!candidates.length) return null;
  const wanted = new Set(words(instruction));
  let best = candidates[0], top = -1;
  for (const c of candidates) {
    const have = new Set(words(c.palavras));
    const score = [...wanted].filter(w => have.has(w)).length;
    if (score > top) { best = c; top = score; }
  }
  return best;
}

const brNumber = (value: number) => String(value).replace('.', ',');
/** Conteúdo do slide de gráfico (formato do JSON do slide) e o fato que o sustenta, com as linhas originais como
 * citação: o A007 (número fora dos fatos) e o rodapé com o nome do arquivo valem como em qualquer slide. */
export function chartFromTable(candidate: ChartCandidate, documentName: string, factId: string) {
  const name = documentName.replace(/\.[^.]+$/, '');
  const titulo = shorten(candidate.titulo || `Dados de ${name}`, 60);
  const unidade = shorten(candidate.unidade, 40);
  const claim = `${titulo}: ${candidate.barras.map(b => `${b.label} ${brNumber(b.value)}${unidade ? ` ${unidade}` : ''}`).join('; ')}.`;
  const extra = candidate.total > candidate.barras.length ? ` O gráfico mostra as ${candidate.barras.length} primeiras de ${candidate.total} linhas.` : '';
  return {
    data: {titulo, unidade, barras: candidate.barras.map(b => ({rotulo: b.label, valor: b.value})), fontes: [factId],
      notas: `Gráfico montado pelo compilador com a tabela do documento ${documentName}, sem IA.${extra}`},
    fact: {claim, quote: candidate.linhas.join('\n'), kind: 'numero', value: '', author: '', relevance: 'alta',
      source_id: 'S1', source_title: documentName, url: `documento:${documentName}#tabela`},
  };
}
