"""Agente com ferramentas: o modelo escolhe o que chamar; o código executa e valida."""

import json
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from app.extraction.pipeline import extrair_proposta, resumir_erros
from app.extraction.prompts import carregar_prompt
from app.llm.base import ChamadaFerramenta, Ferramenta, LLMClient, RespostaLLM, ResultadoFerramenta
from app.llm.uso import somar_uso
from app.pricing import cotar
from app.schemas import (
    Cotacao,
    MetaExecucao,
    Modalidade,
    PassoAgente,
    Proposta,
    RespostaAgente,
    SolicitacaoCotacao,
)

PROMPT_AGENTE = "agente_v1"
MAX_TURNOS = 6
CAMPOS_COTACAO = ("modalidade", "valor_garantia", "vigencia_meses")

FERRAMENTAS = (
    Ferramenta(
        nome="ler_proposta",
        descricao="Lê o documento anexado e devolve os campos da proposta e as pendências.",
        parametros={"type": "object", "properties": {}},
    ),
    Ferramenta(
        nome="calcular_cotacao",
        descricao="Calcula o prêmio ilustrativo de um Seguro Garantia Judicial.",
        parametros={
            "type": "object",
            "properties": {
                "modalidade": {"type": "string", "enum": [m.value for m in Modalidade]},
                "valor_garantia": {"type": "number", "description": "Valor da garantia em reais."},
                "vigencia_meses": {"type": "integer", "description": "Prazo em meses (1 a 120)."},
            },
            "required": list(CAMPOS_COTACAO),
        },
    ),
)


class _ErroFerramenta(Exception):
    """Falha devolvida ao modelo, para ele explicar ou corrigir."""


class _Execucao:
    """Estado de um pedido: o documento, o que já foi lido e a última cotação."""

    def __init__(
        self,
        documento: str | None,
        cliente: LLMClient,
        taxas: dict[Modalidade, Decimal],
        prompt_extracao: str,
    ) -> None:
        self._documento = documento
        self._cliente = cliente
        self._taxas = taxas
        self._prompt_extracao = prompt_extracao
        self.campos: Proposta | None = None
        self.cotacao: Cotacao | None = None
        self.meta_extracao: MetaExecucao | None = None
        self.passos: list[PassoAgente] = []

    def executar(self, chamada: ChamadaFerramenta) -> ResultadoFerramenta:
        try:
            if chamada.nome == "ler_proposta":
                resultado = self._ler_proposta()
            elif chamada.nome == "calcular_cotacao":
                resultado = self._calcular_cotacao(chamada.argumentos)
            else:
                raise _ErroFerramenta(f"Ferramenta inexistente: {chamada.nome}")
        except _ErroFerramenta as exc:
            self._registrar(chamada, erro=str(exc))
            return ResultadoFerramenta(chamada, json.dumps({"erro": str(exc)}), erro=True)
        self._registrar(chamada, resultado=resultado)
        return ResultadoFerramenta(chamada, json.dumps(resultado, ensure_ascii=False))

    def _registrar(self, chamada: ChamadaFerramenta, **saida: Any) -> None:
        self.passos.append(
            PassoAgente(ferramenta=chamada.nome, argumentos=chamada.argumentos, **saida)
        )

    def _ler_proposta(self) -> dict[str, Any]:
        if self._documento is None:
            raise _ErroFerramenta("Nenhum documento foi anexado.")
        # O modelo pode pedir de novo; o documento é o mesmo, então não gasta outra extração
        if self.campos is None:
            extracao = extrair_proposta(self._documento, self._cliente, self._prompt_extracao)
            self.meta_extracao = extracao.meta
            if extracao.campos is None:
                raise _ErroFerramenta("Não foi possível ler os dados do documento.")
            self.campos = extracao.campos
        return {
            "campos": self.campos.model_dump(mode="json"),
            "pendencias": self.campos.campos_pendentes(),
        }

    def _calcular_cotacao(self, argumentos: dict[str, Any]) -> dict[str, Any]:
        try:
            solicitacao = SolicitacaoCotacao.model_validate(argumentos)
        except ValidationError as exc:
            raise _ErroFerramenta(resumir_erros(exc)) from exc
        self.cotacao = cotar(solicitacao, self._taxas)
        return self.cotacao.model_dump(mode="json")

    def fora_do_documento(self) -> list[str]:
        """Campos da cotação que não vieram do documento: o usuário precisa conferi-los."""
        if self.cotacao is None:
            return []
        return [
            campo
            for campo in CAMPOS_COTACAO
            if self.campos is None or getattr(self.campos, campo) != getattr(self.cotacao, campo)
        ]


def executar_agente(
    pedido: str,
    documento: str | None,
    cliente: LLMClient,
    taxas: dict[Modalidade, Decimal],
    prompt_extracao: str,
) -> RespostaAgente:
    """Atende um pedido em linguagem natural.

    Levanta ``LLMError`` se o provedor falhar. Erros das ferramentas voltam para o modelo.
    """
    execucao = _Execucao(documento, cliente, taxas, prompt_extracao)
    conversa = cliente.iniciar_conversa(carregar_prompt(PROMPT_AGENTE), FERRAMENTAS)
    anexo = "Há um documento anexado." if documento is not None else "Não há documento anexado."

    turno = conversa.enviar(f"{pedido}\n\n({anexo})")
    respostas = [turno.resposta]
    while turno.chamadas and len(respostas) < MAX_TURNOS:
        turno = conversa.devolver([execucao.executar(chamada) for chamada in turno.chamadas])
        respostas.append(turno.resposta)

    texto = turno.resposta.texto.strip()
    if turno.chamadas or not texto:
        texto = "Não consegui concluir o pedido. Tente reformular ou use a página da proposta."
    return RespostaAgente(
        texto=texto,
        passos=execucao.passos,
        campos=execucao.campos,
        cotacao=execucao.cotacao,
        fora_do_documento=execucao.fora_do_documento(),
        meta=_somar_meta(cliente, respostas, execucao.meta_extracao),
    )


def _somar_meta(
    cliente: LLMClient, respostas: list[RespostaLLM], extracao: MetaExecucao | None
) -> MetaExecucao:
    """Soma os turnos do agente e a extração."""
    meta = somar_uso(cliente, respostas, PROMPT_AGENTE)
    if extracao is None:
        return meta
    somados = ("latencia_ms", "tokens_entrada", "tokens_saida", "tentativas")
    return meta.model_copy(update={c: getattr(meta, c) + getattr(extracao, c) for c in somados})
