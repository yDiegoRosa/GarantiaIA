"""Limite diário de extrações da demonstração pública."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.api import limite
from app.api.limite import LimiteDiario
from app.api.main import app, obter_cliente, obter_limite
from tests.fake_llm import JSON_VALIDO, ClienteFalso


def test_zero_significa_sem_limite() -> None:
    assert all(LimiteDiario(0).consumir() for _ in range(1000))


def test_limite_vale_para_chamadas_simultaneas() -> None:
    diario = LimiteDiario(10)
    with ThreadPoolExecutor(16) as executor:
        aceitos = list(executor.map(lambda _: diario.consumir(), range(200)))
    assert sum(aceitos) == 10


def test_contagem_recomeca_no_dia_seguinte(monkeypatch: pytest.MonkeyPatch) -> None:
    class Relogio:
        agora = datetime(2027, 1, 1, 23, 59, tzinfo=UTC)

        @classmethod
        def now(cls, _tz: object) -> datetime:
            return cls.agora

    monkeypatch.setattr(limite, "datetime", Relogio)
    diario = LimiteDiario(1)
    assert diario.consumir() and not diario.consumir()

    Relogio.agora = datetime(2027, 1, 2, 0, 0, tzinfo=UTC)
    assert diario.consumir()


def test_api_devolve_429_sem_chamar_o_llm_e_arquivo_invalido_nao_conta() -> None:
    cliente, diario = ClienteFalso(JSON_VALIDO), LimiteDiario(1)
    app.dependency_overrides |= {obter_cliente: lambda: cliente, obter_limite: lambda: diario}
    try:
        api = TestClient(app)
        enviar = lambda conteudo: api.post("/extrair", files={"arquivo": ("p.txt", conteudo)})  # noqa: E731
        assert [enviar(c).status_code for c in (b"", b"proposta", b"proposta")] == [422, 200, 429]
        assert len(cliente.chamadas) == 1
    finally:
        app.dependency_overrides.clear()
