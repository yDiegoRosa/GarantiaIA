"""Layouts de texto das propostas sintéticas.

Cada layout recebe uma ``Proposta`` (completa ou com campos ``None``) e
``DadosComplementares`` (informações realistas que não fazem parte do gabarito,
como corretora, número da proposta e data de emissão, servindo de distratores)
e devolve um ``Documento`` neutro para renderização em PDF ou texto puro.

Layouts disponíveis:

- ``formal``: texto jurídico corrido, em seções numeradas, datas por extenso.
- ``resumido``: ficha em tabela, rótulos curtos e datas numéricas.
- ``fora_de_ordem``: e-mail/ficha com campos embaralhados, rótulos alternativos,
  CNPJ sem máscara, valor sem separador de milhar e vigência informada por
  datas de início e fim (o prazo em meses precisa ser deduzido quando ambas existem).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from dateutil.relativedelta import relativedelta
from faker import Faker

from app.schemas import Modalidade, Proposta
from app.synthetic.generator import DATA_FINAL_PADRAO, DATA_INICIAL_PADRAO
from app.synthetic.variacoes import (
    CARIMBOS_RUIDO,
    MODALIDADE_RUIDO,
    EstiloCampos,
    abreviar_texto,
    formatar_cnpj_variado,
    formatar_data_variada,
    formatar_moeda_variada,
    formatar_prazo_variado,
    formatar_processo_variado,
    formatar_tribunal_variado,
    inserir_quebra_de_linha,
)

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
    return formatar_moeda_variada(valor, "padrao" if separador_milhar else "sem_milhar")


def formatar_data(data: date) -> str:
    return formatar_data_variada(data, "barra")


def formatar_data_extenso(data: date) -> str:
    return formatar_data_variada(data, "extenso")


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

ESTILO_PADRAO_FORMAL = EstiloCampos(
    moeda="padrao",
    data="extenso",
    prazo="meses_extenso",
    cnpj="mascarado",
    processo="mascarado",
    tribunal="completo_com_sigla",
)
ESTILO_PADRAO_RESUMIDO = EstiloCampos(
    moeda="padrao",
    data="barra",
    prazo="meses",
    cnpj="mascarado",
    processo="mascarado",
    tribunal="sigla",
)
ESTILO_PADRAO_FORA_DE_ORDEM = EstiloCampos(
    moeda="sem_milhar",
    data="barra",
    prazo="meses",
    cnpj="digitos",
    processo="mascarado",
    tribunal="sigla",
)


# ----------------------------------------------------------------------
# Dados complementares (distratores fora do gabarito)
# ----------------------------------------------------------------------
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


def _segurado(fake: Faker, modalidade: Modalidade | None, tribunal: str | None) -> str:
    if modalidade is None:
        return "Parte credora indicada nos autos"
    if modalidade is Modalidade.DEPOSITO_RECURSAL_TRABALHISTA:
        return fake.name()
    if modalidade is Modalidade.JUDICIAL_TRIBUTARIO:
        if tribunal is None:
            return "Fazenda Pública competente"
        if tribunal.startswith("TRF-"):
            return "União Federal (Fazenda Nacional)"
        if tribunal == "TJDFT":
            return "Distrito Federal (Fazenda Pública)"
        return f"Fazenda Pública do Estado {ESTADOS.get(tribunal[2:], '')}".strip()
    return fake.company()


def _juizo(fake: Faker, modalidade: Modalidade | None, tribunal: str | None) -> str:
    vara = f"{fake.random_int(1, 20)}ª Vara"
    cidade = fake.city()
    if modalidade is None or tribunal is None:
        return "Juízo competente da comarca"
    if tribunal.startswith("TRT-"):
        return f"{vara} do Trabalho de {cidade}"
    if tribunal.startswith("TRF-"):
        return f"{vara} Federal de Execuções Fiscais de {cidade}"
    if modalidade is Modalidade.JUDICIAL_TRIBUTARIO:
        return f"{vara} da Fazenda Pública de {cidade}"
    return f"{vara} Cível de {cidade}"


def gerar_complementares(fake: Faker, proposta: Proposta) -> DadosComplementares:
    """Gera dados complementares determinísticos sem vazar campos ausentes do gabarito."""
    base_emissao = proposta.vigencia_inicio or fake.date_between_dates(
        DATA_INICIAL_PADRAO, DATA_FINAL_PADRAO
    )
    data_emissao = base_emissao - timedelta(days=fake.random_int(1, 20))
    return DadosComplementares(
        numero_proposta=f"PRP-{data_emissao.year}-{fake.random_int(1, 999_999):06d}",
        data_emissao=data_emissao,
        cidade_emissao=fake.city(),
        juizo=_juizo(fake, proposta.modalidade, proposta.tribunal),
        segurado=_segurado(fake, proposta.modalidade, proposta.tribunal),
        corretora_nome=f"{fake.last_name()} Corretora de Seguros Ltda.",
        corretora_cnpj=fake.cnpj(),
        responsavel=fake.name(),
        email=fake.email(),
        telefone=fake.phone_number(),
    )


def aplicar_ruido_documento(documento: Documento, proposta: Proposta, fake: Faker) -> Documento:
    """Aplica abreviações e quebras de linha artificiais simulando OCR/sistemas legados."""
    proteger = tuple(v for v in (proposta.tomador_nome,) if v)
    novos_blocos: list[Bloco] = [
        Paragrafo(fake.random_element(CARIMBOS_RUIDO), "esquerda"),
    ]
    for bloco in documento.blocos:
        match bloco:
            case Paragrafo(texto=texto, alinhamento=alinhamento):
                abreviado = abreviar_texto(texto, proteger=proteger)
                quebrado = inserir_quebra_de_linha(abreviado, fake)
                novos_blocos.append(Paragrafo(quebrado, alinhamento))
            case Secao(texto=texto):
                novos_blocos.append(Secao(abreviar_texto(texto, proteger=proteger)))
            case Tabela(linhas=linhas, grade=grade):
                novas_linhas = tuple(
                    (
                        abreviar_texto(rotulo, proteger=proteger),
                        abreviar_texto(valor, proteger=proteger),
                    )
                    for rotulo, valor in linhas
                )
                novos_blocos.append(Tabela(novas_linhas, grade=grade))
            case _:
                novos_blocos.append(bloco)
    return Documento(
        layout=documento.layout,
        titulo=documento.titulo,
        fonte=documento.fonte,
        blocos=tuple(novos_blocos),
    )


def _tribunal_texto(sigla: str, estilo: EstiloCampos) -> str:
    return formatar_tribunal_variado(sigla, descrever_tribunal(sigla), estilo.tribunal)


# ----------------------------------------------------------------------
# Layouts
# ----------------------------------------------------------------------
Layout = Callable[..., Documento]


def layout_formal(
    proposta: Proposta,
    extra: DadosComplementares,
    fake: Faker,
    estilo: EstiloCampos | None = None,
) -> Documento:
    e = estilo or ESTILO_PADRAO_FORMAL

    # 1. Tomadora
    corretora_trecho = (
        f"por intermédio de sua corretora {extra.corretora_nome}, inscrita no CNPJ sob o nº "
        f"{extra.corretora_cnpj}, vem apresentar proposta de contratação de seguro garantia "
        "nos termos a seguir."
    )
    if proposta.tomador_nome and proposta.tomador_documento:
        cnpj_txt = formatar_cnpj_variado(proposta.tomador_documento, e.cnpj)
        texto_tomadora = (
            f"{proposta.tomador_nome}, pessoa jurídica de direito privado, inscrita no CNPJ "
            f"sob o nº {cnpj_txt}, doravante denominada TOMADORA, {corretora_trecho}"
        )
    elif proposta.tomador_nome:
        texto_tomadora = (
            f"{proposta.tomador_nome}, pessoa jurídica de direito privado (CNPJ pendente de "
            f"confirmação cadastral), doravante denominada TOMADORA, {corretora_trecho}"
        )
    elif proposta.tomador_documento:
        cnpj_txt = formatar_cnpj_variado(proposta.tomador_documento, e.cnpj)
        texto_tomadora = (
            f"Proponente pessoa jurídica inscrita no CNPJ sob o nº {cnpj_txt} (razão social "
            f"em atualização cadastral), doravante denominada TOMADORA, {corretora_trecho}"
        )
    else:
        texto_tomadora = f"Proponente pessoa jurídica com cadastro pendente, {corretora_trecho}"

    # 2. Objeto
    if proposta.modalidade:
        nome_mod = (
            MODALIDADE_RUIDO[proposta.modalidade]
            if e.ruido
            else NOME_MODALIDADE[proposta.modalidade]
        )
        trecho_mod = (
            f"O presente seguro, na modalidade {nome_mod}, tem por objeto "
            f"garantir {OBJETO_MODALIDADE[proposta.modalidade]}"
        )
    else:
        trecho_mod = (
            "O presente seguro tem por objeto prestar garantia em demanda judicial "
            "(modalidade pendente de enquadramento)"
        )

    if proposta.numero_processo:
        proc_txt = formatar_processo_variado(proposta.numero_processo, e.processo)
        trecho_proc = f"nos autos do processo nº {proc_txt}"
    else:
        trecho_proc = "em medida judicial ainda sem numeração de processo atribuída"

    if proposta.tribunal:
        trecho_trib = (
            f"em trâmite perante a {extra.juizo}, vinculada ao "
            f"{_tribunal_texto(proposta.tribunal, e)}"
        )
    else:
        trecho_trib = f"perante o {extra.juizo} (órgão julgador pendente de distribuição)"

    texto_objeto = (
        f"{trecho_mod}, {trecho_proc}, {trecho_trib}, figurando como segurado(a) {extra.segurado}."
    )

    # 3. Importância segurada
    if proposta.valor_garantia is not None:
        valor_txt = formatar_moeda_variada(proposta.valor_garantia, e.moeda)
        texto_valor = (
            f"A importância segurada pretendida corresponde a {valor_txt}, "
            "conforme valor fixado nos autos."
        )
    else:
        texto_valor = (
            "A importância segurada encontra-se pendente de apuração contábil nos autos, "
            "devendo ser informada antes da emissão definitiva."
        )

    # 4. Vigência
    if proposta.vigencia_inicio and proposta.vigencia_meses:
        prazo_txt = formatar_prazo_variado(proposta.vigencia_meses, e.prazo)
        inicio_txt = formatar_data_variada(proposta.vigencia_inicio, e.data)
        texto_vigencia = (
            f"A apólice vigorará pelo prazo de {prazo_txt}, com início em {inicio_txt}."
        )
    elif proposta.vigencia_inicio:
        inicio_txt = formatar_data_variada(proposta.vigencia_inicio, e.data)
        texto_vigencia = (
            f"A apólice terá início em {inicio_txt}, permanecendo vigente até ulterior "
            "deliberação judicial, sem prazo determinado."
        )
    elif proposta.vigencia_meses:
        prazo_txt = formatar_prazo_variado(proposta.vigencia_meses, e.prazo)
        texto_vigencia = (
            f"A apólice vigorará pelo prazo de {prazo_txt}, com data de início pendente "
            "de homologação."
        )
    else:
        texto_vigencia = (
            "O início e o prazo de vigência serão definidos após despacho de admissibilidade."
        )

    assinante = proposta.tomador_nome or "Proponente (Tomadora)"
    titulo = "PROPOSTA DE SEGURO GARANTIA JUDICIAL"
    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(f"Proposta nº {extra.numero_proposta}", "centro"),
        Espaco(),
        Secao("1. DA TOMADORA"),
        Paragrafo(texto_tomadora),
        Secao("2. DO OBJETO"),
        Paragrafo(texto_objeto),
        Secao("3. DA IMPORTÂNCIA SEGURADA"),
        Paragrafo(texto_valor),
        Secao("4. DA VIGÊNCIA"),
        Paragrafo(texto_vigencia),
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
        Paragrafo(assinante, "centro"),
        Paragrafo("Representante legal", "centro"),
    )
    doc = Documento(layout="formal", titulo=titulo, fonte="serifa", blocos=blocos)
    return aplicar_ruido_documento(doc, proposta, fake) if e.ruido else doc


def layout_resumido(
    proposta: Proposta,
    extra: DadosComplementares,
    fake: Faker,
    estilo: EstiloCampos | None = None,
) -> Documento:
    e = estilo or ESTILO_PADRAO_RESUMIDO
    titulo = "Solicitação de Cotação - Seguro Garantia Judicial"
    marcadores_ausente = ("Não informado", "A confirmar", "—")

    def _adicionar(destino: list[tuple[str, str]], rotulo: str, valor: str | None) -> None:
        if valor is not None:
            destino.append((rotulo, valor))
        elif fake.random_int(0, 1) == 1:
            destino.append((rotulo, fake.random_element(marcadores_ausente)))

    linhas: list[tuple[str, str]] = []
    _adicionar(linhas, "Tomador", proposta.tomador_nome)
    _adicionar(
        linhas,
        "CNPJ",
        formatar_cnpj_variado(proposta.tomador_documento, e.cnpj)
        if proposta.tomador_documento
        else None,
    )
    _adicionar(
        linhas,
        "Modalidade",
        (
            MODALIDADE_RUIDO[proposta.modalidade]
            if e.ruido
            else ROTULO_CURTO_MODALIDADE[proposta.modalidade]
        )
        if proposta.modalidade
        else None,
    )
    _adicionar(
        linhas,
        "Processo",
        formatar_processo_variado(proposta.numero_processo, e.processo)
        if proposta.numero_processo
        else None,
    )
    _adicionar(
        linhas,
        "Tribunal",
        _tribunal_texto(proposta.tribunal, e) if proposta.tribunal else None,
    )
    _adicionar(
        linhas,
        "Importância segurada",
        formatar_moeda_variada(proposta.valor_garantia, e.moeda)
        if proposta.valor_garantia is not None
        else None,
    )
    _adicionar(
        linhas,
        "Início da vigência",
        formatar_data_variada(proposta.vigencia_inicio, e.data)
        if proposta.vigencia_inicio
        else None,
    )
    _adicionar(
        linhas,
        "Prazo",
        formatar_prazo_variado(proposta.vigencia_meses, e.prazo)
        if proposta.vigencia_meses
        else None,
    )
    linhas.extend(
        [
            ("Segurado", extra.segurado),
            ("Corretora", f"{extra.corretora_nome} (CNPJ {extra.corretora_cnpj})"),
            ("Contato", f"{extra.responsavel} - {extra.telefone}"),
        ]
    )

    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(
            f"Ref.: {extra.numero_proposta} | Emitida em {formatar_data(extra.data_emissao)}",
            "centro",
        ),
        Espaco(),
        Tabela(tuple(linhas), grade=True),
        Espaco(),
        Paragrafo("Documento gerado automaticamente para fins de cotação.", "esquerda"),
    )
    doc = Documento(layout="resumido", titulo=titulo, fonte="sem_serifa", blocos=blocos)
    return aplicar_ruido_documento(doc, proposta, fake) if e.ruido else doc


def layout_fora_de_ordem(
    proposta: Proposta,
    extra: DadosComplementares,
    fake: Faker,
    estilo: EstiloCampos | None = None,
) -> Documento:
    e = estilo or ESTILO_PADRAO_FORA_DE_ORDEM
    titulo = "Ficha de Solicitação de Garantia"

    campos_embaralhados: list[tuple[str, str]] = [
        ("Segurado / beneficiário", extra.segurado),
        ("Corretora", f"{extra.corretora_nome} (CNPJ {extra.corretora_cnpj})"),
        ("Data de emissão", formatar_data(extra.data_emissao)),
        ("Juízo", extra.juizo),
    ]

    if proposta.tomador_nome:
        campos_embaralhados.append(("Razão social", proposta.tomador_nome))
    if proposta.tomador_documento:
        campos_embaralhados.append(
            (
                "Documento do tomador (CNPJ)",
                formatar_cnpj_variado(proposta.tomador_documento, e.cnpj),
            )
        )
    if proposta.modalidade:
        rotulo_mod = (
            MODALIDADE_RUIDO[proposta.modalidade]
            if e.ruido
            else ROTULO_ALTERNATIVO_MODALIDADE[proposta.modalidade]
        )
        campos_embaralhados.append(("Tipo de garantia", rotulo_mod))

    if proposta.vigencia_inicio and proposta.vigencia_meses:
        fim = calcular_fim_vigencia(proposta.vigencia_inicio, proposta.vigencia_meses)
        campos_embaralhados.append(
            ("Início da vigência", formatar_data_variada(proposta.vigencia_inicio, e.data))
        )
        campos_embaralhados.append(("Fim da vigência", formatar_data_variada(fim, e.data)))
    elif proposta.vigencia_inicio:
        campos_embaralhados.append(
            ("Início da vigência", formatar_data_variada(proposta.vigencia_inicio, e.data))
        )
        campos_embaralhados.append(("Fim da vigência", "em aberto"))
    elif proposta.vigencia_meses:
        campos_embaralhados.append(
            ("Prazo de vigência", formatar_prazo_variado(proposta.vigencia_meses, e.prazo))
        )
        campos_embaralhados.append(("Início da vigência", "a definir"))

    fake.random.shuffle(campos_embaralhados)

    if proposta.numero_processo:
        assunto = (
            f"Assunto: garantia p/ processo "
            f"{formatar_processo_variado(proposta.numero_processo, e.processo)}"
        )
        ref_proc = "para o processo acima"
    else:
        assunto = f"Assunto: cotação preliminar de garantia ({extra.numero_proposta})"
        ref_proc = "para medida judicial ainda não distribuída"

    trecho_valor = (
        f"no valor de {formatar_moeda_variada(proposta.valor_garantia, e.moeda)}"
        if proposta.valor_garantia is not None
        else "com importância segurada ainda em apuração"
    )
    trecho_trib = (
        f"que tramita no {_tribunal_texto(proposta.tribunal, e)}"
        if proposta.tribunal
        else "com órgão julgador pendente de definição"
    )

    blocos: tuple[Bloco, ...] = (
        Titulo(titulo),
        Paragrafo(f"De: {extra.responsavel} <{extra.email}>", "esquerda"),
        Paragrafo(assunto, "esquerda"),
        Espaco(),
        Paragrafo(
            f"Prezados, solicitamos cotação de garantia {trecho_valor} {ref_proc}, "
            f"{trecho_trib}. Seguem os dados:",
            "esquerda",
        ),
        Tabela(tuple(campos_embaralhados), grade=False),
        Espaco(),
        Paragrafo("Att.,", "esquerda"),
        Paragrafo(extra.responsavel, "esquerda"),
    )
    doc = Documento(layout="fora_de_ordem", titulo=titulo, fonte="monoespacada", blocos=blocos)
    return aplicar_ruido_documento(doc, proposta, fake) if e.ruido else doc


LAYOUTS: dict[str, Layout] = {
    "formal": layout_formal,
    "resumido": layout_resumido,
    "fora_de_ordem": layout_fora_de_ordem,
}
