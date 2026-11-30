"""IC95% descritivos das bancadas T5, T6 e T9, sem executar modelos.

Execute da raiz: python tools/intervalos_artigo.py
Bootstrap percentil de pedidos inteiros; as duas sementes permanecem juntas.
Não estima incerteza das velocidades usadas na projeção de tempo móvel.
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "code/slidedsl/outputs"
OUT = ROOT / "outputs/revisao-artigo"
B = 10_000
SEED = 20261130


def interval(rows, field):
    groups = {}
    for row in rows:
        if field == "completa":
            value = float(row["status"] == "success" and row["valido"] == "true"
                          and row["slides_compilador"] == "0")
        elif field == "slides_compilador":
            # Falha antes de gerar slides não tem slides de reserva; não é completa.
            value = float(row[field] or 0)
        else:
            value = float(row[field])
        groups.setdefault(row["request_id"], []).append(value)
    keys = sorted(groups)
    assert len(keys) == 12, (field, len(keys))
    sums = [sum(groups[k]) for k in keys]
    counts = [len(groups[k]) for k in keys]
    rng = random.Random(SEED)
    samples = []
    for _ in range(B):
        indices = [rng.randrange(len(keys)) for _ in keys]
        samples.append(sum(sums[i] for i in indices) / sum(counts[i] for i in indices))
    samples.sort()
    return {"mean": sum(sums) / sum(counts), "ic95": [samples[249], samples[9749]],
            "n": len(rows), "pedidos": len(keys)}


def main():
    sources, results = {}, {}
    for name, dirname, modes in [
        ("T5", "teste5_app", ["json", "gramatica", "gramatica_limites"]),
        ("T6", "teste6_frases_v2", ["gramatica_limites", "gramatica_limites+frases"]),
        ("T9_q17", "teste9_v077_q17", [None]),
        ("T9_q06", "teste9_v077_q06", [None]),
        ("T9_lora06", "teste9_v077_lora06", [None]),
    ]:
        path = DATA / dirname / "results.csv"
        sources[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for mode in modes:
            selected = [r for r in rows if mode is None or r["mode"] == mode]
            assert len(selected) == 24, (name, mode, len(selected))
            assert len({(r["request_id"], r["seed"]) for r in selected}) == 24
            assert all({r["seed"] for r in selected if r["request_id"] == k} == {"11", "22"}
                       for k in {r["request_id"] for r in selected})
            fields = ["completa", "slides_compilador", "celular_min"]
            fields += ["slide_tokens_saida"] if name == "T5" else []
            fields += ["extracao_tokens_saida", "celular_extracao_min"] if name == "T6" else []
            key = name + ("_" + mode if mode else "")
            results[key] = {field: interval(selected, field) for field in fields}
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {"method": "bootstrap percentil por pedido, duas sementes juntas",
               "resamples": B, "seed": SEED, "input_sha256": sources, "results": results}
    (OUT / "intervalos.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    lines = ["# IC95% descritivos por pedido", "", f"B={B}; semente={SEED}; 12 pedidos × 2 sementes.",
             "Não inclui incerteza das velocidades projetadas nem elimina dependência entre temas.", "",
             "| Condição | Métrica | Média | IC95% |", "|---|---|---:|---|"]
    for key, metrics in results.items():
        for field, value in metrics.items():
            lo, hi = value["ic95"]
            lines.append(f"| {key} | {field} | {value['mean']:.3f} | {lo:.3f}–{hi:.3f} |")
    (OUT / "intervalos.md").write_text("\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
