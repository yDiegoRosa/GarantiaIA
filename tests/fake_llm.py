"""LLM simulado: devolve respostas pré-definidas e registra o que recebeu."""

import json

from app.llm.base import (
    ChamadaFerramenta,
    Conversa,
    LLMClient,
    RespostaLLM,
    ResultadoFerramenta,
    Turno,
)

CAMPOS_VALIDOS = {
    "tomador_nome": "Empresa Exemplo Ltda.",
    "tomador_documento": "00.000.000/0001-00",
    "numero_processo": "0000000-74.2025.5.01.0000",
    "modalidade": "deposito_recursal_trabalhista",
    "valor_garantia": 150000.00,
    "vigencia_inicio": "2026-01-15",
    "vigencia_meses": 12,
    "tribunal": "TRT-1",
}
JSON_VALIDO = json.dumps(CAMPOS_VALIDOS)
JSON_INCOMPLETO = json.dumps({"tomador_nome": "Empresa Exemplo Ltda.", "valor_garantia": None})
JSON_INVALIDO = '{"tomador_nome": "Empresa Exemplo'


class ClienteFalso(LLMClient):
    """Consome ``respostas`` em ordem (a última se repete). Exceções na lista são levantadas."""

    provedor = "falso"
    modelo = "modelo-falso"

    def __init__(self, *respostas: str | Exception) -> None:
        self._respostas = list(respostas)
        self.chamadas: list[tuple[str, str]] = []

    def completar(self, prompt: str, texto: str) -> RespostaLLM:
        self.chamadas.append((prompt, texto))
        indice = min(len(self.chamadas), len(self._respostas)) - 1
        resposta = self._respostas[indice]
        if isinstance(resposta, Exception):
            raise resposta
        return RespostaLLM(
            texto=resposta,
            modelo=self.modelo,
            tokens_entrada=100,
            tokens_saida=20,
            latencia_ms=5,
        )


def _resposta(texto: str = "") -> RespostaLLM:
    return RespostaLLM(
        texto=texto, modelo="modelo-falso", tokens_entrada=10, tokens_saida=2, latencia_ms=1
    )


def pedir(nome: str, **argumentos: object) -> Turno:
    """Turno em que o modelo pede uma ferramenta."""
    return Turno(_resposta(), (ChamadaFerramenta(f"id-{nome}", nome, argumentos),))


def dizer(texto: str) -> Turno:
    """Turno final, só com texto."""
    return Turno(_resposta(texto))


class AgenteFalso(ClienteFalso, Conversa):
    """Segue um roteiro de turnos e registra o que as ferramentas devolveram."""

    def __init__(self, *turnos: Turno | Exception, extracao: str = JSON_VALIDO) -> None:
        super().__init__(extracao)
        self._turnos = list(turnos)
        self.mensagens: list[str] = []
        self.resultados: list[ResultadoFerramenta] = []

    def iniciar_conversa(self, prompt: str, ferramentas: object) -> Conversa:
        return self

    def enviar(self, texto: str) -> Turno:
        self.mensagens.append(texto)
        return self._proximo()

    def devolver(self, resultados: list[ResultadoFerramenta]) -> Turno:
        self.resultados += resultados
        return self._proximo()

    def _proximo(self) -> Turno:
        turno = self._turnos.pop(0) if len(self._turnos) > 1 else self._turnos[0]
        if isinstance(turno, Exception):
            raise turno
        return turno
