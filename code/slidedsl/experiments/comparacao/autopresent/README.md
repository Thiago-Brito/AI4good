# Comparação com o AutoPresent (SlidesBench)

Resultados e limitações: [docs/RESULTADOS_AUTOPRESENT.md](../../../docs/RESULTADOS_AUTOPRESENT.md).

Os scripts rodaram a partir de `D:\concorrentes`, no disco D:, porque o C: está sem espaço. Antes de rodar em outro lugar, ajuste as constantes de caminho no topo de cada arquivo.

## Ambiente

- Venv separada com torch 2.6 cu124, transformers, peft, bitsandbytes, python-pptx, pandas e pymupdf.
- `HF_HOME` em `D:\hf-cache`.
- Clone do AutoPresent em `D:\concorrentes\AutoPresent`.
- LibreOffice instalado.

## Ordem

1. `python run_autopresent.py high_level saida/bench/high_level`, e o mesmo para `no_image`. Gera o código com o Llama 8B + LoRA em 4 bits.
2. `python exec_autopresent.py saida/bench/<modo>`: executa o código gerado com `SlidesLib` e imagens de placeholder.
3. `python run_slidedsl_bench.py <modo> <unico|padrao> saida/bench_sdl/<variante>/<modo>`: roda o SlideDSL com o Ollama e o Qwen3 4B. Precisa da `.venv` do code/slidedsl.
4. `python metricas_pptx.py saida/met_<sistema>_<modo>.jsonl <sistema> <modo> <raiz> <slide.pptx|apresentacao.pptx>`.
5. `python agregar.py saida/resultados`.
6. Juiz sem referência (GPT-4o; precisa de `OPENAI_API_KEY` no ambiente, nunca grave a chave): `python juiz_sem_referencia.py saida/resultados <rotulo> <raiz> <slide.pptx|apresentacao.pptx>` para cada conjunto, depois `python agregar_juiz.py saida/resultados`. Custa cerca de US$ 0,01 por slide. Com 4 conjuntos em paralelo, a conta bateu no limite de 450 mil tokens por minuto; o cliente agora tenta de novo.

Todos os passos são retomáveis: um caso que já tem saída é pulado.
