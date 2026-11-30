"""Mede o tempo do compilador (sem chamar modelo) nos decks do corpus de paridade.

Mesmo corpus e filtros de scripts/format_cost.py (Tabela 2 do artigo): decks com IR, sem duplicados
(hash do texto Alto) e sem imagem. Não altera o código do sistema: só chama as funções existentes.

Para cada deck, três repetições de:
  - validação + layout + IR + regras de design: slidedsl.alto_compile.build_alto
  - geração do PPTX a partir da IR:              slidedsl.compiler.compile_ir
Reporta a mediana das três repetições por deck e, sobre os decks, mediana, p95 e máximo.
Antes da medição, um deck é compilado uma vez para aquecer importações e fontes (descartado).

Uso: .venv\\Scripts\\python scripts\\medir_compilacao.py [--corpus outputs/parity] [--out outputs/compilacao]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
REPETICOES = 3


def percentil(valores, p):
    v = sorted(valores)
    k = (len(v) - 1) * p
    i = int(k)
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (k - i)


def main(argv=None):
    from slidedsl.alto import AltoDeck, print_alto
    from slidedsl.alto_compile import build_alto
    from slidedsl.compiler import compile_ir
    from slidedsl.diagnostics import DSLException

    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(ROOT / "outputs" / "parity"))
    ap.add_argument("--out", default=str(ROOT / "outputs" / "compilacao"))
    args = ap.parse_args(argv)

    decks, excluidos, vistos = [], {"duplicado": 0, "imagem": 0, "sem IR": 0}, set()
    for folder in sorted(Path(args.corpus).iterdir()):
        ir_path, deck_path = folder / "ir.json", folder / "deck.json"
        if not (ir_path.exists() and deck_path.exists()):
            continue
        ir = json.loads(ir_path.read_text("utf-8"))
        if not ir:
            excluidos["sem IR"] += 1
            continue
        deck = AltoDeck.model_validate(json.loads(deck_path.read_text("utf-8")))
        facts_path = folder / "facts.json"
        facts = json.loads(facts_path.read_text("utf-8")) if facts_path.exists() else {}
        key = hashlib.sha256(print_alto(deck).encode("utf-8")).hexdigest()
        if key in vistos:
            excluidos["duplicado"] += 1
            continue
        vistos.add(key)
        if any(e["type"] == "image" for s in ir["slides"] for e in s["elements"]):
            excluidos["imagem"] += 1
            continue
        decks.append((folder.name, deck, facts or None))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        _, d0, f0 = decks[0]
        r0 = build_alto(d0, f0)
        compile_ir(r0.validation.ir, tmp / "aquecimento.pptx")

        linhas = []
        for nome, deck, facts in decks:
            t_build, t_pptx, situacao = [], [], "exportado"
            for _ in range(REPETICOES):
                t = time.perf_counter()
                res = build_alto(deck, facts)
                t_build.append(time.perf_counter() - t)
                if not res.dsl or res.validation is None or res.validation.ir is None:
                    situacao = "recusado na validação"
                    t_pptx.append(0.0)
                    continue
                t = time.perf_counter()
                try:
                    compile_ir(res.validation.ir, tmp / "deck.pptx")
                except DSLException:
                    situacao = "recusado na exportação"
                t_pptx.append(time.perf_counter() - t)
            b, x = statistics.median(t_build), statistics.median(t_pptx)
            linhas.append({"deck": nome, "slides": len(deck.slides), "situacao": situacao,
                           "build_s": round(b, 4), "pptx_s": round(x, 4), "total_s": round(b + x, 4)})

    def resumo(campo):
        v = [l[campo] for l in linhas]
        return {"mediana": round(statistics.median(v), 3), "p95": round(percentil(v, 0.95), 3),
                "max": round(max(v), 3), "media": round(statistics.mean(v), 3)}

    por_slide = [l["total_s"] / l["slides"] for l in linhas]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    resultado = {
        "decks": len(linhas), "slides": sum(l["slides"] for l in linhas), "repeticoes": REPETICOES,
        "excluidos": excluidos,
        "situacao": {k: sum(1 for l in linhas if l["situacao"] == k) for k in
                     ("exportado", "recusado na validação", "recusado na exportação")},
        "build_alto_s": resumo("build_s"), "compile_ir_pptx_s": resumo("pptx_s"), "total_s": resumo("total_s"),
        "total_por_slide_s": {"mediana": round(statistics.median(por_slide), 4),
                              "p95": round(percentil(por_slide, 0.95), 4)},
        "maquina": {"processador": platform.processor(), "sistema": platform.platform(),
                    "python": platform.python_version()},
        "commit": commit,
    }
    (out / "resumo.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), "utf-8")
    (out / "por_deck.json").write_text(json.dumps(linhas, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
