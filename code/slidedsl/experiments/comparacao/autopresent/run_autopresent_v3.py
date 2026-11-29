"""Condição AutoPresent da avaliação cega v3 (emenda de 29/11 em docs/AVALIACAO_CEGA_V3_PROTOCOLO.md).

Para cada assunto: 5 instruções de papel fixo, cada uma com o pedido e o documento da v3. Usa o adaptador
high_level dos autores em 4 bits, com o prompt e a amostragem do repositório. Por slide, tenta as sementes
11, 12 e 13 e para na primeira cujo código executa (SlidesLib do repositório, imagens viram marcador cinza).
Renderiza cada slide com o LibreOffice em slide_0k.png, com 960 px de largura, como na condição externa.

Uso (venv com torch/peft/bitsandbytes, ver README.md):
  python run_autopresent_v3.py <raiz code/slidedsl>
Saída: <raiz>/outputs/avaliacao_cega_v3/autopresent/<assunto>/ e log.jsonl. Retomável por slide.
"""
import os, re, sys, json, time, glob, shutil, subprocess, tempfile
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from peft import PeftModel
import pymupdf as fitz

AQUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1])
V3 = os.path.join(ROOT, "outputs", "avaliacao_cega_v3")
OUT = os.path.join(V3, "autopresent")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
BASE = "unsloth/Meta-Llama-3.1-8B-Instruct-bnb-4bit"
ADAPTER = "JiaxinGe/llama-3.1-8b-autopresent_high_level"
TEMAS = ["vacinas", "reciclagem", "polinizacao", "sistemasolar"]
SEMENTES = [11, 12, 13]
PAPEIS = ["the opening slide of the presentation (the title of the presentation and what it will cover)",
          "the first part of the main content",
          "the second part of the main content",
          "the third part of the main content",
          "the closing slide (conclusion or summary)"]
MOLDURA = ('Create slide {k} of 5 of a presentation written in Brazilian Portuguese (all text on the slide must be '
           'in Portuguese). This slide is {papel}. Presentation request: "{pedido}". Use the source document below '
           'for the content.\n\nSource document:\n{documento}')
INSTRUCTION = """Your task is to create a slide in PPTX format by generating Python programs following the instructions.
You can use the provided images.

Instruction:
INSERT_INSTRUCTION_HERE"""

# cabeçalho + SlidesLib com marcadores de imagem: o mesmo de exec_autopresent.py
_src = open(os.path.join(AQUI, "exec_autopresent.py"), encoding="utf-8").read()
_ns = {}
exec(_src[:_src.index("root = sys.argv[1]")], _ns)
HEADER, LIB = _ns["HEADER"], _ns["LIB"]


def executar(code, d):
    m = re.search(r"```python([\s\S]+?)```", code)
    if m:
        code = m.group(1)
    pptx = os.path.join(d, "slide.pptx")
    if os.path.exists(pptx):
        os.remove(pptx)
    open(os.path.join(d, "run.py"), "w", encoding="utf-8").write(
        HEADER + LIB + "\n\n" + code + "\n\ngenerate_presentation('slide.pptx')\n")
    try:
        p = subprocess.run([sys.executable, "-I", "run.py"], cwd=d, capture_output=True, text=True, timeout=120)
        rc, err = p.returncode, p.stderr
    except subprocess.TimeoutExpired:
        rc, err = -1, "Timeout"
    ok = rc == 0 and os.path.exists(pptx)
    return ok, ("" if ok else (err.strip().splitlines() or [""])[-1][:300])


def renderizar(pptx, png):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(pptx, os.path.join(tmp, "s.pptx"))
        subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", tmp, os.path.join(tmp, "s.pptx")],
                       capture_output=True, timeout=180)
        doc = fitz.open(os.path.join(tmp, "s.pdf"))
        pg = doc[0]
        pg.get_pixmap(matrix=fitz.Matrix(960 / pg.rect.width, 960 / pg.rect.width)).save(png)
        doc.close()


def main():
    reqs = {r["id"]: r for r in json.load(open(os.path.join(V3, "pedidos.json"), encoding="utf-8"))["requests"]}
    tok = AutoTokenizer.from_pretrained(ADAPTER)
    model = AutoModelForCausalLM.from_pretrained(
        BASE, device_map="cuda:0",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16,
                                               bnb_4bit_quant_type="nf4"))
    model = PeftModel.from_pretrained(model, ADAPTER).eval()
    term = [tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")]
    os.makedirs(OUT, exist_ok=True)
    log = open(os.path.join(OUT, "log.jsonl"), "a", encoding="utf-8")
    for tema in TEMAS:
        pedido = reqs[f"{tema}_detalhado"]["prompt"]
        documento = open(os.path.join(V3, "documentos", f"{tema}.txt"), encoding="utf-8").read().strip()
        for k, papel in enumerate(PAPEIS, 1):
            d = os.path.join(OUT, tema, f"slide_{k}")
            if os.path.exists(os.path.join(d, "fim.json")):
                continue
            os.makedirs(d, exist_ok=True)
            instr = MOLDURA.format(k=k, papel=papel, pedido=pedido, documento=documento)
            open(os.path.join(d, "instrucao.txt"), "w", encoding="utf-8").write(instr)
            msgs = [{"role": "user", "content": INSTRUCTION.replace("INSERT_INSTRUCTION_HERE", instr)}]
            ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt",
                                          return_dict=True).to(model.device)
            tentativas = []
            for s in SEMENTES:
                torch.manual_seed(s)
                t0 = time.time()
                with torch.no_grad():
                    out = model.generate(**ids, max_new_tokens=2048, eos_token_id=term, do_sample=True,
                                         temperature=0.6, top_p=0.9)
                resp = tok.decode(out[0][ids["input_ids"].shape[-1]:], skip_special_tokens=True)
                open(os.path.join(d, f"gen_s{s}.py"), "w", encoding="utf-8").write(resp)
                ok, erro = executar(resp, d)
                tentativas.append({"semente": s, "executou": ok, "erro": erro, "segundos": round(time.time() - t0, 1),
                                   "tokens_entrada": int(ids["input_ids"].shape[-1]),
                                   "tokens_saida": int(out.shape[-1] - ids["input_ids"].shape[-1])})
                if ok:
                    renderizar(os.path.join(d, "slide.pptx"), os.path.join(OUT, tema, f"slide_{k:02d}.png"))
                    break
            rec = {"tema": tema, "slide": k, "gerou": tentativas[-1]["executou"], "tentativas": tentativas}
            json.dump(rec, open(os.path.join(d, "fim.json"), "w", encoding="utf-8"), ensure_ascii=False)
            log.write(json.dumps(rec, ensure_ascii=False) + "\n")
            log.flush()
            print(json.dumps(rec, ensure_ascii=False), flush=True)
    print("FIM_V3", flush=True)


if __name__ == "__main__":
    main()
