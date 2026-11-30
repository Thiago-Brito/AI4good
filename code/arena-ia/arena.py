"""Arena dialética: agentes de IA debatem utopia x distopia sobre os impactos da IA.

Uso (na raiz do workspace):
    python code/arena-ia/arena.py                         # distopia (20) + utopia (20) + comparação
    python code/arena-ia/arena.py --cenario duelo         # um debate direto utopia x distopia
    python code/arena-ia/arena.py --rodadas 2             # execução curta
    python code/arena-ia/arena.py --retomar outputs/arena-ia/<pasta>   # continua após falha
    python code/arena-ia/arena.py --tema "IA na educação brasileira"

Só usa a biblioteca padrão. A chave vem de OPENAI_API_KEY no ambiente ou de um
arquivo .env (--env). O valor da chave nunca é impresso nem gravado.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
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
                 "nota_utopista", "nota_distopista", "cenario_mais_plausivel", "eixos", "pontos_sensiveis",
                 "sinais_de_alerta", "pergunta_proxima_rodada"],
    "properties": {
        "analise": {"type": "string"},
        "falhas_utopista": {"type": "array", "items": {"type": "string"}},
        "falhas_distopista": {"type": "array", "items": {"type": "string"}},
        "alegacoes_sem_fonte": {"type": "array", "items": {"type": "string"}},
        "nota_utopista": {"type": "integer"},
        "nota_distopista": {"type": "integer"},
        "cenario_mais_plausivel": {"type": "string", "enum": ["utopia", "distopia", "empate"]},
        "eixos": {
            "type": "object", "additionalProperties": False,
            "required": ["rapido_lento", "silencioso_estrondoso", "doloroso_indolor", "benefico_maldoso"],
            "properties": {k: {"type": "string"} for k in
                           ("rapido_lento", "silencioso_estrondoso", "doloroso_indolor", "benefico_maldoso")},
        },
        "pontos_sensiveis": {"type": "array", "items": {"type": "string"}},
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
        # Substitui o prompt base de agente de código do Codex (~4 mil tokens) por um curto.
        base = Path(tmp) / "base.md"
        base.write_text("Você é um agente de texto numa arena de debate. Não rode comandos nem leia "
                        "arquivos. Responda só com texto, em português.", encoding="utf-8")
        cmd += ["-c", f"model_instructions_file={base}"]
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


# --------------------------------------------------------------------------- qualidade local
def _ngramas(texto: str, n: int = 6) -> set:
    p = re.findall(r"\w+", texto.lower())
    return {tuple(p[i:i + n]) for i in range(len(p) - n + 1)}


def _duvida(texto: str) -> str:
    """Último parágrafo, onde o prompt pede a dúvida não respondida."""
    partes = [p.strip() for p in texto.strip().split("\n") if p.strip()]
    return partes[-1] if partes else ""


def avaliar_local(texto: str, anteriores: list[str], cfg_q: dict) -> dict:
    """Filtro de qualidade do agente local: tamanho, cópia de n-gramas e dúvida repetida."""
    palavras = len(re.findall(r"\w+", texto))
    copia, dup = 0.0, 0.0
    ng = _ngramas(texto)
    for a in anteriores:
        na = _ngramas(a)
        if ng:
            copia = max(copia, len(ng & na) / len(ng))
        dup = max(dup, difflib.SequenceMatcher(None, _duvida(texto).lower(), _duvida(a).lower()).ratio())
    problemas = []
    if not cfg_q["min_palavras"] <= palavras <= cfg_q["max_palavras"]:
        problemas.append(f"tamanho fora de {cfg_q['min_palavras']}-{cfg_q['max_palavras']} palavras ({palavras})")
    if copia >= cfg_q["max_copia_6gramas"]:
        problemas.append(f"copiou {copia:.0%} dos trechos de rodadas anteriores")
    if dup >= cfg_q["max_similaridade_duvida"]:
        problemas.append(f"dúvida {dup:.0%} igual a uma dúvida anterior")
    return {"palavras": palavras, "copia_6gramas": round(copia, 3),
            "similaridade_duvida": round(dup, 3), "problemas": problemas, "aceita": not problemas}


# --------------------------------------------------------------------------- arena
class Arena:
    def __init__(self, cfg: dict, chave: str, saida: Path, tema: str, focos: list[str],
                 chamar=None, backend: str = "openai", cenario: str = "duelo"):
        self.cfg, self.chave, self.saida, self.tema, self.focos = cfg, chave, saida, tema, focos
        self.backend, self.cenario = backend, cenario
        self.cen = cfg["cenarios"][cenario]
        self.chamar_fixo = chamar  # testes injetam uma função única para todos os agentes
        self.rodadas: list[dict] = []
        self.saida.mkdir(parents=True, exist_ok=True)
        self.eventos = saida / "eventos.jsonl"
        self.total = {"chamadas": 0, "buscas": 0, "entrada": 0, "entrada_cache": 0,
                      "saida": 0, "raciocinio": 0}
        self.total_local = {"chamadas": 0, "entrada": 0, "saida": 0, "tentativas_rejeitadas": 0}

    # ---- retomada ---------------------------------------------------------
    def carregar_progresso(self) -> int:
        """Recarrega rodadas já gravadas (checkpoint) para continuar de onde parou."""
        for arq in sorted(self.saida.glob("rodada_*.json")):
            self.rodadas.append(json.loads(arq.read_text(encoding="utf-8")))
        estado = self.saida / "estado.json"
        if estado.exists():
            e = json.loads(estado.read_text(encoding="utf-8"))
            self.total.update(e.get("uso_total", {}))
            self.total_local.update(e.get("uso_local_ollama", {}))
        esperado = list(range(1, len(self.rodadas) + 1))
        if [r["n"] for r in self.rodadas] != esperado:
            raise ArenaErro(f"Checkpoint inconsistente em {self.saida}: rodadas {[r['n'] for r in self.rodadas]}")
        return len(self.rodadas)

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
    def falar(self, aid: str, n: int, entrada: str, schema: dict | None = None,
              ajuste: dict | None = None) -> dict:
        agente = {**self.cfg["por_id"][aid], **(ajuste or {})}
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
        print(f"  [{self.cenario} {n}] {agente['nome']} ({payload['model']}, {backend}, "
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
            f.write(json.dumps({"cenario": self.cenario, "rodada": n, "agente": aid,
                                "parametros": parametros, "entrada": entrada, **r},
                               ensure_ascii=False) + "\n")
        return r

    # ---- protocolo de uma rodada ---------------------------------------
    def cabecalho(self, n: int, foco: str) -> str:
        d = self.cfg["debate"]
        txt = (f"Tema geral: {self.tema}\n"
               f"Cenário desta execução: {self.cenario.upper()} — {self.cen['descricao'].strip()}\n"
               f"Foco da rodada {n}/{len(self.focos)}: {foco}\n"
               f"Eixos a comparar: {'; '.join(d['eixos'])}.\n"
               f"Limites: {d['seguranca'].strip()}\n")
        pergunta = self.pergunta_anterior()
        if pergunta:
            txt += f"Pergunta do Juiz para esta rodada: {pergunta}\n"
        return txt

    def ordem(self, n: int) -> list[str]:
        if self.cen.get("construtor"):
            return [self.cen["construtor"], self.cen["contraponto"]]
        return ["utopista", "distopista"] if n % 2 else ["distopista", "utopista"]

    def rodada(self, n: int, foco: str) -> dict:
        print(f"\n[{self.cenario}] Rodada {n}: {foco}")
        cab = self.cabecalho(n, foco)
        idioma = self.cfg["debate"]["idioma"]

        # 1) Pesquisador (colaborativo): busca na web e monta o dossiê comum.
        pesq = self.falar("pesquisador", n, cab + f"\nPesquise na web e monte o dossiê da rodada, em {idioma}.")
        dossie = pesq["texto"]

        # 2) Debatedores (concorrentes). No duelo a ordem alterna; nos cenários,
        #    o construtor desenvolve o cenário e o contraponto o testa.
        ordem = self.ordem(n)
        falas: dict[str, str] = {}
        for aid in ordem:
            agente = self.cfg["por_id"][aid]
            rival = "distopista" if aid == "utopista" else "utopista"
            partes = [cab, f"\n# Dossiê do Pesquisador\n{dossie}"]
            hist = self.historico(agente)
            if hist:
                partes.append(f"\n# Debate até aqui\n{hist}")
            if rival in falas:
                partes.append(f"\n# Fala do {self.cfg['por_id'][rival]['nome']} nesta rodada\n{falas[rival]}")
            papel = ("construtor" if aid == self.cen.get("construtor") else
                     "contraponto" if aid == self.cen.get("contraponto") else None)
            if papel:
                partes.append(f"\n# Sua tarefa neste cenário ({papel})\n{self.cen['tarefa_' + papel].strip()}")
            partes.append(f"\nSua vez, {agente['nome']}. Responda em {idioma}.")
            falas[aid] = self.falar(aid, n, "\n".join(partes))["texto"]

        # 2b) Cidadão (colaborativo, IA local) com filtro de qualidade e novas tentativas.
        cidadao, tentativas = "", []
        if "cidadao" in self.cfg["por_id"]:
            cidadao, tentativas = self.falar_cidadao(n, foco, cab, ordem, falas)

        # 3) Juiz (raciocínio): avalia a rodada e devolve veredito estruturado.
        juiz_agente = self.cfg["por_id"]["juiz"]
        partes = [cab, f"\n# Dossiê do Pesquisador\n{dossie}"]
        hist = self.historico(juiz_agente)
        if hist:
            partes.append(f"\n# Rodadas anteriores\n{hist}")
        partes.append("\n# Falas desta rodada")
        for aid in ordem:
            partes.append(f"**{self.cfg['por_id'][aid]['nome']}:** {falas[aid]}")
        if cidadao:
            partes.append(f"**Cidadão (modelo local, reação do público; não é debatedor nem fonte):** {cidadao}")
        a_cada = self.cfg["debate"]["balanco_a_cada"]
        if n % a_cada == 0:
            partes.append(f"\nEsta é a rodada {n}: em `pontos_sensiveis`, CONSOLIDE os pontos sensíveis "
                          f"das rodadas {n - a_cada + 1} a {n} (balanço periódico).")
        else:
            partes.append("\nEm `pontos_sensiveis`, liste os pontos sensíveis desta rodada.")
        juiz = self.falar("juiz", n, "\n".join(partes), schema=VEREDITO_SCHEMA)
        try:
            veredito = json.loads(juiz["texto"])
        except json.JSONDecodeError as e:
            raise ArenaErro(f"Juiz devolveu JSON inválido na rodada {n}: {e}") from None

        r = {"n": n, "cenario": self.cenario, "foco": foco, "ordem": ordem, "dossie": dossie,
             "fontes": pesq["fontes"], "buscas": pesq["buscas"],
             "raciocinio_pesquisador": pesq["raciocinio_resumo"],
             "falas": falas, "cidadao": cidadao, "cidadao_tentativas": tentativas,
             "veredito": veredito, "balanco_periodico": n % a_cada == 0,
             "raciocinio_juiz": juiz["raciocinio_resumo"]}
        self.rodadas.append(r)
        self.escrever_rodada(r)
        return r

    def falar_cidadao(self, n, foco, cab, ordem, falas) -> tuple[str, list]:
        agente = self.cfg["por_id"]["cidadao"]
        cfg_q = self.cfg["qualidade_local"]
        anteriores = [r["cidadao"] for r in self.rodadas if r.get("cidadao")]
        partes = [cab]
        hist = self.historico(agente)
        if hist:
            partes.append(f"\n# Rodada anterior\n{hist}")
        partes.append("\n# Falas desta rodada")
        partes += [f"**{self.cfg['por_id'][aid]['nome']}:** {falas[aid]}" for aid in ordem]
        base = "\n".join(partes) + f"\n\nSua vez, Cidadão. Fale sobre o foco «{foco}» em português simples."
        entrada, tentativas, texto = base, [], ""
        for t in range(cfg_q["tentativas"]):
            ajuste = {"temperatura": round(agente["temperatura"] + t * cfg_q["aumento_temperatura"], 2)}
            texto = self.falar("cidadao", n, entrada, ajuste=ajuste)["texto"]
            av = avaliar_local(texto, anteriores, cfg_q)
            tentativas.append({"tentativa": t + 1, **ajuste, **av})
            if av["aceita"]:
                break
            self.total_local["tentativas_rejeitadas"] += 1
            print(f"    Cidadão rejeitado: {'; '.join(av['problemas'])}", flush=True)
            entrada = (base + "\n\nATENÇÃO: sua resposta anterior foi rejeitada ("
                       + "; ".join(av["problemas"]) + "). Não repita frases nem dúvidas de rodadas "
                       f"anteriores. Faça uma dúvida NOVA e específica sobre «{foco}».")
        return texto, tentativas

    def sintese(self) -> dict:
        juiz = dict(self.cfg["por_id"]["juiz"])
        juiz["contexto_rodadas"], juiz["contexto_max_chars"] = len(self.rodadas), 40000
        juiz["max_saida_tokens"] = juiz.get("max_saida_tokens_sintese", juiz["max_saida_tokens"])
        self.cfg["por_id"]["_sintese"] = juiz
        balancos = "\n".join(
            f"- Rodadas {r['n'] - self.cfg['debate']['balanco_a_cada'] + 1}–{r['n']}: "
            + "; ".join(r["veredito"]["pontos_sensiveis"]) for r in self.rodadas if r.get("balanco_periodico"))
        entrada = (f"Tema: {self.tema}\nCenário: {self.cenario.upper()} — {self.cen['descricao'].strip()}\n\n"
                   f"# Balanços periódicos de pontos sensíveis\n{balancos or '(nenhum)'}\n\n"
                   f"# Debate (rodadas mais recentes, limitado)\n{self.historico(juiz)}\n\n"
                   + self.cen["pedido_sintese"].strip() + "\nNão use JSON nesta resposta.")
        return self.falar("_sintese", 0, entrada)

    # ---- registro -------------------------------------------------------
    def escrever_rodada(self, r: dict) -> None:
        v = r["veredito"]
        nomes = self.cfg["por_id"]
        linhas = [f"# {r['cenario'].capitalize()} · Rodada {r['n']} — {r['foco']}\n",
                  "## Pesquisador — buscas na web\n"]
        linhas += [f"- `{b['consulta'] or b['url']}`" for b in r["buscas"] if b["consulta"] or b["url"]]
        linhas += ["", "## Dossiê\n", r["dossie"], ""]
        linhas += ["### Fontes citadas\n"]
        linhas += [f"- [{f['titulo'] or f['url']}]({f['url']})" for f in r["fontes"] if f["citada"]]
        for aid in r["ordem"]:
            papel = (" (construtor)" if aid == self.cen.get("construtor") else
                     " (contraponto)" if aid == self.cen.get("contraponto") else "")
            linhas += ["", f"## {nomes[aid]['nome']}{papel}\n", r["falas"][aid]]
        if r.get("cidadao"):
            c = nomes["cidadao"]
            ts = r.get("cidadao_tentativas") or []
            linhas += ["", f"## Cidadão — IA local ({c['modelo']}, num_ctx {c['contexto_tokens']})\n",
                       r["cidadao"], "",
                       "_Filtro de qualidade: " + " · ".join(
                           f"tentativa {t['tentativa']} (temp {t['temperatura']}): "
                           + ("aceita" if t["aceita"] else "rejeitada — " + "; ".join(t["problemas"]))
                           for t in ts) + "_"]
        e = v["eixos"]
        linhas += ["", "## Juiz — veredito\n",
                   f"**Notas:** Utopista {v['nota_utopista']}/10 · Distopista {v['nota_distopista']}/10 · "
                   f"mais plausível: **{v['cenario_mais_plausivel']}**\n",
                   v["analise"], "",
                   "| Eixo | Leitura do Juiz |", "| --- | --- |",
                   f"| rápido / lento | {e['rapido_lento']} |",
                   f"| silencioso / estrondoso | {e['silencioso_estrondoso']} |",
                   f"| doloroso / indolor | {e['doloroso_indolor']} |",
                   f"| benéfico / maldoso | {e['benefico_maldoso']} |", "",
                   "**Falhas do Utopista:**", *[f"- {x}" for x in v["falhas_utopista"]], "",
                   "**Falhas do Distopista:**", *[f"- {x}" for x in v["falhas_distopista"]], "",
                   "**Alegações sem fonte:**", *[f"- {x}" for x in v["alegacoes_sem_fonte"]], "",
                   "**Sinais de alerta:**", *[f"- {x}" for x in v["sinais_de_alerta"]], "",
                   ("**Balanço dos pontos sensíveis (últimas rodadas):**" if r.get("balanco_periodico")
                    else "**Pontos sensíveis:**"), *[f"- {x}" for x in v["pontos_sensiveis"]], "",
                   f"**Pergunta para a próxima rodada:** {v['pergunta_proxima_rodada']}", "",
                   "<details><summary>Raciocínio do Juiz (resumo devolvido pela API)</summary>\n",
                   r["raciocinio_juiz"] or "(vazio)", "\n</details>\n"]
        (self.saida / f"rodada_{r['n']:02d}.md").write_text("\n".join(linhas), encoding="utf-8")
        (self.saida / f"rodada_{r['n']:02d}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.saida / "estado.json").write_text(json.dumps(
            {"rodadas_concluidas": len(self.rodadas), "uso_total": self.total,
             "uso_local_ollama": self.total_local}, ensure_ascii=False, indent=2), encoding="utf-8")

    def placar(self) -> list[dict]:
        return [{"rodada": r["n"], "foco": r["foco"],
                 "utopista": r["veredito"]["nota_utopista"],
                 "distopista": r["veredito"]["nota_distopista"],
                 "mais_plausivel": r["veredito"]["cenario_mais_plausivel"],
                 "fontes_citadas": sum(1 for f in r["fontes"] if f["citada"]),
                 "buscas": sum(1 for b in r["buscas"] if b["tipo"] == "search"),
                 "cidadao_tentativas": len(r.get("cidadao_tentativas") or [])}
                for r in self.rodadas]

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


def escrever_sintese(arquivo: Path, s: dict) -> None:
    arquivo.write_text(s["texto"] + "\n\n<details><summary>Raciocínio do Juiz</summary>\n\n"
                       + (s["raciocinio_resumo"] or "(vazio)") + "\n\n</details>\n", encoding="utf-8")


def comparar_cenarios(arena: Arena, pasta: Path) -> None:
    """Depois de distopia e utopia, o Juiz compara as duas sínteses."""
    textos = {c: (pasta / c / "sintese_final.md").read_text(encoding="utf-8").split("<details>")[0]
              for c in ("distopia", "utopia")}
    entrada = (f"Tema: {arena.tema}\n\n# Síntese do cenário DISTOPIA\n{textos['distopia']}\n\n"
               f"# Síntese do cenário UTOPIA\n{textos['utopia']}\n\n"
               "Escreva em markdown, em português, a COMPARAÇÃO ENTRE OS CENÁRIOS: uma tabela com os "
               "quatro eixos (rápido/lento, silencioso/estrondoso, doloroso/indolor, benéfico/maldoso) "
               "lado a lado; as bifurcações que levam a um ou outro caminho; os sinais observáveis hoje; "
               "e uma conclusão sobre qual trajetória as evidências atuais tornam mais provável. "
               "Não use JSON.")
    escrever_sintese(pasta / "comparacao_cenarios.md", arena.falar("_sintese", 0, entrada))


# --------------------------------------------------------------------------- main
def hash_config(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()[:16]


def main(argv=None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=AQUI / "agents.toml")
    ap.add_argument("--cenario", choices=["ambos", "distopia", "utopia", "duelo"],
                    help="ambos = distopia e depois utopia, com memórias separadas (padrão: agents.toml)")
    ap.add_argument("--backend", choices=["codex", "openai"],
                    help="codex = Codex CLI pela assinatura ChatGPT; openai = API paga (padrão: agents.toml)")
    ap.add_argument("--env", type=Path, help="arquivo .env com OPENAI_API_KEY (backend openai)")
    ap.add_argument("--rodadas", type=int, help="rodadas por cenário (padrão: um por foco = 20)")
    ap.add_argument("--tema", help="substitui o tema do agents.toml")
    ap.add_argument("--saida", type=Path, default=RAIZ / "outputs" / "arena-ia")
    ap.add_argument("--retomar", type=Path, metavar="PASTA",
                    help="continua uma execução interrompida a partir das rodadas já gravadas")
    ap.add_argument("--aceitar-config-nova", action="store_true",
                    help="com --retomar: aceita agents.toml alterado e registra a troca no manifest")
    ap.add_argument("--sem-sintese", action="store_true", help="pula sínteses e comparação final")
    args = ap.parse_args(argv)

    cfg = carregar_config(args.config)
    if args.retomar:
        pasta = args.retomar.resolve()
        manifesto = json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))
        sha = hash_config(args.config)
        if manifesto["config_sha256"] != sha:
            if not args.aceitar_config_nova:
                raise SystemExit("agents.toml mudou desde o início desta execução; não misturo configurações. "
                                 "Comece uma execução nova ou use --aceitar-config-nova (fica registrado).")
            # A troca fica registrada com o ponto exato em que passou a valer.
            feitas = {c: len(list((pasta / c).glob("rodada_*.json"))) for c in manifesto["cenarios"]}
            manifesto.setdefault("trocas_de_config", []).append(
                {"em": dt.datetime.now().isoformat(timespec="seconds"), "de": manifesto["config_sha256"],
                 "para": sha, "rodadas_ja_feitas": feitas})
            manifesto["config_sha256"] = sha
        tema, focos, backend = manifesto["tema"], manifesto["focos"], manifesto["backend"]
        cenarios, sem_sintese = manifesto["cenarios"], manifesto["sem_sintese"]
    else:
        tema = args.tema or cfg["debate"]["tema"]
        focos = cfg["debate"]["focos"]
        n = args.rodadas or len(focos)
        focos = [focos[i % len(focos)] for i in range(n)]
        backend = args.backend or cfg["backends"]["padrao"]
        escolha = args.cenario or cfg["debate"]["cenario_padrao"]
        cenarios = ["distopia", "utopia"] if escolha == "ambos" else [escolha]
        sem_sintese = args.sem_sintese
        pasta = args.saida / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        pasta.mkdir(parents=True, exist_ok=True)
        manifesto = {"inicio": dt.datetime.now().isoformat(timespec="seconds"), "tema": tema,
                     "backend": backend, "cenarios": cenarios, "focos": focos,
                     "sem_sintese": sem_sintese, "config": args.config.name,
                     "config_sha256": hash_config(args.config),
                     "agentes": [{k: v for k, v in a.items() if k != "prompt_sistema"}
                                 for a in cfg["agentes"]]}
    chave = carregar_chave(args.env) if backend == "openai" else ""
    manifesto["estado"] = "em_execucao"
    (pasta / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Arena IA — {tema}\nCenários: {', '.join(cenarios)} · {len(focos)} rodadas cada · "
          f"backend: {backend}\nSaída: {pasta}")

    arenas: dict[str, Arena] = {}
    try:
        for cen in cenarios:
            # Cada cenário tem a própria instância: nenhuma memória passa de um para o outro.
            arena = Arena(cfg, chave, pasta / cen, tema, focos, backend=backend, cenario=cen)
            arenas[cen] = arena
            feitas = arena.carregar_progresso()
            if feitas:
                print(f"\n[{cen}] retomando após {feitas} rodadas já gravadas")
            for i, foco in enumerate(focos, 1):
                if i > feitas:
                    arena.rodada(i, foco)
            if not sem_sintese and not (arena.saida / "sintese_final.md").exists():
                print(f"\n[{cen}] Síntese final")
                escrever_sintese(arena.saida / "sintese_final.md", arena.sintese())
        if (not sem_sintese and set(cenarios) == {"distopia", "utopia"}
                and not (pasta / "comparacao_cenarios.md").exists()):
            print("\nComparação entre cenários")
            comparar_cenarios(arenas["utopia"], pasta)
        manifesto["estado"] = "concluido"
    except (ArenaErro, KeyboardInterrupt) as e:
        manifesto["estado"] = f"interrompido: {e}"
        print(f"\nERRO: {e}\nPara continuar: python code/arena-ia/arena.py --retomar \"{pasta}\"",
              file=sys.stderr)
    finally:
        manifesto["fim"] = dt.datetime.now().isoformat(timespec="seconds")
        manifesto["por_cenario"] = {
            c: {"rodadas_concluidas": len(a.rodadas), "placar": a.placar(), "uso_total": a.total,
                "uso_local_ollama": a.total_local, "custo_tokens_usd_estimado": a.custo_estimado()}
            for c, a in arenas.items()}
        (pasta / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    for c, a in arenas.items():
        print(f"\n[{c}] placar: " + ", ".join(f"R{p['rodada']} U{p['utopista']}xD{p['distopista']}"
                                               for p in a.placar()))
        print(f"[{c}] uso remoto: {a.total} · local: {a.total_local}")
    return 0 if manifesto["estado"] == "concluido" else 1


if __name__ == "__main__":
    raise SystemExit(main())
