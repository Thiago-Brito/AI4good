"""Feira, etapa 6.4: GPT com a chave do usuário no PC. Só cliente HTTP simulado: nenhuma chamada real à OpenAI.

O `TestClient` é usado sem `with` de propósito: assim a subida do servidor não roda e o `.env` local (que pode ter uma
chave de verdade) não é lido. Onde a subida importa, o teste chama `apply_to_environment()` direto.
"""

import json
import os

from fastapi.testclient import TestClient
import httpx
import pytest

from slidedsl import alto_edit, alto_jobs, user_config
from slidedsl.alto import parse_alto
from slidedsl.alto_compile import build_alto
from slidedsl.models.base import ModelError
from slidedsl.models.openai_model import OpenAITextModel, fit_to_schema
from slidedsl.paths import project_root
from slidedsl.server import app
from test_documentos_edicao_r7 import SOURCE, EditModel

KEY = "sk-test-0000000000000000000000000000FAKE"  # chave falsa, só para o teste
OTHER = "sk-test-1111111111111111111111111111ENVV"


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SLIDEDSL_OPENAI_MODEL", raising=False)


def test_chave_colada_fica_fora_do_repositorio_e_a_api_so_mostra_os_4_ultimos(no_key):
    client = TestClient(app)
    before = client.get("/api/providers").json()["openai"]
    assert before["configured"] is False and before["key_last4"] is None and before["key_source"] is None
    assert before["default_model"] == user_config.DEFAULT_OPENAI_MODEL == "gpt-5.4-mini"
    saved = client.post("/api/openai/config", json={"api_key": f"  {KEY}\n", "model": "gpt-teste"})
    assert saved.status_code == 200
    status = saved.json()["openai"]
    assert status["configured"] is True and status["key_last4"] == "FAKE" and status["key_source"] == "arquivo"
    assert status["default_model"] == "gpt-teste"
    assert KEY not in saved.text and KEY not in client.get("/api/providers").text
    assert os.environ["OPENAI_API_KEY"] == KEY, "o modelo de texto e as imagens por IA passam a usar a chave"
    path = user_config.config_dir() / "config.json"
    assert json.loads(path.read_text("utf-8")) == {"openai_api_key": KEY, "openai_model": "gpt-teste"}
    assert not path.resolve().is_relative_to(project_root()), "a chave não fica em arquivo do repositório"
    removed = client.delete("/api/openai/config").json()["openai"]
    assert removed["configured"] is False and removed["key_last4"] is None
    assert "OPENAI_API_KEY" not in os.environ and "openai_api_key" not in json.loads(path.read_text("utf-8"))
    assert removed["default_model"] == "gpt-teste", "apagar a chave não apaga o modelo escolhido"


