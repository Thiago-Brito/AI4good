"""Executa o codigo gerado pelo AutoPresent como o scripts/clean_generated_code.py deles faz:
cabecalho de imports + funcoes do SlidesLib (stubs so para busca/geracao de imagem) + chamada generate_presentation.
Uso: python exec_autopresent.py <saida_modo_dir>     (ex.: saida\\bench\\high_level)
Gera <caso>/slide.pptx quando executa e grava <saida_modo_dir>/exec.jsonl.
"""
import os, re, sys, glob, subprocess, json

# Funcoes do SlidesLib (o que o clean_generated_code.py deles importa com "from SlidesLib import *").
# Os imports de Selenium/OpenAI/BLIP e o modulo inexistente "mysearchlib" viram stubs:
# busca e geracao de imagem gravam uma imagem cinza neutra em save_path e devolvem o caminho,
# como se a API externa tivesse respondido. Nenhuma outra funcao foi alterada.
_SL = open(r"D:\concorrentes\AutoPresent\SlidesLib\__init__.py", encoding="utf-8").read()
_SL = _SL[_SL.index("def search_result"):]
STUBS = """
import os as _os
from PIL import Image as _Image
def _placeholder(save_path):
    d = _os.path.dirname(save_path)
    if d:
        _os.makedirs(d, exist_ok=True)
    _Image.new("RGB", (800, 600), (200, 200, 200)).save(save_path, format="PNG")
    return save_path
class GoogleSearch:
    @staticmethod
    def search_image(query, save_path="top_images"):
        if not _os.path.splitext(save_path)[1]:
            save_path = save_path + ".png"
        return _placeholder(save_path)
    @staticmethod
    def search_result(question, screenshot_path="screenshot.png"):
        return _placeholder(screenshot_path)
class Dalle3:
    @staticmethod
    def generate_image(query, save_path="downloaded_image.png"):
        return _placeholder(save_path)
class LLM:
    @staticmethod
    def get_answer(question, examples=""):
        return ""
"""
LIB = STUBS + _SL
HEADER = """from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_AUTO_SIZE
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE, MSO_SHAPE_TYPE
"""
root = sys.argv[1]
out = open(os.path.join(root, "exec.jsonl"), "w", encoding="utf-8")
for f in sorted(glob.glob(os.path.join(root, "*", "slide_*", "gen.py"))):
    d = os.path.dirname(f)
    code = open(f, encoding="utf-8").read()
    m = re.search(r"```python([\s\S]+?)```", code)
    if m:
        code = m.group(1)
    pptx = os.path.join(d, "slide.pptx")
    if os.path.exists(pptx):
        os.remove(pptx)
    runner = os.path.join(d, "run.py")
    open(runner, "w", encoding="utf-8").write(
        HEADER + LIB + "\n\n" + code + "\n\ngenerate_presentation('slide.pptx')\n")
    try:
        p = subprocess.run([sys.executable, "-I", "run.py"], cwd=d, capture_output=True, text=True, timeout=120)
        rc, err = p.returncode, p.stderr
    except subprocess.TimeoutExpired:
        rc, err = -1, "Timeout"
    ok = rc == 0 and os.path.exists(pptx)
    last = (err.strip().splitlines() or [""])[-1] if not ok else ""
    rec = {"deck": d.split(os.sep)[-2], "slide": d.split(os.sep)[-1], "executou": ok,
           "erro_tipo": last.split(":")[0] if last else "", "erro": last[:300]}
    out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False), flush=True)
