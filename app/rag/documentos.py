"""Documentos públicos da base de conhecimento e sua divisão em trechos citáveis.

As normas são divididas por artigo e o manual por página, para a citação apontar um lugar que
a pessoa consiga conferir no original.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

DIR_CONHECIMENTO = Path(__file__).resolve().parents[2] / "data" / "conhecimento"
DIR_ORIGINAIS = DIR_CONHECIMENTO / "originais"


@dataclass(frozen=True)
class Fonte:
    id: str
    titulo: str
    arquivo: str
    url: str
    por_artigo: bool = True


@dataclass(frozen=True)
class Trecho:
    """Pedaço de um documento. ``local`` é o artigo ou a página."""

    id: str
    fonte: str
    local: str
    texto: str


FONTES = {
    f.id: f
    for f in (
        Fonte(
            id="susep_662_2022",
            titulo="Circular SUSEP nº 662/2022",
            arquivo="susep_662_2022.pdf",
            url="https://ufsj.edu.br/portal2-repositorio/File/proad/circular%20SUSEP%20662-2022.pdf",
        ),
        Fonte(
            id="tst_ato_1_2019",
            titulo="Ato Conjunto TST.CSJT.CGJT nº 1/2019 (republicado em 2020)",
            arquivo="tst_ato_1_2019.pdf",
            url="https://www.migalhas.com.br/arquivos/2023/12/2A4E4A271CB696_2019_atc0001_tst_csjt_cgjt_rep.pdf",
        ),
        Fonte(
            id="pgfn_2044_2024",
            titulo="Portaria PGFN/MF nº 2.044/2024 (arts. 1º e 2º)",
            arquivo="pgfn_2044_2024_trecho.txt",
            url="https://www.ibet.com.br/portaria-pgfn-2-044-2024-seguro-garantia-regulamentacao-do-oferecimento-e-aceitacao/",
        ),
        Fonte(
            id="susep_manual_2023",
            titulo="Manual de Seguro Garantia da SUSEP (2023)",
            arquivo="susep_manual_2023.pdf",
            url="https://www.gov.br/susep/pt-br/arquivos/manual-seguro-garantia.pdf",
            por_artigo=False,
        ),
    )
}

# Cabeçalhos e rodapés repetidos em todas as páginas
_RUIDO_RE = re.compile(
    r"^(NORMA - Circular 662 .*|Manual Seguro Garantia|2023|\d{1,2}"
    r"|Fonte: Diário Eletrônico da Justiça do Trabalho.*|Brasília, DF, n\. 3002.*)$"
)
_ARTIGO_RE = re.compile(r"^Art\. ?(\d+)[º°.]")
_INICIO_ITEM_RE = re.compile(r"^(Art\.|§|Parágrafo único|[IVXL]+ ?[-–]|[a-z]\)|\d+[º°] )")
# Assinaturas e data de publicação, depois do último artigo
_FIM_DA_NORMA_RE = re.compile(r"^(Documento assinado eletronicamente|JOÃO BATISTA BRITO PEREIRA)")
# A capa e o sumário não respondem nada
_PAGINAS_SEM_CONTEUDO = 2


def _ler_paginas(caminho: Path) -> list[list[str]]:
    """Linhas de cada página, sem cabeçalho e rodapé."""
    if caminho.suffix == ".txt":
        paginas = [caminho.read_text(encoding="utf-8")]
    else:
        with pdfplumber.open(caminho) as pdf:
            paginas = [pagina.extract_text() or "" for pagina in pdf.pages]
    return [
        [linha for linha in map(str.strip, texto.splitlines()) if not _RUIDO_RE.match(linha)]
        for texto in paginas
    ]


def _juntar_linhas(linhas: list[str]) -> str:
    """Desfaz as quebras de linha da página, mantendo um inciso ou parágrafo por linha."""
    itens: list[str] = []
    for linha in linhas:
        if itens and not _INICIO_ITEM_RE.match(linha):
            itens[-1] += f" {linha}"
        else:
            itens.append(linha)
    return "\n".join(itens)


def _dividir_por_artigo(paginas: list[list[str]]) -> Iterator[tuple[str, str]]:
    linhas: list[str] = []
    for pagina in paginas:
        # O PDF da circular repete no topo da página a última linha da página anterior
        linhas += pagina[1:] if linhas and pagina and pagina[0] == linhas[-1] else pagina

    artigo, corpo = None, []
    for linha in linhas:
        if _FIM_DA_NORMA_RE.match(linha):
            break
        inicio = _ARTIGO_RE.match(linha)
        if inicio:
            if artigo:
                yield artigo, _juntar_linhas(_sem_titulos(corpo))
            artigo, corpo = f"art. {inicio.group(1)}", []
        corpo.append(linha)
    if artigo:
        yield artigo, _juntar_linhas(_sem_titulos(corpo))


def _sem_titulos(linhas: list[str]) -> list[str]:
    """Tira do fim do artigo o título da seção seguinte, que vem depois do ponto final."""
    fim = len(linhas)
    while fim > 1 and not linhas[fim - 1].endswith((".", ";", ")")):
        fim -= 1
    return linhas[:fim]


def dividir(fonte: Fonte, diretorio: Path = DIR_ORIGINAIS) -> list[Trecho]:
    """Trechos citáveis de um documento, na ordem em que aparecem."""
    paginas = _ler_paginas(diretorio / fonte.arquivo)
    if fonte.por_artigo:
        partes = list(_dividir_por_artigo(paginas))
    else:
        partes = [
            (f"p. {numero}", _juntar_linhas(linhas))
            for numero, linhas in enumerate(paginas, start=1)
            if numero > _PAGINAS_SEM_CONTEUDO and linhas
        ]
    return [
        Trecho(
            id=f"{fonte.id}:{local.split()[-1]}",
            fonte=fonte.id,
            local=local,
            texto=texto,
        )
        for local, texto in partes
    ]
