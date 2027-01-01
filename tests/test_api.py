"""Rotas da API com o ``TestClient`` e o LLM simulado."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import main
from app.core.config import get_settings
from app.llm import LLMConfigError, LLMError
from tests.fake_llm import (
    CAMPOS_VALIDOS,
    JSON_INCOMPLETO,
    JSON_INVALIDO,
    JSON_VALIDO,
    ClienteFalso,
)

PDF = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "proposta_001.pdf"
Preparar = Callable[..., tuple[TestClient, ClienteFalso]]


@pytest.fixture
def preparar() -> Iterator[Preparar]:
    """Monta a API com um LLM simulado que dá as respostas informadas."""

    def _preparar(*respostas: str | Exception) -> tuple[TestClient, ClienteFalso]:
        falso = ClienteFalso(*respostas)
        main.app.dependency_overrides[main.obter_cliente] = lambda: falso
        return TestClient(main.app), falso

    yield _preparar
    main.app.dependency_overrides.clear()


def _enviar(api: TestClient, conteudo: bytes, nome: str = "proposta.pdf"):
    return api.post("/extrair", files={"arquivo": (nome, conteudo)})


def test_health_e_documentacao() -> None:
    api = TestClient(main.app)

    assert api.get("/health").json() == {"status": "ok"}
    assert api.get("/docs").status_code == 200
    assert {"/health", "/extrair", "/cotar"} <= set(api.get("/openapi.json").json()["paths"])


def test_extrai_pdf_e_cota_com_os_campos_devolvidos(preparar: Preparar) -> None:
    api, falso = preparar(JSON_VALIDO)

    extracao = _enviar(api, PDF.read_bytes())

    assert extracao.status_code == 200
    corpo = extracao.json()
    assert set(corpo) == {"campos", "pendencias", "ocr", "meta"}
    assert corpo["campos"]["tomador_nome"] == CAMPOS_VALIDOS["tomador_nome"]
    assert corpo["pendencias"] == []
    assert corpo["meta"]["modelo"] == "modelo-falso"
    assert "PROPOSTA DE SEGURO GARANTIA" in falso.chamadas[0][1]

    cotacao = api.post("/cotar", json=corpo["campos"])

    assert cotacao.status_code == 200
    assert cotacao.json()["premio"] == "4500.00"


@pytest.mark.parametrize("codificacao", ["utf-8", "utf-8-sig", "cp1252"])
def test_extrai_texto(preparar: Preparar, codificacao: str) -> None:
    api, falso = preparar(JSON_INCOMPLETO)

    resposta = _enviar(api, "Início da vigência".encode(codificacao), "proposta.txt")

    assert resposta.status_code == 200
    assert "valor_garantia" in resposta.json()["pendencias"]
    assert falso.chamadas[0][1] == "Início da vigência"


@pytest.mark.parametrize(
    ("conteudo", "nome", "status", "trecho"),
    [
        (b"\x89PNG\r\n\x1a\n\x00\x00", "foto.png", 415, "Envie um PDF ou um .txt"),
        (b"PK\x03\x04\x14\x00", "proposta.docx", 415, "Envie um PDF ou um .txt"),
        (b"", "vazio.pdf", 422, "vazio"),
        (b"   \n", "vazio.txt", 422, "vazio"),
        (b"isto nao e um pdf", "falso.pdf", 422, "ilegível"),
        (b"%PDF-1.7 lixo", "quebrado.pdf", 422, "PDF"),
        (b"a" * (main.MAX_CARACTERES + 1), "longo.txt", 413, "caracteres"),
    ],
)
def test_arquivo_invalido_nao_chega_ao_llm(
    preparar: Preparar, conteudo: bytes, nome: str, status: int, trecho: str
) -> None:
    api, falso = preparar(JSON_VALIDO)

    resposta = _enviar(api, conteudo, nome)

    assert resposta.status_code == status
    assert trecho in resposta.json()["detail"]
    assert falso.chamadas == []


def test_arquivo_grande_demais(preparar: Preparar) -> None:
    api, falso = preparar(JSON_VALIDO)
    limite = get_settings().max_upload_mb

    resposta = _enviar(api, b"%PDF-" + b"0" * limite * 1024 * 1024)

    assert resposta.status_code == 413
    assert f"{limite} MB" in resposta.json()["detail"]
    assert falso.chamadas == []


def test_extrair_sem_arquivo(preparar: Preparar) -> None:
    api, _ = preparar(JSON_VALIDO)

    resposta = api.post("/extrair")

    assert resposta.status_code == 422
    assert resposta.json()["detail"][0]["loc"] == ["body", "arquivo"]


@pytest.mark.parametrize(
    ("falha", "status", "trecho"),
    [
        (JSON_INVALIDO, 502, "não devolveu dados válidos"),
        (LLMError("segredo interno"), 502, "Aguarde um minuto"),
        (LLMConfigError("segredo interno"), 503, "Serviço de IA indisponível"),
    ],
)
def test_falha_do_llm_nao_expoe_detalhes(
    preparar: Preparar, falha: str | Exception, status: int, trecho: str
) -> None:
    api, _ = preparar(falha)

    resposta = _enviar(api, PDF.read_bytes())

    assert resposta.status_code == status
    assert trecho in resposta.json()["detail"]
    assert "segredo" not in resposta.text


@pytest.mark.parametrize(
    ("corpo", "campo"),
    [
        ('{"modalidade": "judicial_civel", "valor_garantia": 1000}', "vigencia_meses"),
        ('{"modalidade": "x", "valor_garantia": 1000, "vigencia_meses": 12}', "modalidade"),
        (
            '{"modalidade": "judicial_civel", "valor_garantia": -1, "vigencia_meses": 12}',
            "valor_garantia",
        ),
        (
            '{"modalidade": "judicial_civel", "valor_garantia": NaN, "vigencia_meses": 12}',
            "valor_garantia",
        ),
        (
            '{"modalidade": "judicial_civel", "valor_garantia": 1, "vigencia_meses": 12, '
            '"tomador_documento": "123"}',
            "tomador_documento",
        ),
        (
            '{"modalidade": "judicial_civel", "valor_garantia": 1, "vigencia_meses": 12, '
            '"numero_processo": "0000000-74.2020.5.01.0000"}',
            "numero_processo",
        ),
    ],
)
def test_cotar_rejeita_dados_invalidos(corpo: str, campo: str) -> None:
    api = TestClient(main.app)

    resposta = api.post("/cotar", content=corpo, headers={"Content-Type": "application/json"})

    assert resposta.status_code == 422
    assert [erro["loc"] for erro in resposta.json()["detail"]] == [["body", campo]]
