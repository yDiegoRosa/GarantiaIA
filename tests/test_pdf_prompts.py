"""Leitura de PDF e carregamento do prompt versionado."""

import json
import re
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from app.extraction.pdf import ErroLeituraPDF, extrair_texto
from app.extraction.prompts import ErroPrompt, carregar_prompt
from app.schemas import Modalidade, Proposta

DIR_SINTETICOS = Path(__file__).resolve().parents[1] / "data" / "synthetic"


def test_todos_os_pdfs_sinteticos_tem_texto() -> None:
    pdfs = sorted(DIR_SINTETICOS.glob("*.pdf"))

    assert len(pdfs) == 50
    assert all(extrair_texto(pdf) for pdf in pdfs)


def test_pdf_inexistente(tmp_path: Path) -> None:
    with pytest.raises(ErroLeituraPDF, match="não encontrado"):
        extrair_texto(tmp_path / "nao_existe.pdf")


def test_pdf_corrompido(tmp_path: Path) -> None:
    arquivo = tmp_path / "quebrado.pdf"
    arquivo.write_bytes(b"isto nao e um pdf")

    with pytest.raises(ErroLeituraPDF, match="ilegível"):
        extrair_texto(arquivo)


def test_pdf_sem_texto(tmp_path: Path) -> None:
    arquivo = tmp_path / "em_branco.pdf"
    canvas = Canvas(str(arquivo))
    canvas.showPage()
    canvas.save()

    with pytest.raises(ErroLeituraPDF, match="sem texto"):
        extrair_texto(arquivo)


def test_prompt_v1_tem_regra_de_null_e_schema_igual_ao_pydantic() -> None:
    prompt = carregar_prompt("v1")
    schema = json.loads(re.search(r"```json\n(.*?)\n```", prompt, re.DOTALL).group(1))

    assert "Use `null` se o dado não estiver no documento" in prompt
    assert list(schema["properties"]) == list(Proposta.model_fields)
    assert schema["required"] == list(Proposta.model_fields)
    assert schema["properties"]["modalidade"]["enum"] == [*Modalidade, None]


@pytest.mark.parametrize("versao", ["v99", "../README", "", "v1.md"])
def test_prompt_invalido_ou_inexistente(versao: str) -> None:
    with pytest.raises(ErroPrompt):
        carregar_prompt(versao)
