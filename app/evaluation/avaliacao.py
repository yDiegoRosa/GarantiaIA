"""Avaliação comparativa: roda modelos e prompts no mesmo conjunto e grava o relatório."""

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import LLMProvider
from app.evaluation.metricas import (
    Gabaritos,
    Preco,
    Rodada,
    acerto_por_campo,
    calcular_metricas,
    listar_erros,
)
from app.extraction.lote import executar_lote, ler_resultados
from app.llm.base import LLMClient, LLMConfigError, LLMError


class ErroModelos(Exception):
    """Lista de modelos ausente ou inválida."""


class ModeloAvaliado(BaseModel):
    """Um item de ``config/models.yaml``."""

    model_config = ConfigDict(extra="forbid")

    provedor: LLMProvider
    modelo: str = Field(min_length=1)
    preco_entrada: float = Field(ge=0)
    preco_saida: float = Field(ge=0)
    ativo: bool = True


class _ArquivoModelos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modelos: list[ModeloAvaliado]


def carregar_modelos(caminho: Path) -> list[ModeloAvaliado]:
    """Lê os modelos ativos de ``caminho``."""
    try:
        conteudo = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        modelos = _ArquivoModelos.model_validate(conteudo).modelos
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ErroModelos(f"Não foi possível carregar os modelos de {caminho}: {exc}") from exc
    ativos = [m for m in modelos if m.ativo]
    if not ativos:
        raise ErroModelos(f"Nenhum modelo ativo em {caminho}")
    return ativos


def pasta_da_rodada(dir_saida: Path, modelo: str, prompt: str) -> Path:
    return dir_saida / f"{prompt}_{modelo.replace('/', '-').replace(':', '-')}"


def executar_avaliacao(
    modelos: Sequence[ModeloAvaliado],
    prompts: Sequence[str],
    pdfs: Sequence[Path],
    dir_gold: Path,
    dir_saida: Path,
    criar: Callable[[ModeloAvaliado], LLMClient],
    avisar: Callable[[str], None] = print,
) -> tuple[list[Rodada], list[str]]:
    """Roda todas as combinações e devolve as rodadas e as falhas que as interromperam.

    Os modelos rodam em paralelo, porque os limites de uso são por modelo; os documentos de um
    mesmo modelo vão um por vez. O que já estiver em ``dir_saida`` é aproveitado.
    """

    def rodar(item: ModeloAvaliado) -> list[str]:
        falhas = []
        for prompt in prompts:
            nome = f"{item.modelo} / {prompt}"
            try:
                resumo = executar_lote(
                    pdfs,
                    criar(item),
                    prompt,
                    pasta_da_rodada(dir_saida, item.modelo, prompt),
                    dir_gold,
                    retomar=True,
                )
            except LLMError as exc:
                falhas.append(f"{nome}: {exc}")
                avisar(f"  {nome}: INTERROMPIDO ({exc})")
                if isinstance(exc, LLMConfigError):
                    break  # chave, modelo ou cota diária: os outros prompts falhariam igual
            else:
                avisar(
                    f"  {nome}: {resumo.processados} documentos, {resumo.com_erro} com erro, "
                    f"{resumo.com_divergencia} com divergência"
                )
        return falhas

    with ThreadPoolExecutor(max_workers=len(modelos)) as executor:
        falhas = [falha for lista in executor.map(rodar, modelos) for falha in lista]

    ids = {pdf.stem for pdf in pdfs}
    rodadas = []
    for item in modelos:
        for prompt in prompts:
            registros = ler_resultados(pasta_da_rodada(dir_saida, item.modelo, prompt))
            resultados = sorted((r for r in registros if r["id"] in ids), key=lambda r: r["id"])
            if resultados:
                preco = Preco(item.preco_entrada, item.preco_saida)
                rodadas.append(Rodada(item.modelo, prompt, resultados, preco))
    return rodadas, falhas


def _porcento(valor: float) -> str:
    return "n/d" if pd.isna(valor) else f"{valor * 100:.1f}%".replace(".", ",")


def formatar_metricas(metricas: pd.DataFrame) -> str:
    """Tabela em Markdown, no formato usado no README."""
    tabela = pd.DataFrame(
        {
            "Modelo": metricas["modelo"],
            "Prompt": metricas["prompt"],
            "Acerto por campo": metricas["acerto_campo"].map(_porcento),
            "Acerto por documento": metricas["acerto_documento"].map(_porcento),
            "JSON válido": metricas["json_valido"].map(_porcento),
            "Alucinação": metricas["alucinacao"].map(_porcento),
            "Latência p50 / p95": [
                f"{p50 / 1000:.1f} s / {p95 / 1000:.1f} s".replace(".", ",")
                for p50, p95 in zip(
                    metricas["latencia_p50_ms"], metricas["latencia_p95_ms"], strict=True
                )
            ],
            "Custo / doc (US$)": metricas["custo_usd"].map(
                lambda v: "n/d" if pd.isna(v) else f"{v:.5f}".replace(".", ",")
            ),
        }
    )
    return tabela.to_markdown(index=False, disable_numparse=True)


def gravar_relatorio(
    rodadas: Sequence[Rodada],
    gabaritos: Gabaritos,
    total_documentos: int,
    falhas: Sequence[str],
    dir_saida: Path,
) -> pd.DataFrame:
    """Grava os CSVs e ``relatorio.md`` em ``dir_saida`` e devolve as métricas."""
    metricas = calcular_metricas(rodadas, gabaritos)
    por_campo = acerto_por_campo(rodadas, gabaritos)
    erros = listar_erros(rodadas, gabaritos)
    metricas.to_csv(dir_saida / "metricas.csv", index=False)
    por_campo.to_csv(dir_saida / "acerto_por_campo.csv", index=False)
    erros.to_csv(dir_saida / "erros.csv", index=False)

    percentuais = por_campo.copy()
    for campo in percentuais.columns[2:]:
        percentuais[campo] = percentuais[campo].map(_porcento)

    partes = [
        "# Avaliação comparativa",
        f"{total_documentos} documentos por combinação de modelo e prompt.",
        "## Métricas",
        formatar_metricas(metricas),
        "O custo usa o preço do nível pago de `config/models.yaml`.",
        "## Acerto por campo",
        percentuais.to_markdown(index=False, disable_numparse=True),
    ]
    incompletas = metricas[metricas["documentos"] < total_documentos]
    if falhas or len(incompletas):
        partes += [
            "## Rodadas incompletas",
            "**Não compare estas linhas com as demais:** elas não cobrem o conjunto inteiro.",
            "\n".join(
                [
                    f"- {linha.modelo} / {linha.prompt}: {linha.documentos} de {total_documentos}"
                    for linha in incompletas.itertuples()
                ]
                + [f"- {falha}" for falha in falhas]
            ),
        ]
    (dir_saida / "relatorio.md").write_text("\n\n".join(partes) + "\n", encoding="utf-8")
    return metricas
