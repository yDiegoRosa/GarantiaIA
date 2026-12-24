"""Pipeline de extração com LLM simulado: válido, inválido e incompleto."""

import pytest

from app.extraction.pipeline import extrair_proposta
from app.extraction.prompts import carregar_prompt
from app.llm.base import LLMConfigError, LLMError
from app.schemas import Proposta
from tests.fake_llm import JSON_INCOMPLETO, JSON_INVALIDO, JSON_VALIDO, ClienteFalso


def test_json_valido() -> None:
    cliente = ClienteFalso(JSON_VALIDO)

    resultado = extrair_proposta("texto do documento", cliente, "v1")

    assert resultado.erro is None
    assert resultado.campos.tomador_nome == "Empresa Exemplo Ltda."
    assert resultado.pendencias == []
    assert cliente.chamadas == [(carregar_prompt("v1"), "texto do documento")]
    assert resultado.meta.model_dump() == {
        "provedor": "falso",
        "modelo": "modelo-falso",
        "prompt_versao": "v1",
        "latencia_ms": 5,
        "tokens_entrada": 100,
        "tokens_saida": 20,
        "tentativas": 1,
        "parametros": {},
    }


def test_json_incompleto_gera_pendencias() -> None:
    resultado = extrair_proposta("texto", ClienteFalso(JSON_INCOMPLETO), "v1")

    assert resultado.erro is None
    assert resultado.pendencias == [c for c in Proposta.model_fields if c != "tomador_nome"]
    assert resultado.meta.tentativas == 1


def test_json_invalido_e_repetido_ate_acertar() -> None:
    cliente = ClienteFalso(JSON_INVALIDO, JSON_VALIDO)

    resultado = extrair_proposta("texto", cliente, "v1")

    assert resultado.erro is None
    assert resultado.meta.tentativas == 2
    # tokens e latência somam as duas chamadas, pois ambas custam
    assert (resultado.meta.tokens_entrada, resultado.meta.latencia_ms) == (200, 10)
    assert resultado.respostas_brutas == [JSON_INVALIDO, JSON_VALIDO]


@pytest.mark.parametrize(
    "resposta",
    [
        JSON_INVALIDO,
        "",
        "Desculpe, não consigo ajudar.",
        "[1, 2]",
        "null",
        '{"segurado": "campo fora do schema"}',
        '{"vigencia_meses": 0}',
        '{"tomador_documento": "123"}',
    ],
)
def test_resposta_sempre_invalida_vira_erro_tratado(resposta: str) -> None:
    cliente = ClienteFalso(resposta)

    resultado = extrair_proposta("texto", cliente, "v1")

    assert resultado.campos is None
    assert resultado.tipo_erro == "resposta_invalida"
    assert "3 tentativa(s)" in resultado.erro
    assert resultado.pendencias == list(Proposta.model_fields)
    assert len(cliente.chamadas) == 3


@pytest.mark.parametrize("cerca", ["```json\n{}\n```", "```\n{}\n```", "```JSON {} ```"])
def test_aceita_json_em_cerca_de_codigo(cerca: str) -> None:
    resultado = extrair_proposta("texto", ClienteFalso(cerca.format(JSON_VALIDO)), "v1")

    assert resultado.erro is None
    assert resultado.meta.tentativas == 1


def test_falha_de_chamada_vira_erro_sem_repetir() -> None:
    cliente = ClienteFalso(LLMError("tempo esgotado"))

    resultado = extrair_proposta("texto", cliente, "v1")

    assert resultado.tipo_erro == "falha_llm"
    assert "tempo esgotado" in resultado.erro
    assert resultado.meta.tentativas == 0
    assert len(cliente.chamadas) == 1


def test_erro_de_configuracao_e_propagado() -> None:
    with pytest.raises(LLMConfigError):
        extrair_proposta("texto", ClienteFalso(LLMConfigError("chave errada")), "v1")
