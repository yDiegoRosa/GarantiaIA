"""Comparação justa: pares equivalentes são aceitos e pares diferentes, recusados."""

from datetime import date
from decimal import Decimal

import pytest

from app.evaluation.normalizadores import equivalentes


@pytest.mark.parametrize(
    ("campo", "a", "b"),
    [
        ("tomador_nome", "Conceição S/A", "CONCEICAO S.A."),
        ("tomador_nome", "Silva  & Filhos Ltda. - ME", "Silva e Filhos LTDA ME"),
        ("tomador_nome", "Sant'Ana Comércio, Ltda", "SantAna Comércio Ltda."),
        ("tomador_documento", "12.345.678/0001-95", "12345678000195"),
        ("tomador_documento", "12 345 678/0001-95", "12.345.678/0001-95"),
        ("numero_processo", "00012345620234047100", "0001234-56.2023.4.04.7100"),
        ("valor_garantia", "R$ 1.234.567,89", Decimal("1234567.89")),
        ("valor_garantia", "BRL 1 234 567,89", "1234567.89"),
        ("valor_garantia", "1234567,89 reais", 1234567.89),
        ("valor_garantia", "1,234,567.89", "1.234.567,89"),
        ("valor_garantia", "R$ 150.000", 150000),
        ("valor_garantia", "569242.1", Decimal("569242.10")),
        ("vigencia_inicio", "05/03/2026", date(2026, 3, 5)),
        ("vigencia_inicio", "05-03-2026", "2026-03-05"),
        ("vigencia_inicio", "05/mar/2026", "5 de março de 2026"),
        ("vigencia_inicio", "1º de janeiro de 2026", "01.01.2026"),
        ("vigencia_meses", 12, "12"),
        ("modalidade", "judicial_civel", "JUDICIAL_CIVEL"),
        ("tribunal", "TRT-1", "trt 1"),
        ("tribunal", None, None),
    ],
)
def test_pares_equivalentes(campo: str, a: object, b: object) -> None:
    assert equivalentes(campo, a, b)
    assert equivalentes(campo, b, a)


@pytest.mark.parametrize(
    ("campo", "a", "b"),
    [
        ("tomador_nome", "Tomador da Conceição S/A", "da Conceição S/A"),
        ("tomador_nome", "Rosa Ltda. - EPP", "da Rosa Ltda. - EPP"),
        ("tomador_nome", "Silva Ltda.", "Silva S.A."),
        ("tomador_documento", "12.345.678/0001-95", "12.345.678/0002-95"),
        ("tomador_documento", "não informado", "sem CNPJ"),
        ("numero_processo", "0001234-56.2023.4.04.7100", "0001234-56.2024.4.04.7100"),
        ("valor_garantia", "1.234,56", "1.234,57"),
        ("valor_garantia", "150.000", 150),
        ("valor_garantia", "a combinar", 150),
        ("valor_garantia", float("nan"), 150),
        ("vigencia_inicio", "05/03/2026", "2026-05-03"),
        ("vigencia_inicio", "31/02/2026", date(2026, 2, 28)),
        ("vigencia_inicio", "10 de xyz de 2026", date(2026, 1, 10)),
        ("vigencia_meses", 12, 24),
        ("modalidade", "judicial_civel", "judicial_tributario"),
        ("tribunal", "TRT-1", "TRT-10"),
        ("tribunal", None, "TRT-1"),
        ("vigencia_inicio", "2026-01-15", None),
        ("tomador_nome", "null", None),
    ],
)
def test_pares_diferentes(campo: str, a: object, b: object) -> None:
    assert not equivalentes(campo, a, b)
    assert not equivalentes(campo, b, a)
