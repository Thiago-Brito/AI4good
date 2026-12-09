"""Feira, etapa 6.3: voltar e avançar versões da apresentação no PC (mesma regra de history.ts do celular)."""

import pytest
from fastapi.testclient import TestClient

from slidedsl import alto_edit, alto_jobs
from slidedsl.alto import parse_alto
from slidedsl.alto_compile import build_alto
from slidedsl.server import app
from test_documentos_edicao_r7 import SOURCE


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(alto_jobs, "project_root", lambda: tmp_path)
    # Sem renderizar PPTX/PNG: o que se confere aqui é o histórico.
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), build_alto(source, facts))[1])
    monkeypatch.setattr(alto_jobs, "jobs", {})
    id = "9" * 32
    built = build_alto(SOURCE)
    original = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                    folder="outputs/fixture", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state="completed", result=original, payload={"provider": "fixture"}, usage=None))
    return id


def theme(job):
    return parse_alto(job["result"]["alto"]).theme


def titles(job):
    return [s.title for s in parse_alto(job["result"]["alto"]).slides]


def test_desfazer_e_avancar_andam_pelas_versoes_e_edicao_nova_descarta_o_ramo(job):
    edit = lambda **payload: alto_jobs.edit_job(job, {"slide": 1, **payload})  # noqa: E731
    first = titles(alto_jobs.read_job(job))
    edit(acao="ajustar", tema="natural")
    edit(acao="ajustar", slide=2, mover_para=3)
    third = edit(acao="ajustar", slide=1, titulo="Título trocado por voz")
    assert len(third["history"]) == 3 and third["future"] == []

    back = edit(acao="desfazer")
    back = edit(acao="desfazer")
    assert theme(back) == "natural" and titles(back) == first
    assert len(back["history"]) == 1 and len(back["future"]) == 2

    # O histórico fica salvo junto da apresentação: vale depois de reiniciar o servidor.
    alto_jobs.jobs.clear()
    forward = edit(acao="avancar")
    assert titles(forward)[1:3] == [first[2], first[1]] and titles(forward)[0] == first[0]
    assert len(forward["history"]) == 2 and len(forward["future"]) == 1

    new = edit(acao="ajustar", tema="escuro")
    assert new["future"] == [] and len(new["history"]) == 3
    with pytest.raises(ValueError, match="Não há versão à frente"):
        edit(acao="avancar")
    for _ in range(3):
        last = edit(acao="desfazer")
    assert last["result"]["alto"] == SOURCE and last["history"] == [] and len(last["future"]) == 3
    with pytest.raises(ValueError, match="Não há versão anterior"):
        edit(acao="desfazer")


def test_limite_de_30_estados_contando_o_atual(job):
    assert alto_jobs.HISTORY_LIMIT == 30
    themes = ["natural", "escuro", "editorial", "vibrante", "noturno", "claro"]
    for k in range(34):
        last = alto_jobs.edit_job(job, {"acao": "ajustar", "slide": 1, "tema": themes[k % len(themes)]})
    assert len(last["history"]) == 29
    undone = 0
    while last["history"]:
        last = alto_jobs.edit_job(job, {"acao": "desfazer", "slide": 1})
        undone += 1
    assert undone == 29 and len(last["future"]) == 29
    # 34 edições, 29 desfeitas: sobra o estado depois da 5ª edição (as 5 primeiras versões saíram do histórico).
    assert theme(last) == themes[4]


def test_api_aceita_avancar_e_responde_422_sem_versao_a_frente(job):
    with TestClient(app) as client:
        assert client.post(f"/api/criar/{job}/editar", json={"acao": "avancar"}).status_code == 422
        client.post(f"/api/criar/{job}/editar", json={"acao": "ajustar", "tema": "natural"})
        undone = client.post(f"/api/criar/{job}/editar", json={"acao": "desfazer"}).json()
        assert undone["history"] == [] and len(undone["future"]) == 1
        redone = client.post(f"/api/criar/{job}/editar", json={"acao": "avancar"})
        assert redone.status_code == 200 and redone.json()["result"]["report"]["theme"] == "natural"
