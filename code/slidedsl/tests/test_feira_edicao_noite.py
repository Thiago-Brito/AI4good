"""Feira: defeitos de edição achados no teste real de 09/12/2026 (outputs/feira/noite/edicao), lado do PC.
Slide idêntico, gráfico sem números, "deixa mais curto", estilo que não comporta o texto e detalhe da foto.
O celular tem os mesmos casos em mobile/app/test/edicao-noite.test.mjs."""

import json

import pytest

from slidedsl import alto_jobs
from slidedsl.alto import parse_alto
from slidedsl.alto_edit import (ALREADY_SHORT, NEEDS_NUMBERS, SAME_SLIDE, cut_clause, encurtar_slide, estilo_recusado,
                                photo_candidates, refazer_slide, visible_text, wants_shorter)
from slidedsl.diagnostics import Diagnostic, DSLException
from test_documentos_edicao_r7 import SOURCE
from test_feira_historico import job  # noqa: F401  (fixture)

SAME = {"titulo": "O compilador organiza a apresentação", "itens": [
    {"rotulo": "Linguagem formal", "detalhe": "A gramática limita as estruturas aceitas pelo sistema."},
    {"rotulo": "Cena explícita", "detalhe": "O compilador organiza os objetos antes da exportação."}], "fontes": [], "notas": ""}
NEW = {"titulo": "O compilador confere cada slide", "itens": [
    {"rotulo": "Regras claras", "detalhe": "A gramática aceita só as estruturas previstas."},
    {"rotulo": "Cena pronta", "detalhe": "Os objetos são organizados antes de exportar."}], "fontes": [], "notas": ""}
LONG = SOURCE.replace(
    '"A gramática limita as estruturas aceitas pelo sistema."',
    '"A gramática limita as estruturas aceitas pelo sistema, recusa o que sobra e explica o motivo ao autor."').replace(
    '"O compilador organiza os objetos antes da exportação."',
    '"O compilador organiza os objetos antes da exportação, mede cada texto e escolhe o tamanho da letra."')
FACTS = {"F1": {"claim": "A turma colheu 12 kg de alface em março.", "quote": "A turma colheu 12 kg de alface em março.",
                "kind": "numero", "value": "12 kg", "source_title": "horta.md"}}


class Model:
    """Modelo simulado: devolve os conteúdos de `answers` em ordem (o último se repete)."""
    supports_response_schema = True
    metadata = {"provider": "fixture", "model_requested": "mock"}

    def __init__(self, *answers, kind="topicos"):
        self.answers, self.kind, self.calls = list(answers), kind, []

    def generate(self, system, user, **kwargs):
        self.calls.append((user, kwargs))
        content = self.answers[min(len(self.calls), len(self.answers)) - 1]
        return json.dumps({"slide": {"tipo": self.kind, "conteudo": content}})


def slide2(source):
    return parse_alto(source).slides[1]


def test_slide_identico_tenta_de_novo_com_outra_semente_e_se_repetir_avisa():
    model = Model(SAME)
    with pytest.raises(ValueError) as error:
        refazer_slide(SOURCE, 2, "use um tom mais formal", {}, model)
    assert str(error.value) == SAME_SLIDE == "A IA devolveu o mesmo slide; tente um pedido mais específico."
    assert len(model.calls) == 2
    assert "repetiu o slide atual" in model.calls[1][0] and "use um tom mais formal" in model.calls[1][0]
    assert model.calls[0][1]["seed"] != model.calls[1][1]["seed"]

    # A segunda tentativa trouxe um slide novo: é ele que fica.
    model = Model(SAME, NEW)
    assert slide2(refazer_slide(SOURCE, 2, "use um tom mais formal", {}, model)).title == NEW["titulo"]
    assert len(model.calls) == 2
    # Mudança só nas notas também é "o mesmo slide" (o texto visível não mudou).
    with pytest.raises(ValueError, match="devolveu o mesmo slide"):
        refazer_slide(SOURCE, 2, "explique para crianças", {}, Model({**SAME, "notas": "Outra nota."}))


def test_edit_job_nao_guarda_historico_nem_versao_quando_o_slide_volta_identico(job, monkeypatch):  # noqa: F811
    model = Model(SAME)
    monkeypatch.setattr(alto_jobs, "_model", lambda _: model)
    with pytest.raises(ValueError, match="devolveu o mesmo slide"):
        alto_jobs.edit_job(job, {"acao": "refazer", "slide": 2, "instrucao": "explique para crianças"})
    state = alto_jobs.read_job(job)
    assert state["result"]["alto"] == SOURCE and not state.get("history") and not state["result"].get("versoes_slides")
    assert state["editing"] is False and len(model.calls) == 2


