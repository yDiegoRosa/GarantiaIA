"""Limite diário de extrações, para uma demonstração pública não esgotar a cota do LLM."""

from datetime import UTC, date, datetime
from threading import Lock


class LimiteDiario:
    """Conta os usos do dia (UTC) em memória: reiniciar o processo zera a contagem.

    Com ``maximo=0`` não há limite.
    """

    def __init__(self, maximo: int) -> None:
        self._maximo = maximo
        self._dia: date | None = None
        self._usados = 0
        self._trava = Lock()

    def consumir(self) -> bool:
        """Registra um uso. Devolve ``False``, sem registrar, se o limite já foi atingido."""
        hoje = datetime.now(UTC).date()
        with self._trava:
            if hoje != self._dia:
                self._dia, self._usados = hoje, 0
            if self._maximo and self._usados >= self._maximo:
                return False
            self._usados += 1
            return True
