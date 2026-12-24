"""Cliente OpenAI testado com o SDK real sobre um transporte HTTP simulado."""

import json
from collections.abc import Callable

import httpx2
import openai
import pytest

from app.core.config import Settings
from app.llm import LLMConfigError, LLMError, OpenAIClient, criar_cliente


def _resposta_ok(texto: str = '{"a": 1}') -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "resp_1",
            "object": "response",
            "created_at": 0,
            "status": "completed",
            "model": "gpt-6-luna-snapshot",
            "output": [
                {
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": texto, "annotations": []}],
                }
            ],
            "usage": {
                "input_tokens": 321,
                "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                "output_tokens": 45,
                "output_tokens_details": {"reasoning_tokens": 0},
                "total_tokens": 366,
            },
        },
    )


def _erro(status: int, param: str | None = None) -> httpx2.Response:
    return httpx2.Response(status, json={"error": {"message": "recusado", "param": param}})


def _cliente(responder: Callable[[dict], httpx2.Response]) -> tuple[OpenAIClient, list[dict]]:
    pedidos: list[dict] = []

    def tratar(request: httpx2.Request) -> httpx2.Response:
        pedidos.append(json.loads(request.content))
        return responder(pedidos[-1])

    sdk = openai.OpenAI(
        api_key="sk-falsa",
        base_url="http://teste.local/v1",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(tratar)),
    )
    return OpenAIClient(client=sdk), pedidos


def test_envia_requisicao_e_le_metricas() -> None:
    cliente, pedidos = _cliente(lambda _: _resposta_ok())

    resposta = cliente.completar("instruções em JSON", "texto do documento")

    assert resposta.texto == '{"a": 1}'
    assert resposta.modelo == "gpt-6-luna-snapshot"
    assert (resposta.tokens_entrada, resposta.tokens_saida) == (321, 45)
    assert resposta.latencia_ms >= 0
    assert pedidos == [
        {
            "model": "gpt-6-luna",
            "input": [
                {"role": "developer", "content": "instruções em JSON"},
                {"role": "user", "content": "texto do documento"},
            ],
            "text": {"format": {"type": "json_object"}},
            "store": False,
            "temperature": 0.0,
            "reasoning": {"effort": "none"},
        }
    ]


def test_remove_parametro_que_o_modelo_nao_aceita() -> None:
    cliente, pedidos = _cliente(
        lambda corpo: _erro(400, "temperature") if "temperature" in corpo else _resposta_ok()
    )

    resposta = cliente.completar("json", "texto")
    cliente.completar("json", "texto")

    assert resposta.parametros == {"reasoning": {"effort": "none"}}
    assert len(pedidos) == 3  # a segunda chamada já não envia o parâmetro recusado


@pytest.mark.parametrize(
    ("status", "param", "excecao"),
    [
        (401, None, LLMConfigError),
        (404, None, LLMConfigError),
        (400, "model", LLMConfigError),
        (400, "input", LLMError),
        (429, None, LLMError),
        (500, None, LLMError),
    ],
)
def test_traduz_erros_do_sdk(status: int, param: str | None, excecao: type[Exception]) -> None:
    cliente, _ = _cliente(lambda _: _erro(status, param))

    with pytest.raises(excecao) as capturada:
        cliente.completar("json", "texto")

    assert type(capturada.value) is excecao


def test_fabrica() -> None:
    openai_config = Settings(_env_file=None, llm_provider="openai", openai_api_key="sk-falsa")
    assert criar_cliente(openai_config).modelo == "gpt-6-luna"

    with pytest.raises(LLMConfigError, match="OPENAI_API_KEY"):
        criar_cliente(Settings(_env_file=None, llm_provider="openai"))
    with pytest.raises(LLMConfigError, match="ainda não implementado"):
        criar_cliente(Settings(_env_file=None, llm_provider="anthropic"))
