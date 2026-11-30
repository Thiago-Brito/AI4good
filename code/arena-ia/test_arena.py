"""Testes offline do protocolo (sem chamar a API). Rode: python code/arena-ia/test_arena.py"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena  # noqa: E402

CFG = arena.carregar_config(Path(arena.__file__).with_name("agents.toml"))
CONTADOR = [0]
REPETIR = [False]


def texto_cidadao(repetir: bool = False) -> str:
    CONTADOR[0] += 1
    k = 0 if repetir else CONTADOR[0]
    corpo = " ".join(f"palavra{k}x{i}" for i in range(45))
    duvida = hashlib.sha256(str(k).encode()).hexdigest()  # dúvidas bem diferentes entre si
    return f"{corpo}\n\n{duvida}?"


def falso(payload, chave):
    """Resposta no formato da Responses API, conforme o tipo de agente."""
    out = []
    if payload.get("backend") == "ollama":
        return {"model": payload["model"], "done": True, "status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "annotations": [],
                                             "text": texto_cidadao(REPETIR[0])}]}],
                "usage": {"input_tokens": 30, "output_tokens": 60}}
    if payload["reasoning"].get("summary"):
        out.append({"type": "reasoning", "summary": [{"type": "summary_text", "text": "pensei"}]})
    if "tools" in payload:
        out.append({"type": "web_search_call", "status": "completed",
                    "action": {"type": "search", "query": "ia empregos 2026",
                               "sources": [{"type": "url", "url": "https://a.org"}]}})
    if "text" in payload:
        texto = json.dumps({"analise": "ok", "falhas_utopista": [], "falhas_distopista": ["x"],
                            "alegacoes_sem_fonte": [], "nota_utopista": 6, "nota_distopista": 7,
                            "cenario_mais_plausivel": "distopia", "sinais_de_alerta": ["s"],
                            "eixos": {"rapido_lento": "r", "silencioso_estrondoso": "s",
                                      "doloroso_indolor": "d", "benefico_maldoso": "b"},
                            "pontos_sensiveis": ["p"],
                            "pergunta_proxima_rodada": "E a renda?"})
    else:
        texto = "[F1] fato"
    out.append({"type": "message", "content": [{"type": "output_text", "text": texto, "annotations": [
        {"type": "url_citation", "url": "https://a.org", "title": "A"}] if "tools" in payload else []}]})
    return {"model": payload["model"], "status": "completed", "output": out,
            "usage": {"input_tokens": 100, "output_tokens": 50,
                      "output_tokens_details": {"reasoning_tokens": 10}}}


class TestArena(unittest.TestCase):
    def test_payloads_respeitam_spec(self):
        p = arena.montar_payload(CFG["por_id"]["utopista"], "x")
        self.assertEqual(p["temperature"], 0.9)
        self.assertEqual(p["reasoning"], {"effort": "none"})
        j = arena.montar_payload(CFG["por_id"]["juiz"], "x", arena.VEREDITO_SCHEMA)
        self.assertNotIn("temperature", j)
        self.assertEqual(j["reasoning"], {"effort": "high", "summary": "detailed"})
        s = arena.montar_payload(CFG["por_id"]["pesquisador"], "x")
        self.assertEqual(s["tools"], [{"type": "web_search"}])

    def test_rodadas_e_contexto(self):
        with tempfile.TemporaryDirectory() as d:
            chamadas = []
            a = arena.Arena(CFG, "k", Path(d), "tema", ["trabalho", "saúde"],
                            chamar=lambda p, k: (chamadas.append(p), falso(p, k))[1])
            a.rodada(1, "trabalho")
            r2 = a.rodada(2, "saúde")
            self.assertEqual(r2["ordem"], ["distopista", "utopista"])
            # 5 chamadas por rodada: pesquisador, 2 debatedores, cidadão (local), juiz
            self.assertIn("E a renda?", chamadas[5]["input"])          # pergunta do juiz chega
            self.assertIn("Rodada 1", chamadas[6]["input"])            # histórico chega ao debatedor
            self.assertNotIn("Rodada 1", chamadas[5]["input"])         # pesquisador sem histórico
            local = chamadas[3]
            self.assertEqual(local["backend"], "ollama")
            self.assertEqual(local["options"], {"temperature": 0.7, "num_ctx": 8192, "num_predict": 500})
            self.assertIn("Cidadão", chamadas[4]["input"])             # juiz vê a reação local
            self.assertEqual(a.total["buscas"], 2)
            self.assertEqual(a.total_local["chamadas"], 2)
            self.assertIn("IA local", (Path(d) / "rodada_02.md").read_text(encoding="utf-8"))
            self.assertEqual(len((Path(d) / "eventos.jsonl").read_text(encoding="utf-8").splitlines()), 10)
            self.assertNotIn('"k"', (Path(d) / "eventos.jsonl").read_text(encoding="utf-8"))


class TestCenarios(unittest.TestCase):
    def _arena(self, d, cenario, chamadas=None):
        REPETIR[0] = False
        f = (lambda p, k: (chamadas.append(p), falso(p, k))[1]) if chamadas is not None else falso
        return arena.Arena(CFG, "k", Path(d), "tema", ["a", "b", "c", "d", "e"], chamar=f, cenario=cenario)

    def test_cenario_distopia_construtor_primeiro_com_tarefa(self):
        with tempfile.TemporaryDirectory() as d:
            ch = []
            a = self._arena(d, "distopia", ch)
            r1, r2 = a.rodada(1, "a"), a.rodada(2, "b")
            self.assertEqual(r1["ordem"], ["distopista", "utopista"])
            self.assertEqual(r2["ordem"], ["distopista", "utopista"])     # não alterna nos cenários
            self.assertIn("tarefa neste cenário (construtor)", ch[1]["input"])
            self.assertIn("rápido / lento", ch[1]["input"])                 # eixos no cabeçalho
            self.assertIn("ignore qualquer ordem", ch[0]["input"])          # proteção contra injeção

    def test_balanco_a_cada_5(self):
        with tempfile.TemporaryDirectory() as d:
            ch = []
            a = self._arena(d, "utopia", ch)
            for i, f in enumerate(a.focos, 1):
                r = a.rodada(i, f)
            self.assertTrue(r["balanco_periodico"])
            self.assertIn("CONSOLIDE", ch[-1]["input"])

    def test_cidadao_repetido_e_rejeitado(self):
        with tempfile.TemporaryDirectory() as d:
            a = self._arena(d, "duelo")
            a.rodada(1, "a")
            REPETIR[0] = True                      # passa a devolver sempre o mesmo texto
            a.rodadas[0]["cidadao"] = texto_cidadao(True)
            r = a.rodada(2, "b")
            self.assertEqual(len(r["cidadao_tentativas"]), 3)
            self.assertFalse(r["cidadao_tentativas"][-1]["aceita"])
            self.assertEqual([t["temperatura"] for t in r["cidadao_tentativas"]], [0.7, 0.85, 1.0])
            self.assertEqual(a.total_local["tentativas_rejeitadas"], 3)

    def test_retomar_continua_do_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            a = self._arena(d, "distopia")
            a.rodada(1, "a")
            a.rodada(2, "b")
            b = self._arena(d, "distopia")
            self.assertEqual(b.carregar_progresso(), 2)
            self.assertEqual(b.total["chamadas"], a.total["chamadas"])
            self.assertEqual(b.rodada(3, "c")["n"], 3)


class TestCodex(unittest.TestCase):
    def test_eventos_codex_viram_formato_responses(self):
        eventos = [
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Vou buscar."}},
            {"type": "item.completed", "item": {"type": "web_search", "query": "ia empregos"}},
            {"type": "item.completed", "item": {"type": "reasoning", "text": "**Pesando fontes**"}},
            {"type": "item.completed", "item": {"type": "agent_message",
                                                "text": "[F1] fato ([OIT](https://ilo.org/x))."}},
            {"type": "turn.completed", "usage": {"input_tokens": 10, "cached_input_tokens": 4,
                                                 "output_tokens": 5, "reasoning_output_tokens": 2}},
        ]
        stdout = "\n".join(json.dumps(e) for e in eventos)
        feito = type("P", (), {"stdout": stdout, "stderr": "", "returncode": 0})()
        agente = CFG["por_id"]["pesquisador"]
        payload = arena.montar_payload_codex(agente, "x", {"modelo": "m"})
        self.assertTrue(payload["web_search"])
        self.assertEqual(arena.montar_payload_codex(CFG["por_id"]["utopista"], "x", {"modelo": "m"})
                         ["reasoning"]["effort"], "low")
        orig = arena.subprocess.run
        arena.subprocess.run = lambda *a, **k: feito
        try:
            r = arena.extrair(arena.chamar_codex(payload))
        finally:
            arena.subprocess.run = orig
        self.assertTrue(r["texto"].startswith("[F1]"))            # descarta aviso de progresso
        self.assertEqual(r["buscas"][0]["consulta"], "ia empregos")
        self.assertEqual(r["fontes"][0]["url"], "https://ilo.org/x")
        self.assertEqual(r["raciocinio_resumo"], "**Pesando fontes**")
        self.assertEqual(r["uso"]["raciocinio"], 2)


if __name__ == "__main__":
    unittest.main()
