"""Leitura do texto de propostas em PDF (sem OCR)."""

import re
from pathlib import Path

import pdfplumber

# Marcador que o pdfminer usa quando a fonte não permite recuperar o caractere
_GLIFO_DESCONHECIDO_RE = re.compile(r"\(cid:\d+\)")


class ErroLeituraPDF(Exception):
    """PDF inexistente, ilegível ou sem texto."""


def extrair_texto(caminho: Path | str) -> str:
    """Devolve o texto de todas as páginas. Levanta ``ErroLeituraPDF`` se não houver texto."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ErroLeituraPDF(f"PDF não encontrado: {caminho}")
    try:
        with pdfplumber.open(caminho) as pdf:
            paginas = [pagina.extract_text() or "" for pagina in pdf.pages]
    except Exception as exc:  # pdfminer levanta tipos variados para arquivos corrompidos
        raise ErroLeituraPDF(
            f"PDF ilegível (corrompido, protegido por senha ou não é um PDF): {caminho.name}"
        ) from exc

    texto = "\n".join(paginas).strip()
    if not _GLIFO_DESCONHECIDO_RE.sub("", texto).strip():
        raise ErroLeituraPDF(
            f"PDF sem texto extraível (vazio, só imagens ou fonte ilegível): {caminho.name}"
        )
    return texto
