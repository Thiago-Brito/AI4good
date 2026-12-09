"""Gera mobile/app/test/fixtures/editorial_cases.json com as saídas do PC (strip_fact_ids, sentence_case,
capitalize_first). O teste editorial.test.mjs exige que o celular produza exatamente o mesmo texto.

  Uso: .venv/Scripts/python scripts/export_editorial_cases.py
"""

import json
from pathlib import Path

from slidedsl.alto_generation import fallback_queries, strip_fact_ids
from slidedsl.editorial import capitalize_first, proper_words, sentence_case

IDS = ["F1", "F2", "F3", "F12"]
STRIP = [
    "A agricultura consome 70% da água, conforme F2.",
    "As plantas liberam água por transpiração, como em F1.",
    "Segundo F3 e F12, o uso cresceu.",
    "Dados (F1, F2) mostram queda",
    "A F1 é uma categoria do automobilismo",
    "F9 não existe no dossiê",
    "Fonte: F12",
    "A falta de sono prejudica a memória, conforme afirmado em F3.",
    "Os dados foram citados no F2 e no relatório.",
    "Texto sem referência",
    # 09/12/2026: marcador "F#" copiado do prompt, ID que não existe e restos de citação.
    "O processo começa com a lei, conforme definido em F#.",
    "A adoção cresce, como em ações de 2023 (F#)",
    "Há atividade no Mar Sunda, conforme registros de F#.",
    "A vacina protege, conforme evidenciado em F# (F1).",
    "F# indica que o sono reduz a ansiedade",
    "Segundo o F#, o uso cresce.",
    "Reservas de água doce diminuem de forma contínua, conforme em.",
    "A observação permite ajustes nas plantas, conforme o, garantindo a produção.",
    "O uso cresceu 30% (F7).",
    "O uso cresceu, conforme F7.",
    "A Fórmula 1 (F9) usa telemetria",
    "O fato F1 confirma que o sono é essencial para o crescimento.",
    "A lanchonete fica num bairro com 1000 habitantes, conforme registrado em F7.",
    "A memória melhora com sono adequado, conforme indicado em F9",
    "O sono regula o humor. O fato F7 mostra que a memória melhora.",
    "Ele chegou em segundo.",
    "A horta cresceu, conforme o fato F2, e segue o ciclo, conforme o fato",
]
REQUEST = "Explique o Git e o GitHub para a equipe da Petrobras"
CASE = [
    "Como Funciona O Controle De Versões",
    "Como o Git guarda versões",
    "Por Que Usar GitHub Na Petrobras",
    "O SQL E A API REST",
    "Ciclo Da Água",
    "Programação Em C Para Iniciantes",
    "Estatística Com R E Python",
]
QUERIES = ["painel solar casa iluminação natural", "solar panels roof diagram", "ciclo da água", "git version control"]
CAP = ["avaliar fase atual", "Já maiúscula", "", "1º passo", "érica"]

out = {
    "ids": IDS,
    "strip": [[t, strip_fact_ids(t, IDS)] for t in STRIP],
    "request": REQUEST,
    "keep": sorted(proper_words(REQUEST)),
    "case": [[t, sentence_case(t, proper_words(REQUEST))] for t in CASE],
    "capitalize": [[t, capitalize_first(t)] for t in CAP],
    "fallback_queries": [[q, fallback_queries(q)] for q in QUERIES],
}
path = Path(__file__).resolve().parents[1] / "mobile/app/test/fixtures/editorial_cases.json"
path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(path)
