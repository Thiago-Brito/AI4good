"""Qualidade do conteúdo na geração (testes da noite de 09/12/2026, PC com modelo falso).

As mesmas regras existem no app: mobile/app/test/qualidade-feira.test.mjs.
"""
import json
import re

from slidedsl.alto_generation import (
    end_sentence,
    CONTENT_SYSTEM, KIND_RULES, OUTLINE_SYSTEM, SHORT_REQUEST_HINT, clean_notes, clean_visible, dedupe_outline_messages,
    fix_outline_leaks, generate_alto, json_to_slide, outline_leak, request_message, strip_fact_ids,
)
from slidedsl.frases import split_sentences

ITENS = [{"rotulo": "Grito do Ipiranga", "detalhe": "Dom Pedro declarou a separação de Portugal às margens do riacho."},
         {"rotulo": "Reconhecimento externo", "detalhe": "Outros países aceitaram o novo império nos anos seguintes."}]


def outline(messages, kinds=("capa", "topicos", "etapas", "conclusao")):
    return {"titulo": "A Independência do Brasil", "slides": [
        {"tipo": k, "mensagem": m, "objetivo": "Como o país se separou de Portugal?"} for k, m in zip(kinds, messages)]}


class Fake:
    """Modelo falso: roteiro fixo e, por slide, a resposta de `slides[tipo]` (lista = uma por tentativa)."""
    metadata = {"provider": "fake"}

    def __init__(self, plan, slides=None):
        self.plan, self.slides, self.calls, self.count = plan, slides or {}, [], {}

    def generate(self, system, user, temperature=0, seed=None, response_schema=None, grammar=None):
        self.calls.append({"system": system, "user": user})
        if "roteirista" in system:
            return json.dumps(self.plan, ensure_ascii=False)
        kind = re.search(r"\(tipo (\w+)\)", user).group(1)
        n = self.count[kind] = self.count.get(kind, 0) + 1
        default = ({"titulo": "O Brasil se separou de Portugal", "subtitulo": "Como foi a separação", "autor": "", "notas": "Abra pelo contexto."}
                   if kind == "capa" else {"titulo": "O país ganhou um governo próprio", "itens": ITENS, "fontes": [], "notas": "Explique cada passo."})
        answer = self.slides.get(kind, default)
        if isinstance(answer, list):
            answer = answer[min(n, len(answer)) - 1]
        return json.dumps(answer, ensure_ascii=False)

    def slide_calls(self, kind):
        return [c for c in self.calls if f"(tipo {kind})" in c["user"]]


def gerar(model, request="A Independência do Brasil", **kw):
    return generate_alto(request, model, n_slides=4, coverage=False, verify_support=False, **kw)


def test_prompts_sem_assunto_copiavel_nem_marcador_de_fato():
    text = OUTLINE_SYSTEM + CONTENT_SYSTEM + " ".join(KIND_RULES.values())
    for term in ("icrosserv", "onolito", "plataforma", "F#", "loja online", "imóvel"):
        assert term not in text, term


def test_vazamento_de_exemplo_no_roteiro_e_trocado_pelo_pedido():
    request = "A Independência do Brasil"
    assert outline_leak("Microsserviços são plataformas que atendem a qualquer pessoa", request)
    assert outline_leak("A independência do Brasil começa com a criação de microsserviços", request)  # termo forte basta
    assert outline_leak("A plataforma cresce 30% ao ano", "vulcões")  # termo comum, sem nada do pedido
    assert not outline_leak("A plataforma de streaming explica a independência", request)  # tem palavra do pedido
    assert not outline_leak("Microsserviços escalam por parte", "Monolito ou microsserviços para uma startup")
    assert not outline_leak("Dom Pedro declarou a independência em 1822", request)
    assert request_message("vulcões.", "topicos") == "Vulcões: pontos principais"
    plan = outline(["A independência mudou o país", "Microsserviços são plataformas para qualquer pessoa",
                    "A independência começa com a criação de microsserviços", "O país seguiu independente"])
    assert fix_outline_leaks(json.loads(json.dumps(plan)), request) == [2, 3]
    model = Fake(plan)
    result = gerar(model)
    messages = [s["mensagem"] for s in result.outline["slides"]]
    assert messages == ["A independência mudou o país", "A Independência do Brasil: pontos principais",
                        "A Independência do Brasil: como acontece", "O país seguiu independente"]
    assert len([c for c in model.calls if "roteirista" in c["system"]]) == 1  # sem refazer o roteiro
    assert not any("icrosserv" in c["user"] for c in model.calls if "roteirista" not in c["system"])


