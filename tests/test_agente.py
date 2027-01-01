"""Agente: o modelo (simulado) escolhe as ferramentas; o código executa e valida."""

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from app.agent import executar_agente
from app.agent.agente import MAX_TURNOS
from app.api.main import app, obter_cliente, obter_taxas
from app.llm import AnthropicClient
from app.llm.base import LLMConfigError, LLMError
from app.schemas import Modalidade
from tests.fake_llm import JSON_INCOMPLETO, JSON_INVALIDO, AgenteFalso, dizer, pedir
from ui import cliente_api

PAGINA = Path(__file__).resolve().parents[1] / "ui" / "paginas" / "agente.py"
TAXAS = dict.fromkeys(Modalidade, Decimal("0.03"))
COTACAO = {
    "modalidade": "deposito_recursal_trabalhista",
    "valor_garantia": 150000,
    "vigencia_meses": 12,
}


def _executar(cliente: AgenteFalso, documento: str | None = "proposta"):
    return executar_agente("quanto fica?", documento, cliente, TAXAS, "v1")


def test_le_a_proposta_cota_e_responde() -> None:
    cliente = AgenteFalso(
        pedir("ler_proposta"), pedir("calcular_cotacao", **COTACAO), dizer("R$ 4.500,00")
    )

    resposta = _executar(cliente)

    assert resposta.texto == "R$ 4.500,00"
    assert [p.ferramenta for p in resposta.passos] == ["ler_proposta", "calcular_cotacao"]
    assert resposta.cotacao.premio == Decimal("4500.00")
    assert resposta.fora_do_documento == []
    # 3 turnos do agente + 1 extração
    assert resposta.meta.tentativas == 4
    assert resposta.meta.tokens_entrada == 3 * 10 + 100
    assert json.loads(cliente.resultados[1].conteudo)["premio"] == "4500.00"


def test_aponta_valor_que_nao_veio_do_documento() -> None:
    cotacao = pedir("calcular_cotacao", **COTACAO | {"vigencia_meses": 24})

    assert _executar(
        AgenteFalso(pedir("ler_proposta"), cotacao, dizer("ok"))
    ).fora_do_documento == ["vigencia_meses"]
    # Sem ler o documento, nada na cotação foi confirmado por ele
    assert _executar(AgenteFalso(cotacao, dizer("ok"))).fora_do_documento == list(COTACAO)


def test_pendencias_chegam_ao_modelo() -> None:
    cliente = AgenteFalso(pedir("ler_proposta"), dizer("Qual o prazo?"), extracao=JSON_INCOMPLETO)

    resposta = _executar(cliente)

    assert "vigencia_meses" in json.loads(cliente.resultados[0].conteudo)["pendencias"]
    assert resposta.cotacao is None and resposta.texto == "Qual o prazo?"


@pytest.mark.parametrize(
    ("turno", "documento", "extracao", "trecho"),
    [
        (pedir("ler_proposta"), None, "{}", "Nenhum documento"),
        (pedir("ler_proposta"), "proposta", JSON_INVALIDO, "Não foi possível ler"),
        (pedir("calcular_cotacao", modalidade="x"), None, "{}", "vigencia_meses"),
        (pedir("calcular_cotacao", **COTACAO, desconto=10), None, "{}", "desconto"),
        (pedir("apagar_tudo"), None, "{}", "Ferramenta inexistente"),
    ],
)
def test_erro_de_ferramenta_volta_para_o_modelo(
    turno, documento: str | None, extracao: str, trecho: str
) -> None:
    cliente = AgenteFalso(turno, dizer("Não deu."), extracao=extracao)

    resposta = _executar(cliente, documento)

    assert cliente.resultados[0].erro and trecho in resposta.passos[0].erro
    assert resposta.cotacao is None and resposta.texto == "Não deu."


def test_modelo_em_laco_para_no_limite_e_nao_repete_a_extracao() -> None:
    cliente = AgenteFalso(pedir("ler_proposta"))

    resposta = _executar(cliente)

    assert "Não consegui concluir" in resposta.texto
    assert len(resposta.passos) == MAX_TURNOS - 1
    assert len(cliente.chamadas) == 1


def test_provedor_sem_suporte_avisa() -> None:
    with pytest.raises(LLMConfigError, match="não tem suporte"):
        executar_agente("oi", None, AnthropicClient(api_key="falsa"), TAXAS, "v1")


# --- API e tela


@pytest.fixture
def api() -> Iterator[TestClient]:
    app.dependency_overrides[obter_taxas] = lambda: TAXAS
    yield TestClient(app)
    app.dependency_overrides.clear()


def _usar(cliente: AgenteFalso) -> None:
    app.dependency_overrides[obter_cliente] = lambda: cliente


def test_rota_com_e_sem_documento(api: TestClient) -> None:
    cliente = AgenteFalso(dizer("olá"))
    _usar(cliente)

    sem = api.post("/agente", data={"pedido": "quanto fica?"})
    com = api.post(
        "/agente", data={"pedido": "quanto fica?"}, files={"arquivo": ("p.txt", b"proposta")}
    )

    assert (sem.status_code, com.status_code) == (200, 200)
    assert "Não há documento" in cliente.mensagens[0] and "Há um documento" in cliente.mensagens[1]


def test_rota_trata_falhas(api: TestClient) -> None:
    _usar(AgenteFalso(LLMError("chave secreta")))
    falha = api.post("/agente", data={"pedido": "quanto fica?"})
    assert falha.status_code == 502 and "secreta" not in falha.text

    _usar(AgenteFalso(LLMConfigError("chave secreta")))
    falha = api.post("/agente", data={"pedido": "quanto fica?"})
    assert falha.status_code == 503 and "secreta" not in falha.text

    assert api.post("/agente", data={"pedido": ""}).status_code == 422
    vazio = api.post("/agente", data={"pedido": "oi, tudo?"}, files={"arquivo": ("p.pdf", b" ")})
    assert vazio.status_code == 422


def test_tela_mostra_premio_passos_e_o_que_conferir(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _usar(
        AgenteFalso(
            pedir("ler_proposta"),
            pedir("calcular_cotacao", **COTACAO | {"vigencia_meses": 24}),
            dizer("O prêmio é R$ 9.000,00."),
        )
    )
    monkeypatch.setattr(cliente_api, "abrir_cliente", lambda: api)
    tela = AppTest.from_file(str(PAGINA), default_timeout=30).run()
    assert tela.button[0].disabled

    tela.selectbox[0].set_value("Quadro de cotação")
    tela.text_area[0].set_value("quanto fica com 24 meses?").run()
    tela.button[0].click().run()

    assert not tela.exception
    assert tela.metric[0].value == "R$ 9.000,00"
    assert "Prazo (meses)" in tela.warning[0].value
    assert "2 ferramentas" in tela.expander[0].label

    tela.text_area[0].set_value("outro pedido").run()
    assert not tela.metric  # a resposta anterior não fica ao lado do pedido novo
