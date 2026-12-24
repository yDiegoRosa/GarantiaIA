"""Testes dos layouts de texto e da renderização em PDF."""

import io
from datetime import date
from decimal import Decimal

import pdfplumber
import pytest
from faker import Faker

from app.schemas import Proposta
from app.synthetic.generator import GeradorSintetico
from app.synthetic.pdf import renderizar_pdf
from app.synthetic.templates import (
    LAYOUTS,
    DadosComplementares,
    Documento,
    Tabela,
    calcular_fim_vigencia,
    descrever_tribunal,
    formatar_data,
    formatar_data_extenso,
    formatar_moeda,
    gerar_complementares,
)


def _montar(layout: str, seed: int = 3) -> tuple[Proposta, DadosComplementares, Documento]:
    proposta = GeradorSintetico(seed=seed).proposta()
    fake = Faker("pt_BR")
    fake.seed_instance(seed)
    extra = gerar_complementares(fake, proposta)
    return proposta, extra, LAYOUTS[layout](proposta, extra, fake)


def _normalizar(texto: str) -> str:
    return " ".join(texto.split())


# Formatação ------------------------------------------------------------
def test_formatacao_pt_br() -> None:
    assert formatar_moeda(Decimal("1366552.77")) == "R$ 1.366.552,77"
    assert formatar_moeda(Decimal("1366552.77"), separador_milhar=False) == "R$ 1366552,77"
    assert formatar_moeda(Decimal("5000.00")) == "R$ 5.000,00"
    assert formatar_data(date(2026, 1, 5)) == "05/01/2026"
    assert formatar_data_extenso(date(2026, 1, 1)) == "1º de janeiro de 2026"
    assert formatar_data_extenso(date(2025, 6, 19)) == "19 de junho de 2025"
    assert calcular_fim_vigencia(date(2026, 1, 15), 12) == date(2027, 1, 15)


@pytest.mark.parametrize(
    ("sigla", "descricao"),
    [
        ("TRT-1", "Tribunal Regional do Trabalho da 1ª Região"),
        ("TRF-3", "Tribunal Regional Federal da 3ª Região"),
        ("TJSP", "Tribunal de Justiça do Estado de São Paulo"),
        ("TJBA", "Tribunal de Justiça do Estado da Bahia"),
        ("TJDFT", "Tribunal de Justiça do Distrito Federal e dos Territórios"),
    ],
)
def test_descrever_tribunal(sigla: str, descricao: str) -> None:
    assert descrever_tribunal(sigla) == descricao


# Layouts ------------------------------------------------------------------
def test_ha_pelo_menos_tres_layouts() -> None:
    assert {"formal", "resumido", "fora_de_ordem"} <= set(LAYOUTS)


def test_layout_formal() -> None:
    p, extra, doc = _montar("formal")
    texto = doc.texto()

    assert doc.fonte == "serifa"
    assert "PROPOSTA DE SEGURO GARANTIA JUDICIAL" in texto
    assert p.tomador_nome and p.tomador_nome in texto
    assert p.tomador_documento and p.tomador_documento in texto
    assert p.numero_processo and p.numero_processo in texto
    assert p.valor_garantia and formatar_moeda(p.valor_garantia) in texto
    assert p.vigencia_inicio and formatar_data_extenso(p.vigencia_inicio) in texto
    assert f"pelo prazo de {p.vigencia_meses} (" in texto
    assert f"({p.tribunal})" in texto
    assert extra.corretora_cnpj in texto  # distrator


def test_layout_resumido() -> None:
    p, _, doc = _montar("resumido")
    texto = doc.texto()

    assert any(isinstance(b, Tabela) and b.grade for b in doc.blocos)
    assert f"CNPJ: {p.tomador_documento}" in texto
    assert f"Processo: {p.numero_processo}" in texto
    assert f"Tribunal: {p.tribunal}" in texto
    assert p.vigencia_inicio and f"Início da vigência: {formatar_data(p.vigencia_inicio)}" in texto
    assert f"Prazo: {p.vigencia_meses} meses" in texto


def test_layout_fora_de_ordem() -> None:
    p, extra, doc = _montar("fora_de_ordem")
    texto = doc.texto()
    assert p.tomador_documento and p.valor_garantia and p.vigencia_inicio and p.vigencia_meses
    cnpj_sem_mascara = "".join(ch for ch in p.tomador_documento if ch.isdigit())
    fim = calcular_fim_vigencia(p.vigencia_inicio, p.vigencia_meses)

    assert doc.fonte == "monoespacada"
    assert cnpj_sem_mascara in texto
    assert p.tomador_documento not in texto
    assert formatar_moeda(p.valor_garantia, separador_milhar=False) in texto
    assert f"Início da vigência: {formatar_data(p.vigencia_inicio)}" in texto
    assert f"Fim da vigência: {formatar_data(fim)}" in texto
    assert f"{p.vigencia_meses} meses" not in texto  # prazo precisa ser deduzido
    assert extra.corretora_cnpj in texto


def test_fora_de_ordem_embaralha_os_campos() -> None:
    ordens = set()
    for seed in range(1, 8):
        _, _, doc = _montar("fora_de_ordem", seed=seed)
        tabela = next(b for b in doc.blocos if isinstance(b, Tabela))
        ordens.add(tuple(rotulo for rotulo, _ in tabela.linhas))

    assert len(ordens) > 1


def test_layouts_geram_textos_distintos() -> None:
    textos = {_montar(nome)[2].texto() for nome in LAYOUTS}
    assert len(textos) == len(LAYOUTS)


def test_layout_exige_proposta_completa() -> None:
    _, extra, _ = _montar("formal")
    with pytest.raises(ValueError, match="faltam"):
        LAYOUTS["formal"](Proposta(), extra, Faker("pt_BR"))


# PDF ----------------------------------------------------------------------
@pytest.mark.parametrize("layout", list(LAYOUTS))
def test_pdf_tem_texto_extraivel(layout: str) -> None:
    p, _, doc = _montar(layout)
    buffer = io.BytesIO()
    renderizar_pdf(doc, buffer)
    buffer.seek(0)

    with pdfplumber.open(buffer) as pdf:
        texto = _normalizar(" ".join(pagina.extract_text() or "" for pagina in pdf.pages))

    assert p.tomador_nome and _normalizar(p.tomador_nome) in texto
    assert p.numero_processo and p.numero_processo in texto
    assert p.tribunal and p.tribunal in texto
    assert "dados são fictícios" in texto


def test_pdf_reproduzivel_byte_a_byte() -> None:
    _, _, doc = _montar("formal")
    primeiro, segundo = io.BytesIO(), io.BytesIO()
    renderizar_pdf(doc, primeiro)
    renderizar_pdf(doc, segundo)

    assert primeiro.getvalue().startswith(b"%PDF")
    assert primeiro.getvalue() == segundo.getvalue()
