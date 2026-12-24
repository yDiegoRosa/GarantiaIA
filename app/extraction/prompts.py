"""Carregamento dos prompts versionados de ``prompts/``."""

import re
from pathlib import Path

DIR_PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
_VERSAO_RE = re.compile(r"[A-Za-z0-9_-]+")


class ErroPrompt(Exception):
    """Versão de prompt inválida, inexistente ou vazia."""


def carregar_prompt(versao: str, diretorio: Path = DIR_PROMPTS) -> str:
    """Lê ``<diretorio>/<versao>.md`` (ex.: ``v1``)."""
    if not _VERSAO_RE.fullmatch(versao):
        raise ErroPrompt(f"Versão de prompt inválida: {versao!r}")
    caminho = diretorio / f"{versao}.md"
    if not caminho.is_file():
        disponiveis = ", ".join(sorted(p.stem for p in diretorio.glob("*.md"))) or "nenhuma"
        raise ErroPrompt(f"Prompt {versao!r} não encontrado (disponíveis: {disponiveis})")
    texto = caminho.read_text(encoding="utf-8").strip()
    if not texto:
        raise ErroPrompt(f"Prompt {versao!r} está vazio")
    return texto
