"""Divide os documentos de data/conhecimento/originais em trechos e grava os embeddings.

Só é preciso rodar depois de trocar um documento ou o modelo de embeddings:
python scripts/index_documents.py
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from app.core.config import get_settings  # noqa: E402
from app.llm.base import LLMError  # noqa: E402
from app.rag.documentos import FONTES, dividir  # noqa: E402
from app.rag.indice import Vetorizador, salvar  # noqa: E402


def main() -> int:
    trechos = [t for fonte in FONTES.values() for t in dividir(fonte)]
    # O título dá contexto ao artigo: sozinho, "o prazo é de 15 dias" não diz de qual norma é
    textos = [f"{FONTES[t.fonte].titulo}, {t.local}\n{t.texto}" for t in trechos]
    try:
        vetorizador = Vetorizador(get_settings().gemini_api_key, max_esperas=3)
        vetores = vetorizador.vetorizar(textos, "RETRIEVAL_DOCUMENT")
    except LLMError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    salvar(trechos, vetores)
    for fonte in FONTES.values():
        print(f"{sum(t.fonte == fonte.id for t in trechos):3d} trechos  {fonte.titulo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
