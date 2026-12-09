"""Feira: foto do aparelho em qualquer slide e slide novo com foto, no editor do PC (igual ao celular)."""

import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from slidedsl import alto_edit, media
from slidedsl.alto import parse_alto
from slidedsl.alto_compile import build_alto
from slidedsl.alto_edit import ajustar_alto, foto_em_slide, inserir_foto, photo_candidates, short_title
from slidedsl.server import app
from test_documentos_edicao_r7 import SOURCE


@pytest.fixture
def stored(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "project_root", lambda: tmp_path)
    return tmp_path


def photo(width=2400, height=1800, noise=8):
    data = BytesIO()
    Image.effect_noise((width // noise, height // noise), 60).resize((width, height)).convert("RGB").save(data, "JPEG", quality=90)
    return data.getvalue()


def upload(data=None, name="minha foto.jpg"):
    return media.local_image(name, data or photo(), author="Foto do usuário", license_note="Própria",
                             rights_confirmed=True)


def test_foto_grande_e_reduzida_para_1600_no_servidor(stored):
    big = photo(4000, 3000)
    asset = upload(big)
    assert (asset["width"], asset["height"]) == (1600, 1200)
    small = upload(photo(800, 600), "pequena.jpg")
    assert (small["width"], small["height"]) == (800, 600)
    data, reduced = media.reduce_photo(photo(1000, 3200))
    assert reduced and Image.open(BytesIO(data)).size == (500, 1600)
    assert media.reduce_photo(b"<script/>") == (b"<script/>", False)


def test_api_aceita_foto_acima_de_2_mib_quando_a_reducao_resolve(stored):
    big = photo(2000, 1500, 1)
    assert len(big) > 2 * 1024 * 1024
    with TestClient(app) as client:
        response = client.post("/api/images/local", json={
            "name": "foto.jpg", "data_base64": base64.b64encode(big).decode(), "author": "Foto do usuário",
            "license_note": "Própria", "rights_confirmed": True})
    assert response.status_code == 201 and response.json()["width"] == 1600


def test_foto_em_slide_de_topicos_vira_imagem_valida(stored):
    asset = upload()["asset"]
    edited = foto_em_slide(SOURCE, 2, asset, root=stored)
    slide = parse_alto(edited).slides[1]
    assert slide.kind == "imagem" and slide.image_file == asset
    assert slide.title == "O compilador organiza a apresentação"
    assert [i.label for i in slide.items] == ["Linguagem formal", "Cena explícita"]
    assert all(len(i.detail or "") <= 70 for i in slide.items)
    assert "// a comment outside the edited block" in edited
    built = build_alto(edited, root=stored)
    assert built.success()
    texts = [e.text for e in built.validation.ir.slides[1].elements if getattr(e, "text", None)]
    assert "Foto do usuário · Própria" in texts


def test_ajustar_com_foto_arquivo_converte_e_em_imagem_so_troca_a_foto(stored, monkeypatch):
    monkeypatch.setattr(alto_edit, "foto_em_slide",
                        lambda source, numero, asset, facts=None, root=None: foto_em_slide(source, numero, asset, facts, stored))
    first, second = upload()["asset"], upload(photo(1200, 900), "outra.jpg")["asset"]
    converted = ajustar_alto(SOURCE, numero=2, foto_arquivo=first)
    with_caption = converted.replace(f'arquivo "{first}"', f'arquivo "{first}"\n    legenda "Canteiro da turma B"')
    swapped = ajustar_alto(with_caption, numero=2, foto_arquivo=second)
    before, after = parse_alto(with_caption).slides[1], parse_alto(swapped).slides[1]
    assert after.image_file == second and after.caption == "Canteiro da turma B"
    assert after.items == before.items and after.title == before.title
    removed = ajustar_alto(swapped, numero=2, sem_foto=True)
    assert parse_alto(removed).slides[1].image_file is None
    with pytest.raises(ValueError):
        ajustar_alto(SOURCE, numero=2, sem_foto=True)


def test_inserir_foto_antes_da_conclusao_ou_na_posicao_pedida(stored):
    asset = upload()["asset"]
    default = inserir_foto(SOURCE, asset, "Nossa horta em março")
    kinds = [s.kind for s in parse_alto(default).slides]
    assert kinds == ["capa", "topicos", "imagem", "conclusao"]
    assert parse_alto(default).slides[2].title == "Nossa horta em março"
    assert build_alto(default, root=stored).success()
    assert [s.kind for s in parse_alto(inserir_foto(SOURCE, asset, "Foto", 1)).slides][1] == "imagem"
    assert [s.kind for s in parse_alto(inserir_foto(SOURCE, asset, "Foto", 0)).slides][0] == "imagem"
    assert [s.kind for s in parse_alto(inserir_foto(SOURCE, asset, "Foto", 3)).slides][-1] == "imagem"
    with pytest.raises(ValueError):
        inserir_foto(SOURCE, asset, "  ")
    with pytest.raises(ValueError):
        inserir_foto(SOURCE, asset, "Foto", 9)


def test_edit_job_inserir_foto_e_desfazer(stored, monkeypatch):
    from slidedsl import alto_jobs

    monkeypatch.setattr(alto_jobs, "project_root", lambda: stored)
    # Sem renderizar PPTX/PNG: o que se confere aqui é a ação, o histórico e o desfazer.
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), build_alto(source, facts, stored))[1])
    monkeypatch.setattr(alto_jobs, "jobs", {})
    asset = upload()["asset"]
    id = "c" * 32
    built = build_alto(SOURCE)
    original = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                    folder="outputs/fixture", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state="completed", result=original, payload={"provider": "fixture"}, usage=None))
    edited = alto_jobs.edit_job(id, {"acao": "inserir_foto", "slide": 1, "foto_arquivo": asset, "titulo": "Foto da feira"})
    assert len(edited["result"]["ir"]["slides"]) == 4
    restored = alto_jobs.edit_job(id, {"acao": "desfazer", "slide": 1})
    assert restored["result"]["alto"] == SOURCE


