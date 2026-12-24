"""Testes da geração em lote e do script generate_synthetic.py."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from app.schemas import Proposta
from app.synthetic.lote import MANIFESTO, gerar_lote
from app.synthetic.templates import LAYOUTS

RAIZ = Path(__file__).resolve().parents[1]


def test_gera_pdfs_gabaritos_e_manifesto(tmp_path: Path) -> None:
    dir_pdf, dir_gold = tmp_path / "pdf", tmp_path / "gold"
    itens = gerar_lote(n=6, seed=1, dir_pdf=dir_pdf, dir_gold=dir_gold)

    pdfs = sorted(dir_pdf.glob("*.pdf"))
    gabaritos = sorted(dir_gold.glob("*.json"))
    assert [p.name for p in pdfs] == [f"proposta_{i:03d}.pdf" for i in range(1, 7)]
    assert len(gabaritos) == 6
    assert all(p.read_bytes().startswith(b"%PDF") for p in pdfs)
    assert Counter(i.layout for i in itens) == dict.fromkeys(LAYOUTS, 2)

    for gabarito in gabaritos:
        proposta = Proposta.model_validate_json(gabarito.read_text(encoding="utf-8"))
        assert proposta.campos_pendentes() == []

    manifesto = json.loads((dir_pdf / MANIFESTO).read_text(encoding="utf-8"))
    assert manifesto["seed"] == 1
    assert [i["id"] for i in manifesto["itens"]] == [i.id for i in itens]


def test_lote_reproduzivel(tmp_path: Path) -> None:
    gerar_lote(n=3, seed=9, dir_pdf=tmp_path / "a", dir_gold=tmp_path / "ga")
    gerar_lote(n=3, seed=9, dir_pdf=tmp_path / "b", dir_gold=tmp_path / "gb")

    for nome in ("proposta_001", "proposta_002", "proposta_003"):
        assert (tmp_path / "a" / f"{nome}.pdf").read_bytes() == (
            tmp_path / "b" / f"{nome}.pdf"
        ).read_bytes()
        assert (tmp_path / "ga" / f"{nome}.json").read_text(encoding="utf-8") == (
            tmp_path / "gb" / f"{nome}.json"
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


def test_script_cli(tmp_path: Path) -> None:
    resultado = subprocess.run(
        [
            sys.executable,
            str(RAIZ / "scripts" / "generate_synthetic.py"),
            "--n",
            "3",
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
    assert len(list((tmp_path / "pdf").glob("*.pdf"))) == 3
    assert len(list((tmp_path / "gold").glob("*.json"))) == 3
