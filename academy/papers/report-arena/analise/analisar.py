"""Análise da arena (code/arena-ia) para o relatório técnico report-arena.tex.

Lê a execução versionada (E6, code/arena-ia/exemplo) e, se existirem, as execuções
locais E1 (API) e E4 (Codex + Cidadão sem filtro) em outputs/arena-ia/.
Gera figuras em ../figs/ e macros/tabelas LaTeX em ../gerado/.

    python academy/papers/report-arena/analise/analisar.py
"""
from __future__ import annotations

import difflib
import json
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
E6 = RAIZ / "code" / "arena-ia" / "exemplo"
E1 = RAIZ / "outputs" / "arena-ia" / "20261129_194727"
E4 = RAIZ / "outputs" / "arena-ia" / "20261129_201721"
FIGS, GER = AQUI.parent / "figs", AQUI.parent / "gerado"
FIGS.mkdir(exist_ok=True)
GER.mkdir(exist_ok=True)

AZUL, LARANJA, VERDE, CINZA, VERMELHO, ROXO = "#2b6cb0", "#dd6b20", "#2f855a", "#718096", "#c53030", "#6b46c1"
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 150, "savefig.bbox": "tight"})
CEN = ("distopia", "utopia")
TROCA_UTOPIA = 7  # rodada a partir da qual a utopia usou a configuração econômica


# ----------------------------------------------------------------------------- leitura
def rodadas(pasta: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pasta.glob("rodada_*.json"))]


def eventos(pasta: Path) -> list[dict]:
    arq = pasta / "eventos.jsonl"
    return [json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines()] if arq.exists() else []


def config(cen: str, n: int) -> str:
    return "B" if (cen == "utopia" and n >= TROCA_UTOPIA) else "A"


R = {c: rodadas(E6 / c) for c in CEN}
EV = {c: eventos(E6 / c) for c in CEN}
MAN = json.loads((E6 / "manifest.json").read_text(encoding="utf-8"))


def palavras(t: str) -> list[str]:
    return re.findall(r"\w+", t.lower())


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, palavras(a), palavras(b), autojunk=False).ratio()


def mascarar(t: str, foco: str) -> str:
    for w in set(palavras(foco)):
        if len(w) > 3:
            t = re.sub(rf"\b{re.escape(w)}\w*", "<foco>", t, flags=re.I)
    return t


# ----------------------------------------------------------------------------- métricas
num: dict[str, object] = {}

# 1) uso por agente e por configuração (A = original, B = econômica)
por_agente = defaultdict(lambda: defaultdict(list))
desperdicio = 0
for c in CEN:
    vistos = {}
    for i, e in enumerate(EV[c]):
        vistos[(e["rodada"], e["agente"], e.get("parametros", {}).get("temperatura") or
                e.get("parametros", {}).get("options", {}).get("temperature"))] = i
    for i, e in enumerate(EV[c]):
        ag = e["agente"].replace("_sintese", "sintese")
        cfg = "S" if ag == "sintese" else config(c, e["rodada"])
        por_agente[(ag, cfg)]["seg"].append(e["segundos"])
        por_agente[(ag, cfg)]["ent"].append(e["uso"]["entrada"])
        por_agente[(ag, cfg)]["cache"].append(e["uso"]["entrada_cache"])
        por_agente[(ag, cfg)]["sai"].append(e["uso"]["saida"])
        por_agente[(ag, cfg)]["rac"].append(e["uso"]["raciocinio"])
        por_agente[(ag, cfg)]["buscas"].append(sum(1 for b in e["buscas"] if b["tipo"] == "search"))

ordem_ag = ["pesquisador", "utopista", "distopista", "cidadao", "juiz"]
nome_ag = {"pesquisador": "Pesquisador", "utopista": "Utopista", "distopista": "Distopista",
           "cidadao": "Cidadão (local)", "juiz": "Juiz", "sintese": "Juiz (sínteses)"}
