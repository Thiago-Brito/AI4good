"""Metricas iguais para qualquer PPTX de 1 slide (AutoPresent ou SlideDSL), sem API e sem referencia.

Uso: python metricas_pptx.py <saida.jsonl> <sistema> <modo> <raiz> <nome_pptx>
  Procura <raiz>/<deck>/<slide_n>/<nome_pptx>. Caso sem PPTX conta como falha de geracao.

Medicao sobre o slide RENDERIZADO (LibreOffice -> PDF -> PyMuPDF), nao sobre o XML:
- gerou: existe PPTX que o LibreOffice abre.
- texto_fora: alguma linha de texto passa da borda do slide em mais de 2% (texto cortado).
- colisao_texto: duas linhas de texto se cruzam em mais de 20% da menor.
- fonte_pequena: alguma linha de texto com corpo renderizado < 12 pt (slide de 10" ou 13,33").
- vazio: nenhum texto visivel.  palavras: palavras visiveis (sem notas).
- repeticao: 2+ linhas renderizadas repetidas (>= 15 caracteres) e >= 25% das linhas longas.
- imagens: figuras no slide (do PPTX).
Numero de pagina sozinho na linha (ex.: "1/1", "3") nao entra em nenhuma metrica de texto.
Tambem grava <caso>/render.png para inspecao visual.
"""
import os, re, sys, glob, json, shutil, subprocess, tempfile
import pymupdf as fitz
from pptx import Presentation

EXAMPLES = r"D:\concorrentes\AutoPresent\slidesbench\examples"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
NUM_PAGINA = re.compile(r"^\d+(\s*/\s*\d+)?$")
FLAGS = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_MEDIABOX_CLIP  # manter texto fora da pagina


def renderizar_pdf(pptx_path, tmp):
    dst = os.path.join(tmp, "s.pptx")
    shutil.copy(pptx_path, dst)
    perfil = "file:///" + os.path.join(tempfile.gettempdir(), f"lo_perfil_{os.getpid()}").replace("\\", "/")  # perfil proprio: permite rodar em paralelo
    subprocess.run([SOFFICE, "-env:UserInstallation=" + perfil, "--headless", "--convert-to", "pdf", "--outdir", tmp, dst],
                   capture_output=True, timeout=180)
    pdf = os.path.join(tmp, "s.pdf")
    return pdf if os.path.exists(pdf) else None


def medir(pptx_path, png_path=None):
    prs = Presentation(pptx_path)
    m = {"slides": len(prs.slides), "imagens": 0}
    if len(prs.slides):
        m["imagens"] = sum(1 for sh in prs.slides[0].shapes if sh.shape_type == 13)
    with tempfile.TemporaryDirectory() as tmp:
        pdf = renderizar_pdf(pptx_path, tmp)
        if not pdf:
            raise RuntimeError("LibreOffice nao abriu o PPTX")
        doc = fitz.open(pdf)
        page = doc[0]
        R = page.rect
        if png_path:
            page.get_pixmap(dpi=60).save(png_path)
        linhas = []
        for bi, b in enumerate(page.get_text("dict", flags=FLAGS)["blocks"]):
            for ln in b.get("lines", []):
                txt = "".join(s["text"] for s in ln["spans"]).strip()
                if not txt or NUM_PAGINA.match(txt):  # numero de pagina (ex.: "1/1") fica fora das metricas
                    continue
                size = max(s["size"] for s in ln["spans"])
                linhas.append((bi, fitz.Rect(ln["bbox"]), txt, size))
        doc.close()
    # corpo em pt equivalente a um slide de 10" de largura (13,33" e 10" sao os dois tamanhos usados)
    escala = 720.0 / R.width
    tol_x, tol_y = 0.02 * R.width, 0.02 * R.height
    m["texto_fora"] = int(any(r.x0 < R.x0 - tol_x or r.y0 < R.y0 - tol_y or
                              r.x1 > R.x1 + tol_x or r.y1 > R.y1 + tol_y for _, r, _, _ in linhas))
    col = 0
    for i in range(len(linhas)):
        for j in range(i + 1, len(linhas)):
            (_, a, _, _), (_, b, _, _) = linhas[i], linhas[j]
            inter = a & b
            if not inter.is_empty and inter.get_area() > 0.20 * min(a.get_area(), b.get_area()):
                col += 1
    m["colisao_texto"] = col
    m["fonte_pequena"] = int(any(s * escala < 12 for _, _, _, s in linhas))
    m["palavras"] = sum(len(t.split()) for _, _, t, _ in linhas)
    m["vazio"] = m["palavras"] == 0
    # repeticao: linhas renderizadas (>= 15 caracteres) que aparecem mais de uma vez no slide
    longas = [" ".join(t.lower().split()) for _, _, t, _ in linhas if len(t) >= 15]
    dup = len(longas) - len(set(longas))
    m["repeticao"] = int(dup >= 2 and dup >= 0.25 * len(longas))
    return m


def main(saida, sistema, modo, raiz, nome):
    casos = sorted(glob.glob(os.path.join(EXAMPLES, "*", "slide_*")))
    with open(saida, "w", encoding="utf-8") as out:
        for c in casos:
            deck, slide = c.split(os.sep)[-2:]
            d = os.path.join(raiz, deck, slide)
            p = os.path.join(d, nome)
            rec = {"sistema": sistema, "modo": modo, "deck": deck, "slide": slide, "gerou": False}
            if os.path.exists(p):
                try:
                    rec.update(medir(p, os.path.join(d, "render.png")))
                    rec["gerou"] = True
                except Exception as e:  # PPTX que nao abre conta como falha
                    rec["erro_leitura"] = str(e)[:200]
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
    print("ok", saida)


if __name__ == "__main__":
    main(*sys.argv[1:6])
