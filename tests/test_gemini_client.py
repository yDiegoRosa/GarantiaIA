"""Cliente Gemini testado com o SDK real sobre um transporte HTTP simulado."""

import json

import httpx2
import pytest
from google import genai
from google.genai.types import HttpOptions, HttpRetryOptions

from app.core.config import Settings
from app.llm import GeminiClient, LLMConfigError, LLMError, criar_cliente
from app.llm.base import Ferramenta, ResultadoFerramenta
from app.llm.gemini_client import ESPERA_PADRAO_S, MAX_ESPERAS_LIMITE


def _resposta_ok() -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "",
            "status": "completed",
            "model": "gemini-3.5-flash-lite",
            "steps": [
                {"type": "model_output", "content": [{"type": "text", "text": '{"a": 1}'}]},
            ],
            "usage": {
                "total_input_tokens": 321,
                "total_output_tokens": 45,
                "total_thought_tokens": 5,
                "total_tokens": 371,
            },
        },
    )


def _erro(status: int, mensagem: str = "recusado", detalhes: list | None = None) -> httpx2.Response:
    corpo = {"error": {"code": status, "message": mensagem, "details": detalhes or []}}
    return httpx2.Response(status, json=corpo)


def _cliente(*respostas: httpx2.Response) -> tuple[GeminiClient, list[dict], list[float]]:
    """Consome ``respostas`` em ordem (a última se repete) e registra pedidos e esperas."""
    pedidos: list[dict] = []
    esperas: list[float] = []

    def tratar(request: httpx2.Request) -> httpx2.Response:
        pedidos.append(json.loads(request.content))
        modelo = respostas[min(len(pedidos), len(respostas)) - 1]
        return httpx2.Response(modelo.status_code, json=json.loads(modelo.content))

    sdk = genai.Client(
        api_key="falsa",
        http_options=HttpOptions(
            retry_options=HttpRetryOptions(attempts=1),
            httpx_client=httpx2.Client(transport=httpx2.MockTransport(tratar)),
        ),
    )
    return GeminiClient(client=sdk, dormir=esperas.append), pedidos, esperas


def test_envia_requisicao_e_le_metricas() -> None:
    cliente, pedidos, _ = _cliente(_resposta_ok())

    resposta = cliente.completar("instruções", "texto do documento")

    assert resposta.texto == '{"a": 1}'
    assert resposta.modelo == "gemini-3.5-flash-lite"
    assert (resposta.tokens_entrada, resposta.tokens_saida) == (321, 50)  # 45 + 5 de raciocínio
    assert resposta.latencia_ms >= 0
    assert pedidos == [
        {
            "model": "gemini-3.5-flash-lite",
            "system_instruction": "instruções",
            "input": "texto do documento",
            "response_format": {"type": "text", "mime_type": "application/json"},
            "store": False,
        }
    ]


@pytest.mark.parametrize(
    ("limite", "espera"),
    [
        (_erro(429, "cota", [{"@type": "RetryInfo", "retryDelay": "34s"}]), 35),
        (_erro(429, "Please retry in 12.5s."), 13.5),
        (_erro(429, "cota"), ESPERA_PADRAO_S),
    ],
)
def test_limite_por_minuto_espera_e_continua(limite: httpx2.Response, espera: float) -> None:
    cliente, pedidos, esperas = _cliente(limite, _resposta_ok())

    assert cliente.completar("json", "texto").texto == '{"a": 1}'
    assert esperas == [espera]
    assert len(pedidos) == 2


def test_limite_que_nao_cede_vira_erro() -> None:
    cliente, _, esperas = _cliente(_erro(429, "cota"))

    with pytest.raises(LLMError, match="Limite por minuto"):
        cliente.completar("json", "texto")

    assert len(esperas) == MAX_ESPERAS_LIMITE


@pytest.mark.parametrize(
    "limite",
    [
        _erro(429, "cota", [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}]),
        _erro(429, "Please retry in 28800s."),
    ],
)
def test_cota_diaria_interrompe_sem_esperar(limite: httpx2.Response) -> None:
    cliente, pedidos, esperas = _cliente(limite)

    with pytest.raises(LLMConfigError, match="Cota diária"):
        cliente.completar("json", "texto")

    assert (len(pedidos), esperas) == (1, [])


@pytest.mark.parametrize(
    ("resposta", "excecao"),
    [
        (_erro(400, "API key not valid. Please pass a valid API key."), LLMConfigError),
        (_erro(401), LLMConfigError),
        (_erro(404), LLMConfigError),
        (_erro(400), LLMError),
        (_erro(503), LLMError),
    ],
)
def test_traduz_erros_do_sdk(resposta: httpx2.Response, excecao: type[Exception]) -> None:
    cliente, _, _ = _cliente(resposta)

    with pytest.raises(excecao) as capturada:
        cliente.completar("json", "texto")

    assert type(capturada.value) is excecao


def test_fabrica() -> None:
    cliente = criar_cliente(Settings(_env_file=None, gemini_api_key="falsa"))
    assert isinstance(cliente, GeminiClient)

    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        criar_cliente(Settings(_env_file=None))


def test_conversa_com_ferramentas_reenvia_o_historico_completo() -> None:
    passos = [
        {"type": "thought", "signature": "assinatura"},
        {"type": "function_call", "id": "c1", "name": "somar", "arguments": {"a": 1, "b": 2}},
    ]
    pede = httpx2.Response(200, json={"id": "", "status": "requires_action", "steps": passos})
    cliente, pedidos, _ = _cliente(pede, _resposta_ok())
    parametros = {"type": "object", "properties": {"a": {"type": "number"}}}
    conversa = cliente.iniciar_conversa("regras", [Ferramenta("somar", "Soma.", parametros)])

    turno = conversa.enviar("quanto é 1 + 2?")
    (chamada,) = turno.chamadas
    assert (chamada.id, chamada.nome, chamada.argumentos) == ("c1", "somar", {"a": 1, "b": 2})

    final = conversa.devolver([ResultadoFerramenta(chamada, '{"soma": 3}')])
    assert final.chamadas == () and final.resposta.texto == '{"a": 1}'

    assert pedidos[0]["tools"] == [
        {"type": "function", "name": "somar", "description": "Soma.", "parameters": parametros}
    ]
    usuario = {"type": "user_input", "content": [{"type": "text", "text": "quanto é 1 + 2?"}]}
    resultado = {
        "type": "function_result",
        "call_id": "c1",
        "name": "somar",
        "result": '{"soma": 3}',
        "is_error": False,
    }
    # A assinatura do raciocínio precisa voltar intacta, e nada fica guardado no Google
    assert pedidos[1]["input"] == [usuario, *passos, resultado]
    assert all(p["store"] is False and p["system_instruction"] == "regras" for p in pedidos)
