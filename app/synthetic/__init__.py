"""Geração de dados sintéticos (valores fictícios) para propostas."""

from app.synthetic.generator import (
    GeradorSintetico,
    cnj_valido,
    cnpj_valido,
    formatar_cnj,
    gerar_proposta,
)
from app.synthetic.verificacao import verificar_consistencia_texto

__all__ = [
    "GeradorSintetico",
    "cnj_valido",
    "cnpj_valido",
    "formatar_cnj",
    "gerar_proposta",
    "verificar_consistencia_texto",
]
