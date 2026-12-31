"""Proteção global: nenhum teste pode gastar chamadas reais de LLM."""

import pytest


@pytest.fixture(autouse=True)
def sem_chaves_reais(monkeypatch: pytest.MonkeyPatch) -> None:
    for chave in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_GEMINI_BASE_URL",
    ):
        monkeypatch.delenv(chave, raising=False)