linhas = []
for ag in ordem_ag:
    for cfg in ("A", "B"):
        d = por_agente.get((ag, cfg))
        if not d:
            continue
        linhas.append((ag, cfg, len(d["seg"]), st.mean(d["seg"]), st.median(d["seg"]),
                       st.mean(d["ent"]), st.mean(d["cache"]) / max(1, st.mean(d["ent"])),
                       st.mean(d["sai"]), st.mean(d["rac"])))
with open(GER / "tab_agentes.tex", "w", encoding="utf-8") as f:
    for ag, cfg, n, ms, md, me, fc, mo, mr in linhas:
        def v(x):
            return f"{x:.1f}".replace(".", "{,}")
        f.write(f"{nome_ag[ag]} & {cfg} & {n} & {v(ms)} & {v(md)} & {v(me/1000)} & "
                f"{fc*100:.0f}\\% & {mo:.0f} & {mr:.0f} \\\\\n")

# 2) por rodada
serie = {}
for c in CEN:
    s = defaultdict(list)
    tok_r = defaultdict(int)
    seg_r = defaultdict(float)
    for e in EV[c]:
        if e["agente"] != "_sintese":
            tok_r[e["rodada"]] += e["uso"]["entrada"] if e.get("backend") != "ollama" else 0
            seg_r[e["rodada"]] += e["segundos"]
    for r in R[c]:
        v = r["veredito"]
        s["n"].append(r["n"])
        s["U"].append(v["nota_utopista"])
        s["D"].append(v["nota_distopista"])
        s["plaus"].append(v["cenario_mais_plausivel"])
        s["buscas"].append(sum(1 for b in r["buscas"] if b["tipo"] == "search"))
        s["fontes"].append(sum(1 for f in r["fontes"] if f["citada"]))
        s["sem_fonte"].append(len(v["alegacoes_sem_fonte"]))
        s["tent"].append(len(r.get("cidadao_tentativas") or []))
        s["tok"].append(tok_r[r["n"]])
        s["seg"].append(seg_r[r["n"]])
        cit = [len(set(re.findall(r"\[F\d+\]", r["falas"][a]))) for a in r["ordem"]]
        s["cit"].append(st.mean(cit))
    serie[c] = s

for c in CEN:
    s = serie[c]
    num[f"{c}_empates"] = s["plaus"].count("empate")
    num[f"{c}_plaus"] = dict(Counter(s["plaus"]))
    num[f"{c}_U_medio"] = round(st.mean(s["U"]), 2)
    num[f"{c}_D_medio"] = round(st.mean(s["D"]), 2)
    num[f"{c}_buscas"] = sum(s["buscas"])
    num[f"{c}_fontes"] = sum(s["fontes"])
    num[f"{c}_sem_fonte"] = sum(s["sem_fonte"])
    num[f"{c}_cit_media"] = round(st.mean(s["cit"]), 2)
    num[f"{c}_seg_rodada_med"] = round(st.median(s["seg"]), 1)

ua = [t for c in CEN for n, t in zip(serie[c]["n"], serie[c]["tok"]) if config(c, n) == "A"]
ub = [t for n, t in zip(serie["utopia"]["n"], serie["utopia"]["tok"]) if n >= TROCA_UTOPIA]
num["tok_rodada_A"] = round(st.mean(ua))
num["tok_rodada_B"] = round(st.mean(ub))
sa = [t for c in CEN for n, t in zip(serie[c]["n"], serie[c]["seg"]) if config(c, n) == "A"]
sb = [t for n, t in zip(serie["utopia"]["n"], serie["utopia"]["seg"]) if n >= TROCA_UTOPIA]
num["seg_rodada_A"] = round(st.mean(sa), 1)
num["seg_rodada_B"] = round(st.mean(sb), 1)

