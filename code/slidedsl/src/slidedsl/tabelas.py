"""Tabela de um documento → slide de gráfico, sem IA (plano da feira, etapa 2).

Porte de mobile/app/src/pipeline/chart.ts: os dois lados leem os mesmos casos de
mobile/app/test/fixtures/feira_tabelas.json (tests/test_feira_documento.py). Vale só quando o slide pedido é um
gráfico e o documento tem uma tabela: CSV, tabela Markdown, colunas separadas por ";" ou tabulação, ou linhas
"rótulo: número".
"""

from __future__ import annotations

import json
import math
import re
import unicodedata

MAX_BARS, BAR_LABEL = 7, 24
_CELL = re.compile(r"^(R\$|US\$|\$|€)?\s*([0-9]+(?:[.,][0-9]+)*)\s*(mil(?![A-Za-z0-9_]))?\s*(.*)$", re.IGNORECASE)
_RULE = re.compile(r"^[\s|:-]+$")
_HEADING = re.compile(r"^#{1,6}\s+(.+)")


def parse_cell(text: str):
    """Número de uma célula no formato brasileiro: "1.300" → 1300, "6,5" → 6.5, "20 mil" → 20000. Devolve
    (valor, unidade) ou None quando a célula tem outro texto."""
    t = re.sub(r'^"(.*)"$', r"\1", text.strip()).strip()
    m = _CELL.match(t)
    if not m:
        return None
    rest = m.group(4).strip()
    if re.search(r"[0-9]", rest) or len(rest) > 20 or len(rest.split()) > 3:
        return None
    raw = m.group(2)
    if re.fullmatch(r"[0-9]{1,3}([.,][0-9]{3})+", raw):
        raw = re.sub(r"[.,]", "", raw)
    elif "." in raw and "," in raw:
        decimal = "," if raw.rfind(",") > raw.rfind(".") else "."
        raw = raw.replace("." if decimal == "," else ",", "").replace(",", ".")
    else:
        raw = raw.replace(",", ".")
    try:
        value = float(raw)
    except ValueError:
        return None
    if m.group(3):
        value = math.floor(value * 1000 + 0.5)
    if float(value).is_integer():
        value = int(value)
    return value, " ".join(p for p in (m.group(1) or "", rest) if p)


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.category(c).startswith("M"))


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{3,}", _plain(text))


def _split_row(line: str, sep: str) -> list[str]:
    if sep == "|":
        return [c.strip() for c in re.sub(r"\|$", "", re.sub(r"^\|", "", line.strip())).split("|")]
    if sep == ":":
        m = re.match(r"^(.{1,60}?)\s*(?::|=|\s[—–-]\s)\s*(\S.*)$", re.sub(r"^\s*(?:[-*•]|[0-9]+[.)])\s+", "", line))
        return [m.group(1).strip(), m.group(2).strip()] if m else [line]
    out, cell, quoted = [], "", False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        elif ch == sep and not quoted:
            out.append(cell.strip())
            cell = ""
        else:
            cell += ch
    out.append(cell.strip())
    return out


