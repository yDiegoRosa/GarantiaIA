"""Métricas da avaliação, calculadas a partir dos registros de ``resultados.jsonl``."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

from app.evaluation.normalizadores import equivalentes
from app.schemas import Proposta

CAMPOS = tuple(Proposta.model_fields)

Gabaritos = Mapping[str, Proposta]


@dataclass(frozen=True)
class Preco:
    """Preço em dólares por milhão de tokens."""

    entrada: float
    saida: float


@dataclass(frozen=True)
class Rodada:
    """Resultados de uma combinação de modelo e prompt sobre o conjunto."""

    modelo: str
    prompt: str
    resultados: Sequence[dict]
    preco: Preco | None = None

    @property
    def avaliados(self) -> list[dict]:
        """Descarta falhas de chamada (rede, cota): dizem respeito ao serviço, não ao modelo."""
        return [r for r in self.resultados if r["tipo_erro"] != "falha_llm"]


def acertos(resultado: dict, gabarito: Proposta) -> dict[str, bool]:
    """Acerto de cada campo. Sem extração válida, todos contam como erro."""
    campos = resultado["campos"]
    if campos is None:
        return dict.fromkeys(CAMPOS, False)
    return {c: equivalentes(c, campos[c], getattr(gabarito, c)) for c in CAMPOS}


def _media(valores: Sequence[float]) -> float:
    return sum(valores) / len(valores) if valores else float("nan")


def _custo_medio(metas: Sequence[dict], preco: Preco | None) -> float:
    if preco is None:
        return float("nan")
    return _media(
        [
            (m["tokens_entrada"] * preco.entrada + m["tokens_saida"] * preco.saida) / 1_000_000
            for m in metas
        ]
    )


def calcular_metricas(rodadas: Sequence[Rodada], gabaritos: Gabaritos) -> pd.DataFrame:
    """Uma linha por rodada. Proporções vão de 0 a 1; o que não pode ser medido vira ``NaN``.

    - ``acerto_campo``: campos corretos sobre todos os campos;
    - ``acerto_documento``: documentos com todos os campos corretos;
    - ``json_valido``: respostas aprovadas pelo Pydantic sobre todas as respostas, incluindo
      as repetições;
    - ``alucinacao``: campos preenchidos entre os que são ``null`` no gabarito;
    - ``custo_usd``: custo médio por documento, incluindo as repetições.
    """
    linhas = []
    for rodada in rodadas:
        avaliados = rodada.avaliados
        por_documento = [acertos(r, gabaritos[r["id"]]) for r in avaliados]
        validos = [r for r in avaliados if r["campos"] is not None]
        inventados = [
            r["campos"][c] is not None
            for r in validos
            for c in CAMPOS
            if getattr(gabaritos[r["id"]], c) is None
        ]
        metas = [r["meta"] for r in avaliados if "meta" in r]
        respostas = sum(m["tentativas"] for m in metas)
        latencias = pd.Series([m["latencia_ms"] for m in metas], dtype=float)
        linhas.append(
            {
                "modelo": rodada.modelo,
                "prompt": rodada.prompt,
                "documentos": len(avaliados),
                "falhas_chamada": len(rodada.resultados) - len(avaliados),
                "acerto_campo": _media([ok for doc in por_documento for ok in doc.values()]),
                "acerto_documento": _media([all(doc.values()) for doc in por_documento]),
                "json_valido": len(validos) / respostas if respostas else float("nan"),
                "alucinacao": _media(inventados),
                "latencia_p50_ms": latencias.quantile(0.50),
                "latencia_p95_ms": latencias.quantile(0.95),
                "custo_usd": _custo_medio(metas, rodada.preco),
            }
        )
    return pd.DataFrame(linhas)


def acerto_por_campo(rodadas: Sequence[Rodada], gabaritos: Gabaritos) -> pd.DataFrame:
    """Proporção de acerto de cada campo (colunas) em cada rodada (linhas)."""
    linhas = []
    for rodada in rodadas:
        por_documento = [acertos(r, gabaritos[r["id"]]) for r in rodada.avaliados]
        linhas.append(
            {"modelo": rodada.modelo, "prompt": rodada.prompt}
            | {campo: _media([doc[campo] for doc in por_documento]) for campo in CAMPOS}
        )
    return pd.DataFrame(linhas)


def listar_erros(rodadas: Sequence[Rodada], gabaritos: Gabaritos) -> pd.DataFrame:
    """Uma linha por campo errado, para a análise de erros."""
    linhas = []
    for rodada in rodadas:
        for resultado in rodada.avaliados:
            gabarito = gabaritos[resultado["id"]]
            campos = resultado["campos"] or {}
            linhas += [
                {
                    "modelo": rodada.modelo,
                    "prompt": rodada.prompt,
                    "documento": resultado["id"],
                    "campo": campo,
                    "gabarito": getattr(gabarito, campo),
                    "extraido": campos.get(campo) if campos else "(resposta inválida)",
                }
                for campo, certo in acertos(resultado, gabarito).items()
                if not certo
            ]
    colunas = ["modelo", "prompt", "documento", "campo", "gabarito", "extraido"]
    return pd.DataFrame(linhas, columns=colunas)
