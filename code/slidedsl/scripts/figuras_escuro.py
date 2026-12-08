"""Figuras do artigo com o tema escuro (03/12/2026).

Não chama modelo nem gera conteúdo novo. Pega o texto Alto já gravado pelas bancadas (arquivo .slda, ou o
deck.json do aplicativo, que tem o mesmo conteúdo), troca só a linha do tema de "claro" para "escuro",
recompila com o compilador do repositório e renderiza com o LibreOffice. O programa python-pptx da condição A
não tem tema do SlideDSL e aparece como foi executado. As renderizações do SlidesBench ficam no tema claro,
porque foram essas imagens que os juízes avaliaram (figura 5, em figuras_revisao.py).

    .venv\\Scripts\\python scripts\\figuras_escuro.py --figs ../../academy/papers/artigo-overleaf/figs
"""

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from figuras_revisao import FONT, OUT, ROOT, pages
from slidedsl.alto import AltoDeck, print_alto

WORK = OUT / "figuras_escuro"
EXE = ROOT / ".venv" / "Scripts" / "slidedsl.exe"
TEMA = "escuro"


def compile_slda(text: str, tag: str, dossie: Path | None) -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    assert "\n  tema claro\n" in text, tag
    slda = WORK / f"{tag}.slda"
    slda.write_text(text.replace("\n  tema claro\n", f"\n  tema {TEMA}\n", 1), encoding="utf-8")
    pptx = WORK / f"{tag}.pptx"
    cmd = [str(EXE), "alto-compile", str(slda), "--out", str(pptx)]
    if dossie:
        cmd += ["--dossie", str(dossie)]
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    (WORK / f"{tag}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
    if run.returncode != 0:
        raise SystemExit(f"{tag}: o compilador recusou a recompilação\n{run.stdout}{run.stderr}")
    return pptx


def from_app(deck_json: Path, tag: str) -> Path:
    """deck.json do aplicativo -> texto Alto (mesmo conteúdo) -> recompilado no tema escuro."""
    data = json.loads(deck_json.read_text(encoding="utf-8"))
    deck = AltoDeck.model_validate({"title": data["title"], "theme": data.get("theme", "claro"),
                                   "slides": data["slides"]})
    return compile_slda(print_alto(deck), tag, None)


def slide(pptx: Path, tag: str, k: int) -> Image.Image:
    return pages(pptx, f"escuro_{tag}")[k - 1]


def label_grid(rows, path: Path, w: int, label_w: int, head: list[str] | None = None, fs=30, pad=12):
    font = ImageFont.truetype(FONT, fs)
    ncol = max(len(r[1]) for r in rows)
    fitted = [[None if im is None else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS) for im in ims]
              for _, ims in rows]
    heights = [max(im.height for im in ims if im is not None) for ims in fitted]
    th = fs + 2 * pad if head else 0
    canvas = Image.new("RGB", (label_w + ncol * (w + pad) + pad, th + sum(heights) + pad * (len(rows) + 1)), "white")
    d = ImageDraw.Draw(canvas)
    if head:
        for j, h in enumerate(head):
            d.text((label_w + pad + j * (w + pad), pad), h, fill="black", font=font)
    y = th + pad
    for (label, _), ims, h in zip(rows, fitted, heights):
        d.multiline_text((pad, y + h // 2 - fs), label, fill="black", font=font, spacing=6)
        for j, im in enumerate(ims):
            x = label_w + pad + j * (w + pad)
            canvas.paste(im, (x, y))
            d.rectangle([x, y, x + w, y + im.height], outline=(150, 150, 150), width=2)
        y += h + pad
    canvas.save(path, optimize=True)
    print("ok", path)
    return canvas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--figs", default=str(ROOT.parents[1] / "academy" / "papers" / "artigo-overleaf" / "figs"))
    figs = Path(ap.parse_args().figs)
    dossies = ROOT / "benchmark" / "dossies"

    # Mesmo pedido (git_tema) e semente 11 nas três condições da Seção 5.1.
    a = pages(OUT / "teste2" / "runs" / "git_tema__codigo__s11" / "apresentacao.pptx", "t2_git_tema_codigo_s11")
    cmin = compile_slda((OUT / "teste2_minimo" / "runs" / "git_tema__alto_minimo__s11" / "deck_0.slda")
                        .read_text(encoding="utf-8"), "git_tema_minimo_s11", dossies / "git_tema.json")
    crun = OUT / "teste3" / "runs" / "git_tema__gramatica__s11" / "deck"
    cpip = compile_slda((crun / "apresentacao.slda").read_text(encoding="utf-8"), "git_tema_gramatica_s11",
                        crun / "dossie.json")

    # 1. Abertura: slide 4 de A (estouro marcado) contra slide 4 de C-mínimo.
    W2 = 900
    sa, sc = a[3], slide(cmin, "git_tema_minimo_s11", 4)
    sa = sa.resize((W2, round(sa.height * W2 / sa.width)), Image.LANCZOS)
    sc = sc.resize((W2, round(sc.height * W2 / sc.width)), Image.LANCZOS)
    font = ImageFont.truetype(FONT, 30)
    img = Image.new("RGB", (2 * W2 + 30, max(sa.height, sc.height) + 60), "white")
    d = ImageDraw.Draw(img)
    d.text((10, 10), "Programa python-pptx escrito pelo modelo", fill="black", font=font)
    d.text((W2 + 30, 10), "Mesmo modelo escrevendo em Alto", fill="black", font=font)
    img.paste(sa, (0, 50)); img.paste(sc, (W2 + 30, 50))
    d.rectangle([0, 50, W2, 50 + sa.height], outline=(150, 150, 150), width=2)
    y0 = 50 + round(sa.height * 0.80)
    d.rectangle([4, y0, W2 - 4, 50 + sa.height - 2], outline=(220, 0, 0), width=6)
    img.save(figs / "abertura.png", optimize=True)
    print("ok", figs / "abertura.png")

    # 2. Galeria da Seção 5.1: slides 2 e 4 de cada condição (dois por linha, para o texto ficar legível);
    #    no slide 4 de A, moldura vermelha ilustrativa no estouro (a Fig. 1 de abertura saiu do artigo em 03/12).
    a4 = a[3].copy()
    d4 = ImageDraw.Draw(a4)
    lw = max(4, a4.width // 150)
    d4.rectangle([lw, round(a4.height * 0.80), a4.width - lw, a4.height - lw], outline=(220, 0, 0), width=lw)
    label_grid([("A: programa\npython-pptx", [a[1], a4]),
                ("C-mínimo:\nDSL, uma\nchamada", [slide(cmin, "git_tema_minimo_s11", k) for k in (2, 4)]),
                ("C: pipeline\ncompleto,\ngramática", [slide(cpip, "git_tema_gramatica_s11", k) for k in (2, 4)])],
               figs / "galeria_codigo.png", w=900, label_w=230, fs=34)

    # 3. Antes e depois do reparo (exemplo da Seção 3): 1ª versão do slide 5 no lugar da final.
    run = OUT / "teste3" / "runs" / "agua_detalhado__gramatica__s11" / "deck"
    calls = [json.loads(l) for l in (run / "chamadas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    first = next(r["raw"] for r in calls if r["stage"] == "slide" and r["slide"] == 5 and r["attempt"] == 0)
    final = (run / "apresentacao.slda").read_text(encoding="utf-8")
    i = final.index("  etapas {"); j = final.index("\n  }", i) + len("\n  }")
    antes = final[:i] + "\n".join("  " + l for l in first.strip().splitlines()) + final[j:]
    p_antes = compile_slda(antes, "agua_slide5_antes", run / "dossie.json")
    p_depois = compile_slda(final, "agua_slide5_depois", run / "dossie.json")
    label_grid([("", [slide(p_antes, "agua_slide5_antes", 5), slide(p_depois, "agua_slide5_depois", 5)])],
               figs / "exemplo_antes_depois.png", w=900, label_w=0,
               head=["Antes dos reparos", "Depois de dois reparos"])

    # 4. Erros que o compilador não impede (aplicativo): reserva, campo cortado, frase errada.
    t5 = OUT / "teste5_app"
    # reserva montada com os fatos (versão final do aplicativo, Qwen3 1,7B; notas: "Slide montado pelo compilador")
    res = from_app(OUT / "teste9_v077_q17" / "solar_tema__gramatica_limites+frases__s11.deck.json",
                   "app_reserva_solar_tema_s11")
    cor = from_app(t5 / "git_obrigatorio__gramatica_limites__s22.deck.json", "app_cortado_git_obrig_s22")
    fra = from_app(OUT / "teste9_v077_lora06" / "agua_obrigatorio__gramatica_limites+frases__s22.deck.json",
                   "app_frase_agua_obrig_s22")
    sl = [slide(res, "app_reserva_solar_tema_s11", 2), slide(cor, "app_cortado_git_obrig_s22", 5),
          slide(fra, "app_frase_agua_obrig_s22", 3)]
    # recortes ampliados do trecho com defeito (frações da largura e da altura do slide)
    boxes = [(0.03, 0.40, 0.66, 0.80), (0.04, 0.62, 0.50, 0.95), (0.50, 0.50, 0.99, 0.85)]
    zooms = []
    for im, (x0, y0, x1, y1) in zip(sl, boxes):
        W_, H_ = im.size
        zooms.append(im.crop((round(x0 * W_), round(y0 * H_), round(x1 * W_), round(y1 * H_))))
    w4, pad, fs = 620, 12, 30
    font = ImageFont.truetype(FONT, fs)
    fit4 = [im.resize((w4, round(im.height * w4 / im.width)), Image.LANCZOS) for im in sl]
    zf = [z.resize((w4, round(z.height * w4 / z.width)), Image.LANCZOS) for z in zooms]
    hz = max(z.height for z in zf)
    img = Image.new("RGB", (3 * (w4 + pad) + pad, fs + 3 * pad + fit4[0].height + pad + hz + pad), "white")
    d = ImageDraw.Draw(img)
    for k, (h, im, z) in enumerate(zip(["(a) Slide de reserva", "(b) Campo cortado e repetido", "(c) Frase errada"], fit4, zf)):
        x = pad + k * (w4 + pad)
        d.text((x, pad), h, fill="black", font=font)
        y = fs + 2 * pad
        img.paste(im, (x, y)); d.rectangle([x, y, x + w4, y + im.height], outline=(150, 150, 150), width=2)
        x0, y0, x1, y1 = boxes[k]
        d.rectangle([x + round(x0 * w4), y + round(y0 * im.height), x + round(x1 * w4), y + round(y1 * im.height)],
                    outline=(230, 120, 0), width=4)
        y2 = y + im.height + pad
        img.paste(z, (x, y2)); d.rectangle([x, y2, x + w4, y2 + z.height], outline=(230, 120, 0), width=4)
    img.save(figs / "erros_slidedsl.png", optimize=True)
    print("ok", figs / "erros_slidedsl.png")

    # 5. SlidesBench (tema claro: são as renderizações que os juízes viram), um caso por linha, sem cortar o slide.
    from figuras_revisao import BENCH
    casos = [("Caso 1\ngeral", "high_level", "food/slide_8"), ("Caso 2\ngeral", "high_level", "food/slide_21"),
             ("Caso 3\ndetalhada", "no_image", "food/slide_21")]
    W5, pad, fs = 900, 14, 34
    font = ImageFont.truetype(FONT, fs)
    rows = []
    for label, modo, caso in casos:
        ims = []
        for root in (BENCH / "bench" / modo, BENCH / "bench_sdl" / "unico" / modo):
            p = root / caso / "render.png"
            ims.append(Image.open(p).convert("RGB").resize((W5, round(Image.open(p).height * W5 / Image.open(p).width)),
                                                           Image.LANCZOS) if p.exists() else None)
        rows.append((label, ims))
    heights = [max([im.height for im in ims if im is not None] + [round(W5 * 9 / 16)]) for _, ims in rows]
    lw = 200
    img = Image.new("RGB", (lw + 2 * (W5 + pad), fs + 3 * pad + sum(heights) + pad * len(rows)), "white")
    d = ImageDraw.Draw(img)
    for j, h in enumerate(["AutoPresent", "SlideDSL"]):
        d.text((lw + j * (W5 + pad) + W5 // 2 - 90, pad), h, fill="black", font=font)
    y = fs + 3 * pad
    for (label, ims), h in zip(rows, heights):
        d.multiline_text((pad, y + h // 2 - fs), label, fill="black", font=font, spacing=6)
        for j, im in enumerate(ims):
            x = lw + j * (W5 + pad)
            if im is None:
                d.rectangle([x, y, x + W5, y + round(W5 * 9 / 16)], outline=(200, 0, 0), width=4)
                d.text((x + 20, y + 20), "programa não executou", fill=(200, 0, 0), font=font)
                continue
            img.paste(im, (x, y))
            d.rectangle([x, y, x + W5, y + im.height], outline=(150, 150, 150), width=2)
        y += h + pad
    img.save(figs / "slidesbench_dois.png", optimize=True)
    print("ok", figs / "slidesbench_dois.png")

if __name__ == "__main__":
    main()
