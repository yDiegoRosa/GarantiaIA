"""Proteção global: nenhum teste pode gastar chamadas reais de LLM."""

import socket

import pytest

HOSTS_LOCAIS = ("127.0.0.1", "::1", "localhost")


@pytest.fixture(autouse=True)
def sem_chaves_reais(monkeypatch: pytest.MonkeyPatch) -> None:
    for chave in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_GEMINI_BASE_URL",
    ):
        monkeypatch.delenv(chave, raising=False)


@pytest.fixture(autouse=True)
def sem_rede_externa(monkeypatch: pytest.MonkeyPatch) -> None:
    """O ``.env`` local pode ter uma chave real, então a rede externa também é bloqueada."""
    conectar = socket.socket.connect

    def conectar_local(self: socket.socket, endereco: tuple) -> None:
        if endereco[0] not in HOSTS_LOCAIS:
            raise AssertionError(f"Teste tentou acessar a rede externa: {endereco}")
        return conectar(self, endereco)

    monkeypatch.setattr(socket.socket, "connect", conectar_local)
