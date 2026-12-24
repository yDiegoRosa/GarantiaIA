"""Geração em lote de propostas sintéticas: PDFs, gabaritos JSON e manifesto."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from faker import Faker

from app.synthetic.generator import SEED_PADRAO, GeradorSintetico
from app.synthetic.pdf import renderizar_pdf
from app.synthetic.templates import LAYOUTS, gerar_complementares

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
DIR_PDF_PADRAO = RAIZ_PROJETO / "data" / "synthetic"
DIR_GOLD_PADRAO = RAIZ_PROJETO / "data" / "gold"
PREFIXO = "proposta_"
MANIFESTO = "manifest.json"


@dataclass(frozen=True)
class ItemLote:
    id: str
    layout: str
    pdf: str
    gabarito: str
    txt: str | None = None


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


def gerar_lote(
    n: int,
    seed: int = SEED_PADRAO,
    dir_pdf: Path = DIR_PDF_PADRAO,
    dir_gold: Path = DIR_GOLD_PADRAO,
    layout: str | None = None,
    salvar_txt: bool = False,
    limpar: bool = True,
) -> list[ItemLote]:
    """Gera ``n`` propostas em PDF e o gabarito JSON de cada uma.

    Sem ``layout`` fixo, os layouts se alternam em rodízio (distribuição equilibrada).
    A mesma semente gera os mesmos PDFs e gabaritos, byte a byte.
    """
    if n < 1:
        raise ValueError("n deve ser maior ou igual a 1")
    if layout is not None and layout not in LAYOUTS:
        raise ValueError(f"Layout desconhecido: {layout!r}. Opções: {', '.join(LAYOUTS)}")

    dir_pdf.mkdir(parents=True, exist_ok=True)
    dir_gold.mkdir(parents=True, exist_ok=True)
    if limpar:
        _limpar_saidas_anteriores(dir_pdf, dir_gold)

    gerador = GeradorSintetico(seed=seed)
    # Fonte de aleatoriedade separada para os textos: não altera os valores do gabarito
    decorador = Faker("pt_BR")
    decorador.seed_instance(f"{seed}-layouts")

    nomes_layouts = list(LAYOUTS)
    largura = max(3, len(str(n)))
    itens: list[ItemLote] = []

    for indice in range(n):
        proposta = gerador.proposta()
        nome_layout = layout or nomes_layouts[indice % len(nomes_layouts)]
        complementares = gerar_complementares(decorador, proposta)
        documento = LAYOUTS[nome_layout](proposta, complementares, decorador)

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

        itens.append(ItemLote(doc_id, nome_layout, caminho_pdf.name, caminho_gold.name, nome_txt))

    manifesto = {"seed": seed, "n": n, "itens": [asdict(item) for item in itens]}
    (dir_pdf / MANIFESTO).write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return itens
