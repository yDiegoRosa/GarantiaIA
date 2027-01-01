"""Leitura do texto de propostas em PDF, com OCR quando o arquivo é só imagem."""

import logging
import re
from pathlib import Path
from typing import BinaryIO, NamedTuple

import pdfplumber

from app.extraction.ocr import OCRIndisponivel, ler_por_ocr

logger = logging.getLogger(__name__)

# Marcador que o pdfminer usa quando a fonte não permite recuperar o caractere
_GLIFO_DESCONHECIDO_RE = re.compile(r"\(cid:\d+\)")


class ErroLeitura(Exception):
    """Documento inexistente, ilegível ou sem texto."""


class Leitura(NamedTuple):
    """Texto de um documento. ``ocr`` indica que ele pode ter erros de reconhecimento."""

    texto: str
    ocr: bool = False


def extrair_texto(caminho: Path | str) -> str:
    """Lê um PDF do disco. Levanta ``ErroLeitura`` se ele não existir ou não tiver texto."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ErroLeitura(f"PDF não encontrado: {caminho}")
    with caminho.open("rb") as arquivo:
        return ler_pdf(arquivo, caminho.name).texto


def ler_pdf(arquivo: BinaryIO, nome: str) -> Leitura:
    """Devolve o texto do PDF. Levanta ``ErroLeitura`` se não houver texto nem com OCR."""
    try:
        with pdfplumber.open(arquivo) as pdf:
            paginas = [pagina.extract_text() or "" for pagina in pdf.pages]
    except Exception as exc:  # pdfminer levanta tipos variados para arquivos corrompidos
        raise ErroLeitura(
            f"PDF ilegível (corrompido, protegido por senha ou não é um PDF): {nome}"
        ) from exc

    texto = "\n".join(paginas).strip()
    if _GLIFO_DESCONHECIDO_RE.sub("", texto).strip():
        return Leitura(texto)

    arquivo.seek(0)
    try:
        texto = ler_por_ocr(arquivo)
    except OCRIndisponivel as exc:
        logger.warning("PDF sem texto e OCR indisponível: %s", exc)
        raise ErroLeitura(
            f"PDF sem texto extraível, e a leitura de imagens não está disponível: {nome}"
        ) from exc
    if not texto:
        raise ErroLeitura(f"PDF sem texto legível (em branco ou imagem ruim): {nome}")
    return Leitura(texto, ocr=True)
