"""Métricas conferidas com números calculados à mão."""

import math

import pandas as pd
import pytest

from app.evaluation.metricas import (
    Preco,
    Rodada,
    acerto_por_campo,
    calcular_metricas,
    listar_erros,
)
from app.schemas import Proposta
from tests.fake_llm import CAMPOS_VALIDOS

COMPLETA = Proposta.model_validate(CAMPOS_VALIDOS)
SEM_DATA_E_PRAZO = COMPLETA.model_copy(update={"vigencia_inicio": None, "vigencia_meses": None})
GABARITOS = {"a": COMPLETA, "b": SEM_DATA_E_PRAZO, "c": COMPLETA, "d": COMPLETA}


def _resultado(
    documento: str, campos: Proposta | None, latencia: int, tentativas: int = 1, tipo_erro=None
) -> dict:
    return {
        "id": documento,
        "campos": campos.model_dump(mode="json") if campos else None,
        "tipo_erro": tipo_erro,
        "meta": {
            "latencia_ms": latencia,
            "tentativas": tentativas,
            "tokens_entrada": 1000 * tentativas,
            "tokens_saida": 100 * tentativas,
        },
    }


@pytest.fixture
def rodada() -> Rodada:
    inventou_a_data = SEM_DATA_E_PRAZO.model_copy(
        update={"vigencia_inicio": COMPLETA.vigencia_inicio}
    )
    return Rodada(
        "modelo-x",
        "v1",
        [
            _resultado("a", COMPLETA, 1000),
            _resultado("b", inventou_a_data, 2000),
            _resultado("c", None, 9000, tentativas=3, tipo_erro="resposta_invalida"),
            _resultado("d", None, 0, tentativas=0, tipo_erro="falha_llm"),
        ],
        Preco(entrada=1.0, saida=10.0),
    )


def test_calcula_cada_metrica(rodada: Rodada) -> None:
    tabela = calcular_metricas([rodada], GABARITOS)

    assert isinstance(tabela, pd.DataFrame)
    linha = tabela.iloc[0]
    assert (linha.modelo, linha.prompt) == ("modelo-x", "v1")
    # "d" falhou na chamada: aparece à parte e não conta contra o modelo
    assert (linha.documentos, linha.falhas_chamada) == (3, 1)
    assert linha.acerto_campo == pytest.approx((8 + 7 + 0) / 24)
    assert linha.acerto_documento == pytest.approx(1 / 3)
    assert linha.json_valido == pytest.approx(2 / 5)  # 1 + 1 + 3 respostas, 2 válidas
    assert linha.alucinacao == pytest.approx(1 / 2)  # "b" tem dois campos null, um preenchido
    assert linha.latencia_p50_ms == 2000
    assert linha.latencia_p95_ms == pytest.approx(8300)
    # 5 respostas de US$ 0,002 (1000 x 1 + 100 x 10 por milhão), divididas por 3 documentos
    assert linha.custo_usd == pytest.approx(5 * 0.002 / 3)


def test_acerto_por_campo_e_lista_de_erros(rodada: Rodada) -> None:
    por_campo = acerto_por_campo([rodada], GABARITOS).iloc[0]
    assert por_campo.tomador_nome == pytest.approx(2 / 3)
    assert por_campo.vigencia_inicio == pytest.approx(1 / 3)

    erros = listar_erros([rodada], GABARITOS)
    assert len(erros) == 1 + 8
    assert erros.iloc[0].to_dict() == {
        "modelo": "modelo-x",
        "prompt": "v1",
        "documento": "b",
        "campo": "vigencia_inicio",
        "gabarito": None,
        "extraido": "2026-01-15",
    }
    assert set(erros.iloc[1:].extraido) == {"(resposta inválida)"}


def test_o_que_nao_pode_ser_medido_vira_nan() -> None:
    sem_nulos = Rodada("x", "v1", [_resultado("a", COMPLETA, 10)])
    so_falhas = Rodada("y", "v1", [_resultado("d", None, 0, 0, "falha_llm")])

    tabela = calcular_metricas([sem_nulos, so_falhas], GABARITOS)

    assert math.isnan(tabela.alucinacao[0]) and math.isnan(tabela.custo_usd[0])
    assert tabela.documentos[1] == 0 and math.isnan(tabela.acerto_campo[1])


def test_diferenca_de_escrita_nao_e_erro() -> None:
    resultado = _resultado("a", COMPLETA, 10)
    resultado["campos"] |= {"tomador_nome": "EMPRESA EXEMPLO LTDA", "valor_garantia": "150000.0"}

    assert calcular_metricas([Rodada("x", "v1", [resultado])], GABARITOS).acerto_campo[0] == 1.0
