"""Testes dos schemas Pydantic da proposta."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas import Modalidade, Proposta

EXEMPLO_VALIDO: dict[str, Any] = {
    "tomador_nome": "Empresa Exemplo Ltda.",
    "tomador_documento": "00.000.000/0001-00",
    "numero_processo": "0000000-74.2025.5.01.0000",
    "modalidade": "deposito_recursal_trabalhista",
    "valor_garantia": 150000.00,
    "vigencia_inicio": "2026-01-15",
    "vigencia_meses": 12,
    "tribunal": "TRT-1",
}


def test_valida_exemplo_correto() -> None:
    proposta = Proposta.model_validate(EXEMPLO_VALIDO)

    assert proposta.tomador_nome == "Empresa Exemplo Ltda."
    assert proposta.tomador_documento == "00.000.000/0001-00"
    assert proposta.numero_processo == "0000000-74.2025.5.01.0000"
    assert proposta.modalidade is Modalidade.DEPOSITO_RECURSAL_TRABALHISTA
    assert proposta.valor_garantia == Decimal("150000.00")
    assert proposta.vigencia_inicio == date(2026, 1, 15)
    assert proposta.vigencia_meses == 12
    assert proposta.tribunal == "TRT-1"
    assert proposta.campos_pendentes() == []


def test_valida_a_partir_de_json() -> None:
    json_llm = (
        '{"tomador_nome": "Empresa Exemplo Ltda.", "modalidade": "judicial_civel", '
        '"valor_garantia": 98765.43, "vigencia_meses": 24}'
    )
    proposta = Proposta.model_validate_json(json_llm)

    assert proposta.modalidade is Modalidade.JUDICIAL_CIVEL
    assert proposta.valor_garantia == Decimal("98765.43")


def test_aceita_todos_os_campos_nulos() -> None:
    campos_nulos = dict.fromkeys(EXEMPLO_VALIDO)
    proposta = Proposta.model_validate(campos_nulos)

    assert proposta.campos_pendentes() == list(EXEMPLO_VALIDO)
    assert Proposta().campos_pendentes() == list(EXEMPLO_VALIDO)


def test_strings_vazias_viram_null() -> None:
    proposta = Proposta.model_validate({**EXEMPLO_VALIDO, "tribunal": "  ", "tomador_nome": ""})

    assert proposta.tribunal is None
    assert proposta.tomador_nome is None
    assert proposta.campos_pendentes() == ["tomador_nome", "tribunal"]


def test_normaliza_formatos_alternativos() -> None:
    proposta = Proposta.model_validate(
        {
            "tomador_documento": "00000000000100",
            "numero_processo": "00000007420255010000",
            "modalidade": "Judicial Tributário",
            "valor_garantia": "2500.5",
            "tribunal": "tjsp",
        }
    )

    assert proposta.tomador_documento == "00.000.000/0001-00"
    assert proposta.numero_processo == "0000000-74.2025.5.01.0000"
    assert proposta.modalidade is Modalidade.JUDICIAL_TRIBUTARIO
    assert str(proposta.valor_garantia) == "2500.50"
    assert proposta.tribunal == "TJSP"


@pytest.mark.parametrize(
    ("campo", "valor_invalido"),
    [
        ("tomador_documento", "12.345.678/0001"),
        ("tomador_documento", "12-345-678-0001-90"),
        ("numero_processo", "123456-00.2025.5.01.0000"),
        ("numero_processo", "processo 42"),
        ("numero_processo", "0000000-74.2020.5.01.0000"),  # ano trocado: o dígito não confere
        ("modalidade", "garantia_contratual"),
        ("valor_garantia", -1000),
        ("valor_garantia", 0),
        ("valor_garantia", "cento e cinquenta mil"),
        ("valor_garantia", 100.123),
        ("valor_garantia", True),
        ("vigencia_inicio", "15/01/2026"),
        ("vigencia_inicio", "2026-02-30"),
        ("vigencia_meses", 0),
        ("vigencia_meses", 121),
        ("vigencia_meses", 12.5),
    ],
)
def test_rejeita_valores_invalidos(campo: str, valor_invalido: Any) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Proposta.model_validate({**EXEMPLO_VALIDO, campo: valor_invalido})

    erros = exc_info.value.errors()
    assert len(erros) == 1
    assert erros[0]["loc"] == (campo,)


def test_rejeita_campos_extras() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Proposta.model_validate({**EXEMPLO_VALIDO, "segurado": "Fulano"})

    assert exc_info.value.errors()[0]["type"] == "extra_forbidden"
