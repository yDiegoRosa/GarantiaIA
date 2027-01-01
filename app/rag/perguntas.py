"""Responde perguntas só com os trechos encontrados, e confere cada citação no original."""

import logging
import re
from collections.abc import Sequence

from pydantic import BaseModel, ValidationError

from app.extraction.pipeline import sem_cerca
from app.extraction.prompts import carregar_prompt
from app.llm.base import LLMClient, LLMError, RespostaLLM
from app.llm.uso import somar_uso
from app.rag.documentos import FONTES, Trecho
from app.rag.indice import Indice, Vetorizador
from app.schemas import Citacao, RespostaPergunta

logger = logging.getLogger(__name__)

PROMPT_PERGUNTAS = "perguntas_v1"
MAX_TENTATIVAS = 2
# Uma citação de uma ou duas palavras estaria em quase qualquer trecho
MINIMO_CITACAO = 15
NAO_ENCONTRADO = "Não encontrei a resposta nos documentos consultados."


class _CitacaoModelo(BaseModel):
    trecho: int
    texto: str


class _RespostaModelo(BaseModel):
    encontrou: bool
    resposta: str
    citacoes: list[_CitacaoModelo]


def _normalizar(texto: str) -> str:
    """Ignora só o que muda sem alterar as palavras: espaços, maiúsculas, aspas e travessões."""
    texto = re.sub(r"[“”\"'‘’]", "", texto)
    texto = re.sub(r"\s*[–—-]\s*", "-", texto)
    return re.sub(r"\s+", " ", texto).strip(" .;,").casefold()


def conferir_citacao(citacao: _CitacaoModelo, trechos: Sequence[Trecho]) -> Trecho | None:
    """O trecho que contém a citação ao pé da letra, ou ``None`` se nenhum contém."""
    procurada = _normalizar(citacao.texto)
    if len(procurada) < MINIMO_CITACAO:
        return None
    # O modelo às vezes troca o número: vale o trecho em que o texto de fato está
    indicado = trechos[citacao.trecho - 1 : citacao.trecho] if citacao.trecho > 0 else []
    for trecho in [*indicado, *trechos]:
        if procurada in _normalizar(trecho.texto):
            return trecho
    return None


def _montar_mensagem(pergunta: str, trechos: Sequence[Trecho]) -> str:
    partes = [
        f"[{numero}] {FONTES[t.fonte].titulo}, {t.local}\n{t.texto}"
        for numero, t in enumerate(trechos, start=1)
    ]
    return "\n\n".join(["Trechos:", *partes, f"Pergunta: {pergunta}"])


def responder(
    pergunta: str, indice: Indice, vetorizador: Vetorizador, cliente: LLMClient
) -> RespostaPergunta:
    """Busca os trechos, pede a resposta e só a devolve se houver citação conferida.

    Levanta ``LLMError`` se o provedor falhar ou não devolver o formato pedido.
    """
    trechos = indice.buscar(vetorizador.vetorizar([pergunta], "QUESTION_ANSWERING")[0])
    prompt, mensagem = carregar_prompt(PROMPT_PERGUNTAS), _montar_mensagem(pergunta, trechos)

    respostas: list[RespostaLLM] = []
    lida: _RespostaModelo | None = None
    citacoes: list[Citacao] = []
    while len(respostas) < MAX_TENTATIVAS:
        respostas.append(cliente.completar(prompt, mensagem))
        try:
            lida = _RespostaModelo.model_validate_json(sem_cerca(respostas[-1].texto))
        except ValidationError as exc:
            logger.warning("Resposta fora do formato: %s", exc)
            continue
        if not lida.encontrou:
            break
        conferidas = [(c, conferir_citacao(c, trechos)) for c in lida.citacoes]
        citacoes = [_citar(c.texto, trecho) for c, trecho in conferidas if trecho]
        if len(citacoes) < len(conferidas):
            logger.warning("%d citações fora do original", len(conferidas) - len(citacoes))
        if citacoes:
            break
    if lida is None:
        raise LLMError("O modelo não devolveu uma resposta no formato pedido")

    encontrou = bool(lida.encontrou and citacoes and lida.resposta.strip())
    return RespostaPergunta(
        encontrou=encontrou,
        resposta=lida.resposta.strip() if encontrou else NAO_ENCONTRADO,
        citacoes=citacoes if encontrou else [],
        trechos_consultados=[t.id for t in trechos],
        meta=somar_uso(cliente, respostas, PROMPT_PERGUNTAS),
    )


def _citar(texto: str, trecho: Trecho) -> Citacao:
    fonte = FONTES[trecho.fonte]
    return Citacao(
        trecho=trecho.id,
        documento=fonte.titulo,
        local=trecho.local,
        url=fonte.url,
        texto=texto.strip(),
    )
