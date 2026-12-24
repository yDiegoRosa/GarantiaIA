"""Clientes de LLM atrás de uma interface comum."""

from app.llm.base import LLMClient, LLMConfigError, LLMError, RespostaLLM
from app.llm.factory import criar_cliente
from app.llm.openai_client import OpenAIClient

__all__ = [
    "LLMClient",
    "LLMConfigError",
    "LLMError",
    "OpenAIClient",
    "RespostaLLM",
    "criar_cliente",
]
