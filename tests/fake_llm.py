"""LLM simulado: devolve respostas pré-definidas e registra o que recebeu."""

import json

from app.llm.base import LLMClient, RespostaLLM

CAMPOS_VALIDOS = {
    "tomador_nome": "Empresa Exemplo Ltda.",
    "tomador_documento": "00.000.000/0001-00",
    "numero_processo": "0000000-00.2025.5.01.0000",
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