def test_candidatos_iguais_aos_do_celular():
    slide = parse_alto(SOURCE).slides[1]
    slide.items[0].detail = "A gramática limita as estruturas aceitas pelo sistema, e o compilador recusa o que sobra do texto."
    options = photo_candidates(slide, "assets/media/x.png")
    assert [len(o.items) for o in options] == [2, 2, 2, 0, 0]
    assert len(options[0].items[0].detail) <= 70 and options[2].items[0].detail is None
    assert short_title("Uma frase longa que termina em uma preposição de", 48) == "Uma frase longa que termina em uma preposição"


def test_refazer_com_foto_anexada_a_ia_reescreve_e_a_foto_entra_no_slide(stored, monkeypatch):
    """Etapa 6: `refazer` com `foto_arquivo` refaz com a IA e põe a foto no slide resultante; sem foto, nada muda."""
    from slidedsl import alto_jobs
    from test_documentos_edicao_r7 import EditModel

    monkeypatch.setattr(alto_jobs, "project_root", lambda: stored)
    monkeypatch.setattr(alto_edit, "export_edit", lambda source, out, facts=None: (
        out.mkdir(parents=True, exist_ok=True), build_alto(source, facts, stored))[1])
    monkeypatch.setattr(alto_edit, "foto_em_slide",
                        lambda source, numero, asset, facts=None, root=None: foto_em_slide(source, numero, asset, facts, stored))
    monkeypatch.setattr(alto_jobs, "jobs", {})
    model = EditModel()
    monkeypatch.setattr(alto_jobs, "_model", lambda _: model)
    asset = upload()["asset"]
    id = "e" * 32
    built = build_alto(SOURCE)
    original = dict(alto=SOURCE, source=built.dsl, ir=built.validation.ir.model_dump(mode="json"),
                    folder="outputs/fixture", report={"valid": True, "calls": 0})
    alto_jobs._persist(dict(id=id, state="completed", result=original, payload={"provider": "fixture"}, usage=None))

    edited = alto_jobs.edit_job(id, {"acao": "refazer", "slide": 2, "instrucao": "Compare os modos", "foto_arquivo": asset})
    slide = parse_alto(edited["result"]["alto"]).slides[1]
    assert len(model.calls) == 1, "a IA reescreveu o slide"
    assert slide.kind == "imagem" and slide.image_file == asset
    assert slide.title == "Compare os modos de geração", "o título é o do slide refeito pela IA"
    assert len(edited["history"]) == 1, "uma edição só no histórico"

    alto_jobs.edit_job(id, {"acao": "desfazer", "slide": 1})
    plain = alto_jobs.edit_job(id, {"acao": "refazer", "slide": 2, "instrucao": "Compare os modos"})
    without = parse_alto(plain["result"]["alto"]).slides[1]
    assert without.kind == "comparacao" and without.image_file is None
