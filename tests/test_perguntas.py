"""Perguntas com citação: divisão dos documentos, busca, conferência e tela."""

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from google.genai import errors
from streamlit.testing.v1 import AppTest

from app.api.main import app, obter_cliente, obter_indice, obter_vetorizador
from app.llm.base import LLMConfigError, LLMError
from app.rag.documentos import DIR_CONHECIMENTO, FONTES, Trecho, dividir
from app.rag.indice import DIMENSOES, Indice, Vetorizador
from app.rag.perguntas import NAO_ENCONTRADO, responder
from tests.fake_llm import ClienteFalso
from ui import cliente_api

PAGINA = Path(__file__).resolve().parents[1] / "ui" / "paginas" / "perguntas.py"
PREMIO = "O tomador é responsável pelo pagamento do prêmio de seguro."
TEXTOS = {
    "art. 13": "Art. 13. A risco absoluto, sem rateio.",
    "art. 16": f"Art. 16. {PREMIO}\n§ 1º A apólice segue.",
}
TRECHOS = [
    Trecho(f"susep_662_2022:{local[-2:]}", "susep_662_2022", local, texto)
    for local, texto in TEXTOS.items()
]


class VetorizadorFalso:
    """A pergunta aponta para o segundo trecho."""

    def vetorizar(self, textos: list[str], tarefa: str) -> np.ndarray:
        return np.array([[0.1, 1.0]], dtype=np.float32)


@pytest.fixture(scope="module")
def indice() -> Indice:
    return Indice(TRECHOS, np.eye(2, dtype=np.float16))


def _json(citacao: str = PREMIO, trecho: int = 1, encontrou: bool = True) -> str:
    return json.dumps(
        {
            "encontrou": encontrou,
            "resposta": "O tomador." if encontrou else "",
            "citacoes": [{"trecho": trecho, "texto": citacao}] if encontrou else [],
        }
    )


def _responder(indice: Indice, *respostas: str | Exception):
    cliente = ClienteFalso(*respostas)
    return responder("Quem paga o prêmio?", indice, VetorizadorFalso(), cliente), cliente


# --- Documentos e índice


@pytest.mark.parametrize(
    ("fonte", "artigos"), [("susep_662_2022", 38), ("tst_ato_1_2019", 14), ("pgfn_2044_2024", 2)]
)
def test_normas_divididas_por_artigo(fonte: str, artigos: int) -> None:
    trechos = dividir(FONTES[fonte])

    assert [t.local for t in trechos] == [f"art. {n}" for n in range(1, artigos + 1)]
    assert all(t.texto.startswith("Art. ") for t in trechos)
    assert not any("SEI 15414" in t.texto or "CAPÍTULO" in t.texto for t in trechos)


def test_indice_gravado_corresponde_aos_documentos() -> None:
    linhas = (DIR_CONHECIMENTO / "trechos.jsonl").read_text(encoding="utf-8").splitlines()
    gravados = [Trecho(**json.loads(linha)) for linha in linhas]

    assert gravados == [t for fonte in FONTES.values() for t in dividir(fonte)]
    assert np.load(DIR_CONHECIMENTO / "vetores.npy").shape == (len(gravados), DIMENSOES)


def test_busca_ordena_por_proximidade(indice: Indice) -> None:
    assert [t.local for t in indice.buscar(np.array([0.1, 1.0]), 2)] == ["art. 16", "art. 13"]


def test_indice_recusa_vetores_de_outra_versao() -> None:
    with pytest.raises(ValueError, match="reindexe"):
        Indice(TRECHOS, np.eye(3))


def _vetorizador(*respostas: object, max_esperas: int = 0) -> tuple[Vetorizador, list[float]]:
    fila, esperas = list(respostas), []

    def embed_content(**_: object) -> object:
        resposta = fila.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    cliente = SimpleNamespace(models=SimpleNamespace(embed_content=embed_content))
    return Vetorizador(client=cliente, max_esperas=max_esperas, dormir=esperas.append), esperas


def _erro(codigo: int) -> errors.APIError:
    return errors.APIError(codigo, {"error": {"message": "falhou", "status": "X"}})


