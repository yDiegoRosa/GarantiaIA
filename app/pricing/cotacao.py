"""Cotação ilustrativa: ``premio = valor_garantia × taxa_anual × meses / 12``."""

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from app.schemas import Cotacao, Modalidade, SolicitacaoCotacao, TaxaAnual

CENTAVO = Decimal("0.01")


class ErroTaxas(Exception):
    """Arquivo de taxas ausente ou inválido."""


class _ArquivoTaxas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    taxas_anuais: dict[Modalidade, TaxaAnual]


def carregar_taxas(caminho: Path) -> dict[Modalidade, Decimal]:
    """Lê as taxas anuais e garante que toda modalidade tenha a sua."""
    try:
        conteudo = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        taxas = _ArquivoTaxas.model_validate(conteudo).taxas_anuais
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ErroTaxas(f"Não foi possível carregar as taxas de {caminho}: {exc}") from exc
    if faltando := [m.value for m in Modalidade if m not in taxas]:
        raise ErroTaxas(f"Modalidades sem taxa em {caminho}: {', '.join(faltando)}")
    return taxas


def cotar(solicitacao: SolicitacaoCotacao, taxas: dict[Modalidade, Decimal]) -> Cotacao:
    """Calcula o prêmio, arredondado para centavos."""
    taxa = taxas[solicitacao.modalidade]
    # Divide por último para não acumular erro de arredondamento
    premio = solicitacao.valor_garantia * taxa * solicitacao.vigencia_meses / 12
    return Cotacao(
        premio=premio.quantize(CENTAVO, rounding=ROUND_HALF_UP),
        taxa_anual=taxa,
        modalidade=solicitacao.modalidade,
        valor_garantia=solicitacao.valor_garantia,
        vigencia_meses=solicitacao.vigencia_meses,
    )
