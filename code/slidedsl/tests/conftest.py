from pathlib import Path

import pytest

from slidedsl.parser import parse
from slidedsl.semantic import analyze


@pytest.fixture
def root():
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def compile_scene(root):
    def build(commands, theme="claro"):
        return analyze(
            parse(f'apresentacao "Teste" {{ tema {theme} slide 1 {{ {commands} }} }}'), root
        )

    return build


@pytest.fixture(autouse=True)
def isolated_user_config(tmp_path_factory, monkeypatch):
    """A chave da OpenAI que o usuário salvou pelo editor (~/.slidedsl) nunca entra nos testes."""
    from slidedsl import user_config

    monkeypatch.setenv("SLIDEDSL_CONFIG_DIR", str(tmp_path_factory.mktemp("config-usuario")))
    monkeypatch.setattr(user_config, "_environment_key", None)
    monkeypatch.setattr(user_config, "_applied", False)
