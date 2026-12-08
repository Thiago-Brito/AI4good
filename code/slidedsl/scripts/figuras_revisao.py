"""Figuras da revisão do artigo (02/12/2026): slides reais renderizados pelo LibreOffice.

Não gera conteúdo novo: só converte PPTX já produzidos nas bancadas e monta grades.
    python scripts/figuras_revisao.py --figs ../../academy/papers/artigo-overleaf/figs

Requer LibreOffice (soffice) e PyMuPDF (pymupdf) e Pillow.
"""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
WORK = OUT / "figuras_revisao"
SOFFICE = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
BENCH = Path(r"D:\concorrentes\saida")  # renderizações da comparação com o AutoPresent (agregar.py)
FONT = r"C:\Windows\Fonts\arial.ttf"
W = 640  # largura de cada slide na grade, em pixels


def pages(pptx: Path, tag: str) -> list[Image.Image]:
    WORK.mkdir(parents=True, exist_ok=True)
    pdf = WORK / f"{tag}.pdf"
    if not pdf.exists():
        tmp = WORK / "tmp"
        tmp.mkdir(exist_ok=True)
        subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(pptx)],
                       check=True, capture_output=True)
        (tmp / (pptx.stem + ".pdf")).replace(pdf)
    doc = fitz.open(pdf)
    out = []
    for p in doc:
        pix = p.get_pixmap(dpi=150)
        out.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    return out


def fit(img: Image.Image) -> Image.Image:
    return img.resize((W, round(img.height * W / img.width)), Image.LANCZOS)


