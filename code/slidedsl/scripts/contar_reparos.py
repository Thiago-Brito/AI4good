"""Conta os diagnósticos que acionaram reparos na bancada de restrição (teste 3, PC, Qwen3 4B).

Cada tentativa de reparo (attempt > 0) de um slide traz, no prompt, a lista "Problemas encontrados"
com os códigos do compilador (A0xx/D0xx) da tentativa anterior. O script conta, por modo, quantos
reparos houve, quantos slides foram reparados e com que frequência cada código apareceu.

    python scripts/contar_reparos.py [--runs outputs/teste3/runs] [--out outputs/teste3/reparos.json]
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^- ([ADP]\d{3}) (ERRO|AVISO)\b", re.M)  # P0xx: erros de sintaxe do analisador


def problems(user: str) -> list[tuple[str, str]]:
    block = user.rsplit("Problemas encontrados:", 1)
    return LINE.findall(block[1]) if len(block) == 2 else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(ROOT / "outputs" / "teste3" / "runs"))
    ap.add_argument("--out", default=str(ROOT / "outputs" / "teste3" / "reparos.json"))
    a = ap.parse_args()
    by_mode = defaultdict(lambda: {"execucoes": 0, "slides": 0, "slides_reparados": 0, "reparos": 0,
                                   "codigos": Counter(), "reparos_com_codigo": Counter()})
    for calls in sorted(Path(a.runs).glob("*/deck/chamadas.jsonl")):
        mode = calls.parts[-3].split("__")[1]
        m = by_mode[mode]
        m["execucoes"] += 1
        rows = [json.loads(l) for l in calls.read_text(encoding="utf-8").splitlines() if l.strip()]
        slides = {(r["slide"], r.get("candidate")) for r in rows if r["stage"] == "slide"}
        repaired = set()
        for r in rows:
            if r["stage"] != "slide" or not r.get("attempt"):
                continue
            m["reparos"] += 1
            repaired.add((r["slide"], r.get("candidate")))
            codes = problems(r.get("user") or "")
            m["codigos"].update(f"{c} {s}" for c, s in codes)
            m["reparos_com_codigo"].update({c for c, _ in codes})
        m["slides"] += len(slides)
        m["slides_reparados"] += len(repaired)
    # Resolução: códigos que acionaram o 1º reparo de um slide e que já não aparecem na versão aceita
    # (candidatos.json guarda os diagnósticos da versão final de cada slide).
    for calls in sorted(Path(a.runs).glob("*/deck/chamadas.jsonl")):
        mode = calls.parts[-3].split("__")[1]
        m = by_mode[mode]
        m.setdefault("acionou", Counter())
        m.setdefault("resolvido", Counter())
        cand_path = calls.parent / "candidatos.json"
        if not cand_path.exists():
            continue
        final = {}
        for c in json.loads(cand_path.read_text(encoding="utf-8")):
            final[(c["slide"], c.get("candidate", 0))] = {
                d["code"] for d in c.get("diagnostics", []) if d.get("severity") in ("ERRO", "AVISO")}
        rows = [json.loads(l) for l in calls.read_text(encoding="utf-8").splitlines() if l.strip()]
        # Só o 1º reparo do próprio slide, antes de qualquer conferência de sustentação daquele slide:
        # a reescrita pedida pela conferência também gera tentativas (attempt=1) com a mesma chave, e
        # candidatos.json guarda a versão anterior à conferência (revisão independente de 02/12/2026).
        first, sustentado = {}, set()
        for r in rows:
            if r["stage"] == "sustentacao":
                sustentado.add(r["slide"])
            elif r["stage"] == "slide" and r.get("attempt") == 1 and r["slide"] not in sustentado:
                key = (r["slide"], r.get("candidate") or 0)
                first.setdefault(key, {c for c, _ in problems(r.get("user") or "")})
        for key, codes in first.items():
            if key not in final:
                continue
            for c in codes:
                m["acionou"][c] += 1
                if c not in final[key]:
                    m["resolvido"][c] += 1
    # Estimativa do valor do reparo (dos registros; não é ablação): uma apresentação "seria válida sem
    # reparo" se nenhum slide tinha ERRO na sua PRIMEIRA versão, antes de qualquer conferência de
    # sustentação. Erros que só aparecem depois (criados pelo reparo de avisos ou em reescritas da
    # conferência, que o pipeline descarta) não contam. Conta também os slides em que o reparo criou erro.
    import csv
    results = Path(a.runs).parent / "results.csv"
    if results.exists():
        valid = {r["run_id"]: r["valido"] == "True" for r in csv.DictReader(results.open(encoding="utf-8"))}
        for calls in sorted(Path(a.runs).glob("*/deck/chamadas.jsonl")):
            run_id, mode = calls.parts[-3], calls.parts[-3].split("__")[1]
            m = by_mode[mode]
            rows = [json.loads(l) for l in calls.read_text(encoding="utf-8").splitlines() if l.strip()]
            sust, prompts = set(), defaultdict(list)   # prompts de reparo do 1º ciclo de cada slide
            for r in rows:
                if r["stage"] == "sustentacao":
                    sust.add(r["slide"])
                elif r["stage"] == "slide" and r.get("attempt") and r["slide"] not in sust:
                    prompts[(r["slide"], r.get("candidate") or 0)].append(problems(r.get("user") or ""))
            erro_1a = any(any(s == "ERRO" for _, s in ps[0]) for ps in prompts.values() if ps)
            criados = 0
            m.setdefault("tipo_do_erro_criado", Counter())
            for ps in prompts.values():
                if not ps or any(s == "ERRO" for _, s in ps[0]):
                    continue
                later = next((x for x in ps[1:] if any(s == "ERRO" for _, s in x)), None)
                if later is not None:   # tipo: códigos de ERRO no primeiro prompt em que o erro aparece
                    criados += 1
                    m["tipo_do_erro_criado"].update({c for c, s in later if s == "ERRO"})
            ok = valid.get(run_id, False)
            m["apresentacoes_validas"] = m.get("apresentacoes_validas", 0) + int(ok)
            m["validas_sem_erro_na_1a_versao"] = m.get("validas_sem_erro_na_1a_versao", 0) + int(ok and not erro_1a)
            m["slides_com_erro_criado_pelo_reparo"] = m.get("slides_com_erro_criado_pelo_reparo", 0) + criados
    out = {}
    for mode, m in sorted(by_mode.items()):
        out[mode] = {k: (dict(v.most_common()) if isinstance(v, Counter) else v) for k, v in m.items()}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for mode, m in out.items():
        print(f"\n{mode}: {m['execucoes']} execuções, {m['slides']} slides, {m['slides_reparados']} reparados, "
              f"{m['reparos']} reparos")
        for c, n in list(m["reparos_com_codigo"].items())[:10]:
            print(f"  {c}: em {n} reparos ({100 * n / max(1, m['reparos']):.0f}%)")
        print("  resolução (acionou o 1º reparo do slide, antes da conferência -> ausente ao fim dos reparos):")
        for c, n in m.get("acionou", {}).items():
            r = m.get("resolvido", {}).get(c, 0)
            print(f"    {c}: {r}/{n} ({100 * r / max(1, n):.0f}%)")


if __name__ == "__main__":
    main()
