"""Chamadas da interface à API do GarantiaIA.

O endereço vem de ``API_BASE_URL``. Com o valor ``embutida``, a API sobe neste processo.
"""

import httpx2

from app.core.config import get_settings
from ui.api_embutida import iniciar_api
from ui.componentes import Documento

# A extração pode levar até três chamadas ao LLM
TIMEOUT_S = 200


class ErroAPI(Exception):
    """Falha com mensagem pronta para mostrar ao usuário."""


def abrir_cliente() -> httpx2.Client:
    endereco = get_settings().api_base_url
    if endereco.strip().lower() == "embutida":
        endereco = iniciar_api()
    return httpx2.Client(base_url=endereco, timeout=TIMEOUT_S)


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


def pedir_ao_agente(pedido: str, documento: Documento | None) -> dict:
    """``POST /agente``: devolve o texto, os passos, a cotação e ``meta``."""
    arquivos = {"arquivo": (documento.nome, documento.conteudo)} if documento else None
    return _postar("/agente", data={"pedido": pedido}, files=arquivos)


def perguntar(pergunta: str) -> dict:
    """``POST /perguntar``: devolve ``encontrou``, ``resposta``, ``citacoes`` e ``meta``."""
    return _postar("/perguntar", json={"pergunta": pergunta})


def cotar(campos: dict) -> dict:
    """``POST /cotar``: devolve a cotação ilustrativa."""
    return _postar("/cotar", json=campos)
