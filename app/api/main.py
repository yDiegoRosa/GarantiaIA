"""API do GarantiaIA: extração de propostas, cotação ilustrativa, agente e perguntas.

Rodar com ``uvicorn app.api.main:app --reload``; documentação em ``/docs``.
"""

import logging
from decimal import Decimal
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.agent import executar_agente
from app.api.limite import LimiteDiario
from app.core.config import get_settings
from app.extraction.documento import ErroLeitura, FormatoNaoSuportado, ler_documento
from app.extraction.pdf import Leitura
from app.extraction.pipeline import extrair_proposta
from app.llm import LLMClient, LLMConfigError, LLMError, criar_cliente
from app.pricing import carregar_taxas, cotar
from app.rag.indice import Indice, Vetorizador
from app.rag.perguntas import responder
from app.schemas import (
    Cotacao,
    Modalidade,
    RespostaAgente,
    RespostaExtracao,
    RespostaPergunta,
    SolicitacaoCotacao,
    SolicitacaoPergunta,
)

logger = logging.getLogger(__name__)

# Uma proposta tem 1 a 2 mil caracteres; o teto evita gastar a cota do LLM com outros arquivos
MAX_CARACTERES = 50_000


@lru_cache
def obter_cliente() -> LLMClient:
    # Numa requisição HTTP não faz sentido segurar o usuário por minutos à espera do limite
    return criar_cliente(get_settings(), esperar_limite=False)


@lru_cache
def obter_indice() -> Indice:
    return Indice.carregar()


@lru_cache
def obter_vetorizador() -> Vetorizador:
    return Vetorizador(get_settings().gemini_api_key)


@lru_cache
def obter_limite() -> LimiteDiario:
    return LimiteDiario(get_settings().limite_usos_dia)


@lru_cache
def obter_taxas() -> dict[Modalidade, Decimal]:
    return carregar_taxas(get_settings().pricing_config_path)


app = FastAPI(
    title="GarantiaIA",
    version="0.1.0",
    description=(
        "Extração de dados de propostas de Seguro Garantia Judicial e cotação **ilustrativa**. "
        "Projeto de estudo: envie apenas documentos sintéticos."
    ),
)


@app.exception_handler(LLMConfigError)
def tratar_llm_indisponivel(_: Request, exc: LLMConfigError) -> JSONResponse:
    # O detalhe pode citar chave e conta: fica no log, não na resposta
    logger.error("Provedor de LLM indisponível: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Serviço de IA indisponível: chave, modelo ou cota do provedor de LLM. "
            "O log do servidor tem a causa."
        },
    )


@app.exception_handler(RequestValidationError)
def tratar_dados_invalidos(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Não repete o valor recebido: NaN e infinito não são JSON válido e causariam erro 500
    erros = [{chave: erro[chave] for chave in ("loc", "msg", "type")} for erro in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": erros}
    )


def _erro(descricao: str) -> dict:
    esquema = {"type": "object", "properties": {"detail": {"type": "string"}}}
    return {"description": descricao, "content": {"application/json": {"schema": esquema}}}


@app.get("/health", tags=["serviço"])
def health() -> dict[str, str]:
    """Verificação de disponibilidade. Não consulta o LLM."""
    return {"status": "ok"}


ERROS_LLM = {
    413: _erro("Arquivo ou texto acima do limite"),
    415: _erro("O arquivo não é PDF nem texto"),
    429: _erro("Limite diário de usos atingido"),
    502: _erro("O LLM falhou ou não devolveu uma resposta válida"),
    503: _erro("LLM sem chave, sem cota ou mal configurado"),
}
FALHA_LLM = (
    "O provedor de LLM falhou ou atingiu o limite por minuto. Aguarde um minuto e tente de novo."
)


def _ler_arquivo(arquivo: UploadFile) -> Leitura:
    """Texto do arquivo enviado. Levanta o erro HTTP adequado se não der para usá-lo."""
    maximo_mb = get_settings().max_upload_mb
    if (arquivo.size or 0) > maximo_mb * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Arquivo maior que o limite de {maximo_mb} MB."
        )
    try:
        leitura = ler_documento(arquivo.file.read(), arquivo.filename or "arquivo")
    except FormatoNaoSuportado as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc
    except ErroLeitura as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if len(leitura.texto) > MAX_CARACTERES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Documento com {len(leitura.texto)} caracteres; o limite é {MAX_CARACTERES}.",
        )
    return leitura


