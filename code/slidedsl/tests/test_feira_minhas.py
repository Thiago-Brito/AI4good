"""Feira, etapa 6 (item 3b): "Minhas apresentações" no PC: listar, abrir, renomear, baixar e apagar."""

import os

import pytest
from fastapi.testclient import TestClient

from slidedsl import alto_edit, alto_jobs
from slidedsl.alto_compile import build_alto
from slidedsl.server import app
from test_documentos_edicao_r7 import SOURCE


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(alto_jobs, "project_root", lambda: tmp_path)
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), (out / "apresentacao.pptx").write_bytes(b"PK edit"), build_alto(source, facts))[2])
    monkeypatch.setattr(alto_jobs, "jobs", {})
    monkeypatch.setattr(alto_jobs, "_summaries", {})
    return TestClient(app)  # sem `with`: o lifespan (que lê o .env) não roda


def make(id, payload, when, state="completed"):
    built = build_alto(SOURCE)
    result = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                  folder=f"outputs/criar/{id}", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state=state, result=result if state == "completed" else None, payload=payload, usage=None,
                            events=[{"message": "início", "at": "2026-12-01T10:00:00+00:00"}]))
    path = alto_jobs.folder(id)
    (path / "apresentacao.pptx").write_bytes(b"PK original")
    os.utime(path / "job.json", (when, when))
    alto_jobs.jobs.clear()


def test_lista_da_mais_recente_para_a_mais_antiga_com_titulo_data_slides_previa_e_modelo(client):
    a, b, c = "a" * 32, "b" * 32, "c" * 32
    make(a, {"motor": "celular", "modelo_local": "qwen3-0.6b-lora", "pedido": "Horta"}, 1_700_000_000)
    make(b, {"motor": "completo", "provider": "openai", "model": "gpt-5.4-mini", "pedido": "Água"}, 1_700_000_500)
    make(c, {"provider": "ollama", "model": "x"}, 1_700_000_900, state="failed")  # criação que falhou não entra
    (alto_jobs.folder(a).parent / "lixo").mkdir()
    items = client.get("/api/criar").json()["apresentacoes"]
    assert [i["id"] for i in items] == [b, a]
    first = items[0]
    ir = build_alto(SOURCE).validation.ir
    assert first["titulo"] == ir.title and first["slides"] == len(ir.slides) and first["previa"]["number"] == 1
    assert first["modelo"] == "openai · gpt-5.4-mini" and items[1]["modelo"] == "local · qwen3-0.6b-lora"
    assert first["criado_em"] == "2026-12-01T10:00:00+00:00" and first["atualizado_em"] > items[1]["atualizado_em"]
    assert first["versoes"] == 1 and "alto" not in first


def test_abrir_uma_antiga_continua_com_o_historico_e_as_versoes_dos_slides(client):
    a, b = "a" * 32, "b" * 32
    make(a, {"provider": "fixture", "model": "m"}, 1_700_000_000)
    make(b, {"provider": "fixture", "model": "m"}, 1_700_000_500)
    client.post(f"/api/criar/{a}/editar", json={"acao": "ajustar", "slide": 2, "titulo": "Título novo da antiga"})
    alto_jobs.jobs.clear()  # servidor reiniciado: tudo vem do disco
    items = client.get("/api/criar").json()["apresentacoes"]
    assert [i["id"] for i in items] == [a, b] and items[0]["versoes"] == 2  # a editada sobe na lista
    opened = client.get(f"/api/criar/{a}").json()
    assert len(opened["history"]) == 1 and len(opened["result"]["versoes_slides"][1]["items"]) == 2
    undone = client.post(f"/api/criar/{a}/editar", json={"acao": "desfazer"}).json()
    assert undone["result"]["alto"] == SOURCE and undone["future"]
    used = client.post(f"/api/criar/{a}/editar", json={"acao": "avancar"}).json()
    used = client.post(f"/api/criar/{a}/editar", json={"acao": "usar_versao", "slide": 2, "versao": 1}).json()
    assert used["result"]["versoes_slides"][1]["current"] == 0


def test_renomear_baixar_e_apagar(client):
    a = "a" * 32
    make(a, {"provider": "fixture", "model": "m"}, 1_700_000_000)
    assert client.patch(f"/api/criar/{a}", json={"nome": "  Feira:  plano B  "}).json()["nome"] == "Feira: plano B"
    assert client.get("/api/criar").json()["apresentacoes"][0]["titulo"] == "Feira: plano B"
    assert client.patch(f"/api/criar/{a}", json={"nome": "   "}).status_code == 422
    assert client.patch(f"/api/criar/{'f' * 32}", json={"nome": "x"}).status_code == 404

    down = client.get(f"/api/criar/{a}/pptx")
    assert down.status_code == 200 and down.content == b"PK original"
    assert "Feira_%20plano%20B.pptx" in down.headers["content-disposition"]
    client.post(f"/api/criar/{a}/editar", json={"acao": "ajustar", "slide": 1, "tema": "escuro"})
    assert client.get(f"/api/criar/{a}/pptx").content == b"PK edit"  # baixa a versão atual

    assert client.delete(f"/api/criar/{a}").status_code == 204
    assert not alto_jobs.folder(a).exists()
    assert client.get("/api/criar").json()["apresentacoes"] == []
    assert client.get(f"/api/criar/{a}").status_code == 404 and client.delete(f"/api/criar/{a}").status_code == 404
    assert client.delete("/api/criar/..%2F..").status_code in {404, 405}
