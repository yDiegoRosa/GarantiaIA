"""Interface Streamlit de ponta a ponta: tela -> API -> LLM simulado."""

import json
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from app.api.limite import LimiteDiario
from app.api.main import app, obter_cliente, obter_limite, obter_taxas
from app.core.config import get_settings
from app.llm.base import LLMError
from app.schemas import Modalidade
from tests.fake_llm import CAMPOS_VALIDOS, JSON_INCOMPLETO, JSON_VALIDO, ClienteFalso
from ui import cliente_api

APP = Path(__file__).resolve().parents[1] / "ui" / "app.py"
PROPOSTA = ("proposta.txt", b"Proposta de seguro garantia", "text/plain")


@pytest.fixture
def abrir(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., AppTest]]:
    """Abre a tela com o LLM devolvendo ``respostas``."""

    def _abrir(*respostas: str | Exception) -> AppTest:
        cliente = ClienteFalso(*respostas)
        app.dependency_overrides[obter_cliente] = lambda: cliente
        app.dependency_overrides[obter_taxas] = lambda: dict.fromkeys(Modalidade, Decimal("0.03"))
        monkeypatch.setattr(cliente_api, "abrir_cliente", lambda: TestClient(app))
        return AppTest.from_file(str(APP), default_timeout=30).run()

    yield _abrir
    app.dependency_overrides.clear()


def _campo(tela: AppTest, tipo: str, rotulo: str):
    return next(w for w in getattr(tela, tipo) if w.label.startswith(rotulo))


def _extrair(tela: AppTest, arquivo: tuple[str, bytes, str] = PROPOSTA) -> AppTest:
    tela.file_uploader[0].set_value(arquivo).run()
    return _campo(tela, "button", "Extrair").click().run()


def _cotar(tela: AppTest) -> AppTest:
    return _campo(tela, "button", "Conferi").click().run()


def test_envia_confere_edita_e_a_cotacao_muda(abrir: Callable[..., AppTest]) -> None:
    tela = _extrair(abrir(JSON_VALIDO))

    assert not tela.exception
    assert _campo(tela, "text_input", "Tomador").value == CAMPOS_VALIDOS["tomador_nome"]
    assert _campo(tela, "number_input", "Valor").value == 150000.0
    legenda = tela.caption[0].value
    prompt = f"**{get_settings().prompt_version}**"
    assert all(parte in legenda for parte in ("modelo-falso", prompt, "Latência"))
    assert not tela.metric  # nada é cotado antes da conferência

    _cotar(tela)
    assert tela.metric[0].value == "R$ 4.500,00"

    _campo(tela, "number_input", "Prazo").set_value(24).run()
    assert not tela.metric  # a cotação antiga some até recalcular
    assert any("Os dados mudaram" in aviso.value for aviso in tela.info)

    _cotar(tela)
    assert tela.metric[0].value == "R$ 9.000,00"


def test_pendencias_impedem_cotar_ate_serem_preenchidas(abrir: Callable[..., AppTest]) -> None:
    tela = _extrair(abrir(JSON_INCOMPLETO))

    assert "Modalidade" in tela.warning[0].value and "Tribunal" in tela.warning[0].value
    assert _campo(tela, "button", "Conferi").disabled

    _campo(tela, "selectbox", "Modalidade").set_value("judicial_civel")
    _campo(tela, "number_input", "Valor").set_value(1000.0)
    _campo(tela, "number_input", "Prazo").set_value(12).run()
    _cotar(tela)

    assert tela.metric[0].value == "R$ 30,00"


def test_mostra_o_campo_que_a_api_recusou(abrir: Callable[..., AppTest]) -> None:
    tela = _extrair(abrir(JSON_VALIDO))

    _campo(tela, "text_input", "CNPJ").set_value("123").run()
    _cotar(tela)

    assert "tomador_documento" in tela.error[0].value
    assert "CNPJ deve ter o formato" in tela.error[0].value
    assert not tela.metric


def test_falhas_viram_mensagem(
    abrir: Callable[..., AppTest], monkeypatch: pytest.MonkeyPatch
) -> None:
    tela = _extrair(abrir(LLMError("fora do ar")))
    assert "tente de novo" in tela.error[0].value

    tela = _extrair(abrir(JSON_VALIDO), ("vazio.pdf", b"", "application/pdf"))
    assert "Arquivo vazio" in tela.error[0].value

    def recusar(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("recusada")

    tela = abrir(JSON_VALIDO)
    monkeypatch.setattr(
        cliente_api,
        "abrir_cliente",
        lambda: httpx2.Client(base_url="http://api", transport=httpx2.MockTransport(recusar)),
    )
    assert "Ela está rodando?" in _extrair(tela).error[0].value


def test_trocar_o_arquivo_descarta_o_resultado_anterior(abrir: Callable[..., AppTest]) -> None:
    outro = json.dumps(CAMPOS_VALIDOS | {"tomador_nome": "Outra Empresa S.A."})
    tela = _cotar(_extrair(abrir(JSON_VALIDO, outro)))
    assert tela.metric

    tela.file_uploader[0].set_value(("outra.txt", b"outra proposta", "text/plain")).run()
    assert not tela.metric and not tela.text_input

    _campo(tela, "button", "Extrair").click().run()
    assert _campo(tela, "text_input", "Tomador").value == "Outra Empresa S.A."


def test_proposta_de_exemplo_dispensa_o_upload(abrir: Callable[..., AppTest]) -> None:
    tela = abrir(JSON_VALIDO)
    for exemplo in _campo(tela, "selectbox", "Ou use").options:
        _campo(tela, "selectbox", "Ou use").set_value(exemplo).run()
        assert not tela.exception and not tela.text_input  # trocar descarta o resultado anterior
        _campo(tela, "button", "Extrair").click().run()
        assert _campo(tela, "text_input", "Tomador").value == CAMPOS_VALIDOS["tomador_nome"]


def test_api_embutida_atende_sem_outro_processo(
    abrir: Callable[..., AppTest], monkeypatch: pytest.MonkeyPatch
) -> None:
    abrir_cliente = cliente_api.abrir_cliente
    tela = abrir(JSON_VALIDO)
    monkeypatch.setattr(cliente_api, "abrir_cliente", abrir_cliente)  # volta ao HTTP de verdade
    monkeypatch.setattr(get_settings(), "api_base_url", "embutida")

    assert _cotar(_extrair(tela)).metric[0].value == "R$ 4.500,00"


def test_limite_diario_vira_mensagem(abrir: Callable[..., AppTest]) -> None:
    limite = LimiteDiario(1)
    app.dependency_overrides[obter_limite] = lambda: limite
    tela = _extrair(abrir(JSON_VALIDO))
    assert not tela.error

    tela.file_uploader[0].set_value(("outra.txt", b"outra proposta", "text/plain")).run()
    _campo(tela, "button", "Extrair").click().run()
    assert "limite diário" in tela.error[0].value
