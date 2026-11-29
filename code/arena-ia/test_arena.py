"""Testes offline do protocolo (sem chamar a API). Rode: python code/arena-ia/test_arena.py"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena  # noqa: E402

CFG = arena.carregar_config(Path(arena.__file__).with_name("agents.toml"))


def falso(payload, chave):
    """Resposta no formato da Responses API, conforme o tipo de agente."""
    out = []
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