# totais
tot = defaultdict(int)
for c in CEN:
    for k, v in MAN["por_cenario"][c]["uso_total"].items():
        tot[k] += v
    for k, v in MAN["por_cenario"][c]["uso_local_ollama"].items():
        tot["local_" + k] += v
num["totais"] = dict(tot)
num["seg_total_soma"] = round(sum(e["segundos"] for c in CEN for e in EV[c]))

# 3) Cidadão: filtro e evolução
motivos = Counter()
for c in CEN:
    for r in R[c]:
        for t in r.get("cidadao_tentativas") or []:
            for p in t["problemas"]:
                motivos[p.split(" (")[0].split(" ")[0]] += 1
num["cid_motivos"] = dict(motivos)
num["cid_rodadas_retentativa"] = {c: sum(1 for t in serie[c]["tent"] if t > 1) for c in CEN}
num["cid_rejeitadas_final"] = {c: sum(1 for r in R[c] if r.get("cidadao_tentativas")
                                      and not r["cidadao_tentativas"][-1]["aceita"]) for c in CEN}


def duvida(t: str) -> str:
    p = [x.strip() for x in t.strip().split("\n") if x.strip()]
    return p[-1] if p else ""


def evol_duvida(rs: list[dict]) -> list[float]:
    out, prev = [], []
    for r in rs:
        d = duvida(r.get("cidadao", ""))
        out.append(max((difflib.SequenceMatcher(None, d.lower(), p.lower()).ratio() for p in prev), default=0))
        prev.append(d)
    return out


evo = {c: evol_duvida(R[c]) for c in CEN}
evo_e4 = evol_duvida(rodadas(E4)) if E4.exists() else []
num["cid_sim_duvida_media"] = {c: round(st.mean(evo[c][1:]), 2) for c in CEN}
num["cid_sim_duvida_e4"] = round(st.mean(evo_e4[1:]), 2) if evo_e4 else None

# 4) variação entre rodadas por componente (tema mascarado)
comp = {}
for c in CEN:
    rs = R[c]
    cons, contra = rs[0]["ordem"]
    textos = {
        "Juiz: análise": [mascarar(r["veredito"]["analise"], r["foco"]) for r in rs],
        "Juiz: pergunta": [mascarar(r["veredito"]["pergunta_proxima_rodada"], r["foco"]) for r in rs],
        "Construtor": [mascarar(r["falas"][cons], r["foco"]) for r in rs],
        "Contraponto": [mascarar(r["falas"][contra], r["foco"]) for r in rs],
        "Cidadão (local)": [mascarar(r["cidadao"], r["foco"]) for r in rs],
        "Dossiê": [mascarar(r["dossie"], r["foco"]) for r in rs],
    }
    comp[c] = {k: st.mean(sim(v[i], v[j]) for i in range(len(v)) for j in range(i + 1, len(v)))
               for k, v in textos.items()}
num["sim_componentes"] = {c: {k: round(v, 3) for k, v in d.items()} for c, d in comp.items()}

# matriz de similaridade do construtor da distopia
cons = R["distopia"][0]["ordem"][0]
tx = [mascarar(r["falas"][cons], r["foco"]) for r in R["distopia"]]
M = np.array([[sim(a, b) for b in tx] for a in tx])

# 5) eixos: em quantas rodadas o Juiz nomeia cada polo
polos = {"rapido_lento": ("rápid", "lent"), "silencioso_estrondoso": ("silencios", "estrondos"),
         "doloroso_indolor": ("doloros", "indolor"), "benefico_maldoso": ("benéfic", "maldos")}
eixos_tab = {}
for c in CEN:
    for k, (p1, p2) in polos.items():
        t = [r["veredito"]["eixos"][k].lower() for r in R[c]]
        eixos_tab[(c, k)] = (sum(p1 in x for x in t), sum(p2 in x for x in t))
