"""Resumo e renderização das apresentações geradas para a vitrine do artigo (03/12/2026).

Lê o registro de chamadas de cada execução (chamadas.jsonl) e conta, por slide, as tentativas de escrita,
os reparos e as reescritas da conferência de sustentação; renderiza o PPTX exportado com o LibreOffice.
Não altera nada gerado pelo modelo.
    .venv\\Scripts\\python scripts\\vitrine_escuro.py outputs/vitrine_escuro/solar_detalhado_s11 [...]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from figuras_revisao import pages

for arg in sys.argv[1:]:
    run = Path(arg)
    rows = [json.loads(l) for l in (run / "chamadas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    stages = Counter(r.get("stage") for r in rows)
    per = defaultdict(list)
    for r in rows:
        if r.get("slide"):
            per[r["slide"]].append((r.get("stage"), r.get("attempt"), r.get("repair")))
    print(run.name, "chamadas por etapa:", dict(stages))
    for k in sorted(per):
        print("  slide", k, per[k])
    ims = pages(run / "apresentacao.pptx", "vitrine_" + run.name)
    for i, im in enumerate(ims, 1):
        im.save(run / f"slide_{i}.png")
    print("  renderizados:", len(ims))
