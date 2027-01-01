"""Leitura de documentos recebidos como bytes: PDF ou texto puro."""

import re
from io import BytesIO

from app.extraction.pdf import ErroLeitura, Leitura, ler_pdf

# Caracteres de controle que não aparecem em texto (tabulação e quebras de linha são aceitas)
_BINARIO_RE = re.compile(rb"[\x00-\x08\x0e-\x1f]")


class FormatoNaoSuportado(Exception):
    """O conteúdo não é PDF nem texto."""


def ler_documento(conteudo: bytes, nome: str) -> Leitura:
    """Devolve o texto do documento. O tipo vem do conteúdo, não da extensão do arquivo."""
    if not conteudo.strip():
        raise ErroLeitura(f"Arquivo vazio: {nome}")
    if conteudo.lstrip().startswith(b"%PDF-"):
        return ler_pdf(BytesIO(conteudo), nome)
    if nome.lower().endswith(".pdf"):
        raise ErroLeitura(f"PDF ilegível (corrompido ou não é um PDF): {nome}")
    if _BINARIO_RE.search(conteudo):
        raise FormatoNaoSuportado(f"Formato não suportado: {nome}. Envie um PDF ou um .txt.")
    try:
        return Leitura(conteudo.decode("utf-8-sig").strip())
    except UnicodeDecodeError:
        # .txt antigo do Windows
        return Leitura(conteudo.decode("cp1252", errors="replace").strip())