def test_pedido_curto_recebe_a_linha_de_tema_amplo_so_sem_fatos():
    model = Fake(outline(["Vulcões nascem do magma", "O magma sobe pela crosta", "A erupção tem fases", "Vulcões moldam o relevo"]))
    gerar(model, request="vulcões")
    assert SHORT_REQUEST_HINT in model.calls[0]["user"]
    longo = Fake(model.plan)
    gerar(longo, request="Como funciona a internet")
    assert SHORT_REQUEST_HINT not in longo.calls[0]["user"]
    facts = {"F1": {"id": "F1", "claim": "Vulcões expelem lava.", "quote": "Vulcões expelem lava.", "kind": "definicao", "value": ""}}
    com_fatos = Fake({**model.plan, "slides": [{**s, "fatos": []} for s in model.plan["slides"]]})
    gerar(com_fatos, request="vulcões", facts=facts)
    assert SHORT_REQUEST_HINT not in com_fatos.calls[0]["user"]


def test_marcador_de_fato_e_resto_de_citacao_saem_do_texto_e_das_notas():
    cases = [
        ("O processo começa com a lei, conforme definido em F#.", [], "O processo começa com a lei."),
        ("A adoção cresce, como em ações de 2023 (F#)", [], "A adoção cresce, como em ações de 2023"),
        ("Há atividade no Mar Sunda, conforme registros de F#.", [], "Há atividade no Mar Sunda."),
        ("A vacina protege, conforme evidenciado em F# (F1).", [], "A vacina protege."),
        ("F# indica que o sono reduz a ansiedade", [], "O sono reduz a ansiedade"),
        ("Segundo o F#, o uso cresce.", [], "O uso cresce."),
        ("O fato F1 confirma que o sono é essencial para o crescimento.", [], "O sono é essencial para o crescimento."),
        ("Reservas de água doce diminuem de forma contínua, conforme em.", ["F1"], "Reservas de água doce diminuem de forma contínua."),
        ("A observação permite ajustes nas plantas, conforme o, garantindo a produção.", ["F1"],
         "A observação permite ajustes nas plantas, garantindo a produção."),
        ("O uso cresceu 30% (F7).", ["F1"], "O uso cresceu 30%."),  # ID que não existe, em contexto de citação
        ("O uso cresceu, conforme F7.", [], "O uso cresceu."),
        ("Carro de F1 usa telemetria", [], "Carro de F1 usa telemetria"),  # nome próprio fica
        ("A Fórmula 1 (F1) usa telemetria", [], "A Fórmula 1 (F1) usa telemetria"),
        ("Ele chegou em segundo.", [], "Ele chegou em segundo."),
    ]
    for text, ids, expected in cases:
        assert strip_fact_ids(text, ids) == expected, text
    notes = "O valor 9 é diretamente mencionado em F2. A expansão ocorreu entre março e junho."
    assert clean_notes(notes, ["F1", "F2"]) == "A expansão ocorreu entre março e junho."
    assert clean_notes("O fato F1 confirma a data inicial", ["F1"]) == "O fato confirma a data inicial"
    slide = json_to_slide("topicos", {"titulo": "A horta cresceu (F#)", "itens": [
        {"rotulo": "Canteiros", "detalhe": "Eram 9 canteiros em junho, conforme F2."},
        {"rotulo": "Produção", "detalhe": "Foram 48 kg de alimentos (F2)."}], "fontes": ["F2"],
        "notas": "Os 9 canteiros estão em F2. Fale da merenda."})
    clean_visible(slide, {"F2": {}})
    assert slide.title == "A horta cresceu" and slide.notes == "Fale da merenda."
    assert [i.detail for i in slide.items] == ["Eram 9 canteiros em junho.", "Foram 48 kg de alimentos."]
    assert slide.sources == ["F2"]  # a citação válida continua em fontes


def test_a012_sem_fatos_ou_na_capa_nao_vai_ao_reparo():
    capa = {"titulo": "Adolescentes precisam de 8 horas de sono", "subtitulo": "Por que dormir bem importa", "autor": "", "notas": "Comece pela rotina."}
    model = Fake(outline(["O sono sustenta o estudo", "O corpo cresce dormindo", "A rotina tem passos", "Durma mais cedo"]), {"capa": capa})
    result = gerar(model, request="A importância do sono para adolescentes")
    assert len(model.slide_calls("capa")) == 1  # antes: 3 chamadas e o número apagado no reparo
    assert result.deck.slides[0].title == "Adolescentes precisam de 8 horas de sono"
    assert any(d.code == "A012" for d in result.diagnostics)  # o aviso continua no relatório
    # Com fatos, a capa (que não tem "fontes") também não repara; os outros slides continuam reparando.
    facts = {"F1": {"id": "F1", "claim": "A horta tem 9 canteiros.", "quote": "A horta tem 9 canteiros.", "kind": "numero", "value": "9"}}
    plan = outline(["A horta cresceu", "A horta tem canteiros", "O cultivo tem passos", "A horta continua"])
    plan["slides"] = [{**s, "fatos": ["F1"]} for s in plan["slides"]]
    wrong = {"titulo": "A horta tem 12 canteiros hoje", "itens": ITENS, "fontes": ["F1"], "notas": "Explique."}
    right = {**wrong, "titulo": "A horta tem 9 canteiros hoje"}
    model = Fake(plan, {"capa": {**capa, "titulo": "A horta começou com 4 canteiros"}, "topicos": [wrong, right]})
    result = gerar(model, request="Apresente a horta da escola", facts=facts)
    assert len(model.slide_calls("capa")) == 1 and len(model.slide_calls("topicos")) == 2
    assert result.deck.slides[1].title == "A horta tem 9 canteiros hoje"
    # Capa que vai ao reparo por outro aviso (título longo, A018): o A012 não entra no pedido de reparo.
    longa = {**capa, "titulo": "A horta da escola começou em março com 4 canteiros e muitos alunos"}
    model = Fake(plan, {"capa": [longa, {**capa, "titulo": "A horta começou com 4 canteiros"}]})
    gerar(model, request="Apresente a horta da escola", facts=facts)
    repair = model.slide_calls("capa")[1]["user"]
    assert "A018" in repair and "A012" not in repair


