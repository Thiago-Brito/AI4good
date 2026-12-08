"""Mediana de palavras das instruções do SlidesBench (195 slides de teste), por modo.

    python experiments/comparacao/autopresent/medianas_instrucoes.py [pasta examples do SlidesBench]

Resultado em 02/12/2026: alto nível (instruction_high_level) 27 palavras; detalhado (instruction_no_image) 109.
"""

import glob
import os
import statistics
import sys

EX = sys.argv[1] if len(sys.argv) > 1 else r"D:\concorrentes\AutoPresent\slidesbench\examples"
for modo in ("high_level", "no_image"):
    arquivos = glob.glob(os.path.join(EX, "*", "slide_*", f"instruction_{modo}.txt"))
    palavras = [len(open(f, encoding="utf-8").read().split()) for f in arquivos]
    print(f"{modo}: {len(palavras)} instruções, mediana {statistics.median(palavras)} palavras")
