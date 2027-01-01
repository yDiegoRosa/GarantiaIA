"""Soma do uso de várias chamadas ao LLM."""

from collections.abc import Sequence

from app.llm.base import LLMClient, RespostaLLM
from app.schemas import MetaExecucao


def somar_uso(
    cliente: LLMClient, respostas: Sequence[RespostaLLM], prompt_versao: str
) -> MetaExecucao:
    """Tokens e latência de todas as chamadas, pois todas consomem cota."""
    ultima = respostas[-1] if respostas else None
    return MetaExecucao(
        provedor=cliente.provedor,
        modelo=ultima.modelo if ultima else cliente.modelo,
        prompt_versao=prompt_versao,
        latencia_ms=sum(r.latencia_ms for r in respostas),
        tokens_entrada=sum(r.tokens_entrada for r in respostas),
        tokens_saida=sum(r.tokens_saida for r in respostas),
        tentativas=len(respostas),
        parametros=ultima.parametros if ultima else {},
    )
