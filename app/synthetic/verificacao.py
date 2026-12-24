"""Verificação de consistência entre o gabarito (``Proposta``) e o texto do documento.

Confere nos dois sentidos:
- todo campo preenchido no gabarito aparece no texto em uma de suas representações válidas;
- todo campo ``None`` no gabarito está de fato ausente do texto (sem vazamento indireto).
"""

import re

from app.schemas import Modalidade, Proposta
from app.synthetic.templates import calcular_fim_vigencia, descrever_tribunal
from app.synthetic.variacoes import (
    FormatoData,
    FormatoMoeda,
    FormatoPrazo,
    FormatoTribunal,
    abreviar_texto,
    formatar_data_variada,
    formatar_moeda_variada,
    formatar_prazo_variado,
    formatar_tribunal_variado,
)

_FORMATOS_MOEDA: tuple[FormatoMoeda, ...] = (
    "padrao",
    "sem_milhar",
    "brl_espaco",
    "reais_posfixo",
    "compacto",
)
_FORMATOS_DATA: tuple[FormatoData, ...] = ("barra", "extenso", "hifen", "mes_curto", "iso")
_FORMATOS_PRAZO: tuple[FormatoPrazo, ...] = ("meses", "meses_extenso", "anos", "anos_extenso")
_FORMATOS_TRIBUNAL: tuple[FormatoTribunal, ...] = (
    "sigla",
    "completo_com_sigla",
    "regional",
    "extenso_puro",
)

_CNPJ_RE = re.compile(
    r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}"
    r"|\d{2} \d{3} \d{3}/\d{4}-\d{2}"
    r"|(?<!\d)\d{14}(?!\d)"
)
_CNJ_RE = re.compile(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}|(?<!\d)\d{20}(?!\d)")
_VALOR_QUALQUER_RE = re.compile(r"(?:R\$|BRL)\s*\d|\d+,\d{2}\s*reais")
_PRAZO_QUALQUER_RE = re.compile(r"\b\d+\s*(?:\([^)]+\)\s*)?(?:meses|ano|anos)\b", re.IGNORECASE)
_INICIO_COM_DATA_RE = re.compile(
    r"(?:com início em|terá início em|Início da vigência:|Iníc\. vig\.:)\s*\d"
)
_FIM_COM_DATA_RE = re.compile(r"(?:Fim da vigência:|Térm\. vig\.:)\s*\d")
_TRIBUNAL_QUALQUER_RE = re.compile(
    r"\b(?:TRT-\d{1,2}|TRF-\d{1,2}|TRT da \d{1,2}ª|TRF da \d{1,2}ª|TJ[A-Z]{2,3}|TJ/[A-Z]{2,3})\b"
    r"|Trib(?:\.|unal)\s+(?:Regional|de\s+Justiça)"
)

_TERMOS_MODALIDADE: dict[Modalidade, tuple[str, ...]] = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: ("recursal", "dep. rec. trab."),
    Modalidade.JUDICIAL_TRIBUTARIO: (
        "tributário",
        "tributario",
        "jud. trib.",
        "execução fiscal",
        "exec. fiscal",
    ),
    Modalidade.JUDICIAL_CIVEL: ("cível", "civel"),
}


def extrair_cnpjs_digitos(texto: str) -> set[str]:
    """Extrai todos os CNPJs presentes no texto como strings de 14 dígitos."""
    return {re.sub(r"\D", "", m.group(0)) for m in _CNPJ_RE.finditer(texto)}


def extrair_cnjs_digitos(texto: str) -> set[str]:
    """Extrai todos os processos CNJ presentes no texto como strings de 20 dígitos."""
    return {re.sub(r"\D", "", m.group(0)) for m in _CNJ_RE.finditer(texto)}