def test_virar_grafico_sem_fato_com_numero_e_recusado_antes_de_chamar_o_modelo():
    model = Model(SAME)
    for ask in ("faça virar um gráfico", "transforme em números"):
        with pytest.raises(ValueError) as error:
            refazer_slide(SOURCE, 2, ask, {}, model)
        assert str(error.value) == NEEDS_NUMBERS == "Para virar gráfico preciso de números: use um documento ou uma planilha (CSV)."
    # Fato sem número não serve.
    with pytest.raises(ValueError, match="preciso de números"):
        refazer_slide(SOURCE, 2, "faça virar um gráfico", {"F1": {"claim": "A horta fica no pátio.", "quote": "A horta fica no pátio."}}, model)
    assert model.calls == []


def test_grafico_com_numero_fora_dos_fatos_e_recusado_e_com_numero_do_fato_passa():
    invented = {"titulo": "Colheita da horta", "unidade": "kg", "barras": [
        {"rotulo": "Março", "valor": 100}, {"rotulo": "Abril", "valor": 90}], "fontes": ["F1"], "notas": ""}
    model = Model(invented, kind="grafico")
    with pytest.raises(ValueError, match="preciso de números"):
        refazer_slide(SOURCE, 2, "faça virar um gráfico", FACTS, model)
    assert len(model.calls) == 2, "1 chamada + 1 reparo; o A007 bloqueia em gráfico"

    facts = {**FACTS, "F2": {"claim": "Em abril foram 9 kg.", "quote": "Em abril foram 9 kg.", "kind": "numero", "value": "9 kg"}}
    real = {**invented, "barras": [{"rotulo": "Março", "valor": 12}, {"rotulo": "Abril", "valor": 9}], "fontes": ["F1", "F2"]}
    slide = slide2(refazer_slide(SOURCE, 2, "faça virar um gráfico", facts, Model(real, kind="grafico")))
    assert slide.kind == "grafico" and [b.value for b in slide.bars] == [12, 9]


def test_pedido_de_tamanho_e_reconhecido():
    for ask in ("deixa mais curto", "Deixe mais curta", "resuma", "encurta isso", "menos texto", "enxugue", "reduza o texto"):
        assert wants_shorter(ask), ask
    for ask in ("deixa curto", "deixe o texto bem curto", "fique mais curta"):
        assert wants_shorter(ask), ask
    for ask in ("explique para crianças", "use um tom mais formal", "acrescente um exemplo", "fale de reuniões curtas",
                "muda o título para algo mais curto", "deixe os rótulos mais curtos"):
        assert not wants_shorter(ask), ask


def test_cut_clause_corta_na_oracao_completa_ou_devolve_vazio():
    text = "Os alunos aprendem a cuidar das plantas, a dividir tarefas do dia a dia como cozinhar ou organizar a casa."
    assert cut_clause(text, 70) == "Os alunos aprendem a cuidar das plantas."
    assert cut_clause("Os alunos medem o crescimento das plantas com régua e unidades de medida todos os dias.", 70) == ""
    assert cut_clause("Frase curta.", 70) == "Frase curta."
    assert cut_clause("A primeira frase cabe inteira. A segunda frase é longa demais para caber no limite dado aqui.", 60) == "A primeira frase cabe inteira."
    assert cut_clause("Sim, e o resto da frase é longo demais para caber no limite que foi dado aqui.", 40) == "", "oração de 1 palavra não serve"


def test_deixa_mais_curto_que_nao_encurta_tenta_de_novo_e_depois_encurta_sem_ia():
    before = len(visible_text(slide2(LONG)))
    longer = {**SAME, "itens": [{"rotulo": i.label, "detalhe": i.detail + " E ainda mais texto aqui."} for i in slide2(LONG).items]}
    model = Model(longer)
    slide = slide2(refazer_slide(LONG, 2, "deixa mais curto", {}, model))
    assert len(model.calls) == 2, "1 chamada e 1 nova tentativa, sem terceira"
    assert f"{before} caracteres" in model.calls[0][0] and "bem mais curto" in model.calls[1][0]
    assert len(visible_text(slide)) <= before * .9
    assert [i.label for i in slide.items] == ["Linguagem formal", "Cena explícita"], "os rótulos ficam"
    assert [i.detail for i in slide.items] == ["A gramática limita as estruturas aceitas pelo sistema.",
                                              "O compilador organiza os objetos antes da exportação."]

    # A IA encurtou de verdade: fica a versão dela, com 1 chamada.
    model = Model(SAME)
    assert slide2(refazer_slide(LONG, 2, "deixa mais curto", {}, model)).items[0].detail == SAME["itens"][0]["detalhe"]
    assert len(model.calls) == 1
    # A IA devolveu o mesmo slide num pedido de tamanho: em vez de "devolveu o mesmo slide", o compilador encurta.
    same_long = {**SAME, "itens": [{"rotulo": i.label, "detalhe": i.detail} for i in slide2(LONG).items]}
    model = Model(same_long)
    assert len(visible_text(slide2(refazer_slide(LONG, 2, "deixa mais curto", {}, model)))) <= before * .9
    assert len(model.calls) == 2


