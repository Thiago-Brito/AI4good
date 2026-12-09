from pathlib import Path
from contextlib import asynccontextmanager
import hashlib
import json
import tempfile

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from starlette.background import BackgroundTask

from .compiler import compile_ir
from .design_rules import check_design
from .diagnostics import DSLException, failed
from .geometry import aligned_position, bounds, translate
from .ir import Presentation, Relation
from .paths import project_root
from .pipeline import validate_source
from .semantic import validate_ir
from .serializer import to_dsl
from .contextual import GenerationContext


@asynccontextmanager
async def lifespan(app):
    from .local_settings import load_local_settings
    from .user_config import apply_to_environment

    load_local_settings()
    # Chave da OpenAI colada no editor (arquivo na pasta do usuário, fora do repositório): vale sobre o ambiente.
    apply_to_environment()
    yield


app = FastAPI(title="SlideDSL — API local", version="1.1.0", lifespan=lifespan)


class SourcePayload(BaseModel):
    source: str


class IRPayload(BaseModel):
    ir: Presentation


class RelationPayload(IRPayload):
    slide: int
    relation: Relation


class GenerationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=12000)
    strategy: Literal["A", "B", "C", "D"] = "D"
    slides: int | None = Field(default=None, ge=1, le=12)
    strict: bool = True
    seed: int = 42
    reliability: bool = False
    repair_max: int = Field(default=2, ge=0, le=10)
    plan: dict | None = None
    requirements: list[dict] | None = None
    context: GenerationContext | None = None
    base_ir: Presentation | None = None
    current_ir: Presentation | None = None
    media_bindings: dict[str, str] = Field(default_factory=dict, max_length=12)
    base_source: str | None = Field(default=None, max_length=120000)


@app.get("/api/models")
def local_models():
    from .models.base import ModelError
    from .models.ollama_model import OllamaTextModel

    try:
        model = OllamaTextModel("", timeout=5)
        tags = model._request("GET", "/api/tags")
        return {
            "available": True,
            "models": [
                {"name": m["name"], "digest": m.get("digest")} for m in tags.get("models", [])
            ],
        }
    except ModelError as exc:
        return {"available": False, "models": [], "error": str(exc)}


@app.get("/api/modelos-locais")
def modelos_locais_api():
    """GGUF do motor igual ao celular (config/modelos_locais.json), com o que existe nesta máquina."""
    from .motor_celular import modelos_locais

    return {"modelos": modelos_locais()}