def _consumir(limite: LimiteDiario) -> None:
    """Conta um uso. Chamar só quando o LLM vai mesmo ser acionado."""
    if not limite.consumir():
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "O limite diário de usos foi atingido. Tente de novo amanhã.",
        )


@app.post("/extrair", tags=["propostas"], responses=ERROS_LLM)
def extrair(
    arquivo: UploadFile,
    cliente: Annotated[LLMClient, Depends(obter_cliente)],
    limite: Annotated[LimiteDiario, Depends(obter_limite)],
) -> RespostaExtracao:
    """Extrai os campos de uma proposta em **PDF** ou **texto (.txt)**.

    Campos que não estão no documento voltam `null` e aparecem em `pendencias`.
    """
    leitura = _ler_arquivo(arquivo)
    _consumir(limite)
    resultado = extrair_proposta(leitura.texto, cliente, get_settings().prompt_version)
    if resultado.campos is None:
        logger.error("Extração de %r falhou: %s", arquivo.filename, resultado.erro)
        detalhe = (
            "O modelo não devolveu dados válidos para este documento. Tente de novo."
            if resultado.tipo_erro == "resposta_invalida"
            else FALHA_LLM
        )
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detalhe)
    return RespostaExtracao(
        campos=resultado.campos,
        pendencias=resultado.pendencias,
        ocr=leitura.ocr,
        meta=resultado.meta,
    )


@app.post("/cotar", tags=["propostas"])
def cotar_proposta(
    solicitacao: SolicitacaoCotacao,
    taxas: Annotated[dict[Modalidade, Decimal], Depends(obter_taxas)],
) -> Cotacao:
    """Calcula a cotação **ilustrativa** (taxas fictícias).

    Aceita o bloco `campos` devolvido por `/extrair`, desde que `modalidade`, `valor_garantia`
    e `vigencia_meses` estejam preenchidos.
    """
    return cotar(solicitacao, taxas)


@app.post("/agente", tags=["agente"], responses=ERROS_LLM)
def agente(
    pedido: Annotated[str, Form(min_length=3, max_length=1000)],
    cliente: Annotated[LLMClient, Depends(obter_cliente)],
    taxas: Annotated[dict[Modalidade, Decimal], Depends(obter_taxas)],
    limite: Annotated[LimiteDiario, Depends(obter_limite)],
    arquivo: UploadFile | None = None,
) -> RespostaAgente:
    """Atende um **pedido em linguagem natural**, com ou sem documento anexado.

    O modelo decide quando ler a proposta e quando calcular a cotação. Confira os campos em
    `fora_do_documento`: eles foram usados na cotação, mas não vieram do documento.
    """
    leitura = _ler_arquivo(arquivo) if arquivo is not None else None
    _consumir(limite)
    try:
        resposta = executar_agente(
            pedido,
            leitura.texto if leitura else None,
            cliente,
            taxas,
            get_settings().prompt_version,
        )
    except LLMConfigError:
        raise
    except LLMError as exc:
        logger.error("Agente falhou: %s", exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, FALHA_LLM) from exc
    return resposta.model_copy(update={"ocr": bool(leitura and leitura.ocr)})


@app.post(
    "/perguntar",
    tags=["perguntas"],
    responses={codigo: ERROS_LLM[codigo] for codigo in (429, 502, 503)},
)
def perguntar(
    solicitacao: SolicitacaoPergunta,
    cliente: Annotated[LLMClient, Depends(obter_cliente)],
    indice: Annotated[Indice, Depends(obter_indice)],
    vetorizador: Annotated[Vetorizador, Depends(obter_vetorizador)],
    limite: Annotated[LimiteDiario, Depends(obter_limite)],
) -> RespostaPergunta:
    """Responde perguntas sobre as **normas de Seguro Garantia**, com citação.

    Cada citação é conferida no documento original. Sem citação válida, `encontrou` volta falso.
    """
    _consumir(limite)
    try:
        return responder(solicitacao.pergunta, indice, vetorizador, cliente)
    except LLMConfigError:
        raise
    except LLMError as exc:
        logger.error("Pergunta falhou: %s", exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, FALHA_LLM) from exc