with open(GER / "tab_eixos.tex", "w", encoding="utf-8") as f:
    rot = {"rapido_lento": "rápido / lento", "silencioso_estrondoso": "silencioso / estrondoso",
           "doloroso_indolor": "doloroso / indolor", "benefico_maldoso": "benéfico / maldoso"}
    for k in polos:
        d, u = eixos_tab[("distopia", k)], eixos_tab[("utopia", k)]
        f.write(f"{rot[k]} & {d[0]} / {d[1]} & {u[0]} / {u[1]} \\\\\n")

# 6) E1 (API) para comparação do Juiz
if E1.exists():
    r1 = rodadas(E1)
    num["e1_notas"] = [(r["veredito"]["nota_utopista"], r["veredito"]["nota_distopista"],
                        r["veredito"]["cenario_mais_plausivel"], len(r["veredito"]["alegacoes_sem_fonte"]))
                       for r in r1]
num["e6_sem_fonte_media"] = round(st.mean(serie["distopia"]["sem_fonte"] + serie["utopia"]["sem_fonte"]), 2)

# ----------------------------------------------------------------------------- figuras
# F2: notas por rodada
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.0), sharey=True)
for ax, c in zip(axs, CEN):
    s = serie[c]
    ax.plot(s["n"], s["U"], "-o", ms=2.5, color=AZUL, label="Utopista")
    ax.plot(s["n"], s["D"], "-s", ms=2.5, color=LARANJA, label="Distopista")
    for n, p in zip(s["n"], s["plaus"]):
        if p != "empate":
            ax.annotate("D" if p == "distopia" else "U", (n, 10.1), ha="center", fontsize=6, color=VERMELHO)
    if c == "utopia":
        ax.axvspan(TROCA_UTOPIA - 0.5, 20.5, color=CINZA, alpha=0.12, lw=0)
        ax.text(13.5, 5.35, "config. econômica", ha="center", fontsize=6, color=CINZA)
    ax.set_title(c.capitalize(), fontsize=8)
    ax.set_xlabel("rodada")
    ax.set_xticks([1, 5, 10, 15, 20])
    ax.set_ylim(5, 10.5)
axs[0].set_ylabel("nota do Juiz (0–10)")
axs[0].legend(frameon=False, fontsize=6, loc="lower left")
fig.savefig(FIGS / "notas_rodadas.pdf")
plt.close(fig)

# F3: tokens e latência por agente, config A vs B
ags = ["pesquisador", "utopista", "distopista", "juiz", "cidadao"]
x = np.arange(len(ags))
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.0))
for k, (cfg, cor) in enumerate((("A", CINZA), ("B", VERDE))):
    ent = [st.mean(por_agente[(a, cfg)]["ent"]) / 1000 if por_agente.get((a, cfg)) else 0 for a in ags]
    seg = [st.mean(por_agente[(a, cfg)]["seg"]) if por_agente.get((a, cfg)) else 0 for a in ags]
    lab = "original (A)" if cfg == "A" else "econômica (B)"
    axs[0].bar(x + (k - 0.5) * 0.38, ent, 0.38, color=cor, label=lab)
    axs[1].bar(x + (k - 0.5) * 0.38, seg, 0.38, color=cor, label=lab)
for ax, yl in zip(axs, ("mil tokens de entrada / chamada", "segundos / chamada")):
    ax.set_xticks(x, [nome_ag[a].replace(" (local)", "\n(local)") for a in ags], fontsize=6, rotation=25, ha="right")
    ax.set_ylabel(yl)
axs[0].legend(frameon=False, fontsize=6)
fig.savefig(FIGS / "custo_agentes.pdf")
plt.close(fig)

