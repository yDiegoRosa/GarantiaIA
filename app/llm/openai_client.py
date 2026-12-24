"""Cliente OpenAI (Responses API)."""

import time
from typing import Any

import openai

from app.llm.base import LLMClient, LLMConfigError, LLMError, RespostaLLM

MODELO_PADRAO = "gpt-6-luna"
# Extração de campos não precisa de raciocínio; sem ele a chamada é mais rápida e barata
ESFORCO_RACIOCINIO_PADRAO = "none"


class OpenAIClient(LLMClient):
    """Chama modelos da OpenAI pedindo a resposta em modo JSON."""

    provedor = "openai"

    def __init__(
        self,
        api_key: str = "",
        modelo: str = "",
        temperatura: float = 0.0,
        timeout: float = 60,
        esforco_raciocinio: str = ESFORCO_RACIOCINIO_PADRAO,
        client: openai.OpenAI | None = None,
    ) -> None:
        if client is None:
            if not api_key:
                raise LLMConfigError(
                    "OPENAI_API_KEY não definida. Preencha no arquivo .env ou no ambiente."
                )
            client = openai.OpenAI(api_key=api_key, timeout=timeout)
        self._client = client
        self.modelo = modelo or MODELO_PADRAO
        # Nem todo modelo aceita estes parâmetros; os recusados são removidos em ``completar``
        self._opcionais: dict[str, Any] = {
            "temperature": temperatura,
            "reasoning": {"effort": esforco_raciocinio},
        }

    def completar(self, prompt: str, texto: str) -> RespostaLLM:
        while True:
            parametros = dict(self._opcionais)
            inicio = time.perf_counter()
            try:
                resposta = self._client.responses.create(
                    model=self.modelo,
                    # A Responses API exige a palavra "JSON" em ``input``, não em ``instructions``
                    input=[
                        {"role": "developer", "content": prompt},
                        {"role": "user", "content": texto},
                    ],
                    text={"format": {"type": "json_object"}},
                    store=False,
                    **parametros,
                )
                break
            except openai.BadRequestError as exc:
                recusado = (exc.param or "").split(".")[0]
                if self._opcionais.pop(recusado, None) is None:
                    erro = LLMConfigError if exc.param == "model" else LLMError
                    raise erro(f"OpenAI recusou a requisição: {exc.message}") from exc
            except (
                openai.AuthenticationError,
                openai.PermissionDeniedError,
                openai.NotFoundError,
            ) as exc:
                raise LLMConfigError(
                    f"Verifique a chave e o modelo {self.modelo!r}: {exc.message}"
                ) from exc
            except openai.OpenAIError as exc:
                raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        latencia_ms = round((time.perf_counter() - inicio) * 1000)

        if resposta.error is not None:
            raise LLMError(f"OpenAI devolveu erro: {resposta.error.message}")
        uso = resposta.usage
        return RespostaLLM(
            texto=resposta.output_text,
            modelo=resposta.model or self.modelo,
            tokens_entrada=uso.input_tokens if uso else 0,
            tokens_saida=uso.output_tokens if uso else 0,
            latencia_ms=latencia_ms,
            parametros=parametros,
        )
