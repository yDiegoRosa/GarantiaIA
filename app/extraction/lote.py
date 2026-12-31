"""Extração em lote com gravação dos resultados brutos para análise manual."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.evaluation.normalizadores import equivalentes
from app.extraction.pdf import ErroLeitura, extrair_texto
from app.extraction.pipeline import extrair_proposta
from app.llm.base import LLMClient, LLMError
from app.schemas import Proposta

ARQUIVO_RESULTADOS = "resultados.jsonl"
ARQUIVO_ERROS = "erros.md"
MAX_FALHAS_SEGUIDAS = 3


@dataclass
class ResumoLote:
    processados: int = 0
    com_erro: int = 0
    com_divergencia: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0


def campos_divergentes(extraido: Proposta, gabarito: Proposta) -> list[str]:
    """Campos que não representam a mesma informação do gabarito."""
    return [
        c
        for c in Proposta.model_fields
        if not equivalentes(c, getattr(extraido, c), getattr(gabarito, c))
    ]


def carregar_gabarito(dir_gold: Path, documento: str) -> Proposta | None:
    caminho = dir_gold / f"{documento}.json"
    if not caminho.is_file():
        return None
    return Proposta.model_validate_json(caminho.read_text(encoding="utf-8"))


def ler_resultados(dir_saida: Path) -> list[dict]:
    """Registros já gravados numa pasta de rodada (lista vazia se ainda não houver)."""
    caminho = dir_saida / ARQUIVO_RESULTADOS
    if not caminho.is_file():
        return []
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines()]


def _processar(pdf: Path, cliente: LLMClient, prompt_versao: str, dir_gold: Path) -> dict:
    registro: dict = {"id": pdf.stem, "arquivo": pdf.name}
    campos = None
    try:
        texto = extrair_texto(pdf)
    except ErroLeitura as exc:
        registro |= {"campos": None, "erro": str(exc), "tipo_erro": "leitura_pdf"}
    else:
        resultado = extrair_proposta(texto, cliente, prompt_versao)
        campos = resultado.campos
        registro |= resultado.model_dump(mode="json")

    gabarito = carregar_gabarito(dir_gold, pdf.stem)
    if gabarito:
        registro["gabarito"] = gabarito.model_dump(mode="json")
    registro["campos_divergentes"] = (
        campos_divergentes(campos, gabarito) if campos and gabarito else []
    )
    return registro


def _resumir(registros: Sequence[dict]) -> ResumoLote:
    metas = [r["meta"] for r in registros if "meta" in r]
    return ResumoLote(
        processados=len(registros),
        com_erro=sum(bool(r["erro"]) for r in registros),
        com_divergencia=sum(bool(r["campos_divergentes"]) for r in registros),
        tokens_entrada=sum(m["tokens_entrada"] for m in metas),
        tokens_saida=sum(m["tokens_saida"] for m in metas),
    )


def _celula(valor: object) -> str:
    return "null" if valor is None else str(valor).replace("|", "\\|").replace("\n", " ")


def _tabela_de_erros(registros: Sequence[dict]) -> str:
    linhas = [
        "# Erros para conferência manual",
        "",
        "| documento | campo | gabarito | extraído |",
        "|---|---|---|---|",
    ]
    for r in registros:
        if r["erro"]:
            linhas.append(f"| {r['id']} | (falha) | | {_celula(r['erro'])} |")
        linhas += [
            f"| {r['id']} | {c} | {_celula(r['gabarito'][c])} | {_celula(r['campos'][c])} |"
            for c in r["campos_divergentes"]
        ]
    return "\n".join(linhas) + "\n"


def executar_lote(
    pdfs: Sequence[Path],
    cliente: LLMClient,
    prompt_versao: str,
    dir_saida: Path,
    dir_gold: Path,
    ao_processar: Callable[[str, str], None] | None = None,
    retomar: bool = False,
) -> ResumoLote:
    """Processa ``pdfs`` e grava ``resultados.jsonl`` e ``erros.md`` em ``dir_saida``.

    Cada resultado é gravado assim que fica pronto. A rodada é interrompida com ``LLMError``
    após ``MAX_FALHAS_SEGUIDAS`` falhas de chamada, para não insistir num serviço fora do ar.
    Com ``retomar=True``, os documentos já respondidos em ``dir_saida`` são aproveitados.
    """
    dir_saida.mkdir(parents=True, exist_ok=True)
    registros: list[dict] = []
    if retomar:
        registros = [r for r in ler_resultados(dir_saida) if r["tipo_erro"] != "falha_llm"]
    prontos = {r["id"] for r in registros}
    falhas_seguidas = 0

    with (dir_saida / ARQUIVO_RESULTADOS).open("w", encoding="utf-8") as saida:
        saida.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in registros)
        saida.flush()
        for pdf in pdfs:
            if pdf.stem in prontos:
                continue
            registro = _processar(pdf, cliente, prompt_versao, dir_gold)
            registros.append(registro)
            saida.write(json.dumps(registro, ensure_ascii=False) + "\n")
            saida.flush()
            (dir_saida / ARQUIVO_ERROS).write_text(_tabela_de_erros(registros), "utf-8")
            if ao_processar:
                divergentes = len(registro["campos_divergentes"])
                ao_processar(
                    pdf.stem, "erro" if registro["erro"] else f"{divergentes} divergência(s)"
                )

            falhas_seguidas = falhas_seguidas + 1 if registro["tipo_erro"] == "falha_llm" else 0
            if falhas_seguidas >= MAX_FALHAS_SEGUIDAS:
                raise LLMError(
                    f"{falhas_seguidas} falhas seguidas, rodada interrompida. "
                    f"Última: {registro['erro']}"
                )
    return _resumir(registros)
