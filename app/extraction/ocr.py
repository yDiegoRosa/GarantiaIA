"""OCR com Tesseract para PDFs escaneados, que são só imagem."""

import logging
import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pypdfium2
import pytesseract
from PIL import Image, ImageFilter

from app.core.config import get_settings

logger = logging.getLogger(__name__)

IDIOMA = "por"
# Uma coluna de texto: mantém rótulo e valor da tabela na mesma linha
OPCOES = "--psm 4"
DPI = 300
PONTOS_POR_POLEGADA = 72
# Limites para um arquivo enviado não ocupar o servidor por minutos
MAX_PAGINAS = 5
MAX_LADO_PX = 5000
TEMPO_MAXIMO_S = 30

# Tinta é o que está bem mais escuro que o papel em volta
LIMIAR_TINTA = 0.8
# Traço mais longo que qualquer letra: borda de tabela (a 300 DPI, 80 px são 7 mm)
TRACO_MINIMO_PX = 80

_INSTALACAO_WINDOWS = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


class OCRIndisponivel(Exception):
    """Tesseract ou o idioma português não está instalado."""


@lru_cache
def _preparar() -> None:
    """Localiza o Tesseract e confere se ele lê português."""
    config = get_settings()
    programa = config.tesseract_cmd or shutil.which("tesseract")
    if not programa and _INSTALACAO_WINDOWS.is_file():
        programa = str(_INSTALACAO_WINDOWS)
    if not programa:
        raise OCRIndisponivel("Tesseract não encontrado")
    pytesseract.pytesseract.tesseract_cmd = programa

    # Por variável de ambiente, e não por opção, para aceitar espaços no caminho também no Windows
    if (config.tessdata_dir / f"{IDIOMA}.traineddata").is_file():
        os.environ["TESSDATA_PREFIX"] = str(config.tessdata_dir.resolve())
    try:
        idiomas = pytesseract.get_languages()
    except (OSError, pytesseract.TesseractError) as exc:
        raise OCRIndisponivel(f"Tesseract não funcionou: {exc}") from exc
    if IDIOMA not in idiomas:
        raise OCRIndisponivel(f"Idioma {IDIOMA!r} não instalado no Tesseract")


def _tracos_horizontais(tinta: np.ndarray, minimo: int) -> np.ndarray:
    """Marca as sequências horizontais de tinta com pelo menos ``minimo`` pixels."""
    altura, largura = tinta.shape
    if largura < minimo:
        return np.zeros_like(tinta)
    soma = np.zeros((altura, largura + 1), dtype=np.int32)
    np.cumsum(tinta, axis=1, out=soma[:, 1:])
    inicios = soma[:, minimo:] - soma[:, :-minimo] == minimo
    # +1 onde cada sequência começa e -1 onde termina: a soma acumulada diz quem está dentro
    bordas = np.zeros((altura, largura + 1), dtype=np.int32)
    bordas[:, : inicios.shape[1]] += inicios
    bordas[:, minimo:] -= inicios
    return np.cumsum(bordas, axis=1)[:, :largura] > 0


def limpar_imagem(imagem: Image.Image) -> Image.Image:
    """Nivela o fundo e apaga as bordas de tabela, que fazem o Tesseract pular linhas."""
    pixels = np.asarray(imagem, dtype=np.float32)
    # O fundo é estimado numa cópia pequena: o desfoque grande na original seria lento
    pequena = imagem.resize((max(1, imagem.width // 8), max(1, imagem.height // 8)))
    fundo = pequena.filter(ImageFilter.MedianFilter(15)).resize(imagem.size)
    nivelada = pixels / np.maximum(np.asarray(fundo, dtype=np.float32), 1)

    tinta = nivelada < LIMIAR_TINTA
    tracos = _tracos_horizontais(tinta, TRACO_MINIMO_PX)
    tracos |= _tracos_horizontais(tinta.T, TRACO_MINIMO_PX).T
    # Engorda a máscara para pegar também a beirada desfocada do traço
    mascara = Image.fromarray(tracos.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))
    nivelada[np.asarray(mascara) > 0] = 1
    return Image.fromarray((np.clip(nivelada, 0, 1) * 255).astype(np.uint8))


def ler_por_ocr(arquivo: BinaryIO) -> str:
    """Texto das primeiras páginas do PDF. Levanta ``OCRIndisponivel`` se não houver Tesseract."""
    _preparar()
    paginas = []
    with pypdfium2.PdfDocument(arquivo) as pdf:
        if len(pdf) > MAX_PAGINAS:
            logger.warning("OCR só nas %d primeiras de %d páginas", MAX_PAGINAS, len(pdf))
        for indice in range(min(len(pdf), MAX_PAGINAS)):
            pagina = pdf[indice]
            escala = min(DPI / PONTOS_POR_POLEGADA, MAX_LADO_PX / max(pagina.get_size()))
            imagem = pagina.render(scale=escala, grayscale=True).to_pil().convert("L")
            try:
                paginas.append(
                    pytesseract.image_to_string(
                        limpar_imagem(imagem), lang=IDIOMA, config=OPCOES, timeout=TEMPO_MAXIMO_S
                    )
                )
            except RuntimeError as exc:  # tempo esgotado ou falha do Tesseract
                logger.warning("OCR falhou na página %d: %s", indice + 1, exc)
    return "\n".join(paginas).strip()
