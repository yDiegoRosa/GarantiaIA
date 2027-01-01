"""Cliente Google Gemini (Interactions API), preparado para os limites do nível gratuito."""

import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import Any

from google import genai

# O SDK ainda não expõe estes erros num módulo público
from google.genai._interactions import APIError
from google.genai.types import HttpOptions, HttpRetryOptions

from app.llm.base import (
    ChamadaFerramenta,
    Conversa,
    Ferramenta,
    LLMClient,
    LLMConfigError,
    LLMError,
    RespostaLLM,
    ResultadoFerramenta,
    Turno,
)

logger = logging.getLogger(__name__)

MODELO_PADRAO = "gemini-3.5-flash-lite"

MAX_ESPERAS_LIMITE = 5
ESPERA_PADRAO_S = 60.0
# Os limites por minuto liberam em até 60 s; pedido de espera bem maior indica cota diária
ESPERA_MAXIMA_S = 120.0

# A API informa a espera em ``retryDelay`` ou apenas no texto da mensagem
_ESPERA_RE = re.compile(r"(?:retryDelay\W+|retry in )(\d+(?:\.\d+)?)s", re.IGNORECASE)


class GeminiClient(LLMClient):
    """Chama modelos Gemini pedindo a resposta em JSON.

    Não envia temperatura (os modelos atuais a ignoram) nem nível de raciocínio (o padrão do
    Flash-Lite já é o mínimo, e os valores aceitos variam entre modelos).
    """

    provedor = "gemini"

    def __init__(
        self,
        api_key: str = "",
        modelo: str = "",
        timeout: float = 60,
        max_esperas: int = MAX_ESPERAS_LIMITE,
        client: genai.Client | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        if client is None:
            if not api_key:
                raise LLMConfigError(
                    "GEMINI_API_KEY não definida. Crie uma em https://aistudio.google.com/apikey "
                    "e preencha no arquivo .env."
                )
            client = genai.Client(
                api_key=api_key,
                http_options=HttpOptions(
                    timeout=round(timeout * 1000),
                    # O SDK repete falhas do serviço; o 429 é tratado em ``completar``, porque o
                    # SDK ignora o tempo de espera informado pela API
                    retry_options=HttpRetryOptions(
                        attempts=3, http_status_codes=[408, 500, 502, 503, 504]
                    ),
                ),
            )
        self._client = client
        self._dormir = dormir
        self._max_esperas = max_esperas
        self.modelo = modelo or MODELO_PADRAO

    def completar(self, prompt: str, texto: str) -> RespostaLLM:
        interacao, latencia_ms = self.criar_interacao(
            system_instruction=prompt,
            input=texto,
            response_format={"type": "text", "mime_type": "application/json"},
        )
        return self.ler_resposta(interacao, latencia_ms)

    def iniciar_conversa(self, prompt: str, ferramentas: Sequence[Ferramenta]) -> Conversa:
        return ConversaGemini(self, prompt, ferramentas)

    def criar_interacao(self, **parametros: Any) -> tuple[Any, int]:
        """Chama a API, esperando o limite por minuto, e devolve a interação e a latência."""
        esperas = 0
        while True:
            inicio = time.perf_counter()
            try:
                interacao = self._client.interactions.create(
                    model=self.modelo, store=False, **parametros
                )
                break
            except APIError as exc:
                if exc.status_code != 429:
                    raise self._traduzir(exc) from exc
                espera = self._espera_do_limite(exc)
                if esperas >= self._max_esperas:
                    raise LLMError(f"Limite por minuto do Gemini atingido: {exc}") from exc
                esperas += 1
                logger.warning("Limite por minuto do Gemini atingido; aguardando %.0f s", espera)
                self._dormir(espera)
        latencia_ms = round((time.perf_counter() - inicio) * 1000)

        if interacao.status == "failed":
            raise LLMError(f"Gemini devolveu falha: {interacao.errors}")
        return interacao, latencia_ms

    def ler_resposta(self, interacao: Any, latencia_ms: int) -> RespostaLLM:
        uso = interacao.usage
        return RespostaLLM(
            texto=interacao.output_text or "",
            modelo=interacao.model or self.modelo,
            tokens_entrada=(uso.total_input_tokens or 0) if uso else 0,
            # O raciocínio vem à parte, mas conta como saída (como na OpenAI)
            tokens_saida=(uso.total_output_tokens or 0) + (uso.total_thought_tokens or 0)
            if uso
            else 0,
            latencia_ms=latencia_ms,
        )

    def _traduzir(self, exc: APIError) -> LLMError:
        # Chave inválida chega como 400, não 401
        if exc.status_code in (401, 403, 404) or "api key" in str(exc).lower():
            return LLMConfigError(f"Verifique a chave e o modelo {self.modelo!r}: {exc}")
        return LLMError(f"{type(exc).__name__}: {exc}")

    def _espera_do_limite(self, exc: APIError) -> float:
        """Segundos a aguardar. Levanta ``LLMConfigError`` se a cota diária acabou."""
        detalhes = f"{exc} {exc.body}"
        informada = _ESPERA_RE.search(detalhes)
        espera = float(informada.group(1)) + 1 if informada else ESPERA_PADRAO_S
        if "PerDay" in detalhes or espera > ESPERA_MAXIMA_S:
            raise LLMConfigError(
                f"Cota diária do Gemini esgotada para {self.modelo!r} (renova à meia-noite do "
                "Pacífico). Seus limites: https://aistudio.google.com/rate-limit"
            ) from exc
        return espera


class ConversaGemini(Conversa):
    """Conversa com ferramentas. O histórico fica aqui, não nos servidores do Google."""

    def __init__(
        self, cliente: GeminiClient, prompt: str, ferramentas: Sequence[Ferramenta]
    ) -> None:
        self._cliente = cliente
        self._prompt = prompt
        self._ferramentas = [
            {
                "type": "function",
                "name": f.nome,
                "description": f.descricao,
                "parameters": f.parametros,
            }
            for f in ferramentas
        ]
        self._historico: list[dict[str, Any]] = []

    def enviar(self, texto: str) -> Turno:
        return self._avancar([{"type": "user_input", "content": [{"type": "text", "text": texto}]}])

    def devolver(self, resultados: Sequence[ResultadoFerramenta]) -> Turno:
        return self._avancar(
            [
                {
                    "type": "function_result",
                    "call_id": r.chamada.id,
                    "name": r.chamada.nome,
                    "result": r.conteudo,
                    "is_error": r.erro,
                }
                for r in resultados
            ]
        )

    def _avancar(self, novos: list[dict[str, Any]]) -> Turno:
        self._historico += novos
        interacao, latencia_ms = self._cliente.criar_interacao(
            system_instruction=self._prompt, input=self._historico, tools=self._ferramentas
        )
        passos = interacao.steps or []
        # Os passos voltam inteiros: a assinatura do raciocínio é exigida no turno seguinte
        self._historico += [p.model_dump(mode="json", exclude_none=True) for p in passos]
        return Turno(
            resposta=self._cliente.ler_resposta(interacao, latencia_ms),
            chamadas=tuple(
                ChamadaFerramenta(id=p.id, nome=p.name, argumentos=p.arguments or {})
                for p in passos
                if p.type == "function_call"
            ),
        )
