"""Interface comum dos clientes de LLM.

Cada provedor implementa ``LLMClient.completar``: recebe o prompt (instruções) e o texto
do documento e devolve a resposta com as métricas de uso. O restante do sistema não
conhece detalhes de nenhum SDK.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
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


@dataclass(frozen=True)
class Ferramenta:
    """Função que o modelo pode pedir para executar. ``parametros`` é um JSON Schema."""

    nome: str
    descricao: str
    parametros: dict[str, Any]


@dataclass(frozen=True)
class ChamadaFerramenta:
    """Pedido do modelo para executar uma ferramenta."""

    id: str
    nome: str
    argumentos: dict[str, Any]


@dataclass(frozen=True)
class ResultadoFerramenta:
    """O que a ferramenta devolveu, em JSON."""

    chamada: ChamadaFerramenta
    conteudo: str
    erro: bool = False


@dataclass(frozen=True)
class Turno:
    """Uma resposta do modelo numa conversa. Sem ``chamadas``, ele terminou."""

    resposta: RespostaLLM
    chamadas: tuple[ChamadaFerramenta, ...] = ()


class Conversa(ABC):
    """Conversa com ferramentas. Guarda o histórico no formato do provedor."""

    @abstractmethod
    def enviar(self, texto: str) -> Turno:
        """Envia uma mensagem do usuário."""

    @abstractmethod
    def devolver(self, resultados: Sequence[ResultadoFerramenta]) -> Turno:
        """Devolve os resultados de todas as chamadas do turno anterior."""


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

    def iniciar_conversa(self, prompt: str, ferramentas: Sequence[Ferramenta]) -> Conversa:
        """Abre uma conversa com ferramentas, nos provedores que têm suporte a isso aqui."""
        raise LLMConfigError(f"O agente não tem suporte ao provedor {self.provedor!r}; use gemini.")
