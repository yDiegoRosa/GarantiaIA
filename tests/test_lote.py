"""Testes da geração em lote, casos difíceis, consistência PDF-gabarito e reprodutibilidade."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pdfplumber
import pytest

from app.schemas import Proposta
from app.synthetic.lote import MANIFESTO, gerar_lote
from app.synthetic.templates import LAYOUTS
from app.synthetic.verificacao import verificar_consistencia_texto

RAIZ = Path(__file__).resolve().parents[1]


def _ler_pdf(caminho: Path) -> str:
    with pdfplumber.open(caminho) as pdf:
        return "\n".join(pagina.extract_text() or "" for pagina in pdf.pages)


def test_gera_pdfs_gabaritos_casos_dificeis_e_consistencia(tmp_path: Path) -> None:
    """Confere par PDF/JSON, ~20% com campo null, variações/ruído e consistência gabarito-PDF."""
    dir_pdf, dir_gold = tmp_path / "pdf", tmp_path / "gold"
    n = 20
    itens = gerar_lote(n=n, seed=42, dir_pdf=dir_pdf, dir_gold=dir_gold, salvar_txt=True)

    pdfs = sorted(dir_pdf.glob("*.pdf"))
    gabaritos = sorted(dir_gold.glob("*.json"))
    assert [p.stem for p in pdfs] == [g.stem for g in gabaritos]
    assert len(pdfs) == n
    assert all(p.read_bytes().startswith(b"%PDF") for p in pdfs)
    assert set(Counter(i.layout for i in itens)) == set(LAYOUTS)

    com_null = 0
    campos_nulos_vistos: set[str] = set()
    for item in itens:
        caminho_pdf = dir_pdf / item.pdf
        caminho_gold = dir_gold / item.gabarito
        proposta = Proposta.model_validate_json(caminho_gold.read_text(encoding="utf-8"))

        pendentes = proposta.campos_pendentes()
        assert pendentes == item.campos_nulos
        if pendentes:
            com_null += 1
            campos_nulos_vistos.update(pendentes)

        # Gabarito deve bater com o texto extraído do PDF e com o .txt
        texto_pdf = _ler_pdf(caminho_pdf)
        erros_pdf = verificar_consistencia_texto(proposta, texto_pdf)
        assert erros_pdf == [], f"Divergência no PDF {item.id} ({item.layout}): {erros_pdf}"

        assert item.txt is not None
        texto_txt = (dir_pdf / item.txt).read_text(encoding="utf-8")
        assert verificar_consistencia_texto(proposta, texto_txt) == []

    # Cerca de 20% dos documentos devem ter pelo menos um campo null (4 em 20 = 20%)
    proporcao_null = com_null / n
    assert 0.15 <= proporcao_null <= 0.25
    assert len(campos_nulos_vistos) >= 3
    assert any(i.variado for i in itens)
    assert any(i.ruido for i in itens)

    manifesto = json.loads((dir_pdf / MANIFESTO).read_text(encoding="utf-8"))
    assert manifesto["seed"] == 42
    assert manifesto["taxa_campos_ausentes"] == 0.20
    assert [i["id"] for i in manifesto["itens"]] == [i.id for i in itens]


def test_lote_sem_nulos_quando_taxa_zero(tmp_path: Path) -> None:
    dir_pdf, dir_gold = tmp_path / "pdf", tmp_path / "gold"
    gerar_lote(n=6, seed=1, dir_pdf=dir_pdf, dir_gold=dir_gold, taxa_campos_ausentes=0.0)

    for gabarito in sorted(dir_gold.glob("*.json")):
        proposta = Proposta.model_validate_json(gabarito.read_text(encoding="utf-8"))
        assert proposta.campos_pendentes() == []


def test_lote_reproduzivel_com_mesma_semente(tmp_path: Path) -> None:
    itens_a = gerar_lote(n=10, seed=9, dir_pdf=tmp_path / "a", dir_gold=tmp_path / "ga")
    itens_b = gerar_lote(n=10, seed=9, dir_pdf=tmp_path / "b", dir_gold=tmp_path / "gb")

    assert itens_a == itens_b
    for item in itens_a:
        assert (tmp_path / "a" / item.pdf).read_bytes() == (tmp_path / "b" / item.pdf).read_bytes()
        assert (tmp_path / "ga" / item.gabarito).read_text(encoding="utf-8") == (
            tmp_path / "gb" / item.gabarito
        ).read_text(encoding="utf-8")

    # Semente diferente gera dados diferentes
    gerar_lote(n=10, seed=10, dir_pdf=tmp_path / "c", dir_gold=tmp_path / "gc")
    assert (tmp_path / "ga" / "proposta_001.json").read_text(encoding="utf-8") != (
        tmp_path / "gc" / "proposta_001.json"
    ).read_text(encoding="utf-8")


def test_layout_fixo_e_txt(tmp_path: Path) -> None:
    itens = gerar_lote(
        n=2,
        dir_pdf=tmp_path / "pdf",
        dir_gold=tmp_path / "gold",
        layout="resumido",
        salvar_txt=True,
    )

    assert {i.layout for i in itens} == {"resumido"}
    assert len(list((tmp_path / "pdf").glob("*.txt"))) == 2


def test_limpa_apenas_saidas_antigas(tmp_path: Path) -> None:
    dir_pdf, dir_gold = tmp_path / "pdf", tmp_path / "gold"
    dir_pdf.mkdir()
    (dir_pdf / "proposta_999.pdf").write_bytes(b"antigo")
    (dir_pdf / "outro_arquivo.pdf").write_bytes(b"manter")

    gerar_lote(n=1, dir_pdf=dir_pdf, dir_gold=dir_gold)

    assert not (dir_pdf / "proposta_999.pdf").exists()
    assert (dir_pdf / "outro_arquivo.pdf").exists()


def test_parametros_invalidos(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        gerar_lote(n=0, dir_pdf=tmp_path, dir_gold=tmp_path)
    with pytest.raises(ValueError, match="Layout desconhecido"):
        gerar_lote(n=1, dir_pdf=tmp_path, dir_gold=tmp_path, layout="inexistente")
    with pytest.raises(ValueError, match="taxa_campos_ausentes"):
        gerar_lote(n=1, dir_pdf=tmp_path, dir_gold=tmp_path, taxa_campos_ausentes=1.5)


def test_script_cli(tmp_path: Path) -> None:
    resultado = subprocess.run(
        [
            sys.executable,
            str(RAIZ / "scripts" / "generate_synthetic.py"),
            "--n",
            "5",
            "--taxa-null",
            "0.2",
            "--out",
            str(tmp_path / "pdf"),
            "--gold",
            str(tmp_path / "gold"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr
    assert "com null: 1/5 (20%)" in resultado.stdout
    assert len(list((tmp_path / "pdf").glob("*.pdf"))) == 5
    assert len(list((tmp_path / "gold").glob("*.json"))) == 5
