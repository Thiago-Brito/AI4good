"""Sorteia apresentações aprovadas pelo verificador estrito para conferência manual no PowerPoint (04/12/2026).

Três de C-mínimo, três de C com gramática e três de C com JSON Schema, entre as estritamente válidas da
Tabela 2 do artigo (mesmas regras de scripts/analise_teste2.py). Copia os PPTX para
outputs/conferir_powerpoint_c/ e grava a lista, a semente e uma planilha em branco para as anotações.
Não altera nenhum resultado.

    .venv\\Scripts\\python scripts\\selecionar_conferencia_powerpoint.py
"""
import csv
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from analise_teste2 import group_a, group_c  # noqa: E402

SEED = 20261204
OUT = ROOT / "outputs" / "conferir_powerpoint_c"


def main():
    out = ROOT / "outputs"
    groups = {
        "C-minimo": (group_a(out / "teste2_minimo", 6), lambda k: out / "teste2_minimo" / "runs" / f"{k[0]}__alto_minimo__s{k[1]}" / "apresentacao.pptx"),
        "C-gramatica": (group_c(out / "teste3", "gramatica", 6, out / "teste3_recompilado"), lambda k: out / "teste3_recompilado" / f"{k[0]}__gramatica__s{k[1]}" / "apresentacao.pptx"),
        "C-json": (group_c(out / "teste3", "json", 6, out / "teste3_recompilado"), lambda k: out / "teste3_recompilado" / f"{k[0]}__json__s{k[1]}" / "apresentacao.pptx"),
    }
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    chosen = []
    for name, (g, path) in groups.items():
        valid = sorted(k for k, v in g.items() if v["estrito"])
        for k in rng.sample(valid, 3):
            src = path(k)
            if not src.exists():
                raise SystemExit(f"arquivo não encontrado: {src}")
            dst = OUT / f"{name}__{k[0]}__s{k[1]}.pptx"
            shutil.copy2(src, dst)
            chosen.append({"condicao": name, "pedido": k[0], "semente": k[1], "arquivo": dst.name,
                           "origem": str(src.relative_to(ROOT)), "validas_na_condicao": len(valid)})
    (OUT / "selecao.json").write_text(json.dumps({"semente": SEED, "selecionadas": chosen}, ensure_ascii=False, indent=1), "utf-8")
    with (OUT / "anotacoes.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["arquivo", "slide", "texto passa da caixa (sim/nao)", "texto passa da borda do slide (sim/nao)",
                    "PowerPoint reduziu a fonte (sim/nao)", "caixas sobrepostas (sim/nao)", "versao do PowerPoint", "observacao"])
        for c in chosen:
            for s in range(1, 7):
                w.writerow([c["arquivo"], s, "", "", "", "", "", ""])
    for c in chosen:
        print(c["condicao"], c["arquivo"], "<-", c["origem"])


if __name__ == "__main__":
    main()
