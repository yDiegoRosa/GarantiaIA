"""Renderização de ``Documento`` em PDF com reportlab.

Usa apenas as fontes padrão do PDF (Times, Helvetica, Courier), que cobrem os
acentos do português, e ``invariant=True`` para que a mesma entrada gere sempre
o mesmo arquivo, byte a byte (sem data de criação nem ID aleatório).
"""

from pathlib import Path
from typing import BinaryIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.synthetic.templates import Documento, Espaco, Fonte, Paragrafo, Secao, Tabela, Titulo

MARGEM = 2.5 * cm
LARGURA_UTIL = A4[0] - 2 * MARGEM
LARGURA_ROTULO = 5.5 * cm
AVISO_RODAPE = (
    "Documento sintético gerado para fins de estudo (GarantiaIA). Todos os dados são fictícios."
)

FONTES: dict[Fonte, tuple[str, str]] = {
    "serifa": ("Times-Roman", "Times-Bold"),
    "sem_serifa": ("Helvetica", "Helvetica-Bold"),
    "monoespacada": ("Courier", "Courier-Bold"),
}
ALINHAMENTOS = {"justificado": TA_JUSTIFY, "centro": TA_CENTER, "esquerda": TA_LEFT}


def _estilos(fonte: Fonte) -> dict[str, ParagraphStyle]:
    normal, negrito = FONTES[fonte]
    return {
        "titulo": ParagraphStyle(
            "titulo", fontName=negrito, fontSize=14, leading=18, alignment=TA_CENTER, spaceAfter=8
        ),
        "secao": ParagraphStyle(
            "secao", fontName=negrito, fontSize=11, leading=14, spaceBefore=8, spaceAfter=4
        ),
        "paragrafo": ParagraphStyle(
            "paragrafo", fontName=normal, fontSize=10.5, leading=14.5, spaceAfter=4
        ),
        "rotulo": ParagraphStyle("rotulo", fontName=negrito, fontSize=10, leading=13),
        "celula": ParagraphStyle("celula", fontName=normal, fontSize=10, leading=13),
    }


def _html(texto: str) -> str:
    """Escapa XML para o Paragraph do reportlab preservando quebras de linha."""
    return escape(texto).replace("\n", "<br/>")


def _tabela(bloco: Tabela, estilos: dict[str, ParagraphStyle]) -> Table:
    dados = [
        [Paragraph(_html(rotulo), estilos["rotulo"]), Paragraph(_html(valor), estilos["celula"])]
        for rotulo, valor in bloco.linhas
    ]
    tabela = Table(dados, colWidths=[LARGURA_ROTULO, LARGURA_UTIL - LARGURA_ROTULO])
    comandos: list[tuple] = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if bloco.grade:
        comandos += [
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEEEEE")),
        ]
    tabela.setStyle(TableStyle(comandos))
    return tabela


def _flowables(documento: Documento) -> list[Flowable]:
    estilos = _estilos(documento.fonte)
    itens: list[Flowable] = []
    for bloco in documento.blocos:
        match bloco:
            case Titulo(texto=texto):
                itens.append(Paragraph(_html(texto), estilos["titulo"]))
            case Secao(texto=texto):
                itens.append(Paragraph(_html(texto), estilos["secao"]))
            case Paragrafo(texto=texto, alinhamento=alinhamento):
                estilo = ParagraphStyle(
                    f"paragrafo_{alinhamento}",
                    parent=estilos["paragrafo"],
                    alignment=ALINHAMENTOS[alinhamento],
                )
                itens.append(Paragraph(_html(texto), estilo))
            case Tabela():
                itens.append(_tabela(bloco, estilos))
            case Espaco(altura=altura):
                itens.append(Spacer(1, altura))
    return itens


def _rodape(canvas: Canvas, _doc: SimpleDocTemplate) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.grey)
    canvas.drawCentredString(A4[0] / 2, 1.2 * cm, AVISO_RODAPE)
    canvas.restoreState()


def renderizar_pdf(documento: Documento, destino: Path | str | BinaryIO) -> None:
    """Grava o documento como PDF A4 em ``destino`` (caminho ou arquivo binário)."""
    alvo = str(destino) if isinstance(destino, Path | str) else destino
    pdf = SimpleDocTemplate(
        alvo,
        pagesize=A4,
        leftMargin=MARGEM,
        rightMargin=MARGEM,
        topMargin=MARGEM,
        bottomMargin=MARGEM,
        title=documento.titulo,
        author="GarantiaIA (dados sintéticos)",
        subject=f"Layout: {documento.layout}",
        invariant=True,
    )
    pdf.build(_flowables(documento), onFirstPage=_rodape, onLaterPages=_rodape)
