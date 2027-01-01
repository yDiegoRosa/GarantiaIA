"""Extração: texto -> prompt versionado -> LLM -> JSON validado com Pydantic."""

import json
import re

from pydantic import ValidationError
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt

from app.extraction.prompts import carregar_prompt
from app.llm.base import LLMClient, LLMConfigError, LLMError, RespostaLLM
from app.schemas import ERRO_DIGITO_PROCESSO, MetaExecucao, Proposta, ResultadoExtracao

MAX_TENTATIVAS_PADRAO = 3


def _sem_cerca(texto: str) -> str:
    limpo = texto.strip()
    if limpo.startswith("```") and limpo.endswith("```"):
        limpo = re.sub(r"^[A-Za-z]*", "", limpo[3:-3])
    return limpo


def interpretar_resposta(texto: str) -> Proposta:
    """Valida o JSON do modelo. Aceita cercas de código em volta, nada além disso."""
    return Proposta.model_validate_json(_sem_cerca(texto))


def _sem_processo(texto: str, exc: ValidationError) -> Proposta | None:
    """Aproveita os outros campos quando o único problema é o dígito do processo.

    O número pode estar errado no próprio documento, e aí repetir não resolve.
    """
    if any(erro["type"] != ERRO_DIGITO_PROCESSO for erro in exc.errors()):
        return None
    dados = json.loads(_sem_cerca(texto))
    return Proposta.model_validate_json(json.dumps({**dados, "numero_processo": None}))


def _resumir_erros(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, erro['loc'])) or 'json'}: {erro['msg']}" for erro in exc.errors()[:5]
    )


def extrair_proposta(
    texto: str,
    cliente: LLMClient,
    prompt_versao: str,
    max_tentativas: int = MAX_TENTATIVAS_PADRAO,
) -> ResultadoExtracao:
    """Extrai os campos de uma proposta.

    Resposta inválida é repetida até ``max_tentativas``; se continuar inválida, ou se a
    chamada falhar, o resultado volta com ``erro`` preenchido em vez de levantar exceção.
    Se só o dígito verificador do processo continuar errado, o processo vira pendência.
    Só ``LLMConfigError`` e ``ErroPrompt`` são propagados, pois afetam todos os documentos.
    """
    prompt = carregar_prompt(prompt_versao)
    respostas: list[RespostaLLM] = []

    def tentar() -> Proposta:
        resposta = cliente.completar(prompt, texto)
        respostas.append(resposta)
        return interpretar_resposta(resposta.texto)

    repetidor = Retrying(
        stop=stop_after_attempt(max_tentativas),
        retry=retry_if_exception_type(ValidationError),
        reraise=True,
    )

    campos, erro, tipo_erro = None, None, None
    try:
        campos = repetidor(tentar)
    except ValidationError as exc:
        campos = _sem_processo(respostas[-1].texto, exc)
        if campos is None:
            tipo_erro = "resposta_invalida"
            erro = f"Resposta inválida após {len(respostas)} tentativa(s): {_resumir_erros(exc)}"
    except LLMConfigError:
        raise
    except LLMError as exc:
        tipo_erro = "falha_llm"
        erro = f"Falha na chamada ao LLM: {exc}"

    ultima = respostas[-1] if respostas else None
    meta = MetaExecucao(
        provedor=cliente.provedor,
        modelo=ultima.modelo if ultima else cliente.modelo,
        prompt_versao=prompt_versao,
        latencia_ms=sum(r.latencia_ms for r in respostas),
        tokens_entrada=sum(r.tokens_entrada for r in respostas),
        tokens_saida=sum(r.tokens_saida for r in respostas),
        tentativas=len(respostas),
        parametros=ultima.parametros if ultima else {},
    )
    return ResultadoExtracao(
        campos=campos,
        # Sem extração válida, todos os campos precisam de preenchimento humano
        pendencias=campos.campos_pendentes() if campos else list(Proposta.model_fields),
        erro=erro,
        tipo_erro=tipo_erro,
        respostas_brutas=[r.texto for r in respostas],
        meta=meta,
    )