def test_vetorizador_espera_o_limite_so_quando_pedido() -> None:
    certo = SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0, 2.0])])

    vetorizador, esperas = _vetorizador(_erro(429), certo, max_esperas=1)
    assert vetorizador.vetorizar(["a"], "QUESTION_ANSWERING").tolist() == [[1.0, 2.0]]
    assert len(esperas) == 1

    with pytest.raises(LLMError):
        _vetorizador(_erro(429))[0].vetorizar(["a"], "QUESTION_ANSWERING")
    with pytest.raises(LLMConfigError):
        _vetorizador(_erro(403))[0].vetorizar(["a"], "QUESTION_ANSWERING")
    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        Vetorizador("")


# --- Resposta e citações


def test_responde_com_a_citacao_e_o_lugar(indice: Indice) -> None:
    resposta, cliente = _responder(indice, _json())

    assert resposta.encontrou and resposta.resposta == "O tomador."
    (citacao,) = resposta.citacoes
    assert (citacao.local, citacao.texto) == ("art. 16", PREMIO)
    assert citacao.url.startswith("https://")
    assert resposta.trechos_consultados[0] == "susep_662_2022:16"
    assert PREMIO in cliente.chamadas[0][1] and "Quem paga o prêmio?" in cliente.chamadas[0][1]


@pytest.mark.parametrize(
    ("citacao", "trecho"),
    [
        (PREMIO.replace(" é ", "\n é  ").upper(), 1),  # espaços e maiúsculas
        (PREMIO, 2),  # número trocado: vale onde o texto está
        (PREMIO, 99),
    ],
)
def test_citacao_literal_e_aceita(indice: Indice, citacao: str, trecho: int) -> None:
    assert _responder(indice, _json(citacao, trecho))[0].citacoes[0].local == "art. 16"


@pytest.mark.parametrize("citacao", ["O segurado é responsável pelo pagamento.", "tomador", ""])
def test_sem_citacao_valida_nao_ha_resposta(indice: Indice, citacao: str) -> None:
    resposta, cliente = _responder(indice, _json(citacao))

    assert not resposta.encontrou and resposta.resposta == NAO_ENCONTRADO
    assert resposta.citacoes == []
    assert len(cliente.chamadas) == 2  # tentou mais uma vez


def test_modelo_que_nao_encontra_nao_e_chamado_de_novo(indice: Indice) -> None:
    resposta, cliente = _responder(indice, _json(encontrou=False))

    assert not resposta.encontrou and len(cliente.chamadas) == 1


def test_repete_resposta_fora_do_formato(indice: Indice) -> None:
    resposta, _ = _responder(indice, "não é json", _json())
    assert resposta.encontrou and resposta.meta.tentativas == 2

    with pytest.raises(LLMError, match="formato"):
        _responder(indice, "não é json")


# --- API e tela


@pytest.fixture
def api(indice: Indice) -> Iterator[TestClient]:
    app.dependency_overrides[obter_indice] = lambda: indice
    app.dependency_overrides[obter_vetorizador] = VetorizadorFalso
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_rota(api: TestClient) -> None:
    app.dependency_overrides[obter_cliente] = lambda: ClienteFalso(_json())
    resposta = api.post("/perguntar", json={"pergunta": "Quem paga o prêmio?"})
    assert resposta.status_code == 200 and resposta.json()["citacoes"][0]["local"] == "art. 16"

    assert api.post("/perguntar", json={"pergunta": "oi"}).status_code == 422

    app.dependency_overrides[obter_cliente] = lambda: ClienteFalso(LLMError("chave secreta"))
    falha = api.post("/perguntar", json={"pergunta": "Quem paga o prêmio?"})
    assert falha.status_code == 502 and "secreta" not in falha.text


def test_tela_mostra_citacao_ou_avisa(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    cliente = ClienteFalso(_json(), _json(encontrou=False))
    app.dependency_overrides[obter_cliente] = lambda: cliente
    monkeypatch.setattr(cliente_api, "abrir_cliente", lambda: api)
    tela = AppTest.from_file(str(PAGINA), default_timeout=30).run()
    assert tela.button[0].disabled

    tela.text_input[0].set_value("Quem paga o prêmio?").run()
    tela.button[0].click().run()
    assert not tela.exception
    assert any(PREMIO in m.value for m in tela.markdown)
    assert "art. 16" in tela.caption[0].value

    tela.text_input[0].set_value("Qual é a capital da França?").run()
    tela.button[0].click().run()
    assert tela.warning[0].value == NAO_ENCONTRADO
