"""Cliente Anthropic (Messages API)."""

import logging
import time
from typing import Any

import anthropic

from app.llm.base import LLMClient, LLMConfigError, LLMError, RespostaLLM

logger = logging.getLogger(__name__)

MODELO_PADRAO = "claude-haiku-5-5"
# O raciocínio conta neste limite; a resposta em si tem menos de 300 tokens
MAX_TOKENS = 8000


class AnthropicClient(LLMClient):
    """Chama modelos Claude. O formato JSON é pedido no próprio prompt.

    Não envia temperatura, que os modelos atuais recusam. O raciocínio é controlado pelo
    esforço: extração de campos não precisa de mais que ``low``.
    """

    provedor = "anthropic"

    def __init__(
        self,
        api_key: str = "",
        modelo: str = "",
        timeout: float = 60,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        if client is None:
            if not api_key:
                raise LLMConfigError(
                    "ANTHROPIC_API_KEY não definida. Preencha no arquivo .env ou no ambiente."
                )
            client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        self._client = client
        self.modelo = modelo or MODELO_PADRAO

    def completar(self, prompt: str, texto: str) -> RespostaLLM:
        parametros: dict[str, Any] = {"output_config": {"effort": "low"}}
        inicio = time.perf_counter()
        try:
            resposta = self._client.messages.create(
                model=self.modelo,
                max_tokens=MAX_TOKENS,
                system=prompt,
                messages=[{"role": "user", "content": texto}],
                **parametros,
            )
        except (
            anthropic.BadRequestError,  # parâmetro que o modelo não aceita ou conta sem crédito
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            anthropic.NotFoundError,
        ) as exc:
            raise LLMConfigError(
                f"Verifique a chave, os créditos e o modelo {self.modelo!r}: {exc.message}"
            ) from exc
        except anthropic.AnthropicError as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        latencia_ms = round((time.perf_counter() - inicio) * 1000)

        if resposta.stop_reason == "refusal":
            # Sem texto, o documento sai como resposta inválida
            logger.warning("O modelo %s recusou o documento", self.modelo)
        return RespostaLLM(
            texto="".join(bloco.text for bloco in resposta.content if bloco.type == "text"),
            modelo=resposta.model,
            tokens_entrada=resposta.usage.input_tokens,
            tokens_saida=resposta.usage.output_tokens,
            latencia_ms=latencia_ms,
            parametros=parametros,
        )
