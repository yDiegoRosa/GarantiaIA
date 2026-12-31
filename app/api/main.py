"""API do GarantiaIA: extração de propostas e cotação ilustrativa.

Rodar com ``uvicorn app.api.main:app --reload``; documentação em ``/docs``.
"""

import logging
from decimal import Decimal
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.extraction.documento import ErroLeitura, FormatoNaoSuportado, ler_documento
from app.extraction.pipeline import extrair_proposta
from app.llm import LLMClient, LLMConfigError, criar_cliente
from app.pricing import carregar_taxas, cotar
from app.schemas import Cotacao, Modalidade, RespostaExtracao, SolicitacaoCotacao

logger = logging.getLogger(__name__)

# Uma proposta tem 1 a 2 mil caracteres; o teto evita gastar a cota do LLM com outros arquivos
MAX_CARACTERES = 50_000


@lru_cache
def obter_cliente() -> LLMClient:
    # Numa requisição HTTP não faz sentido segurar o usuário por minutos à espera do limite
    return criar_cliente(get_settings(), esperar_limite=False)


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
            "detail": "Extração indisponível: chave, modelo ou cota do provedor de LLM. "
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


@app.post(
    "/extrair",
    tags=["propostas"],
    responses={
        413: _erro("Arquivo ou texto acima do limite"),
        415: _erro("O arquivo não é PDF nem texto"),
        502: _erro("O LLM falhou ou não devolveu uma resposta válida"),
        503: _erro("LLM sem chave, sem cota ou mal configurado"),
    },
)
def extrair(
    arquivo: UploadFile, cliente: Annotated[LLMClient, Depends(obter_cliente)]
) -> RespostaExtracao:
    """Extrai os campos de uma proposta em **PDF** ou **texto (.txt)**.

    Campos que não estão no documento voltam `null` e aparecem em `pendencias`.
    """
    config = get_settings()
    nome = arquivo.filename or "arquivo"
    if (arquivo.size or 0) > config.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Arquivo maior que o limite de {config.max_upload_mb} MB.",
        )
    try:
        texto = ler_documento(arquivo.file.read(), nome)
    except FormatoNaoSuportado as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc
    except ErroLeitura as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if len(texto) > MAX_CARACTERES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Documento com {len(texto)} caracteres; o limite é {MAX_CARACTERES}.",
        )

    resultado = extrair_proposta(texto, cliente, config.prompt_version)
    if resultado.campos is None:
        logger.error("Extração de %r falhou: %s", nome, resultado.erro)
        detalhe = (
            "O modelo não devolveu dados válidos para este documento. Tente de novo."
            if resultado.tipo_erro == "resposta_invalida"
            else "O provedor de LLM falhou ou atingiu o limite por minuto. "
            "Aguarde um minuto e tente de novo."
        )
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detalhe)
    return RespostaExtracao(
        campos=resultado.campos, pendencias=resultado.pendencias, meta=resultado.meta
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