def test_chave_salva_vale_sobre_a_do_ambiente_e_apagar_devolve_a_do_ambiente(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", OTHER)
    client = TestClient(app)
    env = client.get("/api/providers").json()["openai"]
    assert env["key_source"] == "ambiente" and env["key_last4"] == "ENVV"
    assert client.post("/api/openai/config", json={"api_key": KEY}).json()["openai"]["key_last4"] == "FAKE"
    # Servidor reiniciado: a chave salva é aplicada de novo na subida.
    monkeypatch.setenv("OPENAI_API_KEY", OTHER)
    monkeypatch.setattr(user_config, "_applied", False)
    user_config.apply_to_environment()
    client = TestClient(app)
    assert client.get("/api/providers").json()["openai"] | {"pricing": None} == {
        "configured": True, "key_last4": "FAKE", "key_source": "arquivo",
        "default_model": user_config.openai_status()["model"], "pricing": None, "supports_schema": True}
    back = client.delete("/api/openai/config").json()["openai"]
    assert back["key_source"] == "ambiente" and back["key_last4"] == "ENVV" and os.environ["OPENAI_API_KEY"] == OTHER


@pytest.mark.parametrize("payload", [{"api_key": "minha senha secreta 123"}, {"api_key": "sk-curta"},
                                     {"model": "modelo com espaço"}, {}])
def test_chave_ou_modelo_invalido_e_recusado_sem_repetir_o_que_foi_colado(no_key, payload):
    client = TestClient(app)
    response = client.post("/api/openai/config", json=payload)
    assert response.status_code == 422
    assert "secreta" not in response.text and "sk-curta" not in response.text
    assert client.get("/api/providers").json()["openai"]["configured"] is False


def test_pasta_de_configuracao_dentro_do_projeto_e_recusada(monkeypatch):
    monkeypatch.setenv("SLIDEDSL_CONFIG_DIR", str(project_root() / "config"))
    with pytest.raises(ValueError, match="não pode ficar dentro do projeto"):
        user_config.set_openai(api_key=KEY)
    assert not (project_root() / "config" / "config.json").exists()


def client_with(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_testar_chave_consulta_o_catalogo_e_explica_chave_invalida_e_falta_de_internet(no_key, monkeypatch):
    seen = []

    def catalog(request):
        seen.append(request)
        if request.headers["authorization"] != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}})
        if request.url.path.endswith("/gpt-nao-existe"):
            return httpx.Response(404, json={"error": {"message": "not found"}})
        return httpx.Response(200, json={"id": request.url.path.split("/")[-1]})

    original = OpenAITextModel.__init__
    transport = {"handler": catalog}

    def init(self, model, *args, **kwargs):
        original(self, model, *args, **{**kwargs, "client": client_with(transport["handler"])})

    monkeypatch.setattr(OpenAITextModel, "__init__", init)
    client = TestClient(app)
    missing = client.post("/api/openai/test", json={}).json()
    assert missing["ok"] is False and "ausente" in missing["message"] and not seen, "sem chave não há chamada"
    client.post("/api/openai/config", json={"api_key": KEY, "model": "gpt-teste"})
    good = client.post("/api/openai/test", json={}).json()
    assert good == {"ok": True, "model": "gpt-teste", "message":
                    "Chave válida: o modelo “gpt-teste” está acessível. A geração ainda depende de crédito na conta."}
    assert seen[-1].method == "GET" and seen[-1].url.path == "/v1/models/gpt-teste"
    other = client.post("/api/openai/test", json={"model": "gpt-nao-existe"}).json()
    assert other["ok"] is False and "“gpt-nao-existe” não existe" in other["message"]
    client.post("/api/openai/config", json={"api_key": OTHER})
    bad = client.post("/api/openai/test", json={})
    assert bad.json()["ok"] is False and "chave inválida ou revogada" in bad.json()["message"]
    assert "volte ao modelo local" in bad.json()["message"]
    assert KEY not in bad.text and OTHER not in bad.text, "o corpo do erro da OpenAI não vai para a mensagem"

    def offline(request):
        raise httpx.ConnectError("sem rede")

    transport["handler"] = offline
    down = client.post("/api/openai/test", json={}).json()
    assert down["ok"] is False and down["message"].startswith("Sem conexão com a OpenAI")


def test_geracao_usa_saida_estruturada_estrita_e_erros_nao_levam_a_chave(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    schema = {"type": "object", "required": ["titulo"], "properties": {
        "titulo": {"type": "string", "minLength": 3, "maxLength": 40}, "autor": {"type": "string", "minLength": 1}}}
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"titulo": "Horta na escola", "autor": ""})}}]})

    model = OpenAITextModel("gpt-teste", client=client_with(handler))
    assert json.loads(model.generate("s", "u", response_schema=schema)) == {"titulo": "Horta na escola"}
    sent = requests[0]["response_format"]
    assert sent["type"] == "json_schema" and sent["json_schema"]["strict"] is True
    assert sent["json_schema"]["schema"]["required"] == ["titulo", "autor"]
    assert sent["json_schema"]["schema"]["additionalProperties"] is False

    def unauthorized(request):
        return httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {KEY}"}})

    with pytest.raises(ModelError) as error:
        OpenAITextModel("gpt-teste", client=client_with(unauthorized)).generate("s", "u")
    assert "HTTP 401" in str(error.value) and KEY not in str(error.value) and "Incorrect" not in str(error.value)