def test_reparo_para_quando_o_modelo_devolve_a_mesma_resposta():
    longo = {"titulo": "O país ganhou um governo próprio depois de muitos anos de disputa", "itens": ITENS, "fontes": [], "notas": "Explique."}
    model = Fake(outline(["A independência mudou o país", "O país ganhou governo próprio", "A separação teve passos", "O país seguiu independente"]),
                 {"topicos": longo})
    gerar(model, repair_max=4)
    assert len(model.slide_calls("topicos")) == 2  # 1ª resposta + 1 reparo igual: para (antes, 5 chamadas)
    # Resposta diferente a cada tentativa continua usando os reparos.
    varia = [{**longo, "titulo": longo["titulo"] + " " + "x" * k} for k in range(1, 4)]
    model = Fake(model.plan, {"topicos": varia + [{**longo, "titulo": "O país ganhou um governo próprio"}]})
    result = gerar(model, repair_max=4)
    assert len(model.slide_calls("topicos")) == 4 and result.deck.slides[1].title == "O país ganhou um governo próprio"


def test_capa_sem_notas_recebe_o_objetivo_do_roteiro():
    capa = {"titulo": "O Brasil se separou de Portugal", "subtitulo": "Como foi a separação", "autor": "", "notas": ""}
    model = Fake(outline(["A independência mudou o país", "O país ganhou governo próprio", "A separação teve passos", "O país seguiu independente"]),
                 {"capa": capa})
    result = gerar(model)
    assert result.deck.slides[0].notes == "Como o país se separou de Portugal?"
    assert result.deck.slides[1].notes == "Explique cada passo."
    assert end_sentence("Mostrar a data e o início da horta da escola") == "Mostrar a data e o início da horta da escola."
    assert end_sentence("Já termina.") == "Já termina."


def test_cabecalho_de_fonte_e_titulo_de_site_nao_sao_frases():
    text = ("Fonte 5: Ciclo da água está imprevisível e El Niño agrava crise, diz ONU | G1\n"
            "Fonte 2: Água no mundo - Agência Nacional de Águas e Saneamento Básico (ANA)\n"
            "Ciclo da água: importância, etapas e resumo das principais fases - Mundo Educação\n"
            "- Estima-se que 97,5% da água existente no mundo é salgada.\n"
            "- A água evapora do solo - inclusive de lagos e rios - e sobe para a atmosfera.\n")
    assert split_sentences(text) == ["Estima-se que 97,5% da água existente no mundo é salgada.",
                                     "A água evapora do solo - inclusive de lagos e rios - e sobe para a atmosfera."]


def test_roteiro_com_mensagem_repetida_ganha_um_angulo_do_pedido():
    same = "A internet é uma rede de comunicação global"
    plan = outline([same] * 5, ("capa", "topicos", "topicos", "comparacao", "conclusao"))
    assert dedupe_outline_messages(plan, "Como funciona a internet") == [2, 3, 4, 5]
    assert [s["mensagem"] for s in plan["slides"]] == [
        same, "Como funciona a internet: o que é", "Como funciona a internet: exemplos",
        "Como funciona a internet: por que importa", "Como funciona a internet: o que levar daqui"]  # "como funciona" já está no pedido
    distinct = outline(["Um", "Dois", "Três", "Quatro"])
    assert dedupe_outline_messages(distinct, "pedido") == []
    model = Fake(outline([same] * 4))
    result = gerar(model, request="vulcões")
    assert [s["mensagem"] for s in result.outline["slides"]] == [same, "Vulcões: o que é", "Vulcões: como funciona", "Vulcões: o que levar daqui"]
    assert len([c for c in model.calls if "roteirista" in c["system"]]) == 1
