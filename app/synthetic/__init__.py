"""Geração de dados sintéticos (valores fictícios) para propostas."""

from app.synthetic.generator import (
    GeradorSintetico,
    cnj_valido,
    cnpj_valido,
    formatar_cnj,
    gerar_proposta,
)

__all__ = ["GeradorSintetico", "cnj_valido", "cnpj_valido", "formatar_cnj", "gerar_proposta"]