def test_campo_opcional_vazio_do_modo_estrito_e_tratado_como_ausente():
    schema = {"type": "object", "required": ["titulo"], "properties": {
        "titulo": {"type": "string", "minLength": 3, "maxLength": 10}, "autor": {"type": "string", "minLength": 1},
        "notas": {"type": "string"}, "itens": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "string"}}}}
    assert fit_to_schema({"titulo": "Um título comprido", "autor": "", "notas": "", "itens": []}, schema) == {
        "titulo": "Um título ", "notas": ""}
    assert fit_to_schema({"titulo": "", "autor": "Ana", "itens": ["a", "b", "c", "d"]}, schema) == {
        "titulo": "", "autor": "Ana", "itens": ["a", "b", "c"]}


def _job(tmp_path, monkeypatch, payload):
    monkeypatch.setattr(alto_jobs, "project_root", lambda: tmp_path)
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), build_alto(source, facts))[1])
    monkeypatch.setattr(alto_jobs, "jobs", {})
    id = "7" * 32
    built = build_alto(SOURCE)
    original = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                    folder="outputs/fixture", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state="completed", result=original, payload=payload, usage=None))
    return id


def test_edicao_usa_o_gpt_quando_escolhido_mesmo_em_apresentacao_criada_com_modelo_local(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    id = _job(tmp_path, monkeypatch, {"motor": "celular", "modelo_local": "qwen3-0.6b-lora", "provider": "llamacpp"})
    made = []

    class Gpt(EditModel):
        def __init__(self, model, **kwargs):
            super().__init__()
            self.metadata = {"model_requested": model}
            made.append(model)

    monkeypatch.setattr("slidedsl.models.openai_model.OpenAITextModel", Gpt)
    monkeypatch.setattr("slidedsl.motor_celular.refazer_celular",
                        lambda *a, **k: pytest.fail("com o GPT escolhido, o modelo local não é usado"))
    client = TestClient(app)
    edited = client.post(f"/api/criar/{id}/editar", json={
        "acao": "refazer", "slide": 2, "instrucao": "Compare os modos", "ia": "openai", "ia_modelo": "gpt-teste"})
    assert edited.status_code == 200 and made == ["gpt-teste"]
    assert parse_alto(edited.json()["result"]["alto"]).slides[1].kind == "comparacao"
    assert KEY not in edited.text


def test_voltar_ao_modelo_local_em_apresentacao_criada_com_o_gpt_e_gpt_sem_chave_e_recusado(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    id = _job(tmp_path, monkeypatch, {"motor": "completo", "provider": "openai", "model": "gpt-teste"})
    used = []

    def local(model_id=None):
        used.append(model_id)
        return EditModel()

    monkeypatch.setattr(alto_jobs, "_local_model", local)
    monkeypatch.setattr(alto_jobs, "_model", lambda payload: pytest.fail("voltou ao modelo local: a OpenAI não é chamada"))
    client = TestClient(app)
    refused = client.post(f"/api/criar/{id}/editar", json={
        "acao": "refazer", "slide": 2, "instrucao": "Compare os modos", "ia": "openai"})
    assert refused.status_code == 422 and "Cole a chave da OpenAI" in refused.json()["detail"]
    edited = client.post(f"/api/criar/{id}/editar", json={
        "acao": "refazer", "slide": 2, "instrucao": "Compare os modos", "ia": "local", "ia_modelo": "qwen3-0.6b"})
    assert edited.status_code == 200 and used == ["qwen3-0.6b"]
    assert parse_alto(edited.json()["result"]["alto"]).slides[1].kind == "comparacao"
