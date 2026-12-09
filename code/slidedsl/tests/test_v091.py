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


# ---- 1. "Mais curto" mantém os itens; 2. condensação da frase sem IA ----
def test_condensar_frase_igual_ao_celular():
    from slidedsl.alto_edit import clause_heads, condense

    cases = json.loads((FIXTURES / "v091_condensar.json").read_text("utf-8"))
    assert len(cases) >= 80
    for case in cases:
        where = f"{case['limite']} {case['estrito']} {case['frase']}"
        assert clause_heads(case["frase"], case["estrito"]) == case["comecos"], where
        assert condense(case["frase"], case["limite"], case["estrito"]) == case["saida"], where


def test_condensar_nunca_corta_no_meio_e_mantem_numeros_e_nomes():
    from slidedsl.alto import number_tokens
    from slidedsl.alto_edit import condense, entity_words

    text = "O carrossel guarda até 10 versões de cada slide (as mais antigas saem), porque a memória do celular é pequena."
    assert condense(text, 80) == "O carrossel guarda até 10 versões de cada slide."
    # Parêntese com número ou nome próprio fica; enumeração e aposto antes do verbo não são ponto de corte.
    assert condense("A internet é uma rede de redes (ver RFC 791) que liga bilhões de aparelhos, quando há sinal.", 80) == \
        "A internet é uma rede de redes (ver RFC 791) que liga bilhões de aparelhos."
    assert condense("Em junho a horta já tinha 9 canteiros e produziu 48 kg de alface, couve e tomate para a merenda.", 80) == ""
    assert condense("O sono, um processo ativo do cérebro, consolida a memória e regula o humor dos adolescentes.", 80) == ""
    for case in json.loads((FIXTURES / "v091_condensar.json").read_text("utf-8")):
        out = case["saida"]
        if case["estrito"] and out and out != case["frase"].strip():
            assert number_tokens(case["frase"]) <= number_tokens(out) | number_tokens("".join(
                p for p in case["frase"].split("(")[1:])), case["frase"]
            assert len(out) <= case["limite"]
            assert entity_words(out) <= entity_words(case["frase"])


def test_pedido_de_menos_itens_igual_ao_celular():
    from slidedsl.alto_edit import asked_item_count, wants_fewer_items

    cases = json.loads((FIXTURES / "v091_menos_itens.json").read_text("utf-8"))
    assert len(cases) >= 20
    for case in cases:
        assert wants_fewer_items(case["pedido"]) == case["menos"], case["pedido"]
        assert asked_item_count(case["pedido"]) == case["quantos"], case["pedido"]
    assert not wants_fewer_items("encurte os detalhes mas mantenha as quatro etapas")
    assert wants_fewer_items("deixa mais curto, só 3 etapas") and asked_item_count("só 3") == 3


def _slide_from(data):
    from slidedsl.alto import Item, Side

    def items(rows):
        return [Item(label=i["label"], detail=i.get("detail")) for i in rows]

    return AltoSlide(kind=data["kind"], title=data.get("title"), cycle=data.get("cycle", False), notes=data.get("notes"),
                     items=items(data.get("items", [])), sources=data.get("sources", []),
                     sides=[Side(name=s["name"], items=items(s["items"])) for s in data.get("sides", [])])


def test_encurtar_slide_igual_ao_celular_e_mantem_os_itens():
    from slidedsl.alto_edit import encurtar_slide, visible_text

    cases = json.loads((FIXTURES / "v091_encurtar.json").read_text("utf-8"))
    assert len(cases) >= 8
    for case in cases:
        slide = _slide_from(case["slide"])
        assert len(visible_text(slide)) == case["caracteres_antes"], case["nome"]
        out = encurtar_slide(slide, case["meta"], case["menos"])
        got = [{"label": i.label, "detail": i.detail} for i in [*out.items, *(i for s in out.sides for i in s.items)]]
        assert got == case["itens"], (case["nome"], case["menos"])
        assert len(visible_text(out)) == case["caracteres_depois"]
    by = {(c["nome"], c["menos"]): c for c in cases}
    # 4 etapas e 3 tópicos: "mais curto" encurta os detalhes e mantém os itens; com pedido de menos itens, sai um.
    assert len(by["etapas4", False]["itens"]) == 4 and len(by["etapas4", True]["itens"]) == 3
    assert len(by["topicos3", False]["itens"]) == 3 and len(by["topicos3", True]["itens"]) == 2
    assert by["etapas4", False]["caracteres_depois"] <= by["etapas4", False]["meta"]


