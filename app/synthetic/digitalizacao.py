"""Transforma um PDF com texto em um "escaneado": só imagem, torta e com ruído."""

from io import BytesIO
from random import Random

import numpy as np
import pypdfium2
from PIL import Image, ImageFilter

DPI_SCANNER = 200
INCLINACAO_MAXIMA = 1.0  # graus
QUALIDADE_JPEG = 55


def digitalizar(pdf: bytes, rng: Random) -> bytes:
    """Devolve um PDF sem texto, com os defeitos típicos de um scanner de escritório."""
    ruido = np.random.default_rng(rng.getrandbits(32))
    paginas = []
    with pypdfium2.PdfDocument(pdf) as documento:
        for pagina in documento:
            imagem = pagina.render(scale=DPI_SCANNER / 72, grayscale=True).to_pil()
            imagem = imagem.rotate(
                rng.uniform(-INCLINACAO_MAXIMA, INCLINACAO_MAXIMA),
                resample=Image.Resampling.BICUBIC,
                fillcolor=255,
            ).filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.8)))

            pixels = np.asarray(imagem, dtype=np.float32)
            pixels = pixels * rng.uniform(0.75, 0.95) + rng.uniform(5, 25)  # papel acinzentado
            pixels += ruido.normal(0, rng.uniform(4, 10), pixels.shape)
            paginas.append(Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)))

    saida = BytesIO()
    paginas[0].save(
        saida,
        format="PDF",
        save_all=True,
        append_images=paginas[1:],
        resolution=DPI_SCANNER,
        quality=QUALIDADE_JPEG,
    )
    return saida.getvalue()
