"""Roda o AutoPresent (LoRA sobre Llama 3.1 8B Instruct) em 4-bit numa GPU de 12 GB.

Mesmo prompt e mesmos parametros de amostragem de AutoPresent/autopresent/generate.py.
Uso: python run_autopresent.py <modo> <saida_dir>
  modo: high_level | no_image  (with_images nao roda: o repo nao traz as imagens do teste)
Retomavel: pula casos ja gerados. Uma linha JSON por caso em <saida_dir>/gen_log.jsonl.
"""
import os, sys, time, json, glob, torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from peft import PeftModel

BASE = "unsloth/Meta-Llama-3.1-8B-Instruct-bnb-4bit"  # mesmos pesos do meta-llama, sem gate
MODOS = {
    "high_level": ("JiaxinGe/llama-3.1-8b-autopresent_high_level", "instruction_high_level.txt"),
    "no_image": ("JiaxinGe/llama-3.1-8b-autopresent_detailed_instruction", "instruction_no_image.txt"),
}
EXAMPLES = r"D:\concorrentes\AutoPresent\slidesbench\examples"
INSTRUCTION = """Your task is to create a slide in PPTX format by generating Python programs following the instructions.
You can use the provided images.

Instruction:
INSERT_INSTRUCTION_HERE"""

modo, out_dir = sys.argv[1], sys.argv[2]
adapter, instr_name = MODOS[modo]
casos = sorted(glob.glob(os.path.join(EXAMPLES, "*", "slide_*", instr_name)),
               key=lambda p: (p.split(os.sep)[-3], int(p.split(os.sep)[-2].split("_")[1])))
os.makedirs(out_dir, exist_ok=True)
tok = AutoTokenizer.from_pretrained(adapter)
model = AutoModelForCausalLM.from_pretrained(
    BASE, device_map="cuda:0",
    quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16,
                                           bnb_4bit_quant_type="nf4"))
model = PeftModel.from_pretrained(model, adapter).eval()
term = [tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")]
torch.manual_seed(0)
logf = open(os.path.join(out_dir, "gen_log.jsonl"), "a", encoding="utf-8")
for f in casos:
    deck, slide = f.split(os.sep)[-3], f.split(os.sep)[-2]
    caso_dir = os.path.join(out_dir, deck, slide)
    dst = os.path.join(caso_dir, "gen.py")
    if os.path.exists(dst):
        continue
    os.makedirs(caso_dir, exist_ok=True)
    instr = open(f, encoding="utf-8").read().strip()
    msgs = [{"role": "user", "content": INSTRUCTION.replace("INSERT_INSTRUCTION_HERE", instr)}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to(model.device)
    t0 = time.time()
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=2048, eos_token_id=term, do_sample=True,
                             temperature=0.6, top_p=0.9)
    resp = tok.decode(out[0][ids["input_ids"].shape[-1]:], skip_special_tokens=True)
    open(dst, "w", encoding="utf-8").write(resp)
    rec = {"deck": deck, "slide": slide, "seconds": round(time.time() - t0, 1),
           "new_tokens": int(out.shape[-1] - ids["input_ids"].shape[-1]),
           "vram_pico_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}
    logf.write(json.dumps(rec) + "\n"); logf.flush()
    print(json.dumps(rec), flush=True)
print("FIM", modo, flush=True)
