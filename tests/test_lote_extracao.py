"""Rodada em lote: arquivos de resultado, divergências e interrupção por falhas."""

import json
from pathlib import Path

import pytest

from app.extraction.lote import ARQUIVO_ERROS, ARQUIVO_RESULTADOS, executar_lote
from app.llm.base import LLMConfigError, LLMError
from app.schemas import Proposta
from tests.fake_llm import JSON_INVALIDO, ClienteFalso

DADOS = Path(__file__).resolve().parents[1] / "data"
DIR_GOLD = DADOS / "gold"


def _pdfs(quantidade: int) -> list[Path]:
    return sorted((DADOS / "synthetic").glob("*.pdf"))[:quantidade]


def _registros(dir_saida: Path) -> list[dict]:
    linhas = (dir_saida / ARQUIVO_RESULTADOS).read_text("utf-8").splitlines()
    return [json.loads(linha) for linha in linhas]


def test_grava_acerto_divergencia_resposta_invalida_e_pdf_ilegivel(tmp_path: Path) -> None:
    gold_1, gold_2 = (
        Proposta.model_validate_json((DIR_GOLD / f"proposta_00{i}.json").read_text("utf-8"))
        for i in (1, 2)
    )
    errado = gold_2.model_copy(update={"tomador_nome": "Outra Empresa | S.A."})
    cliente = ClienteFalso(gold_1.model_dump_json(), errado.model_dump_json(), JSON_INVALIDO)
    quebrado = tmp_path / "quebrado.pdf"
    quebrado.write_bytes(b"lixo")

    resumo = executar_lote([*_pdfs(3), quebrado], cliente, "v1", tmp_path / "saida", DIR_GOLD)

    assert (resumo.processados, resumo.com_erro, resumo.com_divergencia) == (4, 2, 1)
    assert resumo.tokens_entrada == 500  # 1 + 1 + 3 tentativas
    registros = _registros(tmp_path / "saida")
    assert [r["campos_divergentes"] for r in registros] == [[], ["tomador_nome"], [], []]
    assert [r["tipo_erro"] for r in registros] == [None, None, "resposta_invalida", "leitura_pdf"]
    assert registros[0]["meta"]["prompt_versao"] == "v1"
    assert registros[0]["gabarito"] == registros[0]["campos"]
    erros = (tmp_path / "saida" / ARQUIVO_ERROS).read_text("utf-8")
    assert "Outra Empresa \\| S.A." in erros
    assert "proposta_003" in erros and "quebrado" in erros


def test_interrompe_apos_falhas_seguidas_preservando_o_que_rodou(tmp_path: Path) -> None:
    cliente = ClienteFalso(LLMError("fora do ar"))

    with pytest.raises(LLMError, match="interrompida"):
        executar_lote(_pdfs(10), cliente, "v1", tmp_path, DIR_GOLD)

    assert len(_registros(tmp_path)) == 3


def test_retomar_aproveita_o_que_foi_respondido_e_refaz_as_falhas(tmp_path: Path) -> None:
    gabaritos = [
        Proposta.model_validate_json((DIR_GOLD / f"{pdf.stem}.json").read_text("utf-8"))
        for pdf in _pdfs(3)
    ]
    respostas = [g.model_dump_json() for g in gabaritos]
    primeira = ClienteFalso(respostas[0], LLMError("fora do ar"), LLMConfigError("cota do dia"))
    with pytest.raises(LLMConfigError):
        executar_lote(_pdfs(3), primeira, "v1", tmp_path, DIR_GOLD)

    segunda = ClienteFalso(*respostas[1:])
    resumo = executar_lote(_pdfs(3), segunda, "v1", tmp_path, DIR_GOLD, retomar=True)

    assert len(segunda.chamadas) == 2  # o documento 1 não foi reenviado
    assert (resumo.processados, resumo.com_erro, resumo.com_divergencia) == (3, 0, 0)
    assert sorted(r["id"] for r in _registros(tmp_path)) == [pdf.stem for pdf in _pdfs(3)]
