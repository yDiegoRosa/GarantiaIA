"""Comparação justa entre o valor extraído e o gabarito.

Diferenças só de escrita (pontuação, caixa, acentos, formato) não contam como erro. Quando um
valor não pode ser interpretado, ele é comparado como texto: nunca vira igual a ``null``.
"""

import re
import unicodedata
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation

_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
_DATA_ISO_RE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_DATA_BR_RE = re.compile(r"(\d{1,2})[/.\-](\d{1,2}|[a-z]{3})[/.\-](\d{4})")
_DATA_EXTENSO_RE = re.compile(r"(\d{1,2})[ºo°]? de ([a-z]+) de (\d{4})")


def _texto(valor: object) -> str:
    """Minúsculas, sem acentos e com espaços simples."""
    decomposto = unicodedata.normalize("NFKD", str(valor))
    sem_acentos = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(sem_acentos.casefold().split())


def normalizar_nome(valor: object) -> str:
    """``Conceição S/A`` e ``CONCEICAO S.A.`` ficam iguais. Palavras a mais continuam diferentes."""
    texto = _texto(valor).replace("&", " e ")
    # Ponto e barra unem siglas (S.A., S/A); os demais sinais separam palavras
    texto = re.sub(r"[./'’]", "", texto)
    return " ".join(re.sub(r"[^\w\s]", " ", texto).split())


def normalizar_documento(valor: object) -> str:
    """Só os dígitos de CNPJ e número de processo."""
    return re.sub(r"\D", "", str(valor)) or _texto(valor)


def normalizar_valor(valor: object) -> Decimal | str:
    """Aceita número, ``1234.56``, ``R$ 1.234,56``, ``BRL 1 234,56`` e ``1.234,56 reais``."""
    texto = re.sub(r"r\$|brl|reais|real|\s", "", _texto(valor))
    if "," in texto:
        # O último separador é o decimal: 1.234,56 (brasileiro) ou 1,234.56 (americano)
        decimal, milhar = (",", ".") if texto.rfind(",") > texto.rfind(".") else (".", ",")
        texto = texto.replace(milhar, "").replace(decimal, ".")
    elif isinstance(valor, str) and re.fullmatch(r"\d{1,3}(\.\d{3})+", texto):
        texto = texto.replace(".", "")  # 150.000 é cento e cinquenta mil
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        return _texto(valor)
    return numero.quantize(Decimal("0.01")) if numero.is_finite() else _texto(valor)


def normalizar_data(valor: object) -> date | str:
    """Aceita ``date``, ``2026-01-15``, ``15/01/2026``, ``15/jan/2026`` e a data por extenso."""
    if isinstance(valor, date):
        return valor
    texto = _texto(valor)
    if partes := _DATA_ISO_RE.fullmatch(texto):
        ano, mes, dia = partes.groups()
    elif partes := (_DATA_BR_RE.fullmatch(texto) or _DATA_EXTENSO_RE.fullmatch(texto)):
        dia, mes, ano = partes.groups()
    else:
        return texto
    try:
        numero_mes = int(mes) if mes.isdigit() else _MESES.index(mes[:3]) + 1
        return date(int(ano), numero_mes, int(dia))
    except ValueError:
        return texto


NORMALIZADORES: dict[str, Callable[[object], object]] = {
    "tomador_nome": normalizar_nome,
    "tomador_documento": normalizar_documento,
    "numero_processo": normalizar_documento,
    "valor_garantia": normalizar_valor,
    "vigencia_inicio": normalizar_data,
    "tribunal": normalizar_nome,
}


def equivalentes(campo: str, extraido: object, gabarito: object) -> bool:
    """Diz se os dois valores de ``campo`` representam a mesma informação."""
    if extraido is None or gabarito is None:
        return extraido is gabarito
    normalizar = NORMALIZADORES.get(campo, _texto)
    return normalizar(extraido) == normalizar(gabarito)
