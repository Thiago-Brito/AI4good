"""Arena dialética: agentes de IA debatem utopia x distopia sobre os impactos da IA.

Uso (na raiz do workspace):
    python code/arena-ia/arena.py                 # 5 rodadas, uma por foco
    python code/arena-ia/arena.py --rodadas 2     # execução curta
    python code/arena-ia/arena.py --tema "IA na educação brasileira"

Só usa a biblioteca padrão. A chave vem de OPENAI_API_KEY no ambiente ou de um
arquivo .env (--env). O valor da chave nunca é impresso nem gravado.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
API = "https://api.openai.com/v1/responses"
ENVS_PADRAO = [AQUI / ".env", RAIZ / "code" / "slidedsl" / ".env"]

VEREDITO_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["analise", "falhas_utopista", "falhas_distopista", "alegacoes_sem_fonte",
                 "nota_utopista", "nota_distopista", "cenario_mais_plausivel",
                 "sinais_de_alerta", "pergunta_proxima_rodada"],
    "properties": {
        "analise": {"type": "string"},
        "falhas_utopista": {"type": "array", "items": {"type": "string"}},
        "falhas_distopista": {"type": "array", "items": {"type": "string"}},
        "alegacoes_sem_fonte": {"type": "array", "items": {"type": "string"}},
        "nota_utopista": {"type": "integer"},
        "nota_distopista": {"type": "integer"},
        "cenario_mais_plausivel": {"type": "string", "enum": ["utopia", "distopia", "empate"]},
        "sinais_de_alerta": {"type": "array", "items": {"type": "string"}},
        "pergunta_proxima_rodada": {"type": "string"},
    },
}


class ArenaErro(RuntimeError):
    pass


# --------------------------------------------------------------------------- config
def carregar_config(caminho: Path) -> dict:
    with open(caminho, "rb") as f:
        cfg = tomllib.load(f)
    cfg["por_id"] = {a["id"]: a for a in cfg["agentes"]}
    faltando = {"pesquisador", "utopista", "distopista", "juiz"} - set(cfg["por_id"])
    if faltando:
        raise ArenaErro(f"agents.toml sem os agentes: {sorted(faltando)}")
    return cfg


def carregar_chave(env: Path | None) -> str:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    for caminho in ([env] if env else ENVS_PADRAO):
        if caminho and caminho.exists():
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                if linha.startswith("OPENAI_API_KEY="):
                    return linha.split("=", 1)[1].strip().strip('"').strip("'")
    raise ArenaErro("OPENAI_API_KEY ausente: defina no ambiente ou num .env (--env).")


# --------------------------------------------------------------------------- API
def montar_payload(agente: dict, entrada: str, schema: dict | None = None) -> dict:
    """Traduz a especificação do agente (agents.toml) em parâmetros da Responses API."""
    payload = {
        "model": agente["modelo"],
        "instructions": agente["prompt_sistema"].strip(),
        "input": entrada,
        "max_output_tokens": agente["max_saida_tokens"],
        "reasoning": {"effort": agente["raciocinio"]},
        "store": False,
    }
    if agente["raciocinio"] == "none":
        payload["temperature"] = agente["temperatura"]
    elif agente.get("resumo_raciocinio"):
        payload["reasoning"]["summary"] = agente["resumo_raciocinio"]
    if "web_search" in agente.get("ferramentas", []):
        payload["tools"] = [{"type": "web_search"}]
        payload["include"] = ["web_search_call.action.sources"]
    if schema:
        payload["text"] = {"format": {"type": "json_schema", "name": "veredito",
                                      "strict": True, "schema": schema}}
    return payload


def montar_payload_codex(agente: dict, entrada: str, cfg_codex: dict,
                         schema: dict | None = None) -> dict:
    """Mesma especificação, traduzida para `codex exec` (assinatura ChatGPT, sem crédito de API).

    O Codex CLI não expõe `temperature` e o gpt-6.1-sol só aceita esforço low..max,
    então `raciocinio_codex` (se houver) substitui `raciocinio`.
    """
    esforco = agente.get("raciocinio_codex", agente["raciocinio"])
    return {
        "backend": "codex",
        "model": cfg_codex["modelo"],
        "instructions": agente["prompt_sistema"].strip(),
        "input": entrada,
        "reasoning": {"effort": esforco, "summary": agente.get("resumo_raciocinio", "auto")},
        "web_search": "web_search" in agente.get("ferramentas", []),
        "schema": schema,
    }


def chamar_codex(payload: dict, _chave: str = "") -> dict:
    """Roda `codex exec --json` e converte os eventos para o formato da Responses API."""
    exe = shutil.which("codex")
    if not exe:
        raise ArenaErro("Codex CLI não encontrado no PATH (backend codex).")
    with tempfile.TemporaryDirectory(prefix="arena_codex_") as tmp:
        cmd = [exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check",
               "--ignore-user-config", "-s", "read-only", "-C", tmp,
               "-m", payload["model"],
               "-c", f"model_reasoning_effort={payload['reasoning']['effort']}",
               "-c", f"model_reasoning_summary={payload['reasoning']['summary']}",
               "-c", "web_search=" + ("live" if payload["web_search"] else "disabled")]
        if payload.get("schema"):
            arq = Path(tmp) / "schema.json"
            arq.write_text(json.dumps(payload["schema"]), encoding="utf-8")
            cmd += ["--output-schema", str(arq)]
        # O papel do agente vai como bloco de instruções; o Codex mantém o próprio prompt base.
        prompt = (f"# Instruções do seu papel (siga à risca)\n{payload['instructions']}\n\n"
                  "Você está numa arena de debate: não leia arquivos e não rode comandos de shell; "
                  "responda só com texto.\n\n# Mensagem do orquestrador\n" + payload["input"])
        proc = subprocess.run(cmd + ["-"], input=prompt, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
    saida, uso, erro = [], {}, None
    for linha in proc.stdout.splitlines():
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        it = ev.get("item") or {}
        if ev.get("type") == "item.completed":
            if it.get("type") == "reasoning":
                saida.append({"type": "reasoning", "summary": [{"text": it.get("text", "")}]})
            elif it.get("type") == "web_search":
                saida.append({"type": "web_search_call", "status": "completed",
                              "action": {"type": "search" if it.get("query") else "other",
                                         "query": it.get("query") or None}})
            elif it.get("type") == "agent_message":
                saida.append({"type": "message", "content": [
                    {"type": "output_text", "text": it.get("text", ""), "annotations": []}]})
        elif ev.get("type") == "turn.completed":
            uso = ev.get("usage") or {}
        elif ev.get("type") in ("turn.failed", "error"):
            erro = str(ev.get("error") or ev.get("message"))[:400]
    if erro or proc.returncode != 0:
        raise ArenaErro(f"Codex falhou (código {proc.returncode}): {erro or proc.stderr[-400:]}")
    # Só a última mensagem é a resposta; as anteriores são avisos de progresso do agente.
    mensagens = [o for o in saida if o["type"] == "message"]
    saida = [o for o in saida if o["type"] != "message"] + mensagens[-1:]
    texto = mensagens[-1]["content"][0]["text"] if mensagens else ""
    for url in dict.fromkeys(re.findall(r"https?://[^\s)\]>`\"']+", texto)):
        mensagens[-1]["content"][0]["annotations"].append({"type": "url_citation", "url": url.rstrip(".,;")})
    return {"model": payload["model"] + " (codex exec)", "status": "completed", "output": saida,
            "usage": {"input_tokens": uso.get("input_tokens", 0),
                      "input_tokens_details": {"cached_tokens": uso.get("cached_input_tokens", 0)},
                      "output_tokens": uso.get("output_tokens", 0),
                      "output_tokens_details": {"reasoning_tokens": uso.get("reasoning_output_tokens", 0)}}}


def montar_payload_ollama(agente: dict, entrada: str, cfg_ollama: dict) -> dict:
    """Agente local: temperatura, janela de contexto e limite de saída aplicados pelo Ollama."""
    return {
        "backend": "ollama",
        "url": cfg_ollama["url"],
        "model": agente["modelo"],
        "messages": [{"role": "system", "content": agente["prompt_sistema"].strip()},
                     {"role": "user", "content": entrada}],
        "stream": False,
        "options": {"temperature": agente["temperatura"], "num_ctx": agente["contexto_tokens"],
                    "num_predict": agente["max_saida_tokens"]},
        "reasoning": {"effort": "none"},
    }


def chamar_ollama(payload: dict, _chave: str = "") -> dict:
    """Chama /api/chat do Ollama local e converte para o formato da Responses API."""
    url = payload["url"].rstrip("/")
    if not url.startswith(("http://localhost", "http://127.0.0.1")):
        raise ArenaErro("O agente local precisa de um Ollama em localhost.")
    corpo = {k: payload[k] for k in ("model", "messages", "stream", "options")}

    def post(rota, dados, timeout):
        req = urllib.request.Request(url + rota, data=json.dumps(dados).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    try:
        info = post("/api/show", {"model": payload["model"]}, 15)
        if info.get("remote_host") or info.get("remote_model"):
            raise ArenaErro(f"{payload['model']} é um modelo remoto do Ollama, não local.")
        d = post("/api/chat", corpo, 600)
    except urllib.error.HTTPError as e:
        raise ArenaErro(f"Ollama HTTP {e.code} (modelo {payload['model']} instalado?)") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise ArenaErro(f"Ollama indisponível em {url}: {e}") from None
    incompleta = {"reason": "max_output_tokens"} if d.get("done_reason") == "length" else None
    return {"model": d.get("model", payload["model"]) + " (ollama local)",
            "status": "completed" if d.get("done") else "incomplete",
            "incomplete_details": incompleta,
            "output": [{"type": "message", "content": [{"type": "output_text", "annotations": [],
                                                        "text": d.get("message", {}).get("content", "")}]}],
            "usage": {"input_tokens": d.get("prompt_eval_count", 0),
                      "output_tokens": d.get("eval_count", 0)}}


def chamar_api(payload: dict, chave: str, tentativas: int = 3) -> dict:
    corpo = json.dumps(payload).encode("utf-8")
    # Contexto TLS do sistema: antivírus que inspecionam TLS instalam a raiz no
    # repositório do Windows. A verificação de certificado continua ativa.
    contexto = ssl.create_default_context()
    for n in range(1, tentativas + 1):
        req = urllib.request.Request(API, data=corpo, headers={
            "Authorization": "Bearer " + chave, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, context=contexto, timeout=300) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                msg = json.load(e).get("error", {}).get("message", "")
            except ValueError:
                msg = ""
            sem_credito = "credits" in msg or "quota" in msg
            if e.code in (429, 500, 502, 503) and not sem_credito and n < tentativas:
                time.sleep(5 * n)
                continue
            raise ArenaErro(f"OpenAI HTTP {e.code}: {msg[:300]}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            if n < tentativas:
                time.sleep(5 * n)
                continue
            raise ArenaErro(f"OpenAI indisponível: {e}") from None
    raise ArenaErro("falha inesperada")


def extrair(resposta: dict) -> dict:
    """Separa texto final, resumo do raciocínio, buscas feitas e fontes citadas."""
    texto, raciocinio, buscas, fontes = [], [], [], {}
    for item in resposta.get("output", []):
        tipo = item.get("type")
        if tipo == "reasoning":
            raciocinio += [s.get("text", "") for s in item.get("summary", [])]
        elif tipo == "web_search_call":
            acao = item.get("action") or {}
            buscas.append({"tipo": acao.get("type"), "consulta": acao.get("query"),
                           "url": acao.get("url"), "status": item.get("status")})
            for s in acao.get("sources") or []:
                if s.get("url"):
                    fontes.setdefault(s["url"], {"url": s["url"], "titulo": None, "citada": False})
        elif tipo == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    texto.append(c.get("text", ""))
                    for a in c.get("annotations", []):
                        if a.get("type") == "url_citation":
                            fontes[a["url"]] = {"url": a["url"], "titulo": a.get("title"),
                                                "citada": True}
    uso = resposta.get("usage") or {}
    return {
        "texto": "\n".join(texto).strip(),
        "raciocinio_resumo": "\n\n".join(r for r in raciocinio if r).strip(),
        "buscas": buscas,
        "fontes": list(fontes.values()),
        "modelo_retornado": resposta.get("model"),
        "status": resposta.get("status"),
        "incompleta": (resposta.get("incomplete_details") or {}).get("reason"),
        "uso": {
            "entrada": uso.get("input_tokens", 0),
            "entrada_cache": (uso.get("input_tokens_details") or {}).get("cached_tokens", 0),
            "saida": uso.get("output_tokens", 0),
            "raciocinio": (uso.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
        },
    }


# --------------------------------------------------------------------------- arena
class Arena:
    def __init__(self, cfg: dict, chave: str, saida: Path, tema: str, focos: list[str],
                 chamar=None, backend: str = "openai"):
        self.cfg, self.chave, self.saida, self.tema, self.focos = cfg, chave, saida, tema, focos
        self.backend = backend
        self.chamar_fixo = chamar  # testes injetam uma função única para todos os agentes
        self.rodadas: list[dict] = []
        self.eventos = saida / "eventos.jsonl"
        self.total = {"chamadas": 0, "buscas": 0, "entrada": 0, "entrada_cache": 0,
                      "saida": 0, "raciocinio": 0}
        self.total_local = {"chamadas": 0, "entrada": 0, "saida": 0}

    # ---- contexto -------------------------------------------------------
    def historico(self, agente: dict) -> str:
        k = agente["contexto_rodadas"]
        if k <= 0 or not self.rodadas:
            return ""
        blocos = []
        for r in self.rodadas[-k:]:
            b = [f"## Rodada {r['n']} — foco: {r['foco']}"]
            for aid in r["ordem"]:
                b.append(f"**{self.cfg['por_id'][aid]['nome']}:** {r['falas'][aid]}")
            if r.get("cidadao"):
                b.append(f"**Cidadão (reação do público):** {r['cidadao']}")
            v = r.get("veredito") or {}
            if v:
                b.append(f"**Juiz:** notas U={v.get('nota_utopista')} D={v.get('nota_distopista')}; "
                         f"{v.get('analise', '')}")
            blocos.append("\n".join(b))
        texto = "\n\n".join(blocos)
        limite = agente["contexto_max_chars"]
        return texto[-limite:] if len(texto) > limite else texto

    def pergunta_anterior(self) -> str:
        if self.rodadas and self.rodadas[-1].get("veredito"):
            return self.rodadas[-1]["veredito"]["pergunta_proxima_rodada"]
        return ""

    # ---- chamada de um agente ------------------------------------------
    def falar(self, aid: str, n: int, entrada: str, schema: dict | None = None) -> dict:
        agente = self.cfg["por_id"][aid]
        backend = agente.get("backend", self.backend)
        if backend == "ollama":
            payload, chamar = montar_payload_ollama(agente, entrada, self.cfg["backends"]["ollama"]), chamar_ollama
            busca = False
        elif backend == "codex":
            payload = montar_payload_codex(agente, entrada, self.cfg["backends"]["codex"], schema)
            busca, chamar = payload["web_search"], chamar_codex
        else:
            payload, chamar = montar_payload(agente, entrada, schema), chamar_api
            busca = "tools" in payload
        chamar = self.chamar_fixo or chamar
        print(f"  [{n}] {agente['nome']} ({payload['model']}, {backend}, "
              f"raciocínio={payload['reasoning']['effort']}{', busca web' if busca else ''})...", flush=True)
        t0 = time.time()
        r = extrair(chamar(payload, self.chave))
        r["segundos"] = round(time.time() - t0, 1)
        r["backend"] = backend
        if backend == "ollama":
            self.total_local["chamadas"] += 1
            self.total_local["entrada"] += r["uso"]["entrada"]
            self.total_local["saida"] += r["uso"]["saida"]
        else:
            self.total["chamadas"] += 1
            self.total["buscas"] += sum(1 for b in r["buscas"] if b["tipo"] == "search")
            for k in ("entrada", "entrada_cache", "saida", "raciocinio"):
                self.total[k] += r["uso"][k]
        if not r["texto"] or r["incompleta"]:
            raise ArenaErro(f"{agente['nome']} não concluiu a resposta (status={r['status']}, "
                            f"motivo={r['incompleta']}). Nada foi completado artificialmente.")
        parametros = {k: v for k, v in payload.items() if k not in ("input", "instructions", "messages")}
        with open(self.eventos, "a", encoding="utf-8") as f:
            f.write(json.dumps({"rodada": n, "agente": aid, "parametros": parametros,
                                "entrada": entrada, **r}, ensure_ascii=False) + "\n")
        return r

    # ---- protocolo de uma rodada ---------------------------------------
    def rodada(self, n: int, foco: str) -> dict:
        print(f"\nRodada {n}: {foco}")
        pergunta = self.pergunta_anterior()
        cabecalho = f"Tema do debate: {self.tema}\nFoco desta rodada ({n}): {foco}\n"
        if pergunta:
            cabecalho += f"Pergunta do Juiz para esta rodada: {pergunta}\n"

        # 1) Pesquisador (colaborativo): busca na web e monta o dossiê comum.
        pesq = self.falar("pesquisador", n, cabecalho +
                          f"\nPesquise na web e monte o dossiê da rodada, em {self.cfg['debate']['idioma']}.")
        dossie = pesq["texto"]

        # 2) Debatedores (concorrentes): a ordem alterna para não favorecer um lado.
        ordem = ["utopista", "distopista"] if n % 2 else ["distopista", "utopista"]
        falas: dict[str, str] = {}
        for aid in ordem:
            agente = self.cfg["por_id"][aid]
            rival = "distopista" if aid == "utopista" else "utopista"
            partes = [cabecalho, f"\n# Dossiê do Pesquisador\n{dossie}"]
            hist = self.historico(agente)
            if hist:
                partes.append(f"\n# Debate até aqui\n{hist}")
            if rival in falas:
                partes.append(f"\n# Fala do {self.cfg['por_id'][rival]['nome']} nesta rodada\n{falas[rival]}")
            partes.append(f"\nSua vez, {agente['nome']}. Responda em {self.cfg['debate']['idioma']}.")
            falas[aid] = self.falar(aid, n, "\n".join(partes))["texto"]

        # 2b) Cidadão (colaborativo, IA local): reage às falas em linguagem simples.
        cidadao = ""
        if "cidadao" in self.cfg["por_id"]:
            agente = self.cfg["por_id"]["cidadao"]
            partes = [cabecalho]
            hist = self.historico(agente)
            if hist:
                partes.append(f"\n# Rodada anterior\n{hist}")
            partes.append("\n# Falas desta rodada")
            partes += [f"**{self.cfg['por_id'][aid]['nome']}:** {falas[aid]}" for aid in ordem]
            partes.append("\nSua vez, Cidadão. Responda em português simples.")
            cidadao = self.falar("cidadao", n, "\n".join(partes))["texto"]

        # 3) Juiz (raciocínio): avalia a rodada e devolve veredito estruturado.
        juiz_agente = self.cfg["por_id"]["juiz"]
        partes = [cabecalho, f"\n# Dossiê do Pesquisador\n{dossie}"]
        hist = self.historico(juiz_agente)
        if hist:
            partes.append(f"\n# Rodadas anteriores\n{hist}")
        partes.append("\n# Falas desta rodada")
        for aid in ordem:
            partes.append(f"**{self.cfg['por_id'][aid]['nome']}:** {falas[aid]}")
        if cidadao:
            partes.append(f"**Cidadão (modelo local, reação do público; não é debatedor nem fonte):** {cidadao}")
        juiz = self.falar("juiz", n, "\n".join(partes), schema=VEREDITO_SCHEMA)
        try:
            veredito = json.loads(juiz["texto"])
        except json.JSONDecodeError as e:
            raise ArenaErro(f"Juiz devolveu JSON inválido na rodada {n}: {e}") from None

        r = {"n": n, "foco": foco, "ordem": ordem, "dossie": dossie,
             "fontes": pesq["fontes"], "buscas": pesq["buscas"],
             "raciocinio_pesquisador": pesq["raciocinio_resumo"],
             "falas": falas, "cidadao": cidadao, "veredito": veredito,
             "raciocinio_juiz": juiz["raciocinio_resumo"]}
        self.rodadas.append(r)
        self.escrever_rodada(r)
        return r

    def sintese(self) -> dict:
        juiz = dict(self.cfg["por_id"]["juiz"])
        juiz["contexto_rodadas"], juiz["contexto_max_chars"] = len(self.rodadas), 40000
        juiz["max_saida_tokens"] = juiz.get("max_saida_tokens_sintese", juiz["max_saida_tokens"])
        self.cfg["por_id"]["_sintese"] = juiz
        entrada = (f"Tema: {self.tema}\n\n# Debate completo\n{self.historico(juiz)}\n\n"
                   "Escreva a SÍNTESE FINAL em markdown, em português, com as seções:\n"
                   "1. Cenário utópico mais defensável (o que precisa dar certo)\n"
                   "2. Cenário distópico mais defensável (o que pode dar errado)\n"
                   "3. Sinais de alerta observáveis hoje\n"
                   "4. Pontos em que os dois lados concordaram\n"
                   "5. Recomendações para empurrar o futuro para o lado utópico\n"
                   "6. Veredito final e placar, justificando com as rodadas.\n"
                   "Não use JSON nesta resposta.")
        return self.falar("_sintese", 0, entrada)

    # ---- registro -------------------------------------------------------
    def escrever_rodada(self, r: dict) -> None:
        v = r["veredito"]
        nomes = self.cfg["por_id"]
        linhas = [f"# Rodada {r['n']} — {r['foco']}\n",
                  "## Pesquisador — buscas na web\n"]
        linhas += [f"- `{b['consulta'] or b['url']}`" for b in r["buscas"] if b["consulta"] or b["url"]]
        linhas += ["", "## Dossiê\n", r["dossie"], ""]
        linhas += ["### Fontes citadas\n"]
        linhas += [f"- [{f['titulo'] or f['url']}]({f['url']})" for f in r["fontes"] if f["citada"]]
        for aid in r["ordem"]:
            linhas += ["", f"## {nomes[aid]['nome']}\n", r["falas"][aid]]
        if r.get("cidadao"):
            c = nomes["cidadao"]
            linhas += ["", f"## Cidadão — IA local ({c['modelo']}, temp {c['temperatura']}, "
                           f"num_ctx {c['contexto_tokens']})\n", r["cidadao"]]
        linhas += ["", "## Juiz — veredito\n",
                   f"**Notas:** Utopista {v['nota_utopista']}/10 · Distopista {v['nota_distopista']}/10 · "
                   f"mais plausível: **{v['cenario_mais_plausivel']}**\n",
                   v["analise"], "",
                   "**Falhas do Utopista:**", *[f"- {x}" for x in v["falhas_utopista"]], "",
                   "**Falhas do Distopista:**", *[f"- {x}" for x in v["falhas_distopista"]], "",
                   "**Alegações sem fonte:**", *[f"- {x}" for x in v["alegacoes_sem_fonte"]], "",
                   "**Sinais de alerta:**", *[f"- {x}" for x in v["sinais_de_alerta"]], "",
                   f"**Pergunta para a próxima rodada:** {v['pergunta_proxima_rodada']}", "",
                   "<details><summary>Raciocínio do Juiz (resumo devolvido pela API)</summary>\n",
                   r["raciocinio_juiz"] or "(vazio)", "\n</details>\n"]
        (self.saida / f"rodada_{r['n']:02d}.md").write_text("\n".join(linhas), encoding="utf-8")
        (self.saida / f"rodada_{r['n']:02d}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")

    def custo_estimado(self) -> float | None:
        if self.backend == "codex":
            return None  # consome a cota da assinatura ChatGPT, não crédito de API
        precos = self.cfg.get("precos_usd_por_milhao", {})
        modelos = {a["modelo"] for a in self.cfg["agentes"] if a.get("backend") != "ollama"}
        if len(modelos) != 1 or next(iter(modelos)) not in precos:
            return None
        p = precos[next(iter(modelos))]
        t = self.total
        return round(((t["entrada"] - t["entrada_cache"]) * p["input"] +
                      t["entrada_cache"] * p["cached_input"] + t["saida"] * p["output"]) / 1e6, 4)


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=AQUI / "agents.toml")
    ap.add_argument("--backend", choices=["codex", "openai"],
                    help="codex = Codex CLI pela assinatura ChatGPT; openai = API paga (padrão: agents.toml)")
    ap.add_argument("--env", type=Path, help="arquivo .env com OPENAI_API_KEY (backend openai)")
    ap.add_argument("--rodadas", type=int, help="número de rodadas (padrão: um por foco)")
    ap.add_argument("--tema", help="substitui o tema do agents.toml")
    ap.add_argument("--saida", type=Path, default=RAIZ / "outputs" / "arena-ia")
    ap.add_argument("--sem-sintese", action="store_true", help="pula a síntese final do Juiz")
    args = ap.parse_args(argv)

    cfg = carregar_config(args.config)
    tema = args.tema or cfg["debate"]["tema"]
    focos = cfg["debate"]["focos"]
    n = args.rodadas or len(focos)
    focos = [focos[i % len(focos)] for i in range(n)]
    backend = args.backend or cfg["backends"]["padrao"]
    chave = carregar_chave(args.env) if backend == "openai" else ""

    pasta = args.saida / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    arena = Arena(cfg, chave, pasta, tema, focos, backend=backend)
    manifesto = {"inicio": dt.datetime.now().isoformat(timespec="seconds"), "tema": tema,
                 "backend": backend,
                 "focos": focos, "config": str(args.config.name),
                 "agentes": [{k: v for k, v in a.items() if k != "prompt_sistema"}
                             for a in cfg["agentes"]],
                 "estado": "em_execucao"}
    print(f"Arena IA — {tema}\nBackend: {backend} · Saída: {pasta}")
    try:
        for i, foco in enumerate(focos, 1):
            arena.rodada(i, foco)
        if not args.sem_sintese:
            print("\nSíntese final")
            s = arena.sintese()
            (pasta / "sintese_final.md").write_text(
                s["texto"] + "\n\n<details><summary>Raciocínio do Juiz</summary>\n\n"
                + (s["raciocinio_resumo"] or "(vazio)") + "\n\n</details>\n", encoding="utf-8")
        manifesto["estado"] = "concluido"
    except (ArenaErro, KeyboardInterrupt) as e:
        manifesto["estado"] = f"interrompido: {e}"
        print(f"\nERRO: {e}", file=sys.stderr)
    finally:
        placar = [{"rodada": r["n"], "foco": r["foco"],
                   "utopista": r["veredito"]["nota_utopista"],
                   "distopista": r["veredito"]["nota_distopista"],
                   "mais_plausivel": r["veredito"]["cenario_mais_plausivel"],
                   "fontes_citadas": sum(1 for f in r["fontes"] if f["citada"]),
                   "buscas": sum(1 for b in r["buscas"] if b["tipo"] == "search")}
                  for r in arena.rodadas]
        manifesto.update(fim=dt.datetime.now().isoformat(timespec="seconds"),
                         rodadas_concluidas=len(arena.rodadas), placar=placar,
                         uso_total=arena.total, uso_local_ollama=arena.total_local,
                         custo_tokens_usd_estimado=arena.custo_estimado())
        (pasta / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    print(f"\nPlacar: " + ", ".join(f"R{p['rodada']} U{p['utopista']}xD{p['distopista']}" for p in placar))
    print(f"Uso remoto: {arena.total} · local: {arena.total_local} · "
          f"custo de tokens estimado: US$ {arena.custo_estimado()}")
    return 0 if manifesto["estado"] == "concluido" else 1


if __name__ == "__main__":
    raise SystemExit(main())
