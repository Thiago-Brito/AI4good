"""Defeitos achados ao montar, slide a slide, a apresentação sobre o próprio SlideDSL (09/12/2026,
outputs/feira/teste_slidedsl/PASSO_A_PASSO.md), lado do PC. O celular tem os mesmos casos em
mobile/app/test/teste-slidedsl.test.mjs."""

from slidedsl.alto import AltoSlide
from slidedsl.alto_generation import clean_visible, strip_fact_ids, supported_notes
from slidedsl.tabelas import chart_from_table, tables_from_text

FACTS = {
    "F1": {"claim": "O compilador transforma a SlideDSL Alto e gera o arquivo .pptx.", "quote": "gera o arquivo .pptx"},
    "F6": {"claim": "No emulador de celular, gerar 5 slides levou 1.628 segundos na versão 0.8.0 e 341 segundos na versão 0.8.1.",
           "quote": "gerar 5 slides levou 1.628 segundos na versão 0.8.0 e 341 segundos na versão 0.8.1"},
}


def test_pptx_nao_gruda_e_palavra_repetida_fica_uma_vez():
    assert strip_fact_ids("Gera arquivo .pptx") == "Gera arquivo .pptx"
    assert strip_fact_ids("O compilador gera o arquivo .pptx , sem erro .") == "O compilador gera o arquivo .pptx, sem erro."
    assert strip_fact_ids("Gera apresentações com base em dados reais e reais.") == "Gera apresentações com base em dados reais."
    assert strip_fact_ids("O texto fica claro ou claro para a turma") == "O texto fica claro para a turma"
    assert strip_fact_ids("A turma lê mais e mais a cada mês") == "A turma lê mais e mais a cada mês"
    assert strip_fact_ids("Pesquisa e pesquisadores trabalham juntos") == "Pesquisa e pesquisadores trabalham juntos"


def test_grafico_de_tabela_com_titulo_proprio_usa_o_cabecalho_como_unidade():
    text = ("## Tempo para gerar 5 slides no emulador\n\n| Versão | Segundos |\n| --- | --- |\n"
            "| 0.8.0 | 1628 |\n| 0.8.1 | 341 |\n| 0.9.0 | 248 |\n")
    table = tables_from_text(text)[0]
    assert table["unidade"] == "segundos"
    data, fact = chart_from_table(table, "numeros.md", "F9")
    assert data["unidade"] == "segundos"
    assert "0.8.0 1628 segundos; 0.8.1 341 segundos; 0.9.0 248 segundos." in fact["claim"]
    # Cabeçalho que só repete o título não vira unidade; sigla fica como está.
    other = tables_from_text("## Vendas da horta\n\n| Mês | Vendas |\n| --- | --- |\n| março | 40 |\n| abril | 55 |\n\n"
                             "## Consumo\n\n| Mês | kWh |\n| --- | --- |\n| março | 120 |\n| abril | 98 |\n")
    assert [t["unidade"] for t in other] == ["", "kWh"]


def test_notas_sem_frase_com_numero_fora_dos_fatos_citados():
    notes = "O app gera 5 slides no emulador. O teste usou relatórios de 2022 com 1000 participantes. Fale devagar."
    assert supported_notes(notes, ["F6"], FACTS) == "O app gera 5 slides no emulador. Fale devagar."
    assert supported_notes("Em 2022 havia 1000 participantes.", ["F6"], FACTS) is None
    assert supported_notes("A versão 0.8.1 levou 341 segundos.", ["F6"], FACTS) == "A versão 0.8.1 levou 341 segundos."
    assert supported_notes("Sem números aqui.", [], FACTS) == "Sem números aqui."
    # No slide: vale para as notas de qualquer slide com fatos; a capa (sem fontes) confere com todos os fatos.
    slide = AltoSlide(kind="topicos", title="Tempo de geração", sources=["F6"], notes=notes,
                      items=[{"label": "Versão 0.8.1", "detail": "A geração levou 341 segundos."}, {"label": "Emulador", "detail": "Medido no emulador."}])
    assert clean_visible(slide, FACTS).notes == "O app gera 5 slides no emulador. Fale devagar."
    cover = AltoSlide(kind="capa", title="SlideDSL", notes="A versão 0.8.1 levou 341 segundos. Em 2022 eram 1000 pessoas.")
    assert clean_visible(cover, FACTS).notes == "A versão 0.8.1 levou 341 segundos."
    # Sem fatos (pedido sem pesquisa), as notas não mudam.
    free = AltoSlide(kind="capa", title="SlideDSL", notes="Em 2022 eram 1000 pessoas.")
    assert clean_visible(free, {}).notes == "Em 2022 eram 1000 pessoas."


def test_documento_na_edicao_le_a_secao_citada_no_pedido_e_nao_so_o_titulo_dela(tmp_path, monkeypatch):
    """"resuma em tópicos as funções da feira" casava só com o trecho "## Funções da feira" (título, sem fato)."""
    from slidedsl import documents

    monkeypatch.setattr(documents, "document_root", lambda: tmp_path / "documents")
    doc = documents.add_document("numeros.md", (
        "# SlideDSL em números\n\n## Tempo para gerar 5 slides no emulador\n\n| Versão | Segundos |\n| --- | --- |\n"
        "| 0.8.0 | 1628 |\n| 0.8.1 | 341 |\n\n## Funções da feira\n\n- O carrossel guarda até 10 versões de cada slide.\n"
        "- O visitante pode anexar uma foto ao pedido e a IA refaz o slide com ela.\n").encode())["id"]
    read = []

    class Model:
        supports_response_schema = True
        metadata = {"provider": "fixture", "model_requested": "mock"}

        def generate(self, system, user, **kw):
            import json
            from slidedsl.frases import split_sentences

            text = user.split("TRECHO:\n", 1)[1]
            read.append(text)
            return json.dumps({"fatos": [{"afirmacao": s, "tipo": "definicao", "valor": "", "trecho": s}
                                         for s in split_sentences(text) if not s.startswith("#")]})

    dossier = documents.dossier_from_documents([doc], "resuma em topicos as funcoes da feira", Model(), max_passages=2)
    assert any("O carrossel guarda até 10 versões" in text for text in read)
    assert any("carrossel" in f["claim"] for f in dossier.fact_map().values())
