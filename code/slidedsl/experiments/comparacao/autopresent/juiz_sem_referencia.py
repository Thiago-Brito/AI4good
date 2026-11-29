"""Avaliação sem referência do SlidesBench (juiz GPT-4o) para AutoPresent e SlideDSL.

Reproduz evaluate/reference_free_eval.py do repositório do AutoPresent (commit 98e0c01): mesmo texto de
instrução, mesmos 4 critérios (text, image, layout, color, 0-5), temperatura 0, max_tokens 100, imagem JPEG
q95 em data URL, textos das caixas do PPTX anexados só no critério text, e nota 0 quando a resposta não começa
com número. Única diferença: as chamadas são feitas em paralelo e cada resposta é guardada por caso.

Renderização: LibreOffice -> PDF -> PNG com 960 px de largura, a mesma para os dois sistemas (juiz.png).

Uso (venv com openai, python-pptx, pymupdf):
  python juiz_sem_referencia.py <saida_concorrentes> <rotulo> <raiz_rodada> <nome_pptx> [--limite N]
A chave vem de OPENAI_API_KEY no ambiente (nunca é gravada). Grava <saida>/juiz_<rotulo>.jsonl, retomável.
"""
import os, re, sys, json, glob, base64, shutil, argparse, tempfile, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import pymupdf as fitz
import pptx
import openai

SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
MODELO = "gpt-4o"
INSTRUCTION = """Please evaluate the slide based on the following criteria:
{}

Give an integer score between 0 - {}, higher scores means the criteria is better met.
First, respond with a score; Then, provide your justification for the score in natural language sentences. Your response should look like this: '4. The slide has concise texts summarized in bullet points.'
Only evaluate the slide based on the specified criteria, and no other aspects. Give scores across the full spectrum (1-5) instead of only good ones (3-5).
"""
METRIC_DICT = {
    "text": {"criteria": "The title should be simple and clear to indicate the main point. For main content, avoid too many texts and keep words concise. Use a consistent and readable font size, style, and color.", "scale": 5},
    "image": {"criteria": "Use high-quality images with a reasonable proportion. Do not penalize the slide if no image is involved.", "scale": 5},
    "layout": {"criteria": "Elements should be aligned, do not overlap, and have sufficient margins to each other. All elements should not exceed the page.", "scale": 5},
    "color": {"criteria": "Use high-contrast color especially between the text and the background. Avoid using high-glaring colors.", "scale": 5},
}


def renderizar(pptx_path, png_path):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(pptx_path, os.path.join(tmp, "s.pptx"))
        perfil = "file:///" + os.path.join(tempfile.gettempdir(), f"lo_perfil_juiz_{os.getpid()}_{threading.get_ident()}").replace("\\", "/")
        subprocess.run([SOFFICE, f"-env:UserInstallation={perfil}", "--headless", "--convert-to", "pdf",
                        "--outdir", tmp, os.path.join(tmp, "s.pptx")], capture_output=True, timeout=180)
        doc = fitz.open(os.path.join(tmp, "s.pdf"))
        pg = doc[0]
        z = 960 / pg.rect.width
        pg.get_pixmap(matrix=fitz.Matrix(z, z)).save(png_path)
        doc.close()


def parse_text(path):
    slide = pptx.Presentation(path).slides[0]
    return [s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()]


def avaliar(client, prompt, image_url):
    r = client.chat.completions.create(model=MODELO, temperature=0.0, max_tokens=100, messages=[{
        "role": "user", "content": [{"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": image_url}}]}])
    txt = r.choices[0].message.content.strip()
    try:
        score, just = txt.split(".", 1)
        score = float(score.strip())
    except Exception:
        score, just = 0.0, txt
    return {"score": score, "justification": just.strip()}, r.usage.prompt_tokens, r.usage.completion_tokens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("saida"); ap.add_argument("rotulo"); ap.add_argument("raiz"); ap.add_argument("nome_pptx")
    ap.add_argument("--limite", type=int, default=0)
    a = ap.parse_args()
    casos = sorted(glob.glob(os.path.join(a.raiz, "*", "slide_*")))
    if a.limite:
        casos = casos[:a.limite]
    out = os.path.join(a.saida, f"juiz_{a.rotulo}.jsonl")
    feitos = set()
    if os.path.exists(out):
        feitos = {(r["deck"], r["slide"]) for r in map(json.loads, open(out, encoding="utf-8"))}
    client = openai.OpenAI(max_retries=10)  # 429 de limite por minuto: o cliente espera e tenta de novo
    trava = threading.Lock()
    f = open(out, "a", encoding="utf-8")

    def um(d):
        deck, slide = os.path.basename(os.path.dirname(d)), os.path.basename(d)
        if (deck, slide) in feitos:
            return
        p = os.path.join(d, a.nome_pptx)
        rec = {"rotulo": a.rotulo, "deck": deck, "slide": slide, "gerou": os.path.exists(p)}
        if rec["gerou"]:
            png = os.path.join(d, "juiz.png")
            if not os.path.exists(png):
                renderizar(p, png)
            jpg = os.path.join(d, "juiz.jpg")
            Image.open(png).convert("RGB").save(jpg, format="JPEG", quality=95)
            url = "data:image/jpeg;base64," + base64.b64encode(open(jpg, "rb").read()).decode()
            tin = tout = 0
            for m, md in METRIC_DICT.items():
                prompt = INSTRUCTION.format(md["criteria"], md["scale"])
                if m == "text":
                    prompt += "\n\nTexts in the slide are: \n" + "\n".join(parse_text(p))
                res, i, o = avaliar(client, prompt, url)
                rec[m] = res
                tin += i; tout += o
            rec["total"] = sum(rec[m]["score"] for m in METRIC_DICT)
            rec["tokens_entrada"], rec["tokens_saida"] = tin, tout
        with trava:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            print(deck, slide, rec.get("total"), flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(um, casos))
    print("FIM_JUIZ", a.rotulo, flush=True)


if __name__ == "__main__":
    main()
