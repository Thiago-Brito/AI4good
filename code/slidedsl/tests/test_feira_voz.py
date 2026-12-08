"""Feira, etapa 2b: o interpretador de comandos de voz é um só para o celular e o PC, e o PC troca título por voz."""

from pathlib import Path

import pytest

from slidedsl.alto import parse_alto
from slidedsl.alto_edit import ajustar_alto
from test_documentos_edicao_r7 import SOURCE

ROOT = Path(__file__).parents[1]


def test_interpretador_de_voz_e_o_mesmo_arquivo_no_app_e_no_editor():
    app = (ROOT / "mobile/app/src/pipeline/voiceCommands.ts").read_bytes()
    editor = (ROOT / "editor/src/voiceCommands.ts").read_bytes()
    assert app == editor, "copie mobile/app/src/pipeline/voiceCommands.ts para editor/src/voiceCommands.ts"


def test_titulo_ditado_troca_so_o_campo_e_recusa_campo_que_o_slide_nao_tem():
    source = ajustar_alto(SOURCE, numero=2, titulo="O compilador  confere cada slide")
    slides = parse_alto(source).slides
    assert slides[1].title == "O compilador confere cada slide"
    assert [i.label for i in slides[1].items] == ["Linguagem formal", "Cena explícita"]
    assert "// a comment outside the edited block" in source
    with pytest.raises(ValueError, match="Este slide não tem subtítulo"):
        ajustar_alto(SOURCE, numero=2, subtitulo="Feira de Ciências")
    with pytest.raises(ValueError, match="exatamente um ajuste"):
        ajustar_alto(SOURCE, numero=2, titulo="Um título", excluir=True)