# F4: Cidadão — tentativas e similaridade da dúvida
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.0), gridspec_kw={"wspace": 0.45})
w = 0.38
for k, (c, cor) in enumerate(zip(CEN, (LARANJA, AZUL))):
    axs[0].bar(np.array(serie[c]["n"]) + (k - 0.5) * w, serie[c]["tent"], w, color=cor, label=c)
    for n, r in zip(serie[c]["n"], R[c]):
        t = r.get("cidadao_tentativas") or []
        if t and not t[-1]["aceita"]:
            axs[0].plot(n + (k - 0.5) * w, len(t) + 0.15, "x", color=VERMELHO, ms=4)
    axs[1].plot(serie[c]["n"], evo[c], "-o", ms=2.5, color=cor, label=f"E6 {c} (com filtro)")
if evo_e4:
    axs[1].plot(range(1, len(evo_e4) + 1), evo_e4, "--^", ms=3, color=CINZA, label="E4 (sem filtro)")
axs[1].axhline(0.6, color=VERMELHO, ls=":", lw=0.8)
axs[1].text(20.4, 0.61, "limiar 0,60", fontsize=6, color=VERMELHO, ha="right")
axs[0].set_ylabel("tentativas")
axs[0].set_yticks([1, 2, 3])
axs[1].set_ylabel("sim. máx. da dúvida\ncom as anteriores")
for ax in axs:
    ax.set_xlabel("rodada")
    ax.set_xticks([1, 5, 10, 15, 20])
axs[0].legend(frameon=False, fontsize=6, loc="upper left", ncol=2)
axs[0].set_ylim(0, 3.8)
axs[1].legend(frameon=False, fontsize=6, loc="upper right")
axs[1].set_ylim(0, 1.25)
fig.savefig(FIGS / "cidadao.pdf")
plt.close(fig)

# F5: similaridade entre rodadas por componente + matriz do construtor
fig = plt.figure(figsize=(6.6, 2.3))
ax1 = fig.add_axes([0.08, 0.15, 0.45, 0.78])
ks = list(comp["distopia"])
y = np.arange(len(ks))
ax1.barh(y + 0.2, [comp["distopia"][k] for k in ks], 0.4, color=LARANJA, label="distopia")
ax1.barh(y - 0.2, [comp["utopia"][k] for k in ks], 0.4, color=AZUL, label="utopia")
ax1.set_yticks(y, ks, fontsize=6.5)
ax1.invert_yaxis()
ax1.set_xlim(0, max(max(comp[c].values()) for c in CEN) * 1.25)
ax1.set_xlabel("similaridade média entre pares de rodadas (foco mascarado)")
ax1.legend(frameon=False, fontsize=6)
ax2 = fig.add_axes([0.66, 0.15, 0.28, 0.78])
im = ax2.imshow(M, cmap="Blues", vmin=0, vmax=0.4)
ax2.set_xticks([0, 9, 19], [1, 10, 20])
ax2.set_yticks([0, 9, 19], [1, 10, 20])
ax2.set_title("Distopista (construtor)", fontsize=7)
fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04).ax.tick_params(labelsize=6)
fig.savefig(FIGS / "similaridade.pdf")
plt.close(fig)

# F6: tokens remotos por rodada
fig, ax = plt.subplots(figsize=(6.6, 1.8))
ax.bar(np.array(serie["distopia"]["n"]) - 0.2, np.array(serie["distopia"]["tok"]) / 1000, 0.4,
       color=LARANJA, label="distopia (A)")
cores = [CINZA if n < TROCA_UTOPIA else VERDE for n in serie["utopia"]["n"]]
ax.bar(np.array(serie["utopia"]["n"]) + 0.2, np.array(serie["utopia"]["tok"]) / 1000, 0.4, color=cores,
       label="utopia (A até R6, B depois)")
ax.set_xlabel("rodada")
ax.set_ylabel("mil tokens remotos")
ax.set_xticks(range(1, 21))
ax.legend(frameon=False, fontsize=6)
fig.savefig(FIGS / "tokens_rodada.pdf")
plt.close(fig)

# ----------------------------------------------------------------------------- saída
(GER / "numeros.json").write_text(json.dumps(num, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(num, ensure_ascii=False, indent=1))
for l in linhas:
    print(l)
