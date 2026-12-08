"""Feira, etapa 2: usar um documento na edição de um slide, no PC, com as mesmas regras do celular."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from slidedsl import alto_edit, documents
from slidedsl.alto import parse_alto
from slidedsl.alto_compile import build_alto
from slidedsl.alto_edit import NO_NUMBERS, allowed_kinds, frases_com_numero, usar_documento
from slidedsl.server import app
from slidedsl.tabelas import chart_from_table, parse_cell, pick_table, tables_from_text
from test_documentos_edicao_r7 import SOURCE

FIXTURES = Path(__file__).parents[1] / "mobile/app/test/fixtures"
CSV = "mês,vendas\njaneiro,1300\nfevereiro,1800\nmarço,2100\n"
MD = ("# Clínica escola\n\nA clínica atendeu 1.300 pessoas em 2023 no plano básico. "
      "O plano completo custa R$ 90 por mês e inclui exames.\n\n"
      "O plano básico custa R$ 40 por mês e cobre apenas consultas.\n")
TXT = ("Em 2022 foram 1.300 casos registrados na cidade. Em 2023 foram 1.800 casos registrados na cidade.\n"
       "Em 2024 foram 2.100 casos registrados na cidade. A equipe atribui o aumento às chuvas do verão.")


@pytest.fixture
def local_docs(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "document_root", lambda: tmp_path / "documents")
    return tmp_path


class Model:
    """Leitura: devolve as frases do trecho como fatos. Slide: devolve o conteúdo dado para o tipo pedido."""
    supports_response_schema = True
    metadata = {"provider": "fixture", "model_requested": "mock"}

    def __init__(self, slides=None):
        self.calls, self.slides = [], slides or {}

    def generate(self, system, user, **kw):
        schema = kw.get("response_schema") or {}
        self.calls.append({"user": user, "schema": schema})
        if "fatos" in schema.get("properties", {}):
            text = user.split("TRECHO:\n", 1)[1]
            from slidedsl.frases import split_sentences
            return json.dumps({"fatos": [{"afirmacao": s, "tipo": "numero", "valor": "", "trecho": s}
                                         for s in split_sentences(text)]})
        kind = schema["properties"]["slide"]["properties"]["tipo"]["enum"][0]
        ids = schema["properties"]["slide"]["properties"]["conteudo"]["properties"]["fontes"]["items"]["enum"]
        default = {
            "topicos": {"titulo": "A clínica escola atende a comunidade", "itens": [
                {"rotulo": "Plano básico", "detalhe": "Custa R$ 40 por mês e cobre apenas consultas."},
                {"rotulo": "Plano completo", "detalhe": "Custa R$ 90 por mês e inclui exames."}],
                "fontes": ids[:3], "notas": ""},
            "comparacao": {"titulo": "Os dois planos têm preços diferentes", "lados": [
                {"nome": "Plano básico", "itens": [{"rotulo": "R$ 40 por mês", "detalhe": "Cobre apenas consultas."}]},
                {"nome": "Plano completo", "itens": [{"rotulo": "R$ 90 por mês", "detalhe": "Inclui exames."}]}],
                "fontes": ids[:3], "notas": ""},
        }
        return json.dumps({"slide": {"tipo": kind, "conteudo": self.slides.get(kind) or default[kind]}},
                          ensure_ascii=False)


def add(name, text):
    return documents.add_document(name, text.encode())["id"]


def test_tipo_do_slide_igual_ao_celular():
    for case in json.loads((FIXTURES / "feira_tipos.json").read_text("utf-8")):
        assert allowed_kinds(case["instrucao"], case["atual"]) == case["esperado"], case["instrucao"]


def test_tabelas_iguais_as_do_celular():
    cases = json.loads((FIXTURES / "feira_tabelas.json").read_text("utf-8"))
    assert len(cases) >= 9
    for case in cases:
        found = tables_from_text(case["texto"])
        assert [{k: c[k] for k in ("titulo", "unidade", "barras", "total", "linhas")} for c in found] == case["candidatos"], case["nome"]
        pick = pick_table(found, case["instrucao"])
        assert (found.index(pick) if pick else None) == case["escolhido"], case["nome"]
    assert parse_cell("1.300") == (1300, "") and parse_cell("6,5") == (6.5, "")
    assert parse_cell("20 mil") == (20000, "") and parse_cell("R$ 1.300,50") == (1300.5, "R$")
    assert parse_cell("35%") == (35, "%") and parse_cell("em 2022 foram 1.300") is None
    assert parse_cell("2022 foram 1.300 casos") is None


def test_fato_do_grafico_igual_ao_do_celular():
    # O mesmo texto de afirmação e de notas que chartFromTable (chart.ts) produz para o CSV do teste do celular.
    data, fact = chart_from_table(tables_from_text(CSV)[0], "vendas.csv", "F1")
    assert data["titulo"] == "Vendas por mês" and data["fontes"] == ["F1"]
    assert fact["claim"] == "Vendas por mês: janeiro 1300; fevereiro 1800; março 2100."
    assert fact["quote"] == "mês,vendas\njaneiro,1300\nfevereiro,1800\nmarço,2100"


def test_csv_pedindo_grafico_sai_da_tabela_sem_ia(local_docs):
    def no_model():
        raise AssertionError("gráfico de tabela não usa a IA")

    doc = add("vendas.csv", CSV)
    source, added = usar_documento(SOURCE, 2, doc, "faça um gráfico das vendas por mês", {}, no_model)
    slide = parse_alto(source).slides[1]
    assert slide.kind == "grafico" and slide.title == "Vendas por mês"
    assert [(b.label, b.value) for b in slide.bars] == [("janeiro", 1300), ("fevereiro", 1800), ("março", 2100)]
    assert slide.sources == ["F1"] and "janeiro,1300" in added["F1"]["quote"]
    built = build_alto(source, added)
    assert built.success() and not [d for d in built.all_diagnostics if d.code in {"A007", "A008", "A012"}]
    assert "// a comment outside the edited block" in source
    # O seletor de tipo vale sem instrução, e "inserir" cria um slide depois do escolhido.
    inserted, _ = usar_documento(SOURCE, 2, doc, "", {"F1": {}}, None, tipo="grafico", inserir=True)
    kinds = [s.kind for s in parse_alto(inserted).slides]
    assert kinds == ["capa", "topicos", "grafico", "conclusao"] and parse_alto(inserted).slides[2].sources == ["F2"]


def test_md_pedindo_topicos_sai_topicos_com_fatos_do_documento(local_docs):
    model = Model()
    source, added = usar_documento(SOURCE, 2, add("clinica.md", MD), "Resuma em tópicos", {}, model)
    slide = parse_alto(source).slides[1]
    assert slide.kind == "topicos" and len(added) >= 2
    assert slide.sources and set(slide.sources) <= set(added)
    assert added["F1"]["source_title"] == "clinica.md"
    reads = [c for c in model.calls if "fatos" in c["schema"].get("properties", {})]
    assert len(reads) <= 2 and 'com o documento "clinica.md"' in model.calls[-1]["user"]
    assert "Pedido do usuário para este slide: Resuma em tópicos" in model.calls[-1]["user"]


def test_pedido_de_comparacao_vira_comparacao_e_o_seletor_sobrepoe(local_docs):
    doc = add("clinica.md", MD)
    source, _ = usar_documento(SOURCE, 2, doc, "compare os dois planos", {}, Model())
    assert parse_alto(source).slides[1].kind == "comparacao"
    source, _ = usar_documento(SOURCE, 2, doc, "compare os dois planos", {}, Model(), tipo="topicos")
    assert parse_alto(source).slides[1].kind == "topicos"
    # Capa não mostra documento: sem pedido de tipo, vira tópicos.
    source, _ = usar_documento(SOURCE, 1, doc, "", {}, Model())
    assert parse_alto(source).slides[0].kind == "topicos"


def test_txt_com_frases_numericas_pedindo_grafico(local_docs):
    doc = add("casos.txt", TXT)
    name, raw, chunks = alto_edit.documento_para_edicao(doc)
    assert len(frases_com_numero(chunks, name, "casos")) == 3
    bars = lambda second: {"titulo": "Os casos cresceram em 2023", "unidade": "casos", "barras": [
        {"rotulo": "2022", "valor": 1300}, {"rotulo": "2023", "valor": second}, {"rotulo": "2024", "valor": 2100}],
        "fontes": ["F1", "F2", "F3"], "notas": ""}
    model = Model({"grafico": bars(1800)})
    source, added = usar_documento(SOURCE, 2, doc, "transforme em gráfico dos casos por ano", {}, model)
    slide = parse_alto(source).slides[1]
    assert slide.kind == "grafico" and len(slide.bars) == 3 and "1.300 casos" in added["F1"]["quote"]
    assert len(model.calls) <= 2 and all("fatos" not in c["schema"].get("properties", {}) for c in model.calls)
    # Número que não está no documento: a edição é recusada com a mensagem amigável.
    with pytest.raises(ValueError, match=NO_NUMBERS):
        usar_documento(SOURCE, 2, doc, "transforme em gráfico", {}, Model({"grafico": bars(9999)}))


def test_documento_sem_numeros_pedindo_grafico(local_docs):
    doc = add("texto.md", "# Notas\n\nA equipe gostou do projeto e quer continuar no próximo semestre.\n")
    with pytest.raises(ValueError, match=NO_NUMBERS):
        usar_documento(SOURCE, 2, doc, "faça um gráfico", {}, Model())


def test_api_documento_csv_grafico_dossie_e_desfazer(local_docs, monkeypatch):
    from slidedsl import alto_jobs

    monkeypatch.setattr(alto_jobs, "project_root", lambda: local_docs)
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), build_alto(source, facts, local_docs))[1])
    monkeypatch.setattr(alto_jobs, "jobs", {})
    id = "d" * 32
    built = build_alto(SOURCE)
    original = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                    folder="outputs/fixture", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state="completed", result=original, payload={"provider": "fixture", "pedido": "SlideDSL"}, usage=None))
    client = TestClient(app)
    import base64
    doc = client.post("/api/documents", json={"name": "vendas.csv", "data_base64": base64.b64encode(CSV.encode()).decode()})
    assert doc.status_code == 201
    r = client.post(f"/api/criar/{id}/editar", json={"acao": "documento", "slide": 2, "documento": doc.json()["id"],
                                                     "instrucao": "faça um gráfico das vendas", "inserir": True})
    assert r.status_code == 200, r.text
    slides = parse_alto(r.json()["result"]["alto"]).slides
    assert [s.kind for s in slides] == ["capa", "topicos", "grafico", "conclusao"]
    dossier = json.loads((alto_jobs.folder(id) / "dossie.json").read_text("utf-8"))
    assert dossier["facts"][0]["id"] == "F1" and dossier["facts"][0]["source_title"] == "vendas.csv"
    # Segundo documento: o fato novo é F2. Documento sem números: 422 com a mensagem, e nada muda.
    again = client.post(f"/api/criar/{id}/editar", json={"acao": "documento", "slide": 2, "documento": doc.json()["id"], "tipo": "grafico"})
    assert parse_alto(again.json()["result"]["alto"]).slides[1].sources == ["F2"]
    empty = client.post("/api/documents", json={"name": "t.md", "data_base64": base64.b64encode("Sem dados aqui, apenas texto corrido.".encode()).decode()})
    bad = client.post(f"/api/criar/{id}/editar", json={"acao": "documento", "slide": 2, "documento": empty.json()["id"], "tipo": "grafico"})
    assert bad.status_code == 422 and NO_NUMBERS in bad.json()["detail"]
    client.post(f"/api/criar/{id}/editar", json={"acao": "desfazer", "slide": 1})
    restored = client.post(f"/api/criar/{id}/editar", json={"acao": "desfazer", "slide": 1})
    assert restored.json()["result"]["alto"] == SOURCE
