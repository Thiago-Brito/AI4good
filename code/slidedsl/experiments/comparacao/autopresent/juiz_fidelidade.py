"""Juiz de fidelidade ao pedido (GPT-4o): o slide atende à instrução do SlidesBench?

Complementa juiz_sem_referencia.py, que avalia o slide isolado. Protocolo fixado antes de rodar em
docs/RESULTADOS_AUTOPRESENT.md. Usa a mesma imagem (juiz.jpg, gerada por juiz_sem_referencia.py).

Uso: python juiz_fidelidade.py <saida> <rotulo> <raiz_rodada> <examples_slidesbench> <high_level|no_image>
A chave vem de OPENAI_API_KEY no ambiente (nunca é gravada). Grava <saida>/fidelidade_<rotulo>.jsonl, retomável.
"""
import os, sys, json, glob, base64, threading
from concurrent.futures import ThreadPoolExecutor
import openai

MODELO = "gpt-4o"
PROMPT = """You are evaluating whether a generated presentation slide fulfills the instruction it was created from.

Instruction:
\"\"\"{instrucao}\"\"\"

Look at the slide image and give two integer scores from 0 to 5 (higher means the instruction is better fulfilled):
- "content": the slide contains the requested title and the requested information or text, with the same meaning.
- "visual": the slide contains the requested visual elements: images, charts, arrangement or positions, and colors.

Rules:
- The slide may be written in a different language (for example Portuguese) than the instruction. A faithful translation counts as fulfilling the instruction. Do not penalize the language.
- Image search was disabled, so a plain gray rectangle placed where an image is requested counts as the requested image being present.
- Judge only fulfillment of the instruction, not general aesthetics.
- Use the full range of scores (0-5).

Respond only with JSON: {{"content": <int>, "visual": <int>, "justification": "<one or two sentences>"}}"""


def main():
    saida, rotulo, raiz, examples, modo = sys.argv[1:6]
    arq_instr = {"high_level": "instruction_high_level.txt", "no_image": "instruction_no_image.txt"}[modo]
    casos = sorted(glob.glob(os.path.join(raiz, "*", "slide_*")))
    out = os.path.join(saida, f"fidelidade_{rotulo}.jsonl")
    feitos = set()
    if os.path.exists(out):
        feitos = {(r["deck"], r["slide"]) for r in map(json.loads, open(out, encoding="utf-8"))}
    client = openai.OpenAI(max_retries=10)
    trava = threading.Lock()
    f = open(out, "a", encoding="utf-8")

    def um(d):
        deck, slide = os.path.basename(os.path.dirname(d)), os.path.basename(d)
        if (deck, slide) in feitos:
            return
        jpg = os.path.join(d, "juiz.jpg")
        rec = {"rotulo": rotulo, "deck": deck, "slide": slide, "gerou": os.path.exists(jpg)}
        if rec["gerou"]:
            instr = open(os.path.join(examples, deck, slide, arq_instr), encoding="utf-8").read().strip()
            url = "data:image/jpeg;base64," + base64.b64encode(open(jpg, "rb").read()).decode()
            msgs = [{"role": "user", "content": [{"type": "text", "text": PROMPT.format(instrucao=instr)},
                                                 {"type": "image_url", "image_url": {"url": url}}]}]
            for tentativa in range(2):
                r = client.chat.completions.create(model=MODELO, temperature=0.0, max_tokens=200, messages=msgs,
                                                   response_format={"type": "json_object"})
                try:
                    j = json.loads(r.choices[0].message.content)
                    c, v = int(j["content"]), int(j["visual"])
                    assert 0 <= c <= 5 and 0 <= v <= 5
                    rec.update(content=c, visual=v, justification=j.get("justification", ""), invalido=False)
                    break
                except Exception:
                    rec.update(content=None, visual=None, invalido=True, bruto=r.choices[0].message.content)
            rec["tokens_entrada"], rec["tokens_saida"] = r.usage.prompt_tokens, r.usage.completion_tokens
        with trava:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            print(deck, slide, rec.get("content"), rec.get("visual"), flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(um, casos))
    print("FIM_FIDELIDADE", rotulo, flush=True)


if __name__ == "__main__":
    main()
