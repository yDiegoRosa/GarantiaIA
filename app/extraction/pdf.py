"""Leitura do texto de propostas em PDF (sem OCR)."""

import re
from pathlib import Path
from typing import BinaryIO

import pdfplumber

# Marcador que o pdfminer usa quando a fonte não permite recuperar o caractere
_GLIFO_DESCONHECIDO_RE = re.compile(r"\(cid:\d+\)")


class ErroLeitura(Exception):
    """Documento inexistente, ilegível ou sem texto."""


def extrair_texto(caminho: Path | str) -> str:
    """Lê um PDF do disco. Levanta ``ErroLeitura`` se ele não existir ou não tiver texto."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ErroLeitura(f"PDF não encontrado: {caminho}")
    with caminho.open("rb") as arquivo:
        return ler_pdf(arquivo, caminho.name)


def ler_pdf(arquivo: BinaryIO, nome: str) -> str:
    """Devolve o texto de todas as páginas. Levanta ``ErroLeitura`` se não houver texto."""
    try:
        with pdfplumber.open(arquivo) as pdf:
            paginas = [pagina.extract_text() or "" for pagina in pdf.pages]
    except Exception as exc:  # pdfminer levanta tipos variados para arquivos corrompidos
        raise ErroLeitura(
            f"PDF ilegível (corrompido, protegido por senha ou não é um PDF): {nome}"
        ) from exc

    texto = "\n".join(paginas).strip()
    if not _GLIFO_DESCONHECIDO_RE.sub("", texto).strip():
        raise ErroLeitura(f"PDF sem texto extraível (vazio, só imagens ou fonte ilegível): {nome}")
    return texto
