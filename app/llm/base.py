"""Interface comum dos clientes de LLM.

Cada provedor implementa ``LLMClient.completar``: recebe o prompt (instruções) e o texto
do documento e devolve a resposta com as métricas de uso. O restante do sistema não
conhece detalhes de nenhum SDK.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RespostaLLM:
    """Resposta de uma chamada ao LLM e suas métricas."""

    texto: str
    modelo: str
    tokens_entrada: int
    tokens_saida: int
    latencia_ms: int
    # Parâmetros de geração efetivamente enviados (para reproduzir o resultado)
    parametros: dict[str, Any] = field(default_factory=dict)


class LLMError(Exception):
    """Falha numa chamada ao provedor (rede, limite de uso, erro do serviço)."""


class LLMConfigError(LLMError):
    """Erro que atinge todas as chamadas (chave, modelo, cota diária): repetir não resolve."""


class LLMClient(ABC):
    """Contrato que todo provedor de LLM precisa cumprir."""

    provedor: str
    modelo: str

    @abstractmethod
    def completar(self, prompt: str, texto: str) -> RespostaLLM:
        """Envia ``prompt`` e ``texto`` ao modelo. Levanta ``LLMError`` se a chamada falhar."""
