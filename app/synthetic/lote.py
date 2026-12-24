"""Geração em lote de propostas sintéticas: PDFs, gabaritos JSON e manifesto."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from faker import Faker

from app.synthetic.generator import SEED_PADRAO, GeradorSintetico
from app.synthetic.pdf import renderizar_pdf
from app.synthetic.templates import LAYOUTS, gerar_complementares
from app.synthetic.variacoes import COMBINACOES_CAMPOS_AUSENTES, omitir_campos, sortear_estilo

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
DIR_PDF_PADRAO = RAIZ_PROJETO / "data" / "synthetic"
DIR_GOLD_PADRAO = RAIZ_PROJETO / "data" / "gold"
PREFIXO = "proposta_"
MANIFESTO = "manifest.json"

TAXA_CAMPOS_AUSENTES_PADRAO = 0.20
TAXA_VARIACAO_PADRAO = 0.50
TAXA_RUIDO_PADRAO = 0.40


@dataclass(frozen=True)
class ItemLote:
    id: str
    layout: str
    pdf: str
    gabarito: str
    txt: str | None = None
    campos_nulos: list[str] = field(default_factory=list)
    variado: bool = False
    ruido: bool = False


def _validar_taxa(nome: str, valor: float) -> None:
    if not 0.0 <= valor <= 1.0:
        raise ValueError(f"{nome} deve estar entre 0.0 e 1.0 (recebido: {valor})")


def _limpar_saidas_anteriores(dir_pdf: Path, dir_gold: Path) -> None:
    """Remove apenas arquivos gerados por execuções anteriores (proposta_* e manifesto)."""
    antigos = [
        *dir_pdf.glob(f"{PREFIXO}*.pdf"),
        *dir_pdf.glob(f"{PREFIXO}*.txt"),
        *dir_gold.glob(f"{PREFIXO}*.json"),
        dir_pdf / MANIFESTO,
    ]
    for arquivo in antigos:
        arquivo.unlink(missing_ok=True)


def _sortear_indices(fake: Faker, total: int, taxa: float) -> set[int]:
    qtd = round(total * taxa)
    if qtd <= 0:
        return set()
    return set(fake.random.sample(range(total), min(total, qtd)))


def gerar_lote(
    n: int,
    seed: int = SEED_PADRAO,
    dir_pdf: Path = DIR_PDF_PADRAO,
    dir_gold: Path = DIR_GOLD_PADRAO,
    layout: str | None = None,
    salvar_txt: bool = False,
    limpar: bool = True,
    taxa_campos_ausentes: float = TAXA_CAMPOS_AUSENTES_PADRAO,
    taxa_variacao: float = TAXA_VARIACAO_PADRAO,
    taxa_ruido: float = TAXA_RUIDO_PADRAO,
) -> list[ItemLote]:
    """Gera ``n`` propostas em PDF e o gabarito JSON de cada uma.

    Por padrão:
    - cerca de 20% dos documentos têm ao menos um campo ``null`` no gabarito;
    - 50% usam variações de formatação de valores, datas, prazos, CNPJs e tribunais;
    - 40% incluem ruído textual (abreviações e quebras de linha).

    A mesma semente gera exatamente os mesmos PDFs e gabaritos, byte a byte.
    """
    if n < 1:
        raise ValueError("n deve ser maior ou igual a 1")
    if layout is not None and layout not in LAYOUTS:
        raise ValueError(f"Layout desconhecido: {layout!r}. Opções: {', '.join(LAYOUTS)}")
    _validar_taxa("taxa_campos_ausentes", taxa_campos_ausentes)
    _validar_taxa("taxa_variacao", taxa_variacao)
    _validar_taxa("taxa_ruido", taxa_ruido)

    dir_pdf.mkdir(parents=True, exist_ok=True)
    dir_gold.mkdir(parents=True, exist_ok=True)
    if limpar:
        _limpar_saidas_anteriores(dir_pdf, dir_gold)

    gerador = GeradorSintetico(seed=seed)
    decorador = Faker("pt_BR")
    decorador.seed_instance(f"{seed}-layouts")

    indices_incompletos = _sortear_indices(decorador, n, taxa_campos_ausentes)
    indices_variados = _sortear_indices(decorador, n, taxa_variacao)
    indices_ruido = _sortear_indices(decorador, n, taxa_ruido)

    combinacoes = list(COMBINACOES_CAMPOS_AUSENTES)
    decorador.random.shuffle(combinacoes)

    nomes_layouts = list(LAYOUTS)
    largura = max(3, len(str(n)))
    itens: list[ItemLote] = []
    contador_incompletos = 0

    for indice in range(n):
        proposta = gerador.proposta()
        if indice in indices_incompletos:
            campos_omitidos = combinacoes[contador_incompletos % len(combinacoes)]
            contador_incompletos += 1
            proposta = omitir_campos(proposta, campos_omitidos)

        nome_layout = layout or nomes_layouts[indice % len(nomes_layouts)]
        tem_variacao = indice in indices_variados
        tem_ruido = indice in indices_ruido

        estilo = None
        if tem_variacao:
            estilo = sortear_estilo(decorador, nome_layout, ruido=tem_ruido)
        elif tem_ruido:
            from app.synthetic.templates import (
                ESTILO_PADRAO_FORA_DE_ORDEM,
                ESTILO_PADRAO_FORMAL,
                ESTILO_PADRAO_RESUMIDO,
            )
            from app.synthetic.variacoes import EstiloCampos

            padrao = {
                "formal": ESTILO_PADRAO_FORMAL,
                "resumido": ESTILO_PADRAO_RESUMIDO,
                "fora_de_ordem": ESTILO_PADRAO_FORA_DE_ORDEM,
            }[nome_layout]
            estilo = EstiloCampos(**{**asdict(padrao), "ruido": True})

        complementares = gerar_complementares(decorador, proposta)
        documento = LAYOUTS[nome_layout](proposta, complementares, decorador, estilo=estilo)

        doc_id = f"{PREFIXO}{indice + 1:0{largura}d}"
        caminho_pdf = dir_pdf / f"{doc_id}.pdf"
        renderizar_pdf(documento, caminho_pdf)

        caminho_gold = dir_gold / f"{doc_id}.json"
        gabarito = json.dumps(proposta.model_dump(mode="json"), ensure_ascii=False, indent=2)
        caminho_gold.write_text(gabarito + "\n", encoding="utf-8")

        nome_txt = None
        if salvar_txt:
            nome_txt = f"{doc_id}.txt"
            (dir_pdf / nome_txt).write_text(documento.texto(), encoding="utf-8")

        itens.append(
            ItemLote(
                id=doc_id,
                layout=nome_layout,
                pdf=caminho_pdf.name,
                gabarito=caminho_gold.name,
                txt=nome_txt,
                campos_nulos=proposta.campos_pendentes(),
                variado=tem_variacao,
                ruido=tem_ruido,
            )
        )

    manifesto = {
        "seed": seed,
        "n": n,
        "taxa_campos_ausentes": taxa_campos_ausentes,
        "taxa_variacao": taxa_variacao,
        "taxa_ruido": taxa_ruido,
        "itens": [asdict(item) for item in itens],
    }
    (dir_pdf / MANIFESTO).write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return itens