@app.post("/api/generations", status_code=202)
def start_generation(payload: GenerationPayload):
    from .evolution import requested_count
    from .generation_jobs import submit_job

    try:
        if not payload.prompt.strip():
            raise ValueError("Escreva o pedido da apresentação.")
        requested_count(payload.prompt)  # Reject unsupported counts before queueing.
        if payload.plan is not None:
            from .planning import DeckPlan

            DeckPlan.model_validate(payload.plan)
            if payload.requirements is None:
                raise ValueError("Correção exige os critérios congelados da geração.")
        if (payload.base_ir is None) != (payload.current_ir is None):
            raise ValueError("Sincronização exige cena original e cena editada.")
        if payload.context is not None and payload.strategy not in {"C", "D"}:
            raise ValueError("Configurações contextuais exigem C ou D.")
        if payload.media_bindings:
            import re
            from .media import cached_assets

            catalog = {a["id"] for a in cached_assets()}
            for path, id in payload.media_bindings.items():
                match = re.fullmatch(r"slides\.(\d+)\.media\.(\d+)\.asset", path)
                if not match or id not in catalog or payload.plan is None:
                    raise ValueError("Seleção manual exige campo existente e imagem armazenada.")
                si, mi = map(int, match.groups())
                if si >= len(payload.plan["slides"]) or mi >= len(
                    payload.plan["slides"][si].get("media", [])
                ):
                    raise ValueError("Campo de imagem não existe no plano.")
        if payload.requirements is not None:
            from .requirements import Requirement

            for requirement in payload.requirements:
                Requirement.model_validate(requirement)
        return submit_job(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.get("/api/generations/{id}")
def generation_progress(id: str):
    import re
    from .generation_jobs import read_job

    if not re.fullmatch(r"[a-f0-9]{32}", id):
        raise HTTPException(404, detail="Geração não encontrada.")
    try:
        return read_job(id)
    except KeyError as exc:
        raise HTTPException(404, detail="Geração não encontrada.") from exc


@app.get("/api/providers")
def provider_configuration():
    """Configuração local, sem revelar chave nem consultar serviço remoto."""
    import os

    from .model_usage import pricing_for

    from .user_config import openai_status

    # Da chave só saem os 4 últimos caracteres e de onde ela veio ("arquivo" do usuário ou "ambiente").
    status = openai_status()
    remote = status["model"]
    return {
        "openai": {
            "configured": bool(os.environ.get("OPENAI_API_KEY")),
            "key_last4": status["key_last4"],
            "key_source": status["key_source"],
            "default_model": remote,
            "pricing": pricing_for(remote),
            "supports_schema": True,
        },
    }


class OpenAIConfigPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A chave nunca volta em resposta nem em mensagem de erro: só os 4 últimos caracteres.
    api_key: str | None = Field(default=None, min_length=1, max_length=400)
    model: str | None = Field(default=None, min_length=1, max_length=80)


@app.post("/api/openai/config")
def save_openai_configuration(payload: OpenAIConfigPayload):
    """GPT com a chave do usuário: salva a chave e/ou o modelo na pasta do usuário, fora do repositório."""
    from .user_config import set_openai

    if payload.api_key is None and payload.model is None:
        raise HTTPException(422, detail="Envie a chave ou o modelo.")
    try:
        set_openai(payload.api_key, payload.model)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return provider_configuration()


@app.delete("/api/openai/config")
def remove_openai_key():
    from .user_config import clear_openai_key

    clear_openai_key()
    return provider_configuration()


class OpenAITestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str | None = Field(default=None, min_length=1, max_length=80)


@app.post("/api/openai/test")
def test_openai_key(payload: OpenAITestPayload):
    """Botão "Testar chave": consulta o modelo no catálogo da conta; não gera texto."""
    from .models.openai_model import OpenAITextModel
    from .user_config import openai_status

    model = (payload.model or openai_status()["model"]).strip()
    ok, message = OpenAITextModel(model).available()
    return {"ok": ok, "model": model,
            "message": f"Chave válida: o modelo “{model}” está acessível. A geração ainda depende de crédito na conta."
            if ok else message}


class CriarPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pedido: str = Field(min_length=3, max_length=4000)
    model: str = Field(min_length=1, max_length=200)
    provider: Literal["ollama", "llamacpp", "openai"] = "ollama"
    slides: int = Field(default=6, ge=3, le=12)
    candidatos: int = Field(default=1, ge=1, le=4)
    reparos: int = Field(default=2, ge=0, le=3)
    buscador: Literal["searxng", "nenhum"] = "searxng"
    idiomas: list[Literal["pt", "en", "es"]] = Field(default_factory=lambda: ["pt", "en"])
    tema: Literal["auto", "claro", "escuro", "editorial", "vibrante", "natural", "noturno"] = "auto"
    documentos: list[str] = Field(default_factory=list, max_length=8)
    fontes: Literal["documentos", "documentos+internet"] | None = None
    imagens: bool = False
    lote: bool = False
    imagens_fonte: Literal["livres", "livres_ia", "ia"] = "livres"
    imagens_ia_qualidade: Literal["economica", "media"] = "economica"
    contato: str | None = Field(default=None, max_length=120)
    permitir_sem_fatos: bool = False
    modo: Literal["json", "gramatica", "direto"] | None = None
    # "celular": o mesmo pipeline do app Android (gramática com limites + frases), em modelo GGUF local.
    motor: Literal["completo", "celular"] = "completo"
    modelo_local: str | None = Field(default=None, max_length=80)
    max_calls: int | None = Field(default=None, ge=1, le=200)  # None: 10 por slide, no mínimo 60
    max_output_tokens: int = Field(default=2048, ge=256, le=8192)


@app.post("/api/criar", status_code=202)
def start_creation(payload: CriarPayload):
    """Fluxo SlideDSL Alto: pesquisa → roteiro → slides → PPTX (docs/SLIDEDSL_ALTO.md)."""
    from .alto_jobs import submit

    if not payload.pedido.strip():
        raise HTTPException(422, detail="Escreva o pedido da apresentação.")
    if payload.motor == "celular":
        from .motor_celular import modelo_local

        try:
            modelo_local(payload.modelo_local or "")
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        if not 4 <= payload.slides <= 8 or len(payload.documentos) > 1:
            raise HTTPException(422, detail="O motor do celular aceita de 4 a 8 slides e no máximo um documento.")
        # Edições depois (refazer slide) usam o llama-server que o motor deixou ligado.
        payload = payload.model_copy(update={"provider": "llamacpp", "model": payload.modelo_local})
    if payload.modo == "gramatica" and payload.provider != "llamacpp":
        raise HTTPException(422, detail="O modo gramática (GBNF) exige o provedor llama.cpp.")
    if payload.provider == "openai":
        import os

        if not os.environ.get("OPENAI_API_KEY"):
            raise HTTPException(422, detail="Cole a chave da OpenAI em “GPT com a sua chave” ou configure "
                                            "OPENAI_API_KEY no ambiente do servidor.")
    try:
        from .documents import document_path

        if len(payload.documentos) != len(set(payload.documentos)):
            raise ValueError("Documentos repetidos.")
        for document_id in payload.documentos:
            if not (document_path(document_id) / "index.json").is_file():
                raise ValueError("Documento não encontrado.")
        if payload.fontes and not payload.documentos:
            raise ValueError("Selecione arquivos de base para esse modo de fontes.")
        return submit(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.get("/api/searxng/status")
def searxng_health():
    """Estado do SearXNG local, mostrado no painel antes de criar."""
    from .research import searxng_status

    return searxng_status()


def _job_id(id: str) -> str:
    import re

    if not re.fullmatch(r"[a-f0-9]{32}", id):
        raise HTTPException(404, detail="Criação não encontrada.")
    return id


@app.get("/api/criar")
def list_creations():
    """"Minhas apresentações": criações prontas, da mais recente para a mais antiga."""
    from .alto_jobs import list_jobs

    return {"apresentacoes": list_jobs()}


class RenamePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome: str = Field(min_length=1, max_length=120)


@app.patch("/api/criar/{id}")
def rename_creation(id: str, payload: RenamePayload):
    from .alto_jobs import rename_job

    try:
        return rename_job(_job_id(id), payload.nome)
    except KeyError as exc:
        raise HTTPException(404, detail="Criação não encontrada.") from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.delete("/api/criar/{id}", status_code=204)
def delete_creation(id: str):
    from .alto_jobs import delete_job

    try:
        delete_job(_job_id(id))
    except KeyError as exc:
        raise HTTPException(404, detail="Criação não encontrada.") from exc
    except RuntimeError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.get("/api/criar/{id}/pptx")
def download_creation(id: str):
    from .alto_jobs import job_pptx

    try:
        path, name = job_pptx(_job_id(id))
    except KeyError as exc:
        raise HTTPException(404, detail="Arquivo .pptx não encontrado.") from exc
    return FileResponse(path, filename=name,
                        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation")


@app.get("/api/criar/{id}")
def creation_progress(id: str):
    import re
    from .alto_jobs import read_job

    if not re.fullmatch(r"[a-f0-9]{32}", id):
        raise HTTPException(404, detail="Criação não encontrada.")
    try:
        return read_job(id)
    except KeyError as exc:
        raise HTTPException(404, detail="Criação não encontrada.") from exc


class AltoEditPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # "desfazer" volta uma versão e "avancar" refaz a versão desfeita (botões "Desfazer" e "Refazer" do editor);
    # "refazer" é reescrever um slide com a IA (com `foto_arquivo`, a foto anexada entra no slide refeito).
    acao: Literal["refazer", "ajustar", "sem_foto", "excluir", "desfazer", "avancar", "inserir_foto", "documento",
                  "usar_versao"]
    slide: int = Field(default=1, ge=1)
    instrucao: str | None = Field(default=None, max_length=2000)
    tema: Literal["auto", "claro", "escuro", "editorial", "vibrante", "natural", "noturno"] | None = None
    foto_buscar: str | None = Field(default=None, min_length=1, max_length=200)
    foto_arquivo: str | None = Field(default=None, max_length=250)
    mover_para: int | None = Field(default=None, ge=1)
    # inserir_foto: título do slide novo e posição (depois de qual slide; 0 = começo; ausente = antes da conclusão).
    # ajustar: `titulo` ou `subtitulo` troca o texto desse campo do slide (comando de voz "o título é ...").
    titulo: str | None = Field(default=None, max_length=160)
    subtitulo: str | None = Field(default=None, max_length=300)
    depois: int | None = Field(default=None, ge=0)
    # usar_versao: troca o slide `slide` pela versão `versao` (de 1 a 10) do carrossel; as outras continuam guardadas.
    versao: int | None = Field(default=None, ge=1, le=10)
    # documento: id devolvido por POST /api/documents; o tipo sai da instrução, salvo `tipo`; `inserir` cria um
    # slide novo depois do slide `slide` em vez de substituí-lo.
    documento: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    tipo: Literal["topicos", "numeros", "grafico", "comparacao", "etapas", "linha_do_tempo"] | None = None
    inserir: bool = False
    # Motor das edições com IA (refazer, documento) quando é outro que não o que criou a apresentação:
    # "openai" = GPT com a chave do usuário; "local" = modelo GGUF local (voltar ao modelo local).
    # `ia_modelo`: nome do modelo do GPT ou id do modelo local; ausente = padrão.
    ia: Literal["openai", "local"] | None = None
    ia_modelo: str | None = Field(default=None, min_length=1, max_length=80)


@app.post("/api/criar/{id}/editar")
def edit_creation(id: str, payload: AltoEditPayload):
    import re
    from .alto_jobs import edit_job

    if not re.fullmatch(r"[a-f0-9]{32}", id):
        raise HTTPException(404, detail="Criação não encontrada.")
    try:
        if payload.foto_arquivo:
            from .media import resolve_asset

            resolve_asset(payload.foto_arquivo)
        if payload.ia == "openai" and payload.acao in {"refazer", "documento"}:
            import os

            if not os.environ.get("OPENAI_API_KEY"):
                raise ValueError("Cole a chave da OpenAI em “GPT com a sua chave” antes de editar com o GPT.")
        return edit_job(id, payload.model_dump())
    except KeyError as exc:
        raise HTTPException(404, detail="Criação não encontrada.") from exc
    except (ValueError, OSError, DSLException) as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.post("/api/alto/parse")
def parse_alto_document(payload: SourcePayload):
    """Abre um .slda no editor: compila para SlideDSL 1.1 e devolve a cena."""
    from .alto_compile import build_alto

    result = build_alto(payload.source)
    if result.validation is None or result.validation.ir is None:
        raise HTTPException(422, detail=[d.model_dump() for d in result.all_diagnostics])
    return {
        "source": result.dsl,
        "ir": result.validation.ir,
        "report": {
            **result.validation.report(),
            "diagnostics": [d.model_dump() for d in result.all_diagnostics],
        },
    }


class RequirementsPayload(IRPayload):
    requirements: list[dict]
    source: str | None = None


@app.post("/api/requirements/validate")
def validate_requirements(payload: RequirementsPayload):
    from .pipeline import ValidationResult
    from .requirements import evaluate_requirements
    from .parser import parse

    try:
        result = ValidationResult(ir=payload.ir, semantic_success=not validate_ir(payload.ir))
        if payload.source:
            result.ast = parse(payload.source)
            result.parse_success = True
        return evaluate_requirements(result, payload.requirements)
    except (ValueError, DSLException) as exc:
        raise HTTPException(422, detail=str(exc)) from exc


def normalize_ir(deck: Presentation):
    deck = deck.model_copy(deep=True)
    for s in deck.slides:
        s.elements.sort(key=lambda e: e.z)
        for z, e in enumerate(s.elements):
            e.z = z
            if e.color:
                e.color = e.color.upper()
    return deck


def report_ir(deck: Presentation):
    from .visual_validation import check_visual
    from .diagnostics import Diagnostic

    diagnostics = (
        validate_ir(deck)
        + check_design(deck)
        + [Diagnostic.model_validate(d) for d in check_visual(deck)]
    )
    return {"valid": not failed(diagnostics), "diagnostics": [d.model_dump() for d in diagnostics]}


@app.get("/api/health")
def health():
    return {"status": "ok", "schema_version": "1.1"}


@app.get("/api/local-demo")
def local_demo():
    root = project_root()
    manifest = root / "outputs/demo_local/latest.json"
    if not manifest.is_file():
        raise HTTPException(404, detail="Execute a demo local antes de abrir o resultado.")
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        path = (root / data["source"]).resolve()
        if not path.is_relative_to((root / "outputs").resolve()) or path.suffix != ".sld":
            raise ValueError("Manifesto fora de outputs ou sem SlideDSL.")
        source = path.read_bytes()
        if hashlib.sha256(source).hexdigest() != data["sha256"]:
            raise ValueError("A apresentação mudou desde a publicação da demo.")
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    return {"source": source.decode("utf-8"), "path": data["source"]}


@app.post("/api/parse")
def parse_document(payload: SourcePayload):
    result = validate_source(payload.source)
    if not result.semantic_success:
        raise HTTPException(422, detail=result.report())
    return {"ir": result.ir.model_dump(), "report": result.report()}


@app.post("/api/validate")
def validate_document(payload: IRPayload):
    return report_ir(normalize_ir(payload.ir))


@app.post("/api/export")
def export_document(payload: IRPayload):
    deck = normalize_ir(payload.ir)
    errors = validate_ir(deck)
    if errors or any(e.width <= 0 or e.height <= 0 for s in deck.slides for e in s.elements):
        raise HTTPException(422, detail=report_ir(deck))
    source = to_dsl(deck)
    # Verifica exportação pela mesma cadeia antes de entregar código.
    result = validate_source(source)
    if not result.semantic_success:
        raise HTTPException(422, detail=result.report())
    return {"source": source}


def _compile_to_temp(ir: Presentation) -> Path:
    deck = normalize_ir(ir)
    report = report_ir(deck)
    if not report["valid"]:
        raise HTTPException(422, detail=report)
    folder = project_root() / "outputs/editor"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".pptx", delete=False) as f:
        target = Path(f.name)
    target.unlink()
    try:
        compile_ir(deck, target)
    except DSLException as exc:
        raise HTTPException(422, detail=[d.model_dump() for d in exc.diagnostics]) from exc
    except (OSError, RuntimeError) as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(503, detail=str(exc)) from exc
    return target


class GoogleSlidesPayload(IRPayload):
    title: str = Field(default="Apresentação SlideDSL", max_length=200)


_google_flow = None


def _google():
    global _google_flow
    from . import google_slides

    if _google_flow is None:
        _google_flow = google_slides.LoginFlow()
    return google_slides, _google_flow


@app.get("/api/google/status")
def google_status():
    module, flow = _google()
    return module.status(flow)


@app.post("/api/google/login")
def google_login():
    module, flow = _google()
    try:
        return {"auth_url": flow.start()}
    except module.GoogleError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@app.post("/api/google/slides")
def google_slides_export(payload: GoogleSlidesPayload):
    module, _ = _google()
    if not module.load_token():
        raise HTTPException(401, detail="Faça login no Google primeiro.")
    target = _compile_to_temp(payload.ir)
    try:
        return module.upload_pptx(target, payload.title)
    except module.GoogleError as exc:
        raise HTTPException(502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, detail=f"Sem conexão com o Google: {exc}") from exc
    finally:
        target.unlink(missing_ok=True)


@app.post("/api/compile")
def compile_document(payload: IRPayload):
    target = _compile_to_temp(payload.ir)
    return FileResponse(
        target,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename="apresentacao.pptx",
        background=BackgroundTask(target.unlink, missing_ok=True),
    )


@app.post("/api/relation")
def apply_relation(payload: RelationPayload):
    deck = normalize_ir(payload.ir)
    if validate_ir(deck):
        raise HTTPException(422, detail=report_ir(deck))
    slide = next((s for s in deck.slides if s.number == payload.slide), None)
    if slide is None:
        raise HTTPException(422, detail="Slide não existe.")
    r = payload.relation
    elements = {e.id: e for e in slide.elements}
    groups = {g.id: g for g in slide.groups}

    def objects(id):
        if id in elements:
            return [elements[id]]
        if id in groups:
            return [elements[m] for m in groups[id].members]
        raise HTTPException(422, detail="Referência não existe no mesmo slide.")

    target, reference = objects(r.target), objects(r.reference)
    if {e.id for e in target} & {e.id for e in reference}:
        raise HTTPException(
            422, detail="Relação exige conjuntos diferentes e sem sobreposição de IDs."
        )
    a, b = bounds(target), bounds(reference)
    if r.kind == "below":
        x, y = b[0], b[3] + r.margin
    elif r.kind == "right":
        x, y = b[2] + r.margin, b[1]
    else:
        x, y = aligned_position(a, b, "right" if r.kind == "align_right" else r.kind)
    translate(target, x, y)
    family = "position" if r.kind in {"below", "right"} else "alignment"
    slide.relations = [
        old
        for old in slide.relations
        if not (
            old.target == r.target
            and ("position" if old.kind in {"below", "right"} else "alignment") == family
        )
    ] + [r]
    return {"ir": deck.model_dump()}


@app.get("/api/examples/{name}")
def example(name: str):
    choices = {
        "cinco_slides": "cinco_slides.sld",
        "negativo_fora": "negativo_fora.sld",
        "operacoes": "operacoes.sld",
    }
    if name not in choices:
        raise HTTPException(404, detail="Exemplo não existe.")
    return {"source": (project_root() / "examples" / choices[name]).read_text(encoding="utf-8")}


class ImageSearchPayload(BaseModel):
    provider: Literal["auto", "openverse", "commons", "nasa"] = "auto"
    query: str = Field(min_length=1, max_length=200)
    offline: bool = False


class ImageSelectionPayload(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{64}$")
    reviewed: bool = False


@app.post("/api/images/search")
def image_search(payload: ImageSearchPayload):
    from .media import search_images, automatic_search

    try:
        return (
            automatic_search(payload.query, offline=payload.offline)
            if payload.provider == "auto"
            else search_images(payload.provider, payload.query, offline=payload.offline)
        )
    except Exception as exc:
        raise HTTPException(
            503, detail=f"Busca indisponível; geração offline continua disponível: {exc}"
        ) from exc


@app.post("/api/images/select")
def image_select(payload: ImageSelectionPayload):
    from .media import cache_image

    try:
        return cache_image(payload.id, reviewed=payload.reviewed)
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, detail=f"Download indisponível: {exc}") from exc


@app.get("/api/images/cache")
def image_cache():
    from .media import cached_assets

    return {"results": cached_assets()}


class DocumentPayload(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    data_base64: str = Field(max_length=7_000_000)


class LocalImagePayload(DocumentPayload):
    author: str = Field(default="", max_length=200)
    license_note: str = Field(min_length=1, max_length=300)
    rights_confirmed: bool = False


@app.post("/api/images/local", status_code=201)
def add_local_image(payload: LocalImagePayload):
    import base64
    from .media import local_image

    try:
        return local_image(
            payload.name,
            base64.b64decode(payload.data_base64, validate=True),
            author=payload.author,
            license_note=payload.license_note,
            rights_confirmed=payload.rights_confirmed,
        )
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.post("/api/documents", status_code=201)
def add_reference(payload: DocumentPayload):
    import base64
    from .documents import add_document

    try:
        return add_document(payload.name, base64.b64decode(payload.data_base64, validate=True))
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.delete("/api/documents/{id}")
def remove_reference(id: str):
    from .documents import delete_document

    try:
        delete_document(id)
        return {
            "deleted": True,
            "note": "Trechos já usados permanecem nos trabalhos; exclua os trabalhos para remover essas cópias.",
        }
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.delete("/api/generations/{id}")
def remove_generation(id: str):
    import re
    import shutil
    from .generation_jobs import jobs, lock

    if not re.fullmatch(r"[a-f0-9]{32}", id):
        raise HTTPException(422, detail="Identificador inválido.")
    with lock:
        if id in jobs and jobs[id]["state"] in {"running", "queued"}:
            raise HTTPException(409, detail="Aguarde o trabalho terminar antes de excluir.")
        path = (project_root() / "outputs/generation_jobs" / id).resolve()
        if not path.is_relative_to((project_root() / "outputs/generation_jobs").resolve()):
            raise HTTPException(422, detail="Caminho inválido.")
        if path.exists():
            shutil.rmtree(path)
        jobs.pop(id, None)
    return {"deleted": True}


@app.delete("/api/images/cache/{id}")
def remove_image(id: str):
    from .media import safe_id, store_root

    try:
        safe_id(id)
        # Explicit deletion; callers are told existing presentations may require re-selection.
        (project_root() / "assets/media" / f"{id}.png").unlink(missing_ok=True)
        (store_root() / "assets" / f"{id}.json").unlink(missing_ok=True)
        (store_root() / "candidates" / f"{id}.json").unlink(missing_ok=True)
        for cache in (store_root() / "searches").glob("*.json"):
            entries = json.loads(cache.read_text("utf-8"))
            cache.write_text(json.dumps([i for i in entries if i["id"] != id]), "utf-8")
        return {
            "deleted": True,
            "note": "Apresentações que usam esse arquivo precisam selecionar uma imagem novamente.",
        }
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.middleware("http")
async def bounded_local_requests(request, call_next):
    from fastapi.responses import JSONResponse
    from urllib.parse import urlsplit

    origin = request.headers.get("origin")
    same_origin = origin and urlsplit(origin).netloc == request.headers.get("host")
    development_origin = origin in {
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    } and request.url.hostname in {"127.0.0.1", "localhost"}
    if origin and not (same_origin or development_origin):
        return JSONResponse({"detail": "Origem externa bloqueada."}, status_code=403)
    if request.method in {"POST", "PUT", "PATCH"}:
        data, size = [], 0
        async for part in request.stream():
            size += len(part)
            if size > 4 * 1024 * 1024:
                return JSONResponse({"detail": "Solicitação maior que 4 MiB."}, status_code=413)
            data.append(part)
        request._body = b"".join(data)
    return await call_next(request)


app.mount("/assets", StaticFiles(directory=project_root() / "assets"), name="assets")
dist = project_root() / "editor/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="editor")
