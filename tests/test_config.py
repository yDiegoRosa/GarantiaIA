"""Testes de carregamento de configuração via pydantic-settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings

ENV_KEYS = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_TEMPERATURE",
    "LLM_TIMEOUT_SECONDS",
    "PROMPT_VERSION",
    "LOG_LEVEL",
)


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante os valores padrão quando nenhum .env está presente."""
    _clear_env(monkeypatch)
    cfg = Settings(_env_file=None)

    assert cfg.llm_provider == "anthropic"
    assert cfg.llm_model == ""
    assert cfg.prompt_version == "v1"
    assert cfg.llm_temperature == 0.0
    assert cfg.log_level == "INFO"


def test_load_settings_from_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante leitura de provedor, modelo, prompt e segredos a partir de um arquivo .env."""
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "OPENAI_API_KEY=sk-test-secret-key",
                "LLM_PROVIDER=OPENAI",
                "LLM_MODEL=gpt-4o-mini",
                "PROMPT_VERSION=v2",
                "LOG_LEVEL=debug",
            ]
        ),
        encoding="utf-8",
    )

    cfg = Settings(_env_file=env_file)

    assert cfg.llm_provider == "openai"
    assert cfg.llm_model == "gpt-4o-mini"
    assert cfg.prompt_version == "v2"
    assert cfg.log_level == "DEBUG"
    assert cfg.openai_api_key == "sk-test-secret-key"
    assert "sk-test-secret-key" not in repr(cfg)


def test_invalid_provider_raises_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rejeita provedores fora da lista suportada."""
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_provider="provedor_inexistente")  # type: ignore[arg-type]


def test_gitignore_protects_dotenv() -> None:
    """Confirma que o .env está listado no .gitignore."""
    gitignore_path = Path(__file__).resolve().parents[1] / ".gitignore"
    entries = {
        line.strip()
        for line in gitignore_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert ".env" in entries
