"""Busca por significado nos trechos, com embeddings do Gemini e ChromaDB.

Os vetores dos documentos ficam versionados em ``data/conhecimento``: ao iniciar, a aplicação
só os carrega na memória. Cada pergunta gasta um embedding, o da própria pergunta.
"""

import json
import logging
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal
from uuid import uuid4

import numpy as np
from google import genai
from google.genai import errors, types

from app.llm.base import LLMConfigError, LLMError
from app.rag.documentos import DIR_CONHECIMENTO, Trecho

logger = logging.getLogger(__name__)

MODELO_EMBEDDING = "gemini-embedding-001"
DIMENSOES = 768
# O nível gratuito aceita 30 mil tokens por minuto; 20 trechos somam uns 10 mil
TEXTOS_POR_CHAMADA = 20
ESPERA_LIMITE_S = 60
TRECHOS_POR_PERGUNTA = 6

Tarefa = Literal["RETRIEVAL_DOCUMENT", "QUESTION_ANSWERING"]


class Vetorizador:
    """Transforma textos em vetores, esperando o limite por minuto até ``max_esperas`` vezes."""

    def __init__(
        self,
        api_key: str = "",
        timeout: float = 30,
        max_esperas: int = 0,
        client: genai.Client | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        if client is None:
            if not api_key:
                raise LLMConfigError("As perguntas usam embeddings do Gemini: falta GEMINI_API_KEY")
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=round(timeout * 1000),
                    retry_options=types.HttpRetryOptions(
                        attempts=3, http_status_codes=[408, 500, 502, 503, 504]
                    ),
                ),
            )
        self._client = client
        self._max_esperas = max_esperas
        self._dormir = dormir

    def vetorizar(self, textos: Sequence[str], tarefa: Tarefa) -> np.ndarray:
        """Um vetor por linha. Levanta ``LLMError`` se o serviço falhar."""
        vetores: list[list[float]] = []
        for inicio in range(0, len(textos), TEXTOS_POR_CHAMADA):
            vetores += self._chamar(textos[inicio : inicio + TEXTOS_POR_CHAMADA], tarefa)
        return np.asarray(vetores, dtype=np.float32)

    def _chamar(self, textos: Sequence[str], tarefa: Tarefa) -> list[list[float]]:
        config = types.EmbedContentConfig(task_type=tarefa, output_dimensionality=DIMENSOES)
        esperas = 0
        while True:
            try:
                resposta = self._client.models.embed_content(
                    model=MODELO_EMBEDDING, contents=list(textos), config=config
                )
                return [e.values for e in resposta.embeddings]
            except errors.APIError as exc:
                if exc.code in (401, 403, 404) or "api key" in str(exc).lower():
                    raise LLMConfigError(f"Verifique a chave do Gemini: {exc}") from exc
                if exc.code != 429 or esperas >= self._max_esperas:
                    raise LLMError(f"Embedding falhou: {exc}") from exc
                esperas += 1
                logger.warning("Limite por minuto atingido; aguardando %d s", ESPERA_LIMITE_S)
                self._dormir(ESPERA_LIMITE_S)


def salvar(
    trechos: Sequence[Trecho], vetores: np.ndarray, diretorio: Path = DIR_CONHECIMENTO
) -> None:
    """Grava os trechos e seus vetores, na mesma ordem."""
    linhas = [json.dumps(vars(t), ensure_ascii=False) for t in trechos]
    (diretorio / "trechos.jsonl").write_text(
        "\n".join(linhas) + "\n", encoding="utf-8", newline="\n"
    )
    np.save(diretorio / "vetores.npy", vetores.astype(np.float16))


class Indice:
    """Trechos carregados no ChromaDB, em memória."""

    def __init__(self, trechos: Sequence[Trecho], vetores: np.ndarray) -> None:
        # A importação leva segundos: só paga por ela quem usa as perguntas
        import chromadb

        if len(trechos) != len(vetores):
            raise ValueError(f"{len(trechos)} trechos para {len(vetores)} vetores: reindexe")
        self.trechos = {t.id: t for t in trechos}
        cliente = chromadb.EphemeralClient(chromadb.Settings(anonymized_telemetry=False))
        # O Chroma em memória é um só por processo: o nome único evita misturar dois índices
        self._colecao = cliente.create_collection(
            f"normas-{uuid4().hex}",
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,
        )
        self._colecao.add(ids=[t.id for t in trechos], embeddings=vetores.astype(np.float32))

    @classmethod
    def carregar(cls, diretorio: Path = DIR_CONHECIMENTO) -> "Indice":
        """Lê o índice gravado por ``scripts/index_documents.py``."""
        linhas = (diretorio / "trechos.jsonl").read_text(encoding="utf-8").splitlines()
        return cls([Trecho(**json.loads(x)) for x in linhas], np.load(diretorio / "vetores.npy"))

    def buscar(self, vetor: np.ndarray, quantidade: int = TRECHOS_POR_PERGUNTA) -> list[Trecho]:
        """Os trechos mais próximos do vetor da pergunta, do mais para o menos próximo."""
        resultado = self._colecao.query(query_embeddings=[vetor], n_results=quantidade, include=[])
        return [self.trechos[i] for i in resultado["ids"][0]]
