"""Schemas Pydantic dos dados extraídos das propostas de Seguro Garantia Judicial.

Todos os campos são opcionais: quando a informação não está no documento, o LLM
deve devolver ``null`` e o campo entra na lista de pendências (nunca inventado).
"""

import re
import unicodedata
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

CNPJ_MASK_RE = re.compile(r"^\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}$")
CNJ_MASK_RE = re.compile(r"^\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}$")
ERRO_DIGITO_PROCESSO = "digito_verificador_processo"


class Modalidade(StrEnum):
    """Modalidades de Seguro Garantia Judicial suportadas."""

    DEPOSITO_RECURSAL_TRABALHISTA = "deposito_recursal_trabalhista"
    JUDICIAL_TRIBUTARIO = "judicial_tributario"
    JUDICIAL_CIVEL = "judicial_civel"


def _sem_acentos(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def _somente_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def cnj_valido(numero: str) -> bool:
    """Confere o dígito verificador de um número CNJ (módulo 97)."""
    digitos = _somente_digitos(numero)
    if len(digitos) != 20:
        return False
    sequencial, dv, resto = digitos[:7], digitos[7:9], digitos[9:]
    return int(sequencial + resto + dv) % 97 == 1


def _com_centavos(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"))


ValorMonetario = Annotated[
    Decimal, Field(gt=0, max_digits=15, decimal_places=2), AfterValidator(_com_centavos)
]
TaxaAnual = Annotated[Decimal, Field(gt=0, lt=1)]


class Proposta(BaseModel):
    """Campos extraídos de uma proposta de Seguro Garantia Judicial."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )

    tomador_nome: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
        description="Razão social do tomador.",
        examples=["Empresa Exemplo Ltda."],
    )
    tomador_documento: str | None = Field(
        default=None,
        description="CNPJ do tomador no formato 00.000.000/0000-00.",
        examples=["00.000.000/0001-00"],
    )
    numero_processo: str | None = Field(
        default=None,
        description="Número do processo no padrão CNJ (NNNNNNN-DD.AAAA.J.TR.OOOO).",
        examples=["0000000-74.2025.5.01.0000"],
    )
    modalidade: Modalidade | None = Field(
        default=None,
        description="Modalidade do seguro garantia judicial.",
    )
    valor_garantia: ValorMonetario | None = Field(
        default=None,
        description="Valor da garantia em reais.",
        examples=["150000.00"],
    )
    vigencia_inicio: date | None = Field(
        default=None,
        description="Data de início da vigência (AAAA-MM-DD).",
        examples=["2026-01-15"],
    )
    vigencia_meses: int | None = Field(
        default=None,
        ge=1,
        le=120,
        description="Prazo de vigência em meses.",
        examples=[12],
    )
    tribunal: str | None = Field(
        default=None,
        min_length=2,
        max_length=50,
        description="Sigla do tribunal (ex.: TRT-1, TJSP, TRF-3).",
        examples=["TRT-1"],
    )

    # ------------------------------------------------------------------
    # Normalizações
    # ------------------------------------------------------------------
    @field_validator("*", mode="before")
    @classmethod
    def vazio_para_none(cls, value: object) -> object:
        """Converte strings vazias (comuns em saídas de LLM) em ``None``."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("tomador_documento", mode="before")
    @classmethod
    def normalizar_cnpj(cls, value: object) -> object:
        """Aceita CNPJ com ou sem máscara e devolve sempre mascarado."""
        if not isinstance(value, str):
            return value
        valor = value.strip()
        digitos = _somente_digitos(valor)
        if len(digitos) != 14 or not (valor.isdigit() or CNPJ_MASK_RE.match(valor)):
            raise ValueError("CNPJ deve ter o formato 00.000.000/0000-00")
        return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"

    @field_validator("numero_processo", mode="before")
    @classmethod
    def normalizar_processo(cls, value: object) -> object:
        """Aceita número CNJ com ou sem máscara e devolve sempre mascarado.

        O dígito verificador pega números com formato certo, mas com algum dígito trocado.
        """
        if not isinstance(value, str):
            return value
        valor = value.strip()
        digitos = _somente_digitos(valor)
        if len(digitos) != 20 or not (valor.isdigit() or CNJ_MASK_RE.match(valor)):
            raise ValueError(
                "Número do processo deve seguir o padrão CNJ NNNNNNN-DD.AAAA.J.TR.OOOO"
            )
        if not cnj_valido(digitos):
            raise PydanticCustomError(
                ERRO_DIGITO_PROCESSO,
                "O dígito verificador do processo não confere; algum número está errado",
            )
        return (
            f"{digitos[:7]}-{digitos[7:9]}.{digitos[9:13]}."
            f"{digitos[13]}.{digitos[14:16]}.{digitos[16:]}"
        )

    @field_validator("modalidade", mode="before")
    @classmethod
    def normalizar_modalidade(cls, value: object) -> object:
        """Aceita variações como 'Depósito Recursal Trabalhista' ou 'judicial-cível'."""
        if not isinstance(value, str):
            return value
        chave = _sem_acentos(value).strip().lower()
        return re.sub(r"[\s\-]+", "_", chave)

    @field_validator("valor_garantia", mode="before")
    @classmethod
    def rejeitar_bool(cls, value: object) -> object:
        """Evita que ``True``/``False`` sejam aceitos como 1/0."""
        if isinstance(value, bool):
            raise ValueError("valor_garantia deve ser numérico")
        return value

    @field_validator("tribunal")
    @classmethod
    def normalizar_tribunal(cls, value: str | None) -> str | None:
        """Padroniza a sigla do tribunal em maiúsculas."""
        return value.upper() if value else value

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def campos_pendentes(self) -> list[str]:
        """Lista os campos que vieram ``null`` e precisam de conferência humana."""
        return [nome for nome, valor in self if valor is None]


class MetaExecucao(BaseModel):
    """Rastreabilidade de uma execução. Tokens e latência somam todas as tentativas."""

    provedor: str
    modelo: str
    prompt_versao: str
    latencia_ms: int
    tokens_entrada: int
    tokens_saida: int
    tentativas: int
    parametros: dict[str, Any] = Field(default_factory=dict)


class ResultadoExtracao(BaseModel):
    """Saída do pipeline: campos validados (ou erro tratado), pendências e metadados."""

    campos: Proposta | None
    pendencias: list[str]
    erro: str | None = None
    tipo_erro: Literal["resposta_invalida", "falha_llm"] | None = None
    respostas_brutas: list[str] = Field(default_factory=list)
    meta: MetaExecucao


class RespostaExtracao(BaseModel):
    """Resposta de ``POST /extrair``."""

    campos: Proposta
    pendencias: list[str] = Field(description="Campos `null`, para preenchimento humano.")
    ocr: bool = Field(default=False, description="O texto veio de OCR e pode ter erros de leitura.")
    meta: MetaExecucao


class SolicitacaoCotacao(Proposta):
    """Campos de uma proposta em que os três usados na cotação são obrigatórios."""

    modalidade: Modalidade = Field(description="Modalidade do seguro garantia judicial.")
    valor_garantia: ValorMonetario = Field(
        description="Valor da garantia em reais.", examples=["150000.00"]
    )
    vigencia_meses: int = Field(
        ge=1, le=120, description="Prazo de vigência em meses.", examples=[12]
    )


class Cotacao(BaseModel):
    """Cotação ilustrativa, calculada com taxas fictícias."""

    premio: Decimal
    taxa_anual: Decimal
    modalidade: Modalidade
    valor_garantia: Decimal
    vigencia_meses: int
    aviso: str = "Cotação ilustrativa, com taxas fictícias. Não use para precificar seguros."


class PassoAgente(BaseModel):
    """Uma ferramenta executada a pedido do modelo."""

    ferramenta: str
    argumentos: dict[str, Any]
    resultado: dict[str, Any] | None = None
    erro: str | None = None


class RespostaAgente(BaseModel):
    """Resposta de ``POST /agente``."""

    texto: str
    passos: list[PassoAgente] = Field(description="Ferramentas usadas, na ordem.")
    campos: Proposta | None = Field(description="O que foi lido do documento.")
    cotacao: Cotacao | None
    fora_do_documento: list[str] = Field(
        description="Campos da cotação que não vieram do documento, para conferência."
    )
    ocr: bool = Field(default=False, description="O texto veio de OCR e pode ter erros de leitura.")
    meta: MetaExecucao


class Citacao(BaseModel):
    """Parte literal de um documento que sustenta a resposta, já conferida no original."""

    trecho: str
    documento: str
    local: str = Field(description="Artigo ou página.")
    url: str
    texto: str


class SolicitacaoPergunta(BaseModel):
    """Corpo de ``POST /perguntar``."""

    pergunta: str = Field(min_length=5, max_length=500, examples=["Quem paga o prêmio?"])


class RespostaPergunta(BaseModel):
    """Resposta de ``POST /perguntar``."""

    encontrou: bool = Field(description="Falso quando os documentos não respondem à pergunta.")
    resposta: str
    citacoes: list[Citacao]
    trechos_consultados: list[str] = Field(description="Do mais próximo ao menos próximo.")
    meta: MetaExecucao
