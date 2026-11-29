"""Agrega juiz_<rotulo>.jsonl (juiz_sem_referencia.py) em tabela e teste pareado.

Uso: python agregar_juiz.py <pasta_resultados>   -> imprime e grava resumo_juiz.json
Médias por critério entre os slides gerados; total também com falha de geração = 0 (os 195 casos).
Teste pareado: Wilcoxon de postos sinalizados no total com falha = 0, mesmo caso nos dois sistemas.
"""
import os, sys, json, statistics as st
from scipy.stats import wilcoxon

P = sys.argv[1]
CRIT = ["text", "image", "layout", "color"]
ROT = ["autopresent_high_level", "autopresent_no_image", "slidedsl_unico_high_level", "slidedsl_unico_no_image"]


def carregar(r):
    return {(x["deck"], x["slide"]): x for x in map(json.loads, open(os.path.join(P, f"juiz_{r}.jsonl"), encoding="utf-8"))}


def total0(x, crits=CRIT):
    return sum(x[c]["score"] for c in crits) if x["gerou"] else 0.0


dados = {r: carregar(r) for r in ROT}
res = {}
for r, d in dados.items():
    g = [x for x in d.values() if x["gerou"]]
    lin = {"casos": len(d), "gerados": len(g)}
    for c in CRIT:
        lin[c] = round(st.mean(x[c]["score"] for x in g), 2)
    lin["total_gerados"] = round(st.mean(total0(x) for x in g), 2)
    lin["total_sem_imagem_gerados"] = round(st.mean(total0(x, ["text", "layout", "color"]) for x in g), 2)
    lin["total_com_falha_0"] = round(sum(total0(x) for x in d.values()) / len(d), 2)
    lin["nota_0_parse"] = sum(1 for x in g for c in CRIT if x[c]["score"] == 0)
    lin["tokens_entrada"] = sum(x.get("tokens_entrada", 0) for x in g)
    lin["tokens_saida"] = sum(x.get("tokens_saida", 0) for x in g)
    res[r] = lin

for modo in ["high_level", "no_image"]:
    a, b = dados[f"autopresent_{modo}"], dados[f"slidedsl_unico_{modo}"]
    ks = sorted(set(a) & set(b))
    for nome, crits in [("total", CRIT), ("sem_imagem", ["text", "layout", "color"])]:
        xa = [total0(a[k], crits) for k in ks]
        xb = [total0(b[k], crits) for k in ks]
        w = wilcoxon(xb, xa)
        res[f"wilcoxon_{nome}_{modo}"] = {"casos": len(ks), "sdl_maior": sum(y > x for x, y in zip(xa, xb)),
                                         "ap_maior": sum(x > y for x, y in zip(xa, xb)), "p": float(w.pvalue)}
    # só casos em que os dois geraram
    ks2 = [k for k in ks if a[k]["gerou"] and b[k]["gerou"]]
    xa = [total0(a[k]) for k in ks2]; xb = [total0(b[k]) for k in ks2]
    res[f"wilcoxon_ambos_gerados_{modo}"] = {"casos": len(ks2), "media_ap": round(st.mean(xa), 2),
                                             "media_sdl": round(st.mean(xb), 2), "p": float(wilcoxon(xb, xa).pvalue)}

json.dump(res, open(os.path.join(P, "resumo_juiz.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
