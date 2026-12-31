"""Chamadas da interface à API do GarantiaIA (``API_BASE_URL``)."""

import httpx2

from app.core.config import get_settings

# A extração pode levar até três chamadas ao LLM
TIMEOUT_S = 200


class ErroAPI(Exception):
    """Falha com mensagem pronta para mostrar ao usuário."""


def abrir_cliente() -> httpx2.Client:
    return httpx2.Client(base_url=get_settings().api_base_url, timeout=TIMEOUT_S)


def _mensagem_de_erro(resposta: httpx2.Response) -> str:
    try:
        detalhe = resposta.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"A API devolveu um erro inesperado (HTTP {resposta.status_code})."
    if isinstance(detalhe, str):
        return detalhe
    # Erros de validação: um item por campo
    return "\n".join(
        f"- **{erro['loc'][-1]}**: {erro['msg'].removeprefix('Value error, ')}" for erro in detalhe
    )


def _postar(rota: str, **conteudo) -> dict:
    try:
        with abrir_cliente() as cliente:
            resposta = cliente.post(rota, **conteudo)
    except httpx2.TimeoutException as exc:
        raise ErroAPI("A API demorou demais para responder. Tente de novo.") from exc
    except httpx2.HTTPError as exc:
        raise ErroAPI(
            f"Não foi possível acessar a API em {get_settings().api_base_url}. "
            "Ela está rodando? Inicie com `uvicorn app.api.main:app`."
        ) from exc
    if resposta.is_error:
        raise ErroAPI(_mensagem_de_erro(resposta))
    return resposta.json()


def extrair(nome: str, conteudo: bytes) -> dict:
    """``POST /extrair``: devolve ``campos``, ``pendencias`` e ``meta``."""
    return _postar("/extrair", files={"arquivo": (nome, conteudo)})


def cotar(campos: dict) -> dict:
    """``POST /cotar``: devolve a cotação ilustrativa."""
    return _postar("/cotar", json=campos)