def grid(rows: list[tuple[str, list[Image.Image | None]]], path: Path, label_w=200, pad=10):
    """Cada slide mantém a proporção original (4:3 do python-pptx, 16:9 do SlideDSL), sem corte."""
    font = ImageFont.truetype(FONT, 26)
    ncol = max(len(r[1]) for r in rows)
    heights = [max([fit(i).height for i in imgs if i is not None] or [round(W * 9 / 16)]) for _, imgs in rows]
    canvas = Image.new("RGB", (label_w + ncol * (W + pad) + pad, sum(heights) + pad * (len(rows) + 1)), "white")
    d = ImageDraw.Draw(canvas)
    y = pad
    for (label, imgs), h in zip(rows, heights):
        d.multiline_text((pad, y + h // 2 - 30), label, fill="black", font=font, spacing=6)
        for j, img in enumerate(imgs):
            x = label_w + pad + j * (W + pad)
            if img is None:
                d.rectangle([x, y, x + W, y + round(W * 9 / 16)], outline=(200, 0, 0), width=4)
                d.text((x + 20, y + 20), "não executou", fill=(200, 0, 0), font=font)
                continue
            im = fit(img)
            canvas.paste(im, (x, y))
            d.rectangle([x, y, x + W, y + im.height], outline=(150, 150, 150), width=2)
        y += h + pad
    canvas.save(path, optimize=True)
    print("ok", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--figs", default=str(ROOT.parents[1] / "academy" / "papers" / "artigo-overleaf" / "figs"))
    figs = Path(ap.parse_args().figs)

    # 1. Exemplo da Seção 3: slide 5 do caso água detalhado (teste 3, gramática, semente 11), após os reparos.
    run = OUT / "teste3" / "runs" / "agua_detalhado__gramatica__s11" / "deck"
    fit(pages(run / "apresentacao.pptx", "t3_agua_detalhado_gramatica_s11")[4]).save(figs / "exemplo_slide5.png")

    # 2. Código python-pptx (A) contra Alto em uma chamada (C-mínimo): git_tema, semente 11, slides 1, 2 e 4.
    a = pages(OUT / "teste2" / "runs" / "git_tema__codigo__s11" / "apresentacao.pptx", "t2_git_tema_codigo_s11")
    c = pages(OUT / "teste2_minimo" / "runs" / "git_tema__alto_minimo__s11" / "apresentacao.pptx",
              "t2_git_tema_alto_minimo_s11")
    grid([("A: programa\npython-pptx", [a[1], a[3]]),
          ("C-mínimo:\nAlto", [c[1], c[3]])], figs / "codigo_vs_alto.png")

    # 3. SlidesBench, alto nível: seis dos doze casos sorteados em agregar.py (semente 20261128).
    casos = ["food/slide_8", "technology/slide_2", "art_photos/slide_12",
             "food/slide_21", "food/slide_20", "marketing/slide_29"]

    def render(root, caso):
        p = root / caso / "render.png"
        return Image.open(p).convert("RGB") if p.exists() else None

    ap_root, sdl_root = BENCH / "bench" / "high_level", BENCH / "bench_sdl" / "unico" / "high_level"
    grid([("AutoPresent", [render(ap_root, c) for c in casos[:3]]),
          ("SlideDSL", [render(sdl_root, c) for c in casos[:3]]),
          ("AutoPresent", [render(ap_root, c) for c in casos[3:]]),
          ("SlideDSL", [render(sdl_root, c) for c in casos[3:]])], figs / "slidesbench_casos.png")

    # 4. Celular numa figura só, três slides por linha (legível impresso):
    #    bancada 0.7.7 (solar detalhado, semente 22), slides 2–4; telefone (ciclo da água), slides 1, 3 e 4.
    nome = "solar_detalhado__gramatica_limites+frases__s22.pptx"
    rows = []
    for label, pasta in [("Bancada 0.7.7\nQwen3 1,7B", "teste9_v077_q17"), ("Bancada 0.7.7\nQwen3 0,6B", "teste9_v077_q06"),
                         ("Bancada 0.7.7\n0,6B ajustado", "teste9_v077_lora06")]:
        s = pages(OUT / pasta / nome, f"t9_{pasta}_solar_detalhado_s22")
        rows.append((label, s[1:4]))
    tel = [("Telefone 0.2\nQwen3 1,7B", OUT / "teste4" / "celular_agua_1" / "SlideDSL-1795493652953.pptx", "tel_v02"),
           ("Telefone 0.7.2\n0,6B ajustado", OUT / "celular_25nov" / "SlideDSL-1795577656312.pptx", "tel_v072"),
           ("Telefone 0.7.4\n0,6B ajustado", OUT / "celular_25nov" / "SlideDSL-1795580852821.pptx", "tel_v074")]
    for label, p, tag in tel:
        s = pages(p, tag)
        rows.append((label, [s[0], s[2], s[3]]))
    grid(rows, figs / "celular.png", label_w=250)

    # 5. Figura de abertura (versão focada): um slide de cada lado, maior, com o estouro marcado.
    W2 = 900
    sa, sc = a[3].resize((W2, round(a[3].height * W2 / a[3].width))), c[3].resize((W2, round(c[3].height * W2 / c[3].width)))
    font = ImageFont.truetype(FONT, 30)
    img = Image.new("RGB", (2 * W2 + 30, max(sa.height, sc.height) + 60), "white")
    d = ImageDraw.Draw(img)
    d.text((10, 10), "Programa python-pptx escrito pelo modelo", fill="black", font=font)
    d.text((W2 + 30, 10), "Mesmo modelo escrevendo em Alto", fill="black", font=font)
    img.paste(sa, (0, 50)); img.paste(sc, (W2 + 30, 50))
    d.rectangle([0, 50, W2, 50 + sa.height], outline=(150, 150, 150), width=2)
    d.rectangle([W2 + 30, 50, 2 * W2 + 30, 50 + sc.height], outline=(150, 150, 150), width=2)
    y0 = 50 + round(sa.height * 0.80)  # faixa inferior, onde o texto passa da borda do slide
    d.rectangle([4, y0, W2 - 4, 50 + sa.height - 2], outline=(220, 0, 0), width=6)
    img.save(figs / "abertura.png", optimize=True)

    # 6. Antes e depois do reparo (exemplo da Seção 3): o deck do caso com a 1ª versão do slide 5 no lugar.
    run = OUT / "teste3" / "runs" / "agua_detalhado__gramatica__s11" / "deck"
    rows5 = [json.loads(l) for l in (run / "chamadas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    first = next(r["raw"] for r in rows5 if r["stage"] == "slide" and r["slide"] == 5 and r["attempt"] == 0)
    slda = (run / "apresentacao.slda").read_text(encoding="utf-8")
    i = slda.index("  etapas {")
    j = slda.index("\n  }", i) + len("\n  }")
    antes = slda[:i] + "\n".join("  " + l for l in first.strip().splitlines()) + slda[j:]
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "slide5_antes.slda").write_text(antes, encoding="utf-8")
    exe = ROOT / ".venv" / "Scripts" / "slidedsl.exe"
    subprocess.run([str(exe), "alto-compile", str(WORK / "slide5_antes.slda"), "--out", str(WORK / "slide5_antes.pptx"),
                    "--dossie", str(run / "dossie.json")], check=True, capture_output=True)
    before = pages(WORK / "slide5_antes.pptx", "t3_slide5_antes")[4]
    after = pages(run / "apresentacao.pptx", "t3_agua_detalhado_gramatica_s11")[4]
    # lado a lado, com rótulos acima (ocupa menos altura na página)
    font = ImageFont.truetype(FONT, 30)
    b2, a2 = fit(before), fit(after)
    img = Image.new("RGB", (2 * W + 30, b2.height + 50), "white")
    d = ImageDraw.Draw(img)
    d.text((6, 6), "Antes dos reparos", fill="black", font=font)
    d.text((W + 36, 6), "Depois de dois reparos", fill="black", font=font)
    img.paste(b2, (0, 46)); img.paste(a2, (W + 30, 46))
    d.rectangle([0, 46, W, 46 + b2.height], outline=(150, 150, 150), width=2)
    d.rectangle([W + 30, 46, 2 * W + 30, 46 + a2.height], outline=(150, 150, 150), width=2)
    img.save(figs / "exemplo_antes_depois.png", optimize=True)

    # 7. SlidesBench: dois casos; a instrução vai na legenda do artigo (impressa ficava ilegível).
    tres = ["food/slide_8", "food/slide_21"]  # dois casos escolhidos à mão entre os doze sorteados
    W3, pad, th = 900, 14, 56
    font = ImageFont.truetype(FONT, 34)
    h3 = round(W3 * 9 / 16)
    img = Image.new("RGB", (230 + len(tres) * (W3 + pad), th + 2 * (h3 + pad) + pad), "white")
    d = ImageDraw.Draw(img)
    d.text((10, th + h3 // 2 - 18), "AutoPresent", fill="black", font=font)
    d.text((10, th + h3 + pad + h3 // 2 - 18), "SlideDSL", fill="black", font=font)
    for k, caso in enumerate(tres):
        x = 230 + k * (W3 + pad)
        d.text((x + W3 // 2 - 50, 8), f"Caso {k + 1}", fill="black", font=font)
        for r, root in enumerate([ap_root, sdl_root]):
            y = th + r * (h3 + pad)
            im = render(root, caso)
            if im is None:
                d.rectangle([x, y, x + W3, y + h3], outline=(200, 0, 0), width=4)
                d.text((x + 20, y + 20), "não executou", fill=(200, 0, 0), font=font)
                continue
            im = im.resize((W3, round(im.height * W3 / im.width)))
            img.paste(im.crop((0, 0, W3, min(h3, im.height))), (x, y))
            d.rectangle([x, y, x + W3, y + h3], outline=(150, 150, 150), width=2)
    img.save(figs / "slidesbench_dois.png", optimize=True)


if __name__ == "__main__":
    main()
