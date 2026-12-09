"""Execuções do fluxo SlideDSL Alto para o editor: fila de 1, progresso e evidências."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import json
from threading import RLock
from uuid import uuid4

from .paths import project_root, replace_file

# Histórico de versões de uma apresentação (etapa 6.3 da feira): até 30 estados contando o atual, como no celular
# (mobile/app/src/pipeline/history.ts). `history` guarda os estados anteriores e `future` os desfeitos.
HISTORY_LIMIT = 30

executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="slidedsl-alto")
lock = RLock()
jobs: dict[str, dict] = {}


def folder(id: str):
    return project_root() / "outputs/criar" / id


def _persist(job):
    path = folder(job["id"])
    path.mkdir(parents=True, exist_ok=True)
    temp = path / "job.tmp.json"
    temp.write_text(json.dumps(job, ensure_ascii=False, default=str), "utf-8")
    replace_file(temp, path / "job.json")


def read_job(id: str) -> dict:
    with lock:
        if id in jobs:
            return deepcopy(jobs[id])
    path = folder(id) / "job.json"
    if not path.is_file():
        raise KeyError(id)
    job = json.loads(path.read_text("utf-8"))
    if job["state"] in {"queued", "running"}:
        job.update(state="failed", error="Servidor reiniciado durante a geração; gere novamente.")
    return job


def _model_label(payload):
    """Modelo que criou a apresentação, como aparece em "Minhas apresentações"."""
    if payload.get("motor") == "celular":
        return f"local · {payload.get('modelo_local') or 'padrão'}"
    return " · ".join(str(payload[k]) for k in ("provider", "model") if payload.get(k)) or "desconhecido"


_summaries: dict[str, tuple[float, dict]] = {}


def list_jobs() -> list[dict]:
    """"Minhas apresentações" (feira, etapa 6, item 3b): as criações prontas em outputs/criar/<id>/, da mais
    recente para a mais antiga. Cada item traz título, datas, número de slides, a prévia do 1º slide e o modelo.
    O resumo de cada trabalho fica em memória enquanto o job.json não muda."""
    root = project_root() / "outputs/criar"
    items = []
    for path in root.glob("*/job.json") if root.is_dir() else ():
        id = path.parent.name
        if len(id) != 32 or any(c not in "0123456789abcdef" for c in id):
            continue
        try:
            changed = path.stat().st_mtime
            cached = _summaries.get(id)
            if cached and cached[0] == changed:
                items.append(cached[1])
                continue
            job = json.loads(path.read_text("utf-8"))
            ir = (job.get("result") or {}).get("ir")
            if job.get("state") != "completed" or not ir or not ir.get("slides") or not job["result"].get("alto"):
                continue
            payload = job.get("payload") or {}
            created = next((e.get("at") for e in job.get("events") or [] if e.get("at")), None)
            stamp = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds")  # noqa: E731
            summary = dict(id=id, titulo=job.get("nome") or ir.get("title") or payload.get("pedido") or "Apresentação",
                           criado_em=str(created or stamp(path.parent.stat().st_ctime)), atualizado_em=stamp(changed),
                           slides=len(ir["slides"]), modelo=_model_label(payload), previa=ir["slides"][0],
                           tema=ir.get("theme") or "claro",
                           # Estados guardados: os anteriores, o atual e os desfeitos (como presentationMeta do app).
                           versoes=len(job.get("history") or []) + 1 + len(job.get("future") or []))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # pasta incompleta ou job.json ilegível: fica fora da lista
        _summaries[id] = (changed, summary)
        items.append(summary)
    return sorted(items, key=lambda item: item["atualizado_em"], reverse=True)


def _idle_job(id):
    job = read_job(id)
    if jobs.get(id, {}).get("editing") or jobs.get(id, {}).get("state") in {"queued", "running"}:
        raise RuntimeError("Aguarde a criação ou a edição em andamento terminar.")
    return job


def rename_job(id: str, name: str) -> dict:
    """Renomeia a apresentação na lista (o título dentro dos slides não muda)."""
    name = " ".join(name.split())
    if not name:
        raise ValueError("Escreva um nome para a apresentação.")
    with lock:
        job = _idle_job(id)
        job["nome"] = name[:120]
        jobs[id] = job
        _persist(job)
    return read_job(id)


def delete_job(id: str) -> None:
    """Apaga a apresentação e tudo o que foi gerado com ela (pasta outputs/criar/<id>/)."""
    import shutil

    with lock:
        _idle_job(id)
        jobs.pop(id, None)
        _summaries.pop(id, None)
        shutil.rmtree(folder(id))


def job_pptx(id: str):
    """Caminho do .pptx da versão atual da apresentação e o nome para baixar."""
    job = read_job(id)
    result = job.get("result") or {}
    path = project_root() / (result.get("folder") or "") / "apresentacao.pptx"
    if not result.get("folder") or not path.is_file():
        path = folder(id) / "apresentacao.pptx"
    if not path.is_file():
        raise KeyError(id)
    name = "".join(c if c.isalnum() or c in " -_" else "_" for c in (job.get("nome") or (result.get("ir") or {}).get("title") or "apresentacao"))
    return path, (name.strip()[:80] or "apresentacao") + ".pptx"


def _model(payload):
    from .models.factory import create_model

    model = create_model(payload["provider"], payload["model"])
    if payload["provider"] == "ollama":
        model.context_length = 8192
        model.output_tokens = 2048
        model.metadata.update(num_ctx=8192, num_predict=2048)
    elif payload["provider"] == "openai":
        model.output_tokens = payload.get("max_output_tokens", 2048)
    return model


def _local_model(model_id=None):
    """Modelo GGUF local pelo llama-server do motor "igual ao celular" (o padrão do config, se não vier o id)."""
    from .models.llamacpp_model import LlamaCppTextModel
    from .motor_celular import modelo_local, modelos_locais, servidor

    if not model_id:
        available = [m for m in modelos_locais() if m["disponivel"]]
        if not available:
            raise ValueError("Nenhum modelo local (GGUF) encontrado em SLIDEDSL_GGUF_DIR.")
        model_id = next((m for m in available if m.get("padrao")), available[0])["id"]
    return LlamaCppTextModel("local", base_url=servidor.garantir(modelo_local(model_id)["arquivo"]))


def _edit_model(job, payload):
    """Modelo das edições com IA (refazer, documento). Sem `ia` no pedido, é o motor que criou a apresentação;
    com `ia`, o usuário trocou de motor depois: "openai" = GPT com a chave dele, "local" = modelo GGUF local
    (feira, etapa 6.4: "quando escolhido, a geração e as edições usam a OpenAI" e "voltar ao modelo local")."""
    created = job["payload"]
    ia = payload.get("ia")
    if ia == "openai":
        from .models.openai_model import OpenAITextModel
        from .user_config import openai_status

        return OpenAITextModel(payload.get("ia_modelo") or openai_status()["model"],
                               output_tokens=created.get("max_output_tokens", 2048))
    if ia == "local" or created.get("motor") == "celular":
        return _local_model(payload.get("ia_modelo") if ia == "local" else created["modelo_local"])
    return _model(created)


def _completo(payload, out, say, usage):
    """Fluxo completo do PC: pesquisa na internet/documentos, imagens, candidatos, lote."""
    from .alto_generation import create_presentation

    model = _model(payload)
    ok, message = model.available()
    if not ok:
        raise ValueError(f"Modelo indisponível: {message}")
    mode = payload.get("modo") or ("gramatica" if payload["provider"] == "llamacpp" else "json")
    return create_presentation(
        payload["pedido"],
        out,
        model,
        research_provider=None if payload["buscador"] == "nenhum" else payload["buscador"],
        langs=tuple(payload["idiomas"]),
        document_ids=payload.get("documentos"),
        sources_mode=payload.get("fontes"),
        n_slides=payload["slides"],
        theme=payload["tema"],
        mode=mode,
        candidates=payload["candidatos"],
        repair_max=payload["reparos"],
        images=payload["imagens"],
        batch=payload.get("lote", False),
        image_source=payload.get("imagens_fonte", "livres"),
        ai_profile=payload.get("imagens_ia_qualidade", "economica"),
        contact=payload.get("contato") or None,
        allow_without_facts=payload["permitir_sem_fatos"],
        progress=say,
        max_calls=payload.get("max_calls"),  # None: 10 por slide, no mínimo 60
        on_usage=usage,
    )


def _work(id: str, payload: dict):
    def usage(summary):
        with lock:
            jobs[id]["usage"] = summary
            _persist(jobs[id])

    def say(message: str):
        with lock:
            jobs[id]["events"].append(
                {"message": str(message)[:300], "at": datetime.now(timezone.utc).isoformat()}
            )
            _persist(jobs[id])

    with lock:
        jobs[id]["state"] = "running"
        _persist(jobs[id])
    out = folder(id)
    try:
        from .pipeline import validate_source

        if payload.get("motor") == "celular":
            from .motor_celular import create_presentation_celular

            report = create_presentation_celular(
                payload["pedido"], out, modelo=payload["modelo_local"], n_slides=payload["slides"],
                document_ids=payload.get("documentos"), imagens=payload.get("imagens", False), progress=say)
        else:
            report = _completo(payload, out, say, usage)
        result = {"report": report, "folder": str(out.relative_to(project_root()))}
        dossier = out / "dossie.json"
        if dossier.is_file():
            data = json.loads(dossier.read_text("utf-8"))
            result["facts"] = [
                {k: f[k] for k in ("id", "claim", "kind", "value", "url", "source_title")}
                for f in data.get("facts", [])
            ]
        if (out / "apresentacao.slda").is_file():
            result["alto"] = (out / "apresentacao.slda").read_text("utf-8")
        if (out / "apresentacao.sld").is_file():
            source = (out / "apresentacao.sld").read_text("utf-8")
            validation = validate_source(source)
            result.update(
                source=source,
                ir=validation.ir.model_dump(mode="json") if validation.ir else None,
                diagnostics=[d.model_dump() for d in validation.diagnostics],
            )
        if (out / "validacao.json").is_file():
            result["validation"] = json.loads((out / "validacao.json").read_text("utf-8"))
        with lock:
            jobs[id].update(state="completed", result=result)
            _persist(jobs[id])
    except Exception as exc:  # o erro vai para a interface e para job.json
        with lock:
            jobs[id].update(state="failed", error=str(exc))
            _persist(jobs[id])


def submit(payload: dict) -> dict:
    with lock:
        if any(j["state"] in {"queued", "running"} for j in jobs.values()):
            raise RuntimeError("Já existe uma criação em andamento; aguarde terminar.")
        id = uuid4().hex
        jobs[id] = {
            "id": id,
            "state": "queued",
            "events": [],
            "result": None,
            "error": None,
            "payload": payload,
            "usage": None,
        }
        _persist(jobs[id])
    executor.submit(_work, id, payload)
    return read_job(id)


def _total_usage(out):
    """All attempts remain charged, including undone and failed revisions."""
    paths = [out / "uso.json", *(out / "versoes").glob("*/uso.json")]
    summaries = [json.loads(p.read_text("utf-8")) for p in paths if p.is_file()]
    if not summaries:
        return None
    result = dict(summaries[0])
    for key in ("calls", "max_calls", "failed_calls", "known_usage_calls", "unknown_usage_calls",
                "known_input_tokens", "known_output_tokens", "known_cached_input_tokens",
                "known_cost_usd", "text_cost_usd", "image_cost_usd", "image_calls", "unknown_image_cost"):
        result[key] = sum(s.get(key, 0) or 0 for s in summaries)
    result["cost_usd"] = (sum(s["cost_usd"] for s in summaries)
                          if all(s.get("cost_usd") is not None for s in summaries) else None)
    return result


def _add_facts(out, added, topic):
    """Fatos de um documento usado na edição entram no dossiê do trabalho (e em fatos.json, do motor do celular):
    as próximas edições e a conferência dos números (A007) passam a vê-los."""
    from .research import Dossier, Fact, Source

    path = out / "dossie.json"
    dossier = Dossier.load(path) if path.exists() else Dossier(topic=topic)
    for fid, fact in added.items():
        source = Source(id=f"S{len(dossier.sources) + 1}", title=fact["source_title"], url=fact["url"],
                        provider="documentos", snippet=fact["quote"][:300])
        dossier.sources.append(source)
        dossier.facts.append(Fact(id=fid, **{**fact, "source_id": source.id}))
    dossier.save(path)
    mobile = out / "fatos.json"
    if mobile.is_file():
        data = json.loads(mobile.read_text("utf-8"))
        data.update(added)
        mobile.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def edit_job(id, payload):
    from . import slide_versions
    from .alto import parse_alto
    from .alto_edit import ajustar_alto, estilo_recusado, export_edit, refazer_slide
    from .diagnostics import DSLException
    from .model_usage import RecordedModel
    from .research import Dossier

    with lock:
        job = read_job(id)
        if job["state"] != "completed" or not job.get("result", {}).get("alto"):
            raise ValueError("Criação ainda não está pronta para edição.")
        if jobs.get(id, {}).get("editing"):
            raise RuntimeError("Já existe uma edição em andamento.")
        jobs[id] = job
        job["editing"] = True
        _persist(job)
    out = folder(id)
    revision = out / "versoes" / uuid4().hex
    action = payload["acao"]
    try:
        if action in {"desfazer", "avancar"}:
            # Desfazer volta um estado e guarda o atual em `future`; avançar ("Refazer") faz o caminho contrário.
            source_list, target_list = (("history", "future") if action == "desfazer" else ("future", "history"))
            stack = job.setdefault(source_list, [])
            if not stack:
                raise ValueError("Não há versão anterior." if action == "desfazer" else "Não há versão à frente.")
            wanted = json.loads((out / stack[-1]).read_text("utf-8"))
            revision.mkdir(parents=True, exist_ok=True)
            current_path = revision / ("desfeita.json" if action == "desfazer" else "anterior.json")
            current_path.write_text(json.dumps(job["result"], ensure_ascii=False), "utf-8")
            stack.pop()
            job.setdefault(target_list, []).append(str(current_path.relative_to(out)))
            job["result"] = wanted
        else:
            facts = Dossier.load(out / "dossie.json").fact_map() if (out / "dossie.json").exists() else {}
            source = job["result"]["alto"]
            added = {}
            if action == "refazer" and job["payload"].get("motor") == "celular" and payload.get("ia") != "openai":
                # Trabalho do motor do celular: refaz com o código do app (gramática com limites), como no celular.
                from .motor_celular import refazer_celular

                source = refazer_celular(out, source, payload["slide"], payload.get("instrucao") or "",
                                         payload.get("ia_modelo") if payload.get("ia") == "local" and payload.get("ia_modelo")
                                         else job["payload"]["modelo_local"])
            elif action == "refazer":
                # 1 chamada + 1 reparo e, se o slide voltar idêntico ou não encurtar, mais 1 tentativa (refazer_slide).
                tracked = RecordedModel(_edit_model(job, payload), revision, max_calls=3)
                outline = json.loads((out / "roteiro.json").read_text("utf-8")) if (out / "roteiro.json").exists() else None
                source = refazer_slide(source, payload["slide"], payload.get("instrucao") or "",
                                       facts, tracked, roteiro=outline)
            elif action == "documento":
                from .alto_edit import usar_documento

                def edit_model():
                    # Só é chamado quando a IA é necessária (gráfico de tabela não carrega modelo).
                    return RecordedModel(_edit_model(job, payload), revision, max_calls=6)

                source, added = usar_documento(source, payload["slide"], payload.get("documento") or "",
                                               payload.get("instrucao") or "", facts, edit_model,
                                               tipo=payload.get("tipo"), inserir=bool(payload.get("inserir")))
                facts = {**facts, **added}
            elif action == "usar_versao":
                # Carrossel de versões do slide: troca o slide pela versão escolhida; as outras continuam guardadas.
                source = slide_versions.chosen_source(job["result"].get("versoes_slides"), source,
                                                      payload["slide"], payload.get("versao") or 0)
            elif action == "inserir_foto":
                from .alto_edit import inserir_foto
                from .media import resolve_asset

                source = inserir_foto(source, resolve_asset(payload.get("foto_arquivo") or "")["asset"],
                                      payload.get("titulo") or "", payload.get("depois"))
            else:
                source = ajustar_alto(source, numero=payload["slide"],
                    tema=payload.get("tema"), foto_buscar=payload.get("foto_buscar"),
                    foto_arquivo=payload.get("foto_arquivo"), sem_foto=action == "sem_foto",
                    mover_para=payload.get("mover_para"), excluir=action == "excluir",
                    titulo=payload.get("titulo") if action == "ajustar" else None,
                    subtitulo=payload.get("subtitulo") if action == "ajustar" else None)
            if action == "refazer" and payload.get("foto_arquivo"):
                # Foto anexada ao pedido (etapa 6 da feira): a IA refaz o slide e a foto entra no resultado pelo
                # mesmo caminho da foto do aparelho (ajustar + foto_arquivo), como redoSlide com `photo` no celular.
                source = ajustar_alto(source, numero=payload["slide"], foto_arquivo=payload["foto_arquivo"])
            try:
                built = export_edit(source, revision, facts)
            except DSLException as exc:
                # Trocar estilo: "O estilo X não comporta o texto do slide N", como no celular, em vez do A010 cru.
                message = (estilo_recusado(parse_alto(source).theme, exc.diagnostics)
                           if action == "ajustar" and payload.get("tema") else None)
                if message:
                    raise ValueError(message) from exc
                raise
            previous_path = revision / "anterior.json"
            previous_path.write_text(json.dumps(job["result"], ensure_ascii=False), "utf-8")
            job.setdefault("history", []).append(str(previous_path.relative_to(out)))
            # No máximo HISTORY_LIMIT estados, contando o atual; edição nova descarta o ramo desfeito.
            job["history"] = job["history"][-(HISTORY_LIMIT - 1):]
            job["future"] = []
            if added:
                _add_facts(out, added, job["payload"].get("request") or job["payload"].get("pedido") or "")
            if (out / "dossie.json").exists():
                Dossier.load(out / "dossie.json").save(revision / "dossie.json")
            result = deepcopy(job["result"])
            new_ir = built.validation.ir.model_dump(mode="json")
            # Versões por slide: ficam dentro de `result`, então o desfazer/avançar acima as leva junto.
            if action == "usar_versao":
                versions = slide_versions.choose(result["versoes_slides"], payload["slide"], payload["versao"], new_ir["slides"])
            else:
                versions = slide_versions.track(result.get("versoes_slides"), result["alto"], result["ir"]["slides"],
                                                source, new_ir["slides"])
            result.update(alto=source, source=built.dsl, ir=new_ir, versoes_slides=versions,
                folder=str(revision.relative_to(project_root())),
                diagnostics=[d.model_dump() for d in built.all_diagnostics], validation=built.report())
            result["report"].update(valid=True, pptx=str(revision / "apresentacao.pptx"), theme=built.deck.theme)
            job["result"] = result
    finally:
        with lock:
            job["usage"] = _total_usage(out) or job.get("usage")
            if job.get("result") and job.get("usage"):
                job["result"]["report"].update(usage=job["usage"], calls=job["usage"]["calls"])
            job["editing"] = False
            _persist(job)
    return read_job(id)
