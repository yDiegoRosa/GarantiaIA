"""Extração em lote com gravação dos resultados brutos para análise manual."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.extraction.pdf import ErroLeituraPDF, extrair_texto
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
    """Campos cujo valor normalizado difere do gabarito."""
    return [c for c in Proposta.model_fields if getattr(extraido, c) != getattr(gabarito, c)]


def _celula(valor: object) -> str:
    return "null" if valor is None else str(valor).replace("|", "\\|").replace("\n", " ")


def executar_lote(
    pdfs: Sequence[Path],
    cliente: LLMClient,
    prompt_versao: str,
    dir_saida: Path,
    dir_gold: Path,
    ao_processar: Callable[[str, str], None] | None = None,
) -> ResumoLote:
    """Processa ``pdfs`` e grava ``resultados.jsonl`` e ``erros.md`` em ``dir_saida``.

    Cada resultado é gravado assim que fica pronto. A rodada é interrompida com ``LLMError``
    após ``MAX_FALHAS_SEGUIDAS`` falhas de chamada, para não insistir num serviço fora do ar.
    """
    dir_saida.mkdir(parents=True, exist_ok=True)
    resumo = ResumoLote()
    linhas_erros = [
        "# Erros para conferência manual",
        "",
        "| documento | campo | gabarito | extraído |",
        "|---|---|---|---|",
    ]
    falhas_seguidas = 0

    with (dir_saida / ARQUIVO_RESULTADOS).open("w", encoding="utf-8") as saida:
        for pdf in pdfs:
            registro: dict = {"id": pdf.stem, "arquivo": pdf.name}
            resultado = None
            try:
                texto = extrair_texto(pdf)
            except ErroLeituraPDF as exc:
                registro |= {"campos": None, "erro": str(exc), "tipo_erro": "leitura_pdf"}
            else:
                resultado = extrair_proposta(texto, cliente, prompt_versao)
                registro |= resultado.model_dump(mode="json")
                resumo.tokens_entrada += resultado.meta.tokens_entrada
                resumo.tokens_saida += resultado.meta.tokens_saida

            resumo.processados += 1
            caminho_gold = dir_gold / f"{pdf.stem}.json"
            gabarito = None
            if caminho_gold.is_file():
                gabarito = Proposta.model_validate_json(caminho_gold.read_text(encoding="utf-8"))
                registro["gabarito"] = gabarito.model_dump(mode="json")

            divergentes: list[str] = []
            if registro["erro"]:
                resumo.com_erro += 1
                linhas_erros.append(f"| {pdf.stem} | (falha) | | {_celula(registro['erro'])} |")
            elif resultado and resultado.campos and gabarito:
                divergentes = campos_divergentes(resultado.campos, gabarito)
                if divergentes:
                    resumo.com_divergencia += 1
                linhas_erros += [
                    f"| {pdf.stem} | {campo} | {_celula(getattr(gabarito, campo))} "
                    f"| {_celula(getattr(resultado.campos, campo))} |"
                    for campo in divergentes
                ]
            registro["campos_divergentes"] = divergentes

            saida.write(json.dumps(registro, ensure_ascii=False) + "\n")
            saida.flush()
            (dir_saida / ARQUIVO_ERROS).write_text("\n".join(linhas_erros) + "\n", "utf-8")
            if ao_processar:
                situacao = "erro" if registro["erro"] else f"{len(divergentes)} divergência(s)"
                ao_processar(pdf.stem, situacao)

            falhas_seguidas = falhas_seguidas + 1 if registro["tipo_erro"] == "falha_llm" else 0
            if falhas_seguidas >= MAX_FALHAS_SEGUIDAS:
                raise LLMError(
                    f"{falhas_seguidas} falhas seguidas, rodada interrompida. "
                    f"Última: {registro['erro']}"
                )
    return resumo
