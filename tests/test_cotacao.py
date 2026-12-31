"""Regra de cotação ilustrativa e arquivo de taxas."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.pricing import ErroTaxas, carregar_taxas, cotar
from app.schemas import Modalidade, SolicitacaoCotacao

ARQUIVO_TAXAS = Path(__file__).resolve().parents[1] / "config" / "pricing.yaml"
TAXAS = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: Decimal("0.03"),
    Modalidade.JUDICIAL_TRIBUTARIO: Decimal("0.02"),
    Modalidade.JUDICIAL_CIVEL: Decimal("0.025"),
}
VALIDA = {"modalidade": "judicial_civel", "valor_garantia": "1000.00", "vigencia_meses": 12}


@pytest.mark.parametrize(
    ("modalidade", "valor", "meses", "premio"),
    [
        ("deposito_recursal_trabalhista", "150000.00", 12, "4500.00"),
        ("judicial_tributario", "150000.00", 24, "6000.00"),
        ("judicial_civel", "150000.00", 6, "1875.00"),
        ("judicial_civel", "1626031.72", 60, "203253.97"),  # 203253.965 arredonda para cima
        ("judicial_tributario", "100000.00", 1, "166.67"),
    ],
)
def test_premio_por_modalidade(modalidade: str, valor: str, meses: int, premio: str) -> None:
    solicitacao = SolicitacaoCotacao(
        modalidade=modalidade, valor_garantia=valor, vigencia_meses=meses
    )

    cotacao = cotar(solicitacao, TAXAS)

    assert cotacao.premio == Decimal(premio)
    assert cotacao.taxa_anual == TAXAS[Modalidade(modalidade)]
    assert "ilustrativa" in cotacao.aviso


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("valor_garantia", 0),
        ("valor_garantia", -10),
        ("valor_garantia", None),
        ("valor_garantia", "NaN"),
        ("vigencia_meses", 0),
        ("vigencia_meses", 121),
        ("vigencia_meses", None),
        ("modalidade", "garantia_contratual"),
        ("modalidade", None),
    ],
)
def test_solicitacao_rejeita_valores_invalidos(campo: str, valor: Any) -> None:
    with pytest.raises(ValidationError) as exc_info:
        SolicitacaoCotacao.model_validate({**VALIDA, campo: valor})

    assert [erro["loc"] for erro in exc_info.value.errors()] == [(campo,)]


def test_arquivo_do_projeto_tem_taxa_para_cada_modalidade() -> None:
    assert carregar_taxas(ARQUIVO_TAXAS) == TAXAS


@pytest.mark.parametrize(
    "conteudo",
    [
        "",
        "taxas_anuais: [",
        "taxas_anuais: {judicial_civel: 0.02}",
        "taxas_anuais: {modalidade_errada: 0.02}",
        "taxas_anuais: {deposito_recursal_trabalhista: 3, judicial_tributario: 0.02, "
        "judicial_civel: 0.02}",
    ],
)
def test_arquivo_de_taxas_invalido(tmp_path: Path, conteudo: str) -> None:
    arquivo = tmp_path / "pricing.yaml"
    arquivo.write_text(conteudo, encoding="utf-8")

    with pytest.raises(ErroTaxas):
        carregar_taxas(arquivo)
    with pytest.raises(ErroTaxas):
        carregar_taxas(tmp_path / "nao_existe.yaml")