def shorten(label: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", label.strip())
    if len(text) <= limit:
        return text
    out = ""
    for word in text.split(" "):
        nxt = f"{out} {word}" if out else word
        if len(nxt) > limit:
            break
        out = nxt
    return out or text[:limit]


def tables_from_text(text: str) -> list[dict]:
    """Tabelas do texto como candidatos a gráfico: uma por coluna numérica, com as 7 primeiras linhas."""
    lines = re.sub(r"\r\n?", "\n", text).split("\n")
    found, seen, heading, start = [], set(), "", 0
    while start < len(lines):
        first = lines[start].strip()
        h = _HEADING.match(first)
        if h:
            heading = h.group(1).strip()
            start += 1
            continue
        if not first:
            start += 1
            continue
        nxt = start + 1
        for sep in ("|", ";", "\t", ":", ","):
            rows, end, columns = [], start, 0
            while end < len(lines) and lines[end].strip():
                if re.match(r"^#{1,6}\s", lines[end].strip()):
                    break
                if sep == "|" and _RULE.match(lines[end]) and "-" in lines[end]:
                    end += 1
                    continue
                cells = _split_row(lines[end], sep)
                if len(cells) < 2 or (columns and len(cells) != columns):
                    break
                columns = len(cells)
                rows.append(cells)
                end += 1
            if len(rows) < 2:
                continue
            before = lines[start - 1].strip() if start > 0 else ""
            caption = re.sub(r"[:.]$", "", before) if before and not before.startswith("#") and len(before) <= 80 else ""
            source = [l for l in lines[start:end] if l.strip() and not (_RULE.match(l) and "-" in l)]
            made = []
            for col in range(1, columns):
                header = None if parse_cell(rows[0][col]) else rows[0]
                data = rows[1:] if header else rows
                parsed = [parse_cell(r[col]) for r in data]
                if len(data) < 2 or any(p is None for p in parsed) or any(not r[0].strip() for r in data):
                    continue
                if len({_plain(p[1]) for p in parsed}) > 1:
                    continue
                unit_match = re.search(r"\(([^)]{1,20})\)\s*$", header[col]) if header else None
                unidade = parsed[0][1] or (unit_match.group(1) if unit_match else "")
                column = re.sub(r"\s*\([^)]*\)\s*$", "", header[col]).strip() if header else ""
                table = heading or caption
                if table:
                    title = f"{table}: {column}" if columns > 2 and column else table
                elif column:
                    title = f"{column} por {header[0].strip().lower()}" if header[0].strip() else column
                else:
                    title = ""
                titulo = title[:1].upper() + title[1:]
                # Tabela de 2 colunas com título próprio (seção ou legenda): o cabeçalho da coluna dos números é a
                # unidade ("| Versão | Segundos |" → segundos). Não vale quando o cabeçalho só repete o título.
                if not unidade and table and columns == 2 and column and not all(w in _words(title) for w in _words(column)):
                    unidade = column.lower() if re.fullmatch(r"[^\W\d_][^\W\d_\s]*(?:\s+[^\W\d_]+)*", column) and column[1:] == column[1:].lower() and column[:1].isupper() else column
                kept = [source[0], *source[1:1 + MAX_BARS]] if header else source[:MAX_BARS]
                barras = [{"label": shorten(r[0], BAR_LABEL), "value": parsed[k][0]} for k, r in enumerate(data[:MAX_BARS])]
                key = json.dumps([titulo, barras], ensure_ascii=False)
                if key in seen:
                    continue
                seen.add(key)
                made.append({"titulo": titulo, "unidade": unidade, "barras": barras, "linhas": kept, "total": len(data),
                             "palavras": " ".join([table, caption, column, header[0] if header else "", unidade,
                                                   *(r[0] for r in data)])})
            if made:
                found.extend(made)
                nxt = end
                break
        start = nxt
    return found


def pick_table(candidates: list[dict], instruction: str):
    """A tabela com mais palavras em comum com a instrução; no empate, a primeira do documento."""
    if not candidates:
        return None
    wanted = set(_words(instruction))
    best, top = candidates[0], -1
    for c in candidates:
        score = len(wanted & set(_words(c["palavras"])))
        if score > top:
            best, top = c, score
    return best


def _br(value) -> str:
    return str(value).replace(".", ",")


def chart_from_table(candidate: dict, document_name: str, fact_id: str):
    """Conteúdo do slide de gráfico (JSON do slide) e o fato que o sustenta: as linhas originais são a citação,
    então o A007 (número fora dos fatos) e a fonte com o nome do arquivo valem como em qualquer slide."""
    name = re.sub(r"\.[^.]+$", "", document_name)
    titulo = shorten(candidate["titulo"] or f"Dados de {name}", 60)
    unidade = shorten(candidate["unidade"], 40)
    bars = candidate["barras"]
    claim = f"{titulo}: " + "; ".join(f"{b['label']} {_br(b['value'])}{f' {unidade}' if unidade else ''}" for b in bars) + "."
    extra = (f" O gráfico mostra as {len(bars)} primeiras de {candidate['total']} linhas."
             if candidate["total"] > len(bars) else "")
    return ({"titulo": titulo, "unidade": unidade, "barras": [{"rotulo": b["label"], "valor": b["value"]} for b in bars],
             "fontes": [fact_id],
             "notas": f"Gráfico montado pelo compilador com a tabela do documento {document_name}, sem IA.{extra}"},
            {"claim": claim, "quote": "\n".join(candidate["linhas"]), "kind": "numero", "value": "", "author": "",
             "relevance": "alta", "source_id": "S1", "source_title": document_name,
             "url": f"documento:{document_name}#tabela"})
