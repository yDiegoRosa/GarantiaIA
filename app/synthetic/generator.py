"""Gerador de valores fictícios para propostas sintéticas de Seguro Garantia Judicial.

Toda a aleatoriedade vem de uma única instância de ``Faker("pt_BR")`` semeada com
``seed_instance``. Sem estado global e sem depender da data atual, a mesma semente
gera sempre a mesma sequência de registros (na mesma versão do Faker).
"""

import re
from datetime import date
from decimal import Decimal

from faker import Faker

from app.schemas import Modalidade, Proposta

SEED_PADRAO = 42
DATA_INICIAL_PADRAO = date(2025, 1, 1)
DATA_FINAL_PADRAO = date(2026, 12, 31)

# Segmentos do Judiciário no número CNJ (Resolução CNJ nº 65/2008)
SEGMENTO_FEDERAL = 4
SEGMENTO_TRABALHO = 5
SEGMENTO_ESTADUAL = 8

QTD_TRFS = 6
QTD_TRTS = 24
# Na Justiça Estadual, o código TR é a posição da UF nesta tupla (1 = AC ... 27 = TO)
UFS_TRIBUNAIS_ESTADUAIS = (
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SE", "SP", "TO",
)  # fmt: skip

PROBABILIDADE_TRIBUTARIO_FEDERAL = 70  # % das garantias tributárias na Justiça Federal

FAIXAS_VALOR: dict[Modalidade, tuple[Decimal, Decimal]] = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: (Decimal("5000.00"), Decimal("500000.00")),
    Modalidade.JUDICIAL_TRIBUTARIO: (Decimal("50000.00"), Decimal("5000000.00")),
    Modalidade.JUDICIAL_CIVEL: (Decimal("10000.00"), Decimal("2000000.00")),
}
VIGENCIAS_MESES = (12, 24, 36, 48, 60)
ANOS_MAXIMOS_PROCESSO = 5  # processo ajuizado até 5 anos antes do início da vigência

SUFIXOS_JURIDICOS = ("Ltda.", "S.A.", "Ltda. - ME", "Ltda. - EPP")
_SUFIXO_JURIDICO_RE = re.compile(r"(S/A|S\.A\.|Ltda\.?|ME|EI|EPP)$")

_PESOS_CNPJ = ((5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))


# ----------------------------------------------------------------------
# Número CNJ e CNPJ
# ----------------------------------------------------------------------
def calcular_dv_cnj(sequencial: int, ano: int, segmento: int, tribunal: int, origem: int) -> int:
    """Calcula o dígito verificador do número CNJ (ISO 7064, módulo 97)."""
    base = int(f"{sequencial:07d}{ano:04d}{segmento:01d}{tribunal:02d}{origem:04d}00")
    return 98 - base % 97


def formatar_cnj(sequencial: int, ano: int, segmento: int, tribunal: int, origem: int) -> str:
    """Monta o número no formato NNNNNNN-DD.AAAA.J.TR.OOOO com dígito verificador válido."""
    dv = calcular_dv_cnj(sequencial, ano, segmento, tribunal, origem)
    return f"{sequencial:07d}-{dv:02d}.{ano:04d}.{segmento}.{tribunal:02d}.{origem:04d}"


def cnj_valido(numero: str) -> bool:
    """Confere o dígito verificador de um número CNJ."""
    digitos = re.sub(r"\D", "", numero)
    if len(digitos) != 20:
        return False
    sequencial, dv, resto = digitos[:7], digitos[7:9], digitos[9:]
    return int(sequencial + resto + dv) % 97 == 1


def cnpj_valido(cnpj: str) -> bool:
    """Confere os dígitos verificadores de um CNPJ."""
    digitos = re.sub(r"\D", "", cnpj)
    if len(digitos) != 14 or len(set(digitos)) == 1:
        return False
    calculado = digitos[:12]
    for pesos in _PESOS_CNPJ:
        resto = sum(int(d) * p for d, p in zip(calculado, pesos, strict=True)) % 11
        calculado += "0" if resto < 2 else str(11 - resto)
    return calculado == digitos


