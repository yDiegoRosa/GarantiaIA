"""Cliente Anthropic testado com o SDK real sobre um transporte HTTP simulado."""

import json
from collections.abc import Callable

import anthropic
import httpx2
import pytest

from app.core.config import Settings
from app.extraction.pipeline import extrair_proposta
from app.llm import AnthropicClient, LLMConfigError, LLMError, criar_cliente
from tests.fake_llm import JSON_VALIDO


def _resposta_ok(texto: str = '{"a": 1}', stop_reason: str = "end_turn") -> httpx2.Response:
    conteudo = [{"type": "thinking", "thinking": "", "signature": "x"}]
    if texto:
        conteudo.append({"type": "text", "text": texto})
    return httpx2.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": conteudo,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 321, "output_tokens": 45},
        },
    )


def _erro(status: int) -> httpx2.Response:
    corpo = {"type": "error", "error": {"type": "erro", "message": "recusado"}}
    return httpx2.Response(status, json=corpo)


def _cliente(responder: Callable[[], httpx2.Response]) -> tuple[AnthropicClient, list[dict]]:
    pedidos: list[dict] = []

    def tratar(request: httpx2.Request) -> httpx2.Response:
        pedidos.append(json.loads(request.content))
        return responder()

    sdk = anthropic.Anthropic(
        api_key="chave-falsa",
        base_url="http://teste.local",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(tratar)),
    )
    return AnthropicClient(client=sdk), pedidos


def test_envia_requisicao_e_le_metricas() -> None:
    cliente, pedidos = _cliente(_resposta_ok)

    resposta = cliente.completar("instruções", "texto do documento")

    assert resposta.texto == '{"a": 1}'
    assert resposta.modelo == "claude-haiku-5-5"
    assert (resposta.tokens_entrada, resposta.tokens_saida) == (321, 45)
    assert pedidos == [
        {
            "model": "claude-haiku-5-5",
            "max_tokens": 8000,
            "system": "instruções",
            "messages": [{"role": "user", "content": "texto do documento"}],
            "output_config": {"effort": "low"},
        }
    ]


def test_funciona_no_pipeline_sem_mudar_o_resto() -> None:
    cliente, _ = _cliente(lambda: _resposta_ok(f"```json\n{JSON_VALIDO}\n```"))

    resultado = extrair_proposta("texto", cliente, "v1")

    assert resultado.campos and resultado.campos.tribunal == "TRT-1"
    assert resultado.meta.provedor == "anthropic"


def test_recusa_do_modelo_vira_resposta_invalida() -> None:
    cliente, _ = _cliente(lambda: _resposta_ok("", stop_reason="refusal"))

    assert extrair_proposta("texto", cliente, "v1").tipo_erro == "resposta_invalida"


@pytest.mark.parametrize(
    ("status", "excecao"),
    [
        (400, LLMConfigError),
        (401, LLMConfigError),
        (403, LLMConfigError),
        (404, LLMConfigError),
        (429, LLMError),
        (500, LLMError),
        (529, LLMError),
    ],
)
def test_traduz_erros_do_sdk(status: int, excecao: type[Exception]) -> None:
    cliente, _ = _cliente(lambda: _erro(status))

    with pytest.raises(excecao) as capturada:
        cliente.completar("prompt", "texto")

    assert type(capturada.value) is excecao


def test_fabrica() -> None:
    config = Settings(_env_file=None, llm_provider="anthropic", anthropic_api_key="falsa")
    assert criar_cliente(config).modelo == "claude-haiku-5-5"

    with pytest.raises(LLMConfigError, match="ANTHROPIC_API_KEY"):
        criar_cliente(Settings(_env_file=None, llm_provider="anthropic"))
