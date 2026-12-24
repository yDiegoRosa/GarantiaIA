"""Cria o cliente do provedor configurado (``LLM_PROVIDER``)."""

from app.core.config import Settings
from app.llm.base import LLMClient, LLMConfigError
from app.llm.openai_client import OpenAIClient


def criar_cliente(config: Settings) -> LLMClient:
    """Instancia o cliente de acordo com a configuração."""
    if config.llm_provider == "openai":
        return OpenAIClient(
            api_key=config.openai_api_key,
            modelo=config.llm_model,
            temperatura=config.llm_temperature,
            timeout=config.llm_timeout_seconds,
        )
    raise LLMConfigError(
        f"Provedor {config.llm_provider!r} ainda não implementado (disponível: openai). "
        "Defina LLM_PROVIDER=openai no .env."
    )
