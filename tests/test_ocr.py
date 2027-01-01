"""PDF escaneado: sem texto, só imagem."""

from io import BytesIO
from pathlib import Path
from random import Random

import numpy as np
import pdfplumber
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app.core.config import Settings
from app.extraction import ocr, pdf
from app.extraction.pdf import ErroLeitura, ler_pdf
from app.synthetic.digitalizacao import digitalizar

QUADRO = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "proposta_011.pdf"


def _tem_tesseract() -> bool:
    try:
        ocr._preparar()
    except ocr.OCRIndisponivel:
        return False
    return True


precisa_do_tesseract = pytest.mark.skipif(
    not _tem_tesseract(), reason="Tesseract com português não está instalado"
)


@pytest.fixture(scope="module")
def escaneado() -> bytes:
    return digitalizar(QUADRO.read_bytes(), Random(1))


def test_digitalizar_tira_o_texto_e_e_reproduzivel(escaneado: bytes) -> None:
    with pdfplumber.open(BytesIO(escaneado)) as documento:
        assert not (documento.pages[0].extract_text() or "").strip()
        assert documento.pages[0].images


@precisa_do_tesseract
def test_le_todas_as_linhas_de_uma_tabela_escaneada(escaneado: bytes) -> None:
    leitura = ler_pdf(BytesIO(escaneado), "escaneado.pdf")

    assert leitura.ocr
    # Com as bordas da tabela, o Tesseract pulava estas linhas
    for esperado in ("98.026.219/0001-64", "6829333-72.2024.8.08.3120", "1.278.816,63", "60 meses"):
        assert esperado in leitura.texto


def test_pdf_com_texto_nao_passa_pelo_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    def falhar(_: object) -> str:
        raise AssertionError("o OCR não deveria rodar")

    monkeypatch.setattr(pdf, "ler_por_ocr", falhar)

    assert not ler_pdf(BytesIO(QUADRO.read_bytes()), "nativo.pdf").ocr


def test_sem_tesseract_explica_o_motivo(escaneado: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ocr, "get_settings", lambda: Settings(tesseract_cmd="nao_existe"))
    ocr._preparar.cache_clear()
    try:
        with pytest.raises(ErroLeitura, match="leitura de imagens não está disponível"):
            ler_pdf(BytesIO(escaneado), "escaneado.pdf")
    finally:
        ocr._preparar.cache_clear()


def test_le_no_maximo_as_primeiras_paginas(monkeypatch: pytest.MonkeyPatch) -> None:
    arquivo = BytesIO()
    canvas = Canvas(arquivo)
    for _ in range(ocr.MAX_PAGINAS + 2):
        canvas.showPage()
    canvas.save()
    lidas = []
    monkeypatch.setattr(ocr, "_preparar", lambda: None)
    monkeypatch.setattr(
        ocr.pytesseract, "image_to_string", lambda *a, **k: lidas.append(1) or "texto"
    )

    assert ocr.ler_por_ocr(arquivo).count("texto") == ocr.MAX_PAGINAS
    assert len(lidas) == ocr.MAX_PAGINAS


def test_limpeza_apaga_bordas_e_preserva_letras() -> None:
    pixels = np.full((200, 400), 200, dtype=np.uint8)  # papel cinza
    pixels[50:53, 20:380] = 40  # borda horizontal
    pixels[20:180, 30:33] = 40  # borda vertical
    pixels[100:130, 200:206] = 40  # haste de uma letra
    limpa = np.asarray(ocr.limpar_imagem(Image.fromarray(pixels)))

    assert limpa[51, 300] == 255 and limpa[150, 31] == 255
    assert limpa[115, 203] < 100
    assert limpa[10, 200] > 240  # o fundo virou branco