def verificar_consistencia_texto(proposta: Proposta, texto: str) -> list[str]:
    """Compara cada campo de ``proposta`` com ``texto`` e lista eventuais divergências."""
    norm = " ".join(texto.split())
    norm_lower = norm.lower()
    erros: list[str] = []

    # 1. tomador_nome
    if proposta.tomador_nome is not None:
        esperado = " ".join(proposta.tomador_nome.split())
        if esperado not in norm:
            erros.append(f"tomador_nome ausente no texto: {esperado!r}")
    else:
        if "Razão social:" in norm:
            erros.append("tomador_nome é None, mas 'Razão social:' aparece preenchida")

    # 2. tomador_documento (sempre há 1 CNPJ distrator da corretora)
    cnpjs = extrair_cnpjs_digitos(norm)
    if proposta.tomador_documento is not None:
        digitos_cnpj = re.sub(r"\D", "", proposta.tomador_documento)
        if digitos_cnpj not in cnpjs:
            erros.append(f"tomador_documento ausente no texto: {proposta.tomador_documento}")
    else:
        if len(cnpjs) > 1:
            erros.append(f"tomador_documento é None, mas há mais de 1 CNPJ no texto: {cnpjs}")

    # 3. numero_processo
    cnjs = extrair_cnjs_digitos(norm)
    if proposta.numero_processo is not None:
        digitos_cnj = re.sub(r"\D", "", proposta.numero_processo)
        if digitos_cnj not in cnjs:
            erros.append(f"numero_processo ausente no texto: {proposta.numero_processo}")
    else:
        if cnjs:
            erros.append(f"numero_processo é None, mas há CNJ no texto: {cnjs}")

    # 4. modalidade
    if proposta.modalidade is not None:
        termos_esperados = _TERMOS_MODALIDADE[proposta.modalidade]
        if not any(t in norm_lower for t in termos_esperados):
            erros.append(f"modalidade {proposta.modalidade} sem termos correspondentes no texto")
        for outra, termos_outra in _TERMOS_MODALIDADE.items():
            if outra is not proposta.modalidade and any(t in norm_lower for t in termos_outra):
                erros.append(f"texto contém termos de outra modalidade ({outra})")
    else:
        for mod, termos in _TERMOS_MODALIDADE.items():
            if any(t in norm_lower for t in termos):
                erros.append(f"modalidade é None, mas texto menciona {mod}")

    # 5. valor_garantia
    if proposta.valor_garantia is not None:
        opcoes_valor = {
            formatar_moeda_variada(proposta.valor_garantia, fmt) for fmt in _FORMATOS_MOEDA
        }
        if not any(op in norm for op in opcoes_valor):
            erros.append(f"valor_garantia {proposta.valor_garantia} ausente no texto")
    else:
        if _VALOR_QUALQUER_RE.search(norm):
            erros.append("valor_garantia é None, mas há valor monetário no texto")

    # 6. vigencia_inicio
    if proposta.vigencia_inicio is not None:
        opcoes_inicio = {
            formatar_data_variada(proposta.vigencia_inicio, fmt) for fmt in _FORMATOS_DATA
        }
        if not any(op in norm for op in opcoes_inicio):
            erros.append(f"vigencia_inicio {proposta.vigencia_inicio} ausente no texto")
    else:
        if _INICIO_COM_DATA_RE.search(norm):
            erros.append("vigencia_inicio é None, mas há data de início de vigência no texto")

    # 7. vigencia_meses
    if proposta.vigencia_meses is not None:
        opcoes_prazo = {
            formatar_prazo_variado(proposta.vigencia_meses, fmt) for fmt in _FORMATOS_PRAZO
        }
        if proposta.vigencia_inicio is not None:
            fim = calcular_fim_vigencia(proposta.vigencia_inicio, proposta.vigencia_meses)
            opcoes_prazo |= {formatar_data_variada(fim, fmt) for fmt in _FORMATOS_DATA}
        if not any(op in norm for op in opcoes_prazo):
            erros.append(f"vigencia_meses {proposta.vigencia_meses} não representado no texto")
    else:
        if _PRAZO_QUALQUER_RE.search(norm) or _FIM_COM_DATA_RE.search(norm):
            erros.append("vigencia_meses é None, mas há prazo ou data final de vigência no texto")

    # 8. tribunal
    if proposta.tribunal is not None:
        descricao = descrever_tribunal(proposta.tribunal)
        opcoes_trib = {
            formatar_tribunal_variado(proposta.tribunal, descricao, fmt)
            for fmt in _FORMATOS_TRIBUNAL
        }
        opcoes_trib |= {abreviar_texto(op) for op in opcoes_trib}
        if not any(op in norm for op in opcoes_trib):
            erros.append(f"tribunal {proposta.tribunal} ausente no texto")
    else:
        if _TRIBUNAL_QUALQUER_RE.search(norm):
            erros.append("tribunal é None, mas há menção a tribunal no texto")

    return erros