def test_encurtar_sem_ia_tira_o_ultimo_item_ou_corta_na_palavra_quando_nao_ha_oracao():
    three = parse_alto(SOURCE.replace(
        '    item "Cena explícita" "O compilador organiza os objetos antes da exportação."\n',
        '    item "Cena explícita" "O compilador organiza os objetos antes da exportação."\n'
        '    item "Texto medido" "Cada texto é medido antes de o slide ser montado."\n')).slides[1]
    size = len(visible_text(three))
    cut = encurtar_slide(three, int(size * .9))
    assert [i.label for i in cut.items] == ["Linguagem formal", "Cena explícita"] and len(three.items) == 3
    two = slide2(SOURCE)  # 2 itens, sem vírgula: corta na palavra inteira, sem preposição no fim
    cut = encurtar_slide(two, int(len(visible_text(two)) * .9))
    assert len(visible_text(cut)) < len(visible_text(two))
    assert all(i.detail.endswith(".") and not i.detail.endswith((" de.", " da.", " antes.")) for i in cut.items)
    assert all(parse_alto(SOURCE).slides[1].items[k].detail.startswith(i.detail.rstrip(".")) for k, i in enumerate(cut.items))
    # Slide só com título: não há o que encurtar e a edição avisa.
    with pytest.raises(ValueError) as error:
        refazer_slide(SOURCE, 1, "deixa mais curto", {}, Model({"titulo": "SlideDSL", "subtitulo": "", "autor": "", "notas": ""}, kind="capa"))
    assert str(error.value) == ALREADY_SHORT


def test_estilo_que_nao_comporta_o_texto_vira_mensagem_clara(job, monkeypatch):  # noqa: F811
    from slidedsl import alto_edit

    diagnostics = [Diagnostic(code="A010", severity="ERRO", slide=3, message="Texto não cabe no layout.")]
    assert estilo_recusado("editorial", diagnostics) == (
        "O estilo editorial não comporta o texto do slide 3. Escolha outro estilo ou encurte esse slide.")
    assert estilo_recusado("editorial", [Diagnostic(code="A005", severity="ERRO", slide=3, message="x")]) is None

    def refuse(source, out, facts=None):
        raise DSLException(diagnostics)

    monkeypatch.setattr(alto_edit, "export_edit", refuse)
    with pytest.raises(ValueError, match="O estilo editorial não comporta o texto do slide 3"):
        alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 1, "tema": "editorial"})
    assert not alto_jobs.read_job(job).get("history")
    # Outra edição com o mesmo erro continua com o diagnóstico do compilador.
    with pytest.raises(DSLException):
        alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 2, "titulo": "Outro título"})


def test_foto_detalhe_do_item_nao_termina_no_meio_da_frase():
    slide = slide2(SOURCE)
    slide.items[0].detail = "Os alunos aprendem a cuidar das plantas, a dividir tarefas do dia a dia como cozinhar ou organizar a casa."
    slide.items[1].detail = "Os alunos medem o crescimento das plantas com régua e unidades de medida todos os dias."
    first = photo_candidates(slide, "assets/media/x.png")[0]
    assert first.items[0].detail == "Os alunos aprendem a cuidar das plantas."
    assert first.items[1].detail is None and first.items[1].label == "Cena explícita", "sem oração que caiba, fica só o rótulo"


def test_minhas_apresentacoes_conta_tambem_os_estados_desfeitos(job):  # noqa: F811
    alto_jobs._summaries.clear()
    alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 2, "titulo": "Primeira troca"})
    alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 2, "titulo": "Segunda troca"})
    count = lambda: next(i["versoes"] for i in alto_jobs.list_jobs() if i["id"] == job)  # noqa: E731
    assert count() == 3
    alto_jobs.edit_job(job, {"acao": "desfazer", "slide": 1})
    alto_jobs._summaries.clear()
    assert count() == 3, "1 anterior + o atual + 1 desfeito, como presentationMeta do celular"
