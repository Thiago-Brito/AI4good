"""Agrega metricas + logs de geracao e monta folhas de contato lado a lado.

Uso: python agregar.py <dir_resultados>
Le saida/met_<sistema>_<modo>.jsonl, saida/bench*/<modo>/gen_log.jsonl e exec.jsonl.
Escreve <dir_resultados>/resumo.json, tabela.md e contato_<modo>.png.
"""
import os, sys, json, random, statistics as st
import pymupdf as fitz

S = r"D:\concorrentes\saida"
out_dir = sys.argv[1]
os.makedirs(out_dir, exist_ok=True)
CONF = [("autopresent", "high_level", os.path.join(S, "bench", "high_level"), "slide.pptx"),
        ("autopresent", "no_image", os.path.join(S, "bench", "no_image"), "slide.pptx"),
        ("slidedsl_unico", "high_level", os.path.join(S, "bench_sdl", "unico", "high_level"), "apresentacao.pptx"),
        ("slidedsl_unico", "no_image", os.path.join(S, "bench_sdl", "unico", "no_image"), "apresentacao.pptx"),
        ("slidedsl_padrao", "high_level", os.path.join(S, "bench_sdl", "padrao", "high_level"), "apresentacao.pptx"),
        ("slidedsl_padrao", "no_image", os.path.join(S, "bench_sdl", "padrao", "no_image"), "apresentacao.pptx")]


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if os.path.exists(p) else []


def pct(n, d):
    return round(100.0 * n / d, 1) if d else None


resumo = {}
for sis, modo, raiz, _ in CONF:
    met = jl(os.path.join(S, f"met_{sis}_{modo}.jsonl"))
    gen = jl(os.path.join(raiz, "gen_log.jsonl"))
    if not met:
        continue
    n = len(met)
    ok = [m for m in met if m["gerou"]]
    limpo = [m for m in ok if not m["texto_fora"] and not m["colisao_texto"] and not m["vazio"]
             and not m.get("repeticao")]
    tempos = [g["seconds"] for g in gen]
    r = {"casos": n, "gerou_pct": pct(len(ok), n),
         "texto_fora_pct_dos_gerados": pct(sum(m["texto_fora"] for m in ok), len(ok)),
         "colisao_pct_dos_gerados": pct(sum(1 for m in ok if m["colisao_texto"]), len(ok)),
         "fonte_pequena_pct_dos_gerados": pct(sum(m["fonte_pequena"] for m in ok), len(ok)),
         "vazio_pct_dos_gerados": pct(sum(m["vazio"] for m in ok), len(ok)),
         "repeticao_pct_dos_gerados": pct(sum(m.get("repeticao", 0) for m in ok), len(ok)),
         "limpo_pct_do_total": pct(len(limpo), n),
         "palavras_mediana": st.median([m["palavras"] for m in ok]) if ok else None,
         "com_imagem_pct_dos_gerados": pct(sum(1 for m in ok if m["imagens"]), len(ok)),
         "tempo_mediano_s": round(st.median(tempos), 1) if tempos else None,
         "tempo_total_min": round(sum(tempos) / 60, 1) if tempos else None}
    if sis == "autopresent":
        ex = jl(os.path.join(raiz, "exec.jsonl"))
        erros = {}
        for e in ex:
            if not e["executou"]:
                erros[e["erro_tipo"] or "?"] = erros.get(e["erro_tipo"] or "?", 0) + 1
        r["erros_execucao"] = dict(sorted(erros.items(), key=lambda kv: -kv[1]))
        r["tokens_saida_mediana"] = st.median([g["new_tokens"] for g in gen]) if gen else None
        r["chamadas_por_slide"] = 1
    else:
        r["validos_pct"] = pct(sum(1 for g in gen if g.get("valido")), len(gen)) if gen else None
        ch = [g["chamadas"] for g in gen if g.get("chamadas")]
        r["chamadas_mediana"] = st.median(ch) if ch else None
        to = [g["tokens_out"] for g in gen if g.get("tokens_out")]
        r["tokens_saida_mediana"] = st.median(to) if to else None
        tipos = {}
        for g in gen:
            tipos[g.get("tipo") or "?"] = tipos.get(g.get("tipo") or "?", 0) + 1
        r["tipos_de_slide"] = dict(sorted(tipos.items(), key=lambda kv: -kv[1]))
        falhas = {}
        for g in gen:
            if not g["gerou"]:
                k = (g.get("saida") or ["?"])[-1][:80]
                falhas[k] = falhas.get(k, 0) + 1
        r["falhas"] = falhas
    resumo[f"{sis}/{modo}"] = r

json.dump(resumo, open(os.path.join(out_dir, "resumo.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
linhas = ["| métrica | " + " | ".join(resumo) + " |", "|---|" + "---|" * len(resumo)]
chaves = [k for k in next(iter(resumo.values())).keys()] if resumo else []
todas = []
for r in resumo.values():
    for k in r:
        if k not in todas:
            todas.append(k)
for k in todas:
    linhas.append(f"| {k} | " + " | ".join(str(r.get(k, "—")) for r in resumo.values()) + " |")
open(os.path.join(out_dir, "tabela.md"), "w", encoding="utf-8").write("\n".join(linhas) + "\n")
print("\n".join(linhas))

# folhas de contato: mesmos 12 casos sorteados (semente fixa), AutoPresent em cima, SlideDSL embaixo
import glob
EX = r"D:\concorrentes\AutoPresent\slidesbench\examples"
casos = sorted(os.path.relpath(c, EX) for c in glob.glob(os.path.join(EX, "*", "slide_*")))
amostra = random.Random(20261128).sample(casos, 12)
json.dump(amostra, open(os.path.join(out_dir, "amostra_contato.json"), "w"), indent=1)
for modo in ("high_level", "no_image"):
    cw, ch, pad = 320, 180, 6
    doc = fitz.open()
    page = doc.new_page(width=12 * (cw + pad) + pad, height=2 * (ch + pad) + pad + 40)
    for row, (sis, raiz) in enumerate([("AutoPresent", os.path.join(S, "bench", modo)),
                                       ("SlideDSL (slide unico)", os.path.join(S, "bench_sdl", "unico", modo))]):
        page.insert_text((pad, 14 + row * (ch + pad + 20)), f"{sis} ({modo})", fontsize=11)
        for i, c in enumerate(amostra):
            x, y = pad + i * (cw + pad), 20 + row * (ch + pad + 20)
            rect = fitz.Rect(x, y, x + cw, y + ch)
            png = os.path.join(raiz, c, "render.png")
            if os.path.exists(png):
                page.insert_image(rect, filename=png, keep_proportion=True)
            else:
                page.draw_rect(rect, color=(0.8, 0, 0))
                page.insert_text((x + 8, y + 20), "falhou", fontsize=12, color=(0.8, 0, 0))
            page.draw_rect(rect, color=(0.6, 0.6, 0.6), width=0.5)
    page.get_pixmap(dpi=110).save(os.path.join(out_dir, f"contato_{modo}.png"))
print("ok", out_dir)
