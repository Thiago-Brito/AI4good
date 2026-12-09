"""Configuração do usuário fora do repositório: a chave da OpenAI colada no editor e o modelo do GPT.

Feira, etapa 6.4 ("GPT com a chave do usuário"). O arquivo fica na pasta do usuário (`~/.slidedsl/config.json`, ou
`SLIDEDSL_CONFIG_DIR`), nunca dentro do projeto, e a interface só recebe os 4 últimos caracteres da chave.
A chave salva aqui vale sobre a variável de ambiente `OPENAI_API_KEY` (e sobre o `.env`): quem colou uma chave no
editor espera que ela seja a usada. Apagar a chave salva devolve a do ambiente, se houver.
Nada daqui escreve a chave em log, em mensagem de erro ou em resposta da API.
"""

import json
import os
from pathlib import Path
import re

from .paths import project_root, replace_file

# O mesmo padrão do app (mobile/app/src/pipeline/openai.ts, DEFAULT_OPENAI_MODEL).
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"
_KEY = re.compile(r"sk-[A-Za-z0-9_-]{20,300}")
_MODEL = re.compile(r"[A-Za-z0-9._:-]{1,80}")
# Chave que já estava no ambiente antes de a chave salva ser aplicada (None = ainda não aplicada).
_environment_key: str | None = None
_applied = False


def config_dir() -> Path:
    custom = os.environ.get("SLIDEDSL_CONFIG_DIR")
    path = (Path(custom) if custom else Path.home() / ".slidedsl").resolve()
    if path.is_relative_to(project_root()):
        raise ValueError("A pasta de configuração do usuário não pode ficar dentro do projeto.")
    return path


def _path() -> Path:
    return config_dir() / "config.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp.json")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    try:
        temp.chmod(0o600)  # no Windows só tira a escrita de outros; a pasta do usuário já é privada
    except OSError:
        pass
    replace_file(temp, path)


def clean_key(key: str) -> str:
    """Chave sem espaços e quebras de linha (colar do navegador costuma trazer)."""
    return "".join((key or "").split())


def key_hint(key: str | None) -> str | None:
    """Só os 4 últimos caracteres: é tudo o que a interface mostra."""
    key = clean_key(key or "")
    return key[-4:] if len(key) >= 8 else None


def apply_to_environment() -> None:
    """Chamado na subida do servidor: a chave salva pelo editor passa a valer para todo o código que lê
    OPENAI_API_KEY (modelo de texto e imagens por IA)."""
    global _environment_key, _applied
    if not _applied:
        _environment_key = os.environ.get("OPENAI_API_KEY") or ""
        _applied = True
    saved = _load().get("openai_api_key")
    if isinstance(saved, str) and _KEY.fullmatch(saved):
        os.environ["OPENAI_API_KEY"] = saved


def openai_status() -> dict:
    data = _load()
    saved = data.get("openai_api_key") if isinstance(data.get("openai_api_key"), str) else None
    current = os.environ.get("OPENAI_API_KEY") or None
    model = data.get("openai_model") if isinstance(data.get("openai_model"), str) else None
    return {
        "configured": bool(current),
        "key_last4": key_hint(current),
        # "arquivo": colada no editor e salva na pasta do usuário; "ambiente": OPENAI_API_KEY ou .env.
        "key_source": None if not current else "arquivo" if saved and saved == current else "ambiente",
        "model": model or os.environ.get("SLIDEDSL_OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
    }


def set_openai(api_key: str | None = None, model: str | None = None) -> dict:
    global _environment_key, _applied
    data = _load()
    if api_key is not None:
        key = clean_key(api_key)
        if not _KEY.fullmatch(key):
            # A mensagem não repete o que foi colado.
            raise ValueError("Isso não parece uma chave da OpenAI (ela começa com “sk-”). Nada foi salvo.")
        if not _applied:
            _environment_key = os.environ.get("OPENAI_API_KEY") or ""
            _applied = True
        data["openai_api_key"] = key
        os.environ["OPENAI_API_KEY"] = key
    if model is not None:
        name = model.strip()
        if not _MODEL.fullmatch(name):
            raise ValueError("Nome de modelo inválido: use letras, números, ponto, hífen e dois-pontos (até 80).")
        data["openai_model"] = name
    _save(data)
    return openai_status()


def clear_openai_key() -> dict:
    """Apaga a chave salva; a do ambiente (se havia) volta a valer."""
    data = _load()
    saved = data.pop("openai_api_key", None)
    _save(data)
    if saved and os.environ.get("OPENAI_API_KEY") == saved:
        if _environment_key:
            os.environ["OPENAI_API_KEY"] = _environment_key
        else:
            os.environ.pop("OPENAI_API_KEY", None)
    return openai_status()
