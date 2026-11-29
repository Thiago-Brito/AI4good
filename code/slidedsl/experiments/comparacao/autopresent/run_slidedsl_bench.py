"""Roda o SlideDSL (fluxo do PC, Qwen3 4B no Ollama) nas instrucoes do SlidesBench, 1 slide por caso.

Uso: python run_slidedsl_bench.py <modo> <variante> <saida_dir>
  modo: high_level | no_image
  variante: padrao (CLI sem mudanca) | unico (slidedsl_slide_unico.py; capa so se a instrucao
            pede abertura, pela expressao ABERTURA abaixo)
Sem pesquisa (--buscador nenhum --sem-fatos): o SlidesBench nao traz documento e o AutoPresent
tambem nao pesquisa. Semente 11, uma amostra por caso (como o AutoPresent). Retomavel.
"""
import os, re, sys, glob, json, time, subprocess

SDL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))  # raiz de code/slidedsl
EXE = os.path.join(SDL, ".venv", "Scripts", "slidedsl.exe")
EXAMPLES = r"D:\concorrentes\AutoPresent\slidesbench\examples"
INSTR = {"high_level": "instruction_high_level.txt", "no_image": "instruction_no_image.txt"}
ABERTURA = re.compile(r"\b(opening (page|slide)|title (slide|page)|cover (slide|page)|introduction slide|welcome slide|first slide)\b", re.I)
PY = os.path.join(SDL, ".venv", "Scripts", "python.exe")
WRAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slidedsl_slide_unico.py")
modo, variante, out_dir = sys.argv[1], sys.argv[2], os.path.abspath(sys.argv[3])
casos = sorted(glob.glob(os.path.join(EXAMPLES, "*", "slide_*", INSTR[modo])),
               key=lambda p: (p.split(os.sep)[-3], int(p.split(os.sep)[-2].split("_")[1])))
os.makedirs(out_dir, exist_ok=True)
log = open(os.path.join(out_dir, "gen_log.jsonl"), "a", encoding="utf-8")
env = dict(os.environ, PYTHONIOENCODING="utf-8")
for f in casos:
    deck, slide = f.split(os.sep)[-3], f.split(os.sep)[-2]
    d = os.path.join(out_dir, deck, slide)
    if os.path.exists(os.path.join(d, "fim.json")):
        continue
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    cmd = [EXE] if variante == "padrao" else [PY, WRAP]
    permite_capa = bool(ABERTURA.search(open(f, encoding="utf-8").read()))
    env_caso = dict(env, SDL_PERMITE_CAPA="1" if permite_capa else "0")
    try:
        p = subprocess.run(cmd + ["criar", "@" + f, "--out", d, "--slides", "1", "--buscador", "nenhum",
                            "--sem-fatos", "--seed", "11"], cwd=SDL, env=env_caso, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=900)
        rc, tail = p.returncode, (p.stdout + p.stderr).strip().splitlines()[-3:]
    except subprocess.TimeoutExpired:
        rc, tail = -1, ["Timeout 900 s"]
    rel, uso = {}, {}
    try:
        rel = json.load(open(os.path.join(d, "relatorio.json"), encoding="utf-8"))
        uso = json.load(open(os.path.join(d, "uso.json"), encoding="utf-8"))
    except Exception:
        pass
    tipo = None
    try:
        tipo = json.load(open(os.path.join(d, "roteiro.json"), encoding="utf-8"))["slides"][0]["tipo"]
    except Exception:
        pass
    rec = {"deck": deck, "slide": slide, "variante": variante, "permite_capa": permite_capa,
           "tipo": tipo, "seconds": round(time.time() - t0, 1), "rc": rc,
           "gerou": os.path.exists(os.path.join(d, "apresentacao.pptx")), "valido": rel.get("valid"),
           "chamadas": rel.get("calls"), "tokens_in": uso.get("known_input_tokens"),
           "tokens_out": uso.get("known_output_tokens"), "saida": tail}
    json.dump(rec, open(os.path.join(d, "fim.json"), "w", encoding="utf-8"), ensure_ascii=False)
    log.write(json.dumps(rec, ensure_ascii=False) + "\n"); log.flush()
    print(json.dumps(rec, ensure_ascii=False), flush=True)
print("FIM", modo, flush=True)
