"""Chama o CLI do SlideDSL com uma adaptacao minima para tarefas de UM slide (SlidesBench).

Sem esta adaptacao, todo deck de 1 slide vira capa: o prompt do roteiro diz "O primeiro slide e capa
e o ultimo e conclusao", fix_outline() troca o primeiro slide para capa e, mesmo sem isso, o Qwen3 4B
escolhe capa quando o numero de slides e 1. Num benchmark de slide unico isso descarta o conteudo
pedido. A adaptacao vale so em tempo de execucao (o repositorio nao muda):
  1. troca a regra do prompt por uma regra de slide unico;
  2. desliga o forcamento de capa em fix_outline() quando o deck tem 1 slide;
  3. tira "capa" do esquema JSON do roteiro, exceto se SDL_PERMITE_CAPA=1 (o runner liga isso
     quando a instrucao pede abertura; regra fixa por expressao regular, igual para todos os casos).
O resto do fluxo (escrita do slide, validacao, layout, compilador) e o mesmo.
Uso: python slidedsl_slide_unico.py criar ... (mesmos argumentos do slidedsl.exe)
"""
import os
import sys
import slidedsl.alto_generation as ag
from slidedsl.cli import main

REGRA = "- O primeiro slide é capa e o último é conclusao.\n"
assert REGRA in ag.OUTLINE_SYSTEM, "prompt do roteiro mudou; revisar a adaptacao"
ag.OUTLINE_SYSTEM = ag.OUTLINE_SYSTEM.replace(
    REGRA,
    "- O deck tem um único slide: escolha o tipo que o pedido descreve "
    "(capa só se o pedido for a abertura da apresentação).\n")

_fix = ag.fix_outline
_schema = ag.outline_schema


def fix_outline_slide_unico(outline, kinds, images=False):
    if len(outline.get("slides", [])) == 1:
        return outline
    return _fix(outline, kinds, images=images)


def outline_schema_slide_unico(n_slides, kinds, *args, **kwargs):
    if n_slides == 1 and os.environ.get("SDL_PERMITE_CAPA") != "1":
        kinds = [k for k in kinds if k != "capa"]
    return _schema(n_slides, kinds, *args, **kwargs)


ag.fix_outline = fix_outline_slide_unico
ag.outline_schema = outline_schema_slide_unico

if __name__ == "__main__":
    sys.argv[0] = "slidedsl"
    sys.exit(main())
