"""Intervalos de 95% para os experimentos E1 (AutoPresent no SlidesBench) e E2 (python-pptx x SlideDSL).

Não roda modelo nem juiz: só lê os resultados por caso já gravados.
- proporções: intervalo de Wilson;
- médias e diferenças pareadas: bootstrap por caso (10.000 reamostragens, semente 20261129).

Uso: python experiments/comparacao/ic95.py [dir_E1] [analise_E2.json]
"""
import json
import math
import os
import random
import sys

E1 = sys.argv[1] if len(sys.argv) > 1 else "outputs/comparacao_autopresent/20261129"
E2 = sys.argv[2] if len(sys.argv) > 2 else "outputs/teste2/analise.json"
B = 10_000
SEMENTE = 20261129


def jl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - m, c + m


def boot_media(xs, rng):
    n = len(xs)
    ms = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    return sum(xs) / n, ms[int(0.025 * B)], ms[int(0.975 * B) - 1]


def pct(t):
    return f"{100 * t[0]:.1f}% [{100 * t[1]:.1f}; {100 * t[2]:.1f}]"


def num(t):
    return f"{t[0]:.2f} [{t[1]:.2f}; {t[2]:.2f}]"


def chave(r):
    return (r["deck"], r["slide"])


def e1():
    rng = random.Random(SEMENTE)
    print("## E1 · SlideDSL x AutoPresent no SlidesBench (195 casos por modo)\n")
    print("| modo | sistema | gerou | limpo (do total) |")
    print("|---|---|---|---|")
    for modo in ("high_level", "no_image"):
        for sis, rot in (("autopresent", "AutoPresent"), ("slidedsl_unico", "SlideDSL unico"),
                         ("slidedsl_padrao", "SlideDSL padrao")):
            met = jl(os.path.join(E1, f"met_{sis}_{modo}.jsonl"))
            n = len(met)
            g = sum(1 for m in met if m["gerou"])
            limpo = sum(1 for m in met if m["gerou"] and not m["texto_fora"] and not m["colisao_texto"]
                        and not m["vazio"] and not m.get("repeticao"))
            print(f"| {modo} | {rot} | {pct(wilson(g, n))} | {pct(wilson(limpo, n))} |")

    print("\n| modo | nota (0–5), entre os gerados | AutoPresent | SlideDSL unico | diferença SDL − AP, só onde os dois geraram |")
    print("|---|---|---|---|---|")
    for modo in ("high_level", "no_image"):
        ap = {chave(r): r for r in jl(os.path.join(E1, f"fidelidade_autopresent_{modo}.jsonl"))
              if r.get("gerou") and not r.get("invalido")}
        sd = {chave(r): r for r in jl(os.path.join(E1, f"fidelidade_slidedsl_unico_{modo}.jsonl"))
              if r.get("gerou") and not r.get("invalido")}
        ambos = sorted(set(ap) & set(sd))
        for nota, rot in (("content", "fidelidade: conteúdo"), ("visual", "fidelidade: elementos visuais")):
            a = boot_media([ap[k][nota] for k in ap], rng)
            s = boot_media([sd[k][nota] for k in sd], rng)
            d = boot_media([sd[k][nota] - ap[k][nota] for k in ambos], rng)
            print(f"| {modo} | {rot} | {num(a)} | {num(s)} | {num(d)} (n = {len(ambos)}) |")

        def total(r):
            return sum(r[c]["score"] for c in ("text", "image", "layout", "color"))

        def sem_img(r):
            return sum(r[c]["score"] for c in ("text", "layout", "color"))

        ja = {chave(r): r for r in jl(os.path.join(E1, f"juiz_autopresent_{modo}.jsonl")) if r.get("gerou")}
        js = {chave(r): r for r in jl(os.path.join(E1, f"juiz_slidedsl_unico_{modo}.jsonl")) if r.get("gerou")}
        ambos = sorted(set(ja) & set(js))
        for f, rot in ((total, "juiz oficial: total (0–20)"), (sem_img, "juiz oficial: sem imagem (0–15)")):
            a = boot_media([f(ja[k]) for k in ja], rng)
            s = boot_media([f(js[k]) for k in js], rng)
            d = boot_media([f(js[k]) - f(ja[k]) for k in ambos], rng)
            print(f"| {modo} | {rot} | {num(a)} | {num(s)} | {num(d)} (n = {len(ambos)}) |")


def e2():
    g = json.load(open(E2, encoding="utf-8"))["grupos"]
    print("\n## E2 · o modelo escreve python-pptx x SlideDSL (12 pedidos x 2 sementes)\n")
    print("| condição | válido estrutural | válido estrito | tokens de saída (IC do bootstrap já gravado) | tempo (s) |")
    print("|---|---|---|---|---|")
    for k, rot in (("A_codigo", "A: código"), ("C_minimo", "C-mín.: Alto, 1 chamada"),
                   ("C_gramatica", "C: pipeline, GBNF"), ("C_json", "C: pipeline, JSON")):
        if k not in g:
            continue
        r = g[k]
        n = r["execucoes"]
        ts = r.get("tokens_saida_ic95") or [float("nan")] * 2
        tp = r.get("tempo_ic95") or [float("nan")] * 2
        print(f"| {rot} | {pct(wilson(r['validos'], n))} | {pct(wilson(r['validos_estritos'], n))} | "
              f"{r['tokens_saida']} [{ts[0]:.0f}; {ts[1]:.0f}] | {r['tempo_s']} [{tp[0]:.1f}; {tp[1]:.1f}] |")
    print("\nnota: no E2 as 24 execuções são 12 pedidos x 2 sementes, não 24 casos independentes;"
          " o intervalo de Wilson trata cada execução como independente e por isso é otimista.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    e1()
    e2()