# ----------------------------------------------------------------------
# Gerador
# ----------------------------------------------------------------------
class GeradorSintetico:
    """Gera propostas fictícias completas e reproduzíveis a partir de uma semente."""

    def __init__(
        self,
        seed: int = SEED_PADRAO,
        data_inicial: date = DATA_INICIAL_PADRAO,
        data_final: date = DATA_FINAL_PADRAO,
    ) -> None:
        if data_inicial > data_final:
            raise ValueError("data_inicial deve ser anterior ou igual a data_final")
        self.seed = seed
        self.data_inicial = data_inicial
        self.data_final = data_final
        self._fake = Faker("pt_BR")
        self._fake.seed_instance(seed)

    # Campos individuais ------------------------------------------------
    def modalidade(self) -> Modalidade:
        return self._fake.random_element(list(Modalidade))

    def tomador_nome(self) -> str:
        """Razão social fictícia, sempre com natureza jurídica (Ltda., S.A. etc.)."""
        nome = self._fake.company()
        if _SUFIXO_JURIDICO_RE.search(nome):
            return nome
        return f"{nome} {self._fake.random_element(SUFIXOS_JURIDICOS)}"

    def cnpj(self) -> str:
        return self._fake.cnpj()

    def vigencia_inicio(self) -> date:
        return self._fake.date_between_dates(self.data_inicial, self.data_final)

    def vigencia_meses(self) -> int:
        return self._fake.random_element(VIGENCIAS_MESES)

    def valor_garantia(self, modalidade: Modalidade) -> Decimal:
        minimo, maximo = FAIXAS_VALOR[modalidade]
        centavos = self._fake.random_int(int(minimo * 100), int(maximo * 100))
        return (Decimal(centavos) / 100).quantize(Decimal("0.01"))

    def tribunal(self, modalidade: Modalidade) -> tuple[int, int, str]:
        """Sorteia um tribunal coerente com a modalidade.

        Retorna ``(segmento, codigo_tribunal, sigla)``, por exemplo ``(5, 1, "TRT-1")``.
        """
        if modalidade is Modalidade.DEPOSITO_RECURSAL_TRABALHISTA:
            codigo = self._fake.random_int(1, QTD_TRTS)
            return SEGMENTO_TRABALHO, codigo, f"TRT-{codigo}"
        if (
            modalidade is Modalidade.JUDICIAL_TRIBUTARIO
            and self._fake.random_int(1, 100) <= PROBABILIDADE_TRIBUTARIO_FEDERAL
        ):
            codigo = self._fake.random_int(1, QTD_TRFS)
            return SEGMENTO_FEDERAL, codigo, f"TRF-{codigo}"
        return self._tribunal_estadual()

    def _tribunal_estadual(self) -> tuple[int, int, str]:
        indice = self._fake.random_int(0, len(UFS_TRIBUNAIS_ESTADUAIS) - 1)
        uf = UFS_TRIBUNAIS_ESTADUAIS[indice]
        sigla = "TJDFT" if uf == "DF" else f"TJ{uf}"
        return SEGMENTO_ESTADUAL, indice + 1, sigla

    def numero_processo(self, segmento: int, codigo_tribunal: int, ano: int) -> str:
        sequencial = self._fake.random_int(1, 9_999_999)
        origem = self._fake.random_int(1, 9_999)
        return formatar_cnj(sequencial, ano, segmento, codigo_tribunal, origem)

    # Registro completo -------------------------------------------------
    def proposta(self, modalidade: Modalidade | None = None) -> Proposta:
        """Gera uma proposta com todos os campos preenchidos e coerentes entre si."""
        modalidade = modalidade or self.modalidade()
        tomador_nome = self.tomador_nome()
        tomador_documento = self.cnpj()
        vigencia_inicio = self.vigencia_inicio()
        vigencia_meses = self.vigencia_meses()
        valor_garantia = self.valor_garantia(modalidade)
        segmento, codigo_tribunal, sigla_tribunal = self.tribunal(modalidade)
        ano_processo = self._fake.random_int(
            vigencia_inicio.year - ANOS_MAXIMOS_PROCESSO, vigencia_inicio.year
        )
        numero_processo = self.numero_processo(segmento, codigo_tribunal, ano_processo)

        return Proposta(
            tomador_nome=tomador_nome,
            tomador_documento=tomador_documento,
            numero_processo=numero_processo,
            modalidade=modalidade,
            valor_garantia=valor_garantia,
            vigencia_inicio=vigencia_inicio,
            vigencia_meses=vigencia_meses,
            tribunal=sigla_tribunal,
        )

    def propostas(self, n: int) -> list[Proposta]:
        """Gera ``n`` propostas em sequência (reproduzível para a mesma semente)."""
        if n < 0:
            raise ValueError("n deve ser maior ou igual a zero")
        return [self.proposta() for _ in range(n)]


def gerar_proposta(seed: int = SEED_PADRAO, modalidade: Modalidade | None = None) -> Proposta:
    """Atalho: gera uma única proposta completa e reproduzível para a semente informada."""
    return GeradorSintetico(seed=seed).proposta(modalidade)
