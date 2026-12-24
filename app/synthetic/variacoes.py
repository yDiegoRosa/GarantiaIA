"""Variações de escrita de valores, omissão controlada de campos e ruído textual.

Usado para criar casos difíceis no conjunto sintético:
- campos ausentes (``null`` no gabarito) sem vazamento indireto no texto;
- valores, datas, prazos, CNPJs, processos e tribunais escritos em formatos variados;
- ruído realista de documentos (abreviações jurídicas/operacionais e quebras de linha).
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from faker import Faker

from app.schemas import Modalidade, Proposta

FormatoMoeda = Literal["padrao", "sem_milhar", "brl_espaco", "reais_posfixo", "compacto"]
FormatoData = Literal["barra", "extenso", "hifen", "mes_curto", "iso"]
FormatoPrazo = Literal["meses", "meses_extenso", "anos", "anos_extenso"]
FormatoCnpj = Literal["mascarado", "digitos", "espacos"]
FormatoProcesso = Literal["mascarado", "digitos"]
FormatoTribunal = Literal["sigla", "completo_com_sigla", "regional", "extenso_puro"]

MESES_EXTENSO = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip
MESES_CURTOS = (
    "jan", "fev", "mar", "abr", "mai", "jun",
    "jul", "ago", "set", "out", "nov", "dez",
)  # fmt: skip
NUMEROS_EXTENSO = {
    1: "um",
    2: "dois",
    3: "três",
    4: "quatro",
    5: "cinco",
    12: "doze",
    24: "vinte e quatro",
    36: "trinta e seis",
    48: "quarenta e oito",
    60: "sessenta",
}

# Combinações de campos que podem ser omitidos sem que um campo restante entregue a resposta.
# Nota: quando ``tribunal`` é omitido, ``numero_processo`` também é omitido porque os dígitos
# J.TR do padrão CNJ identificam diretamente o tribunal (ex.: 5.01 -> TRT-1).
COMBINACOES_CAMPOS_AUSENTES: tuple[tuple[str, ...], ...] = (
    ("tomador_documento",),
    ("numero_processo",),
    ("valor_garantia",),
    ("vigencia_inicio",),
    ("vigencia_meses",),
    ("tomador_nome",),
    ("numero_processo", "tribunal"),
    ("vigencia_inicio", "vigencia_meses"),
    ("valor_garantia", "numero_processo"),
)


@dataclass(frozen=True)
class EstiloCampos:
    """Define como cada tipo de valor será escrito no documento."""

    moeda: FormatoMoeda = "padrao"
    data: FormatoData = "barra"
    prazo: FormatoPrazo = "meses"
    cnpj: FormatoCnpj = "mascarado"
    processo: FormatoProcesso = "mascarado"
    tribunal: FormatoTribunal = "sigla"
    ruido: bool = False


def sortear_estilo(fake: Faker, layout: str, ruido: bool = False) -> EstiloCampos:
    """Sorteia variações de formatação compatíveis com o layout."""
    moedas: tuple[FormatoMoeda, ...] = (
        "padrao",
        "sem_milhar",
        "brl_espaco",
        "reais_posfixo",
        "compacto",
    )
    datas: tuple[FormatoData, ...] = ("barra", "extenso", "hifen", "mes_curto", "iso")
    prazos: tuple[FormatoPrazo, ...] = ("meses", "meses_extenso", "anos", "anos_extenso")
    cnpjs: tuple[FormatoCnpj, ...] = ("mascarado", "digitos", "espacos")
    processos: tuple[FormatoProcesso, ...] = ("mascarado", "digitos")
    tribunais: tuple[FormatoTribunal, ...] = (
        "sigla",
        "completo_com_sigla",
        "regional",
        "extenso_puro",
    )
    # No layout formal mantemos pelo menos variação plausível ao estilo jurídico
    if layout == "formal":
        datas = ("extenso", "barra", "mes_curto")
    return EstiloCampos(
        moeda=fake.random_element(moedas),
        data=fake.random_element(datas),
        prazo=fake.random_element(prazos),
        cnpj=fake.random_element(cnpjs),
        processo=fake.random_element(processos),
        tribunal=fake.random_element(tribunais),
        ruido=ruido,
    )


def omitir_campos(proposta: Proposta, campos: tuple[str, ...]) -> Proposta:
    """Retorna uma cópia de ``proposta`` com ``campos`` definidos como ``None``."""
    dados = proposta.model_dump()
    for campo in campos:
        if campo not in dados:
            raise ValueError(f"Campo desconhecido para omissão: {campo!r}")
        dados[campo] = None
    return Proposta.model_validate(dados)


# ----------------------------------------------------------------------
# Formatadores com variações
# ----------------------------------------------------------------------
def formatar_moeda_variada(valor: Decimal, formato: FormatoMoeda) -> str:
    com_ponto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    sem_ponto = f"{valor:.2f}".replace(".", ",")
    match formato:
        case "padrao":
            return f"R$ {com_ponto}"
        case "sem_milhar":
            return f"R$ {sem_ponto}"
        case "brl_espaco":
            return f"BRL {com_ponto.replace('.', ' ')}"
        case "reais_posfixo":
            return f"{com_ponto} reais"
        case "compacto":
            return f"R${com_ponto}"


def formatar_data_variada(data: date, formato: FormatoData) -> str:
    match formato:
        case "barra":
            return data.strftime("%d/%m/%Y")
        case "extenso":
            dia = "1º" if data.day == 1 else str(data.day)
            return f"{dia} de {MESES_EXTENSO[data.month - 1]} de {data.year}"
        case "hifen":
            return data.strftime("%d-%m-%Y")
        case "mes_curto":
            return f"{data.day:02d}/{MESES_CURTOS[data.month - 1]}/{data.year}"
        case "iso":
            return data.isoformat()


def formatar_prazo_variado(meses: int, formato: FormatoPrazo) -> str:
    if formato in {"anos", "anos_extenso"} and meses % 12 == 0:
        anos = meses // 12
        unidade = "ano" if anos == 1 else "anos"
        if formato == "anos_extenso" and anos in NUMEROS_EXTENSO:
            return f"{anos} ({NUMEROS_EXTENSO[anos]}) {unidade}"
        return f"{anos} {unidade}"
    if formato == "meses_extenso" and meses in NUMEROS_EXTENSO:
        return f"{meses} ({NUMEROS_EXTENSO[meses]}) meses"
    return f"{meses} meses"


def formatar_cnpj_variado(cnpj: str, formato: FormatoCnpj) -> str:
    digitos = "".join(ch for ch in cnpj if ch.isdigit())
    match formato:
        case "mascarado":
            return cnpj
        case "digitos":
            return digitos
        case "espacos":
            return f"{digitos[:2]} {digitos[2:5]} {digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"


def formatar_processo_variado(processo: str, formato: FormatoProcesso) -> str:
    if formato == "digitos":
        return "".join(ch for ch in processo if ch.isdigit())
    return processo


def formatar_tribunal_variado(sigla: str, descricao_completa: str, formato: FormatoTribunal) -> str:
    match formato:
        case "sigla":
            return sigla
        case "completo_com_sigla":
            return f"{descricao_completa} ({sigla})"
        case "extenso_puro":
            return descricao_completa
        case "regional":
            if sigla.startswith("TRT-"):
                return f"TRT da {sigla[4:]}ª Reg."
            if sigla.startswith("TRF-"):
                return f"TRF da {sigla[4:]}ª Reg."
            if sigla == "TJDFT":
                return "TJ/DFT"
            if sigla.startswith("TJ"):
                return f"TJ/{sigla[2:]}"
            return sigla


# ----------------------------------------------------------------------
# Ruído textual (abreviações e quebras de linha)
# ----------------------------------------------------------------------
_ABREVIACOES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bpessoa jurídica de direito privado\b", re.IGNORECASE), "PJ dir. priv."),
    (re.compile(r"\binscrita no CNPJ sob o nº\b", re.IGNORECASE), "inscr. CNPJ nº"),
    (re.compile(r"\bnos autos do processo nº\b", re.IGNORECASE), "autos Proc. nº"),
    (re.compile(r"\bprocesso nº\b", re.IGNORECASE), "Proc. nº"),
    (re.compile(r"\bProcesso\b"), "Proc."),
    (re.compile(r"\bImportância segurada\b"), "Imp. Seg."),
    (re.compile(r"\bimportância segurada\b"), "imp. seg."),
    (re.compile(r"\bInício da vigência\b"), "Iníc. vig."),
    (re.compile(r"\bFim da vigência\b"), "Térm. vig."),
    (re.compile(r"\bPrazo de vigência\b"), "Prazo vig."),
    (re.compile(r"\bDocumento do tomador \(CNPJ\)\b"), "Doc. Tomador (CNPJ)"),
    (re.compile(r"\bModalidade\b"), "Mod."),
    (re.compile(r"\bTribunal\b"), "Trib."),
    (re.compile(r"\bCorretora de Seguros\b"), "Corret. Seg."),
    (re.compile(r"\bRepresentante legal\b"), "Rep. legal"),
    (re.compile(r"\bDepósito Recursal Trabalhista\b"), "Dep. Rec. Trab."),
    (re.compile(r"\bJudicial Tributário\b"), "Jud. Trib."),
    (re.compile(r"\bJudicial Cível\b"), "Jud. Cível"),
)

CARIMBOS_RUIDO = (
    "[VIA DIGITALIZADA - SGC/OCR pág. 1/1]",
    "[CÓPIA INTERNA CORRETORA - CONFERIR DADOS]",
    "[EXTRATO DE COTAÇÃO - SISTEMA LEGADO v2.4]",
)

MODALIDADE_RUIDO = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: "Seg. Gar. Jud. - Dep. Rec. Trab.",
    Modalidade.JUDICIAL_TRIBUTARIO: "Seg. Gar. Jud. - Exec. Fiscal / Trib.",
    Modalidade.JUDICIAL_CIVEL: "Seg. Gar. Jud. - Cível",
}


def abreviar_texto(texto: str, proteger: tuple[str, ...] = ()) -> str:
    """Aplica abreviações realistas preservando literais sensíveis (ex.: razão social)."""
    mapa: dict[str, str] = {}
    resultado = texto
    for indice, literal in enumerate(proteger):
        if literal and literal in resultado:
            chave = f"__PROTEGIDO_{indice}__"
            mapa[chave] = literal
            resultado = resultado.replace(literal, chave)

    for padrao, substituto in _ABREVIACOES:
        resultado = padrao.sub(substituto, resultado)

    for chave, literal in mapa.items():
        resultado = resultado.replace(chave, literal)
    return resultado


def inserir_quebra_de_linha(texto: str, fake: Faker, min_tamanho: int = 48) -> str:
    """Insere uma quebra de linha artificial no meio de frases longas."""
    if "\n" in texto or len(texto) < min_tamanho:
        return texto
    palavras = texto.split(" ")
    if len(palavras) < 6:
        return texto
    meio = len(palavras) // 2
    desvio = fake.random_int(-2, 2)
    corte = max(2, min(len(palavras) - 2, meio + desvio))
    return " ".join(palavras[:corte]) + "\n" + " ".join(palavras[corte:])
