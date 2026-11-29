# Fontes da comparação com o AutoPresent no SlidesBench (28–29/11/2026)

Registro anterior ao relatório (`docs/RESULTADOS_AUTOPRESENT.md`).

- Artigo: GE, J. et al. *AutoPresent: Designing Structured Visuals from Scratch*. CVPR 2025.
  https://arxiv.org/abs/2501.00912
- Código e SlidesBench (instruções de teste, 10 decks, 195 slides): https://github.com/para-lost/AutoPresent,
  commit `98e0c012e89469863d9c3c8bc87eac967d82b2e6` (26/05/2025).
- Adaptadores LoRA dos autores (Hugging Face):
  - `JiaxinGe/llama-3.1-8b-autopresent_high_level`, revisão `0df32188dc42cbd162e095b7728214948dbee334`
    (pareado com `instruction_high_level.txt`);
  - `JiaxinGe/llama-3.1-8b-autopresent_detailed_instruction`, revisão `a4dc4d22e57671c4edbddae82f0355d1e07b2108`
    (pareado com `instruction_no_image.txt`).
- Modelo base: o original `meta-llama/Llama-3.1-8B-Instruct` é de acesso restrito. Usada a cópia aberta
  quantizada `unsloth/Meta-Llama-3.1-8B-Instruct-bnb-4bit`, revisão `f15c379fb32bb402fa06a7ae9aecb1febf4b79ec`
  (NF4, bitsandbytes). Isso é diferente do artigo, que usa bf16.
- Amostragem igual a `autopresent/generate.py` do repositório: temperatura 0,6, top_p 0,9,
  2048 tokens novos, 1 amostra por caso.
- Execução do código gerado: funções de `SlidesLib/__init__.py` do repositório. Busca e geração de imagem
  trocadas por uma imagem cinza 800×600 (sem rede e sem DALL·E).
- Não reproduzido:
  - avaliação com referência: os PPTX de referência só estão no SlideShare, com login;
  - modo com imagens: as imagens de teste não estão no repositório.
- Os conjuntos `JustinZekai/SlidesBench` e `F171636/SlidesBench` no Hugging Face não são o conjunto de teste.
- Renderização para as métricas: LibreOffice (headless, PPTX → PDF) e PyMuPDF.
- Avaliação sem referência (29/11/2026): `evaluate/reference_free_eval.py` do mesmo commit, reproduzido em
  `experiments/comparacao/autopresent/juiz_sem_referencia.py`, com o modelo `gpt-4o` da API da OpenAI e temperatura 0.