def test_refazer_mais_curto_nao_aceita_versao_da_ia_com_item_a_menos():
    from slidedsl.alto import AltoDeck, Item, parse_alto, print_alto
    from slidedsl.alto_edit import refazer_slide, visible_text
    from test_feira_edicao_noite import Model

    steps = [("Escreve o roteiro", "O modelo escreve o roteiro e depois cada slide na SlideDSL Alto"),
             ("Usa gramática limitada", "Uma gramática livre de contexto limita o que o modelo pode escrever"),
             ("Transforma em .pptx", "O compilador transforma a SlideDSL Alto em uma representação intermediária com a posição de cada elemento"),
             ("Verifica a precisão", "O verificador emite diagnósticos quando um texto não cabe")]
    current = AltoSlide(kind="etapas", title="Como funciona, em 4 passos", items=[Item(label=a, detail=b) for a, b in steps])
    source = print_alto(AltoDeck(title="SlideDSL", slides=[
        AltoSlide(kind="capa", title="SlideDSL"), current,
        AltoSlide(kind="conclusao", title="Experimente hoje", items=[Item(label="Teste o app"), Item(label="Teste o editor")])]))
    three = {"titulo": "Como funciona", "itens": [{"rotulo": a, "detalhe": "Passo curto."} for a, _ in steps[:3]], "fontes": [], "notas": ""}
    model = Model(three, kind="etapas")
    kept = parse_alto(refazer_slide(source, 2, "deixa mais curto", {}, model)).slides[1]
    # Sem pedido de menos itens: a versão da IA com 3 etapas não serve; o compilador encurta e as 4 etapas ficam.
    assert [i.label for i in kept.items] == [a for a, _ in steps]
    assert len(visible_text(kept)) <= int(len(visible_text(current)) * .9)
    assert "Mantenha os 4 itens." in model.calls[0][0]
    # Com "só 3 etapas", a versão da IA com 3 é aceita.
    model = Model(three, kind="etapas")
    fewer = parse_alto(refazer_slide(source, 2, "deixa mais curto, só 3 etapas", {}, model)).slides[1]
    assert len(fewer.items) == 3 and fewer.items[0].detail == "Passo curto."
    assert "Mantenha os 4 itens." not in model.calls[0][0]


# ---- 6. Título pela IA ----
def test_pedido_so_de_titulo_igual_ao_celular():
    from slidedsl.alto_edit import wants_title_change

    cases = json.loads((FIXTURES / "v091_titulo.json").read_text("utf-8"))
    assert len(cases) >= 20
    for case in cases:
        assert wants_title_change(case["pedido"]) is case["titulo"], case["pedido"]


def test_mude_o_titulo_fica_o_titulo_novo_e_o_resto_do_slide_atual():
    import pytest
    from slidedsl.alto import AltoDeck, Item, parse_alto, print_alto
    from slidedsl.alto_edit import SAME_SLIDE, refazer_slide
    from test_feira_edicao_noite import Model

    steps = [("Escreve o roteiro", "O modelo escreve o roteiro e depois cada slide."),
             ("Usa gramática limitada", "Uma gramática limita o que o modelo pode escrever."),
             ("Transforma em .pptx", "O compilador gera o arquivo da apresentação.")]
    current = AltoSlide(kind="etapas", title="Como funciona, passo a passo", items=[Item(label=a, detail=b) for a, b in steps])
    source = print_alto(AltoDeck(title="SlideDSL", slides=[
        AltoSlide(kind="capa", title="SlideDSL"), current,
        AltoSlide(kind="conclusao", title="Experimente hoje", items=[Item(label="Teste o app"), Item(label="Teste o editor")])]))

    def answer(title):
        return {"titulo": title, "itens": [{"rotulo": a + " novo", "detalhe": f"A IA escreveu outra frase sobre {a.lower()}."} for a, _ in steps],
                "fontes": [], "notas": ""}

    model = Model(answer("Do pedido ao arquivo pronto"), kind="etapas")
    slide = parse_alto(refazer_slide(source, 2, "título mais chamativo", {}, model)).slides[1]
    assert len(model.calls) == 1 and "título NOVO" in model.calls[0][0]
    assert slide.title == "Do pedido ao arquivo pronto"
    assert [(i.label, i.detail) for i in slide.items] == steps, "os itens do slide atual ficam"
    # A IA repete o título na 1ª chamada e muda na 2ª: fica o da 2ª.
    model = Model(answer(current.title), answer("O caminho até o arquivo pronto"), kind="etapas")
    slide = parse_alto(refazer_slide(source, 2, "mude o título", {}, model)).slides[1]
    assert len(model.calls) == 2 and slide.title == "O caminho até o arquivo pronto"
    assert [i.label for i in slide.items] == [a for a, _ in steps]
    # A IA repete o título duas vezes: aviso, sem trocar nada.
    model = Model(answer(current.title), kind="etapas")
    with pytest.raises(ValueError) as error:
        refazer_slide(source, 2, "mude o título", {}, model)
    assert str(error.value) == SAME_SLIDE and len(model.calls) == 2
    # Pedido sem "título" (ou com "mantenha o título"): o slide é refeito inteiro, como antes.
    for request in ("escreva de outro jeito", "escreva de outro jeito mas mantenha o mesmo título"):
        model = Model(answer("Como funciona, passo a passo"), kind="etapas")
        slide = parse_alto(refazer_slide(source, 2, request, {}, model)).slides[1]
        assert slide.items[0].label == "Escreve o roteiro novo"
