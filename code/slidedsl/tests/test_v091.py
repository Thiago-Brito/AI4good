"""Melhorias da 0.9.1 (outputs/feira/teste_slidedsl/PASSO_A_PASSO.md, seção 11), lado do PC. O app tem os mesmos casos em
mobile/app/test/v091.test.mjs; as fixtures v091_*.json são lidas pelos dois lados."""

import json
from pathlib import Path

from slidedsl.alto import AltoDeck, AltoSlide, Bar
from slidedsl.alto_compile import build_alto
from slidedsl.editorial import chart_direction, chart_highlight
from slidedsl.svg_diagrams import barras_svg

FIXTURES = Path(__file__).parents[1] / "mobile/app/test/fixtures"


# ---- 4. Destaque do gráfico ----
def test_destaque_do_grafico_igual_ao_do_celular():
    cases = json.loads((FIXTURES / "v091_destaque.json").read_text("utf-8"))
    assert len(cases) >= 15
    for case in cases:
        assert chart_highlight(case["titulo"], case["unidade"], case["valores"]) == case["destaque"], case["titulo"]
    assert chart_direction("Tempo para gerar 5 slides", "segundos") == -1
    assert chart_direction("Vendas por mês", "") == 1 and chart_direction("Alunos por turma", None) == 0


def _bar_colors(title, unit, values):
    bars = [Bar(label=f"v{k}", value=v) for k, v in enumerate(values)]
    deck = AltoDeck(title="T", slides=[AltoSlide(kind="capa", title="Capa de teste"),
                                       AltoSlide(kind="grafico", title=title, unit=unit, bars=bars)])
    lines = [line for line in build_alto(deck).dsl.splitlines() if "_barra_" in line]
    assert len(lines) == len(values)
    return [line.split(" cor ")[1].split()[0] for line in lines], bars


def test_grafico_de_tempo_destaca_a_menor_barra_no_slide_e_no_svg():
    # "Tempo para gerar 5 slides no emulador" (segundos: 1628, 341, 248) destacava 1628, o pior tempo (09/12/2026).
    colors, bars = _bar_colors("Tempo para gerar 5 slides no emulador", "segundos", [1628, 341, 248])
    assert colors[0] == colors[1] != colors[2]
    svg = barras_svg(bars, "segundos", "Tempo para gerar 5 slides no emulador").svg
    fills = [part.split('fill="')[1].split('"')[0] for part in svg.split('data-role="barra"')[1:]]
    assert fills[0] == fills[1] != fills[2]
    # Maior é melhor: a maior. Sem direção conhecida: nenhuma barra destacada.
    colors, _ = _bar_colors("Vendas por mês", None, [1300, 2100, 1800])
    assert colors[0] == colors[2] != colors[1]
    colors, _ = _bar_colors("Alunos por turma", None, [32, 28, 35])
    assert len(set(colors)) == 1
