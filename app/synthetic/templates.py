"""Layouts de texto das propostas sintéticas.

Cada layout recebe uma ``Proposta`` completa e ``DadosComplementares`` (informações
realistas que não fazem parte do gabarito, como corretora, número da proposta e data
de emissão, e que servem de "distratores" para o LLM) e devolve um ``Documento``
neutro, que pode ser renderizado em PDF (``app.synthetic.pdf``) ou em texto puro.

Layouts disponíveis:

- ``formal``: texto jurídico corrido, em seções numeradas, datas por extenso.
- ``resumido``: ficha em tabela, rótulos curtos e datas numéricas.
- ``fora_de_ordem``: e-mail/ficha com campos embaralhados, rótulos alternativos,
  CNPJ sem máscara, valor sem separador de milhar e vigência informada por
  datas de início e fim (o prazo em meses precisa ser deduzido).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal, NamedTuple

from dateutil.relativedelta import relativedelta
from faker import Faker

from app.schemas import Modalidade, Proposta

# ----------------------------------------------------------------------
# Modelo neutro de documento
# ----------------------------------------------------------------------
Alinhamento = Literal["justificado", "centro", "esquerda"]
Fonte = Literal["serifa", "sem_serifa", "monoespacada"]


@dataclass(frozen=True)
class Titulo:
    texto: str


@dataclass(frozen=True)
class Secao:
    texto: str


@dataclass(frozen=True)
class Paragrafo:
    texto: str
    alinhamento: Alinhamento = "justificado"


@dataclass(frozen=True)
class Tabela:
    linhas: tuple[tuple[str, str], ...]
    grade: bool = True


@dataclass(frozen=True)
class Espaco:
    altura: float = 12.0


Bloco = Titulo | Secao | Paragrafo | Tabela | Espaco


@dataclass(frozen=True)
class Documento:
    layout: str
    titulo: str
    fonte: Fonte
    blocos: tuple[Bloco, ...]

    def texto(self) -> str:
        """Representação em texto puro (útil para .txt e para testes)."""
        linhas: list[str] = []
        for bloco in self.blocos:
            match bloco:
                case Titulo(texto=texto) | Secao(texto=texto) | Paragrafo(texto=texto):
                    linhas.append(texto)
                case Tabela(linhas=pares):
                    linhas.extend(f"{rotulo}: {valor}" for rotulo, valor in pares)
                case Espaco():
                    linhas.append("")
        return "\n".join(linhas).strip() + "\n"


# ----------------------------------------------------------------------
# Formatação pt-BR
# ----------------------------------------------------------------------
MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip
MESES_POR_EXTENSO = {
    12: "doze",
    24: "vinte e quatro",
    36: "trinta e seis",
    48: "quarenta e oito",
    60: "sessenta",
}

ESTADOS = {
    "AC": "do Acre", "AL": "de Alagoas", "AP": "do Amapá", "AM": "do Amazonas",
    "BA": "da Bahia", "CE": "do Ceará", "ES": "do Espírito Santo", "GO": "de Goiás",
    "MA": "do Maranhão", "MT": "de Mato Grosso", "MS": "de Mato Grosso do Sul",
    "MG": "de Minas Gerais", "PA": "do Pará", "PB": "da Paraíba", "PR": "do Paraná",
    "PE": "de Pernambuco", "PI": "do Piauí", "RJ": "do Rio de Janeiro",
    "RN": "do Rio Grande do Norte", "RS": "do Rio Grande do Sul", "RO": "de Rondônia",
    "RR": "de Roraima", "SC": "de Santa Catarina", "SE": "de Sergipe",
    "SP": "de São Paulo", "TO": "do Tocantins",
}  # fmt: skip


def formatar_moeda(valor: Decimal, separador_milhar: bool = True) -> str:
    """``Decimal("1366552.77")`` -> ``"R$ 1.366.552,77"``."""
    texto = f"{valor:,.2f}" if separador_milhar else f"{valor:.2f}"
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def formatar_data(data: date) -> str:
    return data.strftime("%d/%m/%Y")


def formatar_data_extenso(data: date) -> str:
    dia = "1º" if data.day == 1 else str(data.day)
    return f"{dia} de {MESES[data.month - 1]} de {data.year}"


def calcular_fim_vigencia(inicio: date, meses: int) -> date:
    return inicio + relativedelta(months=meses)


def descrever_tribunal(sigla: str) -> str:
    """``"TRT-1"`` -> ``"Tribunal Regional do Trabalho da 1ª Região"``."""
    if sigla.startswith("TRT-"):
        return f"Tribunal Regional do Trabalho da {sigla[4:]}ª Região"
    if sigla.startswith("TRF-"):
        return f"Tribunal Regional Federal da {sigla[4:]}ª Região"
    if sigla == "TJDFT":
        return "Tribunal de Justiça do Distrito Federal e dos Territórios"
    if sigla.startswith("TJ") and sigla[2:] in ESTADOS:
        return f"Tribunal de Justiça do Estado {ESTADOS[sigla[2:]]}"
    return sigla


NOME_MODALIDADE = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: "Seguro Garantia Judicial para Depósito Recursal",
    Modalidade.JUDICIAL_TRIBUTARIO: "Seguro Garantia Judicial Tributário",
    Modalidade.JUDICIAL_CIVEL: "Seguro Garantia Judicial Cível",
}
OBJETO_MODALIDADE = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: (
        "o depósito recursal exigido para a interposição de recurso na Justiça do Trabalho"
    ),
    Modalidade.JUDICIAL_TRIBUTARIO: "o débito tributário discutido em execução fiscal",
    Modalidade.JUDICIAL_CIVEL: "o cumprimento das obrigações discutidas em ação judicial cível",
}
ROTULO_CURTO_MODALIDADE = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: "Depósito Recursal Trabalhista",
    Modalidade.JUDICIAL_TRIBUTARIO: "Judicial Tributário",
    Modalidade.JUDICIAL_CIVEL: "Judicial Cível",
}
ROTULO_ALTERNATIVO_MODALIDADE = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: "garantia p/ depósito recursal (trabalhista)",
    Modalidade.JUDICIAL_TRIBUTARIO: "garantia em execução fiscal (judicial tributário)",
    Modalidade.JUDICIAL_CIVEL: "garantia judicial em ação cível",
}


# ----------------------------------------------------------------------
# Dados de entrada dos layouts
# ----------------------------------------------------------------------
class _Campos(NamedTuple):
    tomador_nome: str
    tomador_documento: str
    numero_processo: str
    modalidade: Modalidade
    valor_garantia: Decimal
    vigencia_inicio: date
    vigencia_meses: int
    tribunal: str


def _campos(proposta: Proposta) -> _Campos:
    pendentes = proposta.campos_pendentes()
    if pendentes:
        raise ValueError(f"Os layouts exigem proposta completa; faltam: {', '.join(pendentes)}")
    return _Campos(**proposta.model_dump())


@dataclass(frozen=True)
class DadosComplementares:
    """Informações realistas do documento que não fazem parte do gabarito."""

    numero_proposta: str
    data_emissao: date
    cidade_emissao: str
    juizo: str
    segurado: str
    corretora_nome: str
    corretora_cnpj: str
    responsavel: str
    email: str
    telefone: str


def _segurado(fake: Faker, modalidade: Modalidade, tribunal: str) -> str:
    if modalidade is Modalidade.DEPOSITO_RECURSAL_TRABALHISTA:
        return fake.name()
    if modalidade is Modalidade.JUDICIAL_TRIBUTARIO:
        if tribunal.startswith("TRF-"):
            return "União Federal (Fazenda Nacional)"
        if tribunal == "TJDFT":
            return "Distrito Federal (Fazenda Pública)"
        return f"Fazenda Pública do Estado {ESTADOS.get(tribunal[2:], '')}".strip()
    return fake.company()


def _juizo(fake: Faker, modalidade: Modalidade, tribunal: str) -> str:
    vara = f"{fake.random_int(1, 20)}ª Vara"
    cidade = fake.city()
    if tribunal.startswith("TRT-"):
        return f"{vara} do Trabalho de {cidade}"
    if tribunal.startswith("TRF-"):
        return f"{vara} Federal de Execuções Fiscais de {cidade}"
    if modalidade is Modalidade.JUDICIAL_TRIBUTARIO:
        return f"{vara} da Fazenda Pública de {cidade}"
    return f"{vara} Cível de {cidade}"


def gerar_complementares(fake: Faker, proposta: Proposta) -> DadosComplementares:
    """Gera os dados complementares de forma determinística a partir do ``fake`` semeado."""
    campos = _campos(proposta)
    data_emissao = campos.vigencia_inicio - timedelta(days=fake.random_int(1, 20))
    return DadosComplementares(
        numero_proposta=f"PRP-{data_emissao.year}-{fake.random_int(1, 999_999):06d}",
        data_emissao=data_emissao,
        cidade_emissao=fake.city(),
        juizo=_juizo(fake, campos.modalidade, campos.tribunal),
        segurado=_segurado(fake, campos.modalidade, campos.tribunal),
        corretora_nome=f"{fake.last_name()} Corretora de Seguros Ltda.",
        corretora_cnpj=fake.cnpj(),
        responsavel=fake.name(),
        email=fake.email(),
        telefone=fake.phone_number(),
    )


# ----------------------------------------------------------------------
# Layouts
# ----------------------------------------------------------------------
Layout = Callable[[Proposta, DadosComplementares, Faker], Documento]


def layout_formal(proposta: Proposta, extra: DadosComplementares, fake: Faker) -> Documento:
    c = _campos(proposta)
    meses_extenso = MESES_POR_EXTENSO.get(c.vigencia_meses)
    prazo = f"{c.vigencia_meses} meses"
    if meses_extenso:
        prazo = f"{c.vigencia_meses} ({meses_extenso}) meses"
    titulo = "PROPOSTA DE SEGURO GARANTIA JUDICIAL"
    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(f"Proposta nº {extra.numero_proposta}", "centro"),
        Espaco(),
        Secao("1. DA TOMADORA"),
        Paragrafo(
            f"{c.tomador_nome}, pessoa jurídica de direito privado, inscrita no CNPJ sob o "
            f"nº {c.tomador_documento}, doravante denominada TOMADORA, por intermédio de sua "
            f"corretora {extra.corretora_nome}, inscrita no CNPJ sob o nº "
            f"{extra.corretora_cnpj}, vem apresentar proposta de contratação de seguro "
            "garantia nos termos a seguir."
        ),
        Secao("2. DO OBJETO"),
        Paragrafo(
            f"O presente seguro, na modalidade {NOME_MODALIDADE[c.modalidade]}, tem por objeto "
            f"garantir {OBJETO_MODALIDADE[c.modalidade]}, nos autos do processo nº "
            f"{c.numero_processo}, em trâmite perante a {extra.juizo}, vinculada ao "
            f"{descrever_tribunal(c.tribunal)} ({c.tribunal}), figurando como segurado(a) "
            f"{extra.segurado}."
        ),
        Secao("3. DA IMPORTÂNCIA SEGURADA"),
        Paragrafo(
            "A importância segurada pretendida corresponde a "
            f"{formatar_moeda(c.valor_garantia)}, conforme valor fixado nos autos."
        ),
        Secao("4. DA VIGÊNCIA"),
        Paragrafo(
            f"A apólice vigorará pelo prazo de {prazo}, com início em "
            f"{formatar_data_extenso(c.vigencia_inicio)}."
        ),
        Secao("5. DAS DECLARAÇÕES"),
        Paragrafo(
            "A TOMADORA declara, sob as penas da lei, que as informações acima são verdadeiras "
            "e que está ciente das condições gerais e especiais aplicáveis ao seguro."
        ),
        Espaco(18),
        Paragrafo(
            f"{extra.cidade_emissao}, {formatar_data_extenso(extra.data_emissao)}.", "esquerda"
        ),
        Espaco(30),
        Paragrafo("_" * 45, "centro"),
        Paragrafo(c.tomador_nome, "centro"),
        Paragrafo("Representante legal", "centro"),
    )
    return Documento(layout="formal", titulo=titulo, fonte="serifa", blocos=blocos)


def layout_resumido(proposta: Proposta, extra: DadosComplementares, fake: Faker) -> Documento:
    c = _campos(proposta)
    titulo = "Solicitação de Cotação - Seguro Garantia Judicial"
    linhas = (
        ("Tomador", c.tomador_nome),
        ("CNPJ", c.tomador_documento),
        ("Modalidade", ROTULO_CURTO_MODALIDADE[c.modalidade]),
        ("Processo", c.numero_processo),
        ("Tribunal", c.tribunal),
        ("Importância segurada", formatar_moeda(c.valor_garantia)),
        ("Início da vigência", formatar_data(c.vigencia_inicio)),
        ("Prazo", f"{c.vigencia_meses} meses"),
        ("Segurado", extra.segurado),
        ("Corretora", extra.corretora_nome),
        ("Contato", f"{extra.responsavel} - {extra.telefone}"),
    )
    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(
            f"Ref.: {extra.numero_proposta} | Emitida em {formatar_data(extra.data_emissao)}",
            "centro",
        ),
        Espaco(),
        Tabela(linhas, grade=True),
        Espaco(),
        Paragrafo("Documento gerado automaticamente para fins de cotação.", "esquerda"),
    )
    return Documento(layout="resumido", titulo=titulo, fonte="sem_serifa", blocos=blocos)


def layout_fora_de_ordem(proposta: Proposta, extra: DadosComplementares, fake: Faker) -> Documento:
    c = _campos(proposta)
    titulo = "Ficha de Solicitação de Garantia"
    fim = calcular_fim_vigencia(c.vigencia_inicio, c.vigencia_meses)
    campos_embaralhados = [
        ("Fim da vigência", formatar_data(fim)),
        ("Documento do tomador (CNPJ)", "".join(ch for ch in c.tomador_documento if ch.isdigit())),
        ("Tipo de garantia", ROTULO_ALTERNATIVO_MODALIDADE[c.modalidade]),
        ("Segurado / beneficiário", extra.segurado),
        ("Início da vigência", formatar_data(c.vigencia_inicio)),
        ("Razão social", c.tomador_nome),
        ("Corretora", f"{extra.corretora_nome} (CNPJ {extra.corretora_cnpj})"),
        ("Data de emissão", formatar_data(extra.data_emissao)),
        ("Juízo", extra.juizo),
    ]
    fake.random.shuffle(campos_embaralhados)
    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(f"De: {extra.responsavel} <{extra.email}>", "esquerda"),
        Paragrafo(f"Assunto: garantia p/ processo {c.numero_processo}", "esquerda"),
        Espaco(),
        Paragrafo(
            "Prezados, solicitamos cotação de garantia no valor de "
            f"{formatar_moeda(c.valor_garantia, separador_milhar=False)} para o processo "
            f"acima, que tramita no {c.tribunal}. Seguem os dados:",
            "esquerda",
        ),
        Tabela(tuple(campos_embaralhados), grade=False),
        Espaco(),
        Paragrafo("Att.,", "esquerda"),
        Paragrafo(extra.responsavel, "esquerda"),
    )
    return Documento(layout="fora_de_ordem", titulo=titulo, fonte="monoespacada", blocos=blocos)


LAYOUTS: dict[str, Layout] = {
    "formal": layout_formal,
    "resumido": layout_resumido,
    "fora_de_ordem": layout_fora_de_ordem,
}
