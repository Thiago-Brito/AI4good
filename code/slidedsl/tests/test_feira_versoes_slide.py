"""Feira, etapa 6: versões por slide no PC (carrossel), junto do desfazer/refazer da apresentação inteira."""

import pytest

from slidedsl import alto_jobs, slide_versions
from slidedsl.alto import parse_alto
from test_feira_historico import job, titles  # noqa: F401  (fixture)


def versions(state):
    return state["result"].get("versoes_slides")


def retitle(id, slide, title):
    return alto_jobs.edit_job(id, {"acao": "ajustar", "slide": slide, "titulo": title})


def test_cada_edicao_do_slide_guarda_a_versao_anterior_e_escolher_uma_antiga_nao_apaga_as_outras(job):  # noqa: F811
    original = titles(alto_jobs.read_job(job))[1]
    retitle(job, 2, "Segunda versão")
    state = retitle(job, 2, "Terceira versão")
    entry = versions(state)[1]
    assert [parse_title(i["alto"]) for i in entry["items"]] == [original, "Segunda versão", "Terceira versão"]
    assert entry["current"] == 2 and all(i["ir"]["number"] == 2 for i in entry["items"])
    assert all(v is None for k, v in enumerate(versions(state)) if k != 1)  # os outros slides não têm versões

    state = alto_jobs.edit_job(job, {"acao": "usar_versao", "slide": 2, "versao": 1})
    assert titles(state)[1] == original
    entry = versions(state)[1]
    assert entry["current"] == 0 and len(entry["items"]) == 3

    # Edição nova parte da versão escolhida e entra no fim da lista.
    state = retitle(job, 2, "Quarta versão")
    entry = versions(state)[1]
    assert [parse_title(i["alto"]) for i in entry["items"]] == [original, "Segunda versão", "Terceira versão", "Quarta versão"]
    assert entry["current"] == 3

    with pytest.raises(ValueError, match="já é a versão em uso"):
        alto_jobs.edit_job(job, {"acao": "usar_versao", "slide": 2, "versao": 4})
    with pytest.raises(ValueError, match="não tem essa versão"):
        alto_jobs.edit_job(job, {"acao": "usar_versao", "slide": 2, "versao": 9})
    with pytest.raises(ValueError, match="não tem essa versão"):
        alto_jobs.edit_job(job, {"acao": "usar_versao", "slide": 1, "versao": 1})


def parse_title(slide_text):
    return parse_alto('deck "x" {\n' + slide_text + "\n}").slides[0].title


def test_trocar_de_versao_e_um_estado_do_historico_e_as_versoes_acompanham_mover_excluir_e_estilo(job):  # noqa: F811
    original = titles(alto_jobs.read_job(job))
    retitle(job, 2, "Outra versão")
    state = alto_jobs.edit_job(job, {"acao": "usar_versao", "slide": 2, "versao": 1})
    assert len(state["history"]) == 2 and titles(state) == original

    # Desfazer da apresentação volta a troca de versão; avançar a refaz. As versões vão junto, salvas no trabalho.
    alto_jobs.jobs.clear()
    back = alto_jobs.edit_job(job, {"acao": "desfazer"})
    assert titles(back)[1] == "Outra versão" and versions(back)[1]["current"] == 1
    forward = alto_jobs.edit_job(job, {"acao": "avancar"})
    assert titles(forward) == original and versions(forward)[1]["current"] == 0
    first = alto_jobs.edit_job(job, {"acao": "desfazer"})
    first = alto_jobs.edit_job(job, {"acao": "desfazer"})
    assert versions(first) is None
    alto_jobs.edit_job(job, {"acao": "avancar"})
    alto_jobs.edit_job(job, {"acao": "avancar"})

    # Estilo não cria versão de slide; mover leva as versões com o slide; excluir outro slide as realinha.
    state = alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 1, "tema": "natural"})
    assert [v is not None for v in versions(state)] == [False, True] + [False] * (len(original) - 2)
    state = alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 2, "mover_para": 3})
    assert [k for k, v in enumerate(versions(state)) if v] == [2] and len(versions(state)[2]["items"]) == 2
    state = alto_jobs.edit_job(job, {"acao": "excluir", "slide": 2})
    assert [k for k, v in enumerate(versions(state)) if v] == [1] and len(versions(state)) == len(original) - 1
    state = alto_jobs.edit_job(job, {"acao": "excluir", "slide": 2})
    assert all(v is None for v in versions(state))


def test_limite_de_10_versoes_por_slide(job):  # noqa: F811
    assert slide_versions.SLIDE_VERSION_LIMIT == 10
    original = titles(alto_jobs.read_job(job))[1]
    for k in range(13):
        state = retitle(job, 2, f"Versão número {k + 1}")
    entry = versions(state)[1]
    assert len(entry["items"]) == 10 and entry["current"] == 9
    # No limite a original fica sempre; sai a segunda mais antiga.
    assert [parse_title(i["alto"]) for i in entry["items"]] == [original] + [f"Versão número {k}" for k in range(5, 14)]
    assert titles(state)[1] == "Versão número 13"
