"""Análise de sensibilidade à dependência entre observações (artigo SlideDSL, 04/12/2026).

Não altera nenhum resultado original: só lê os registros e grava em code/slidedsl/outputs/sensibilidade/.

Para cada comparação principal do artigo, refaz a diferença com o agrupamento natural dos dados:
- nos nossos pedidos, o grupo é o pedido (12 grupos; as duas sementes ficam juntas);
- no SlidesBench, o grupo é a apresentação original (10 grupos, campo "deck").

Em cada comparação:
- estimativa: diferença média agrupada (soma das diferenças / número de pares), igual à do artigo;
- IC95%: bootstrap percentil de grupos inteiros, 10.000 reamostragens, semente fixa;
- p: teste exato de troca de sinais nos totais por grupo (todas as 2^G combinações). Sob a hipótese nula
  de nenhuma diferença entre as condições, o total das diferenças de cada grupo tem distribuição simétrica
  em torno de zero e os grupos são independentes entre si; trocar o sinal do total de um grupo equivale a
  trocar os rótulos das condições dentro dele. O menor p possível é 2/2^G (0,00049 com 12 grupos;
  0,00195 com 10).
- ponderação: a estatística soma os totais dos grupos, então cada grupo pesa pelo número de pares que tem
  (no SlidesBench, pelo número de slides da apresentação). Também damos a versão com peso igual por grupo
  (média das médias), para ver se uma apresentação grande domina o resultado.
- para comparação, o p original (McNemar exato ou Wilcoxon pareado, pares tratados como independentes).

Executar da raiz do workspace com o Python do projeto:
  code\\slidedsl\\.venv\\Scripts\\python tools\\sensibilidade_dependencia.py
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "code" / "slidedsl"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from analise_teste2 import group_a, group_c  # noqa: E402
from analise_teste3 import mcnemar_exact  # noqa: E402
from format_cost import wilcoxon  # noqa: E402

B = 10_000
SEED = 20261204
OUT = ROOT / "outputs" / "sensibilidade"


def cluster_stats(pairs: dict, label: str, kind: str, orig_p=None) -> dict:
    """pairs: {(grupo, unidade): diferença}. kind: 'binaria' ou 'quantidade'."""
    groups: dict = {}
    for (g, _), d in pairs.items():
        groups.setdefault(g, []).append(d)
    keys = sorted(groups)
    tot = [sum(groups[k]) for k in keys]
    n = [len(groups[k]) for k in keys]
    N = sum(n)
    est = sum(tot) / N
    eq = sum(t / m for t, m in zip(tot, n)) / len(keys)
    rng = random.Random(SEED)
    boots, boots_eq = [], []
    G = len(keys)
    for _ in range(B):
        idx = [rng.randrange(G) for _ in range(G)]
        boots.append(sum(tot[i] for i in idx) / sum(n[i] for i in idx))
        boots_eq.append(sum(tot[i] / n[i] for i in idx) / G)
    boots.sort(); boots_eq.sort()
    ci = (boots[int(0.025 * B)], boots[int(0.975 * B) - 1])
    ci_eq = (boots_eq[int(0.025 * B)], boots_eq[int(0.975 * B) - 1])
    obs, obs_eq = abs(sum(tot)), abs(sum(t / m for t, m in zip(tot, n)))
    hits = hits_eq = 0
    combos = 0
    for signs in itertools.product((1, -1), repeat=G):
        combos += 1
        if abs(sum(s * t for s, t in zip(signs, tot))) >= obs - 1e-12:
            hits += 1
        if abs(sum(s * t / m for s, t, m in zip(signs, tot, n))) >= obs_eq - 1e-12:
            hits_eq += 1
    return {"comparacao": label, "tipo": kind, "grupos": G, "pares": N,
            "diferenca": est, "ic95_bootstrap_grupos": ci, "p_troca_sinais": hits / combos,
            "diferenca_peso_igual": eq, "ic95_peso_igual": ci_eq, "p_troca_sinais_peso_igual": hits_eq / combos,
            "grupos_com_diferenca_positiva": sum(t > 0 for t in tot),
            "grupos_com_diferenca_negativa": sum(t < 0 for t in tot),
            "p_original": orig_p}


def paired_binary(a: dict, b: dict, label: str) -> dict:
    keys = sorted(set(a) & set(b))
    so_b = sum(1 for k in keys if b[k] and not a[k]); so_a = sum(1 for k in keys if a[k] and not b[k])
    pairs = {k: int(b[k]) - int(a[k]) for k in keys}
    r = cluster_stats(pairs, label, "binaria", mcnemar_exact(so_a, so_b))
    r["discordantes"] = {"so_segunda": so_b, "so_primeira": so_a}
    r["contagens"] = {"primeira": sum(map(bool, (a[k] for k in keys))), "segunda": sum(map(bool, (b[k] for k in keys)))}
    return r


def paired_quant(a: dict, b: dict, label: str) -> dict:
    keys = sorted(set(a) & set(b))
    pairs = {k: b[k] - a[k] for k in keys}
    w = wilcoxon([b[k] for k in keys], [a[k] for k in keys])
    r = cluster_stats(pairs, label, "quantidade", w.get("p") if isinstance(w, dict) else w)
    r["medias"] = {"primeira": sum(a[k] for k in keys) / len(keys), "segunda": sum(b[k] for k in keys) / len(keys)}
    return r


def csv_rows(path: Path) -> dict:
    rows = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows[r["run_id"]] = r
    return rows


def jl(p: Path) -> list:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def main():
    res = []
    # ---- 5.1: A x C-mínimo x C (estrito) e tokens
    out = ROOT / "outputs"
    A = group_a(out / "teste2", 6)
    M = group_a(out / "teste2_minimo", 6)
    CG = group_c(out / "teste3", "gramatica", 6, out / "teste3_recompilado")
    CJ = group_c(out / "teste3", "json", 6, out / "teste3_recompilado")
    est = lambda g: {k: v["estrito"] for k, v in g.items()}
    res.append(paired_binary(est(A), est(M), "5.1 válida (estrito): C-mínimo − A"))
    res.append(paired_binary(est(A), est(CG), "5.1 válida (estrito): C gramática − A"))
    res.append(paired_binary(est(A), est(CJ), "5.1 válida (estrito): C JSON − A"))
    res.append(paired_binary({k: v["valido"] for k, v in M.items()}, {k: v["valido"] for k, v in A.items()},
                             "5.1 válida (estrutural): A − C-mínimo"))
    res.append(paired_quant({k: v["tin"] + v["tout"] for k, v in A.items()},
                            {k: v["tin"] + v["tout"] for k, v in M.items()}, "5.1 tokens totais: C-mínimo − A"))
    res.append(paired_quant({k: v["tout"] for k, v in A.items()}, {k: v["tout"] for k, v in M.items()},
                            "5.1 tokens gerados: C-mínimo − A"))
    # ---- 5.2: exportadas por modo
    t3 = csv_rows(out / "teste3" / "results.csv")
    by = {m: {(r["request_id"], r["seed"]): r["valido"] == "True" for r in t3.values() if r["condition"] == m}
          for m in ("direto", "json", "gramatica")}
    res.append(paired_binary(by["direto"], by["gramatica"], "5.2 exportadas: gramática − sem restrição"))
    res.append(paired_binary(by["direto"], by["json"], "5.2 exportadas: JSON Schema − sem restrição"))
    num3 = lambda m, f: {(r["request_id"], r["seed"]): f(r) for r in t3.values() if r["condition"] == m}
    for rot, f in (("tokens de saída", lambda r: float(r["tokens_saida"])),
                   ("tempo total (s)", lambda r: float(r["wall_ms"]) / 1000),
                   ("tokens totais", lambda r: float(r["tokens_entrada"]) + float(r["tokens_saida"]))):
        res.append(paired_quant(num3("json", f), num3("gramatica", f), f"5.2 {rot}: gramática − JSON Schema"))
    # ---- 5.4: completas
    t5 = csv_rows(out / "teste5_app" / "results.csv")
    comp = lambda r: r["status"] == "success" and r["valido"] == "true" and float(r["slides_compilador"] or 0) == 0
    by5 = {m: {(r["request_id"], r["seed"]): comp(r) for r in t5.values() if r["mode"] == m}
           for m in ("json", "gramatica", "gramatica_limites")}
    res.append(paired_binary(by5["gramatica"], by5["gramatica_limites"], "5.4 completas: gramática com limites do compilador − com limites genéricos"))
    res.append(paired_binary(by5["json"], by5["gramatica_limites"], "5.4 completas: gramática com limites do compilador − JSON Schema"))
    # ---- 5.5: bancada 0.7.7
    t9 = {m: csv_rows(out / f"teste9_v077_{m}" / "results.csv") for m in ("q17", "q06", "lora06")}
    c9 = {m: {(r["request_id"], r["seed"]): r["slides_compilador"] == "0" for r in t9[m].values()} for m in t9}
    tm9 = {m: {(r["request_id"], r["seed"]): float(r["celular_min"]) for r in t9[m].values()} for m in t9}
    res.append(paired_binary(c9["q17"], c9["lora06"], "5.5 completas: 0,6B ajustado − 1,7B"))
    res.append(paired_binary(c9["q06"], c9["lora06"], "5.5 completas: 0,6B ajustado − 0,6B"))
    res.append(paired_quant(tm9["q17"], tm9["lora06"], "5.5 tempo projetado (min): 0,6B ajustado − 1,7B"))
    res.append(paired_quant(tm9["q06"], tm9["lora06"], "5.5 tempo projetado (min): 0,6B ajustado − 0,6B"))
    # ---- 5.3: SlidesBench, grupo = apresentação original
    S = out / "comparacao_autopresent" / "20261129"
    for modo in ("high_level", "no_image"):
        def limpo(m):
            return bool(m["gerou"] and not m["texto_fora"] and not m["colisao_texto"] and not m["vazio"] and not m.get("repeticao"))
        ap = {(m["deck"], m["slide"]): limpo(m) for m in jl(S / f"met_autopresent_{modo}.jsonl")}
        sd = {(m["deck"], m["slide"]): limpo(m) for m in jl(S / f"met_slidedsl_unico_{modo}.jsonl")}
        res.append(paired_binary(ap, sd, f"5.3 slide limpo ({modo}): SlideDSL − AutoPresent"))
        fa = {(r["deck"], r["slide"]): r for r in jl(S / f"fidelidade_autopresent_{modo}.jsonl") if r.get("gerou") and not r.get("invalido")}
        fs = {(r["deck"], r["slide"]): r for r in jl(S / f"fidelidade_slidedsl_unico_{modo}.jsonl") if r.get("gerou") and not r.get("invalido")}
        for nota in ("content", "visual"):
            res.append(paired_quant({k: fa[k][nota] for k in fa}, {k: fs[k][nota] for k in fs},
                                    f"5.3 juiz de fidelidade, {nota} ({modo}): SlideDSL − AutoPresent"))
        def total0(r):
            return sum(r[c]["score"] for c in ("text", "image", "layout", "color")) if r.get("gerou") else 0
        ja = {(r["deck"], r["slide"]): total0(r) for r in jl(S / f"juiz_autopresent_{modo}.jsonl")}
        js = {(r["deck"], r["slide"]): total0(r) for r in jl(S / f"juiz_slidedsl_unico_{modo}.jsonl")}
        res.append(paired_quant(ja, js, f"5.3 juiz de imagem, total com 0 para não gerado ({modo}): SlideDSL − AutoPresent"))
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"metodo": __doc__, "reamostragens": B, "semente": SEED}
    (OUT / "sensibilidade.json").write_text(json.dumps({"meta": meta, "resultados": res}, ensure_ascii=False, indent=1), "utf-8")
    lines = ["| Comparação | G | pares | diferença | IC95% (grupos) | p troca de sinais | p original | dif. peso igual [IC] | p peso igual |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        f = (lambda x: f"{x:.3f}") if r["tipo"] == "binaria" or abs(r["diferenca"]) < 100 else (lambda x: f"{x:.0f}")
        po = r["p_original"]
        lines.append(f"| {r['comparacao']} | {r['grupos']} | {r['pares']} | {f(r['diferenca'])} | "
                     f"[{f(r['ic95_bootstrap_grupos'][0])}; {f(r['ic95_bootstrap_grupos'][1])}] | {r['p_troca_sinais']:.4f} | "
                     f"{po if po is None else f'{po:.2g}'} | {f(r['diferenca_peso_igual'])} [{f(r['ic95_peso_igual'][0])}; {f(r['ic95_peso_igual'][1])}] | "
                     f"{r['p_troca_sinais_peso_igual']:.4f} |")
    (OUT / "sensibilidade.md").write_text("\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
