"""Avaliação completa com LLM simulado: arquivos gerados, falhas e retomada."""

from pathlib import Path

import pandas as pd
import pytest

from app.evaluation.avaliacao import ErroModelos, carregar_modelos, pasta_da_rodada
from app.llm.base import LLMClient, LLMConfigError
from scripts import evaluate
from tests.fake_llm import ClienteFalso

RAIZ = Path(__file__).resolve().parents[1]
DOIS_MODELOS = """
modelos:
  - {provedor: gemini, modelo: bom, preco_entrada: 1, preco_saida: 2}
  - {provedor: openai, modelo: ruim, preco_entrada: 1, preco_saida: 2}
  - {provedor: anthropic, modelo: desligado, preco_entrada: 1, preco_saida: 2, ativo: false}
"""


@pytest.fixture
def modelos(tmp_path: Path) -> Path:
    caminho = tmp_path / "models.yaml"
    caminho.write_text(DOIS_MODELOS, encoding="utf-8")
    return caminho


@pytest.fixture
def clientes(monkeypatch: pytest.MonkeyPatch) -> dict[str, LLMClient]:
    """Cliente usado para cada modelo. O teste preenche; modelo ausente vira erro de teste."""
    disponiveis: dict[str, LLMClient] = {}
    monkeypatch.setattr(evaluate, "criar_cliente", lambda config: disponiveis[config.llm_model])
    return disponiveis


def _gabaritos(quantidade: int) -> list[str]:
    caminhos = sorted((RAIZ / "data" / "gold").glob("*.json"))[:quantidade]
    return [c.read_text(encoding="utf-8") for c in caminhos]


def _rodar(modelos: Path, saida: Path, *prompts: str) -> int:
    argumentos = ["--models", str(modelos), "--limite", "2", "--out", str(saida)]
    return evaluate.main([*argumentos, "--prompts", *prompts])


def test_um_comando_gera_o_relatorio_completo(
    modelos: Path, clientes: dict[str, LLMClient], tmp_path: Path
) -> None:
    clientes["bom"] = ClienteFalso(*_gabaritos(2) * 2)
    clientes["ruim"] = ClienteFalso("não é JSON")
    saida = tmp_path / "relatorio"

    assert _rodar(modelos, saida, "v1", "v2") == 0

    metricas = pd.read_csv(saida / "metricas.csv")
    assert list(zip(metricas.modelo, metricas.prompt, strict=True)) == [
        ("bom", "v1"),
        ("bom", "v2"),
        ("ruim", "v1"),
        ("ruim", "v2"),
    ]
    assert list(metricas.acerto_documento) == [1, 1, 0, 0]
    assert (saida / "acerto_por_campo.csv").is_file()
    assert len(pd.read_csv(saida / "erros.csv")) == 2 * 2 * 8
    relatorio = (saida / "relatorio.md").read_text(encoding="utf-8")
    assert "100,0%" in relatorio and "desligado" not in relatorio
    assert "incompletas" not in relatorio


def test_falha_de_um_modelo_nao_derruba_os_outros_e_pode_ser_retomada(
    modelos: Path, clientes: dict[str, LLMClient], tmp_path: Path
) -> None:
    respostas = _gabaritos(2)
    clientes["bom"] = ClienteFalso(*respostas)
    clientes["ruim"] = ClienteFalso(respostas[0], LLMConfigError("cota diária esgotada"))
    saida = tmp_path / "relatorio"

    assert _rodar(modelos, saida, "v1") == 1
    relatorio = (saida / "relatorio.md").read_text(encoding="utf-8")
    assert "ruim / v1: 1 de 2" in relatorio and "cota diária esgotada" in relatorio

    clientes["bom"] = ClienteFalso(AssertionError("não deveria chamar de novo"))
    clientes["ruim"] = ClienteFalso(respostas[1])
    assert _rodar(modelos, saida, "v1") == 0
    assert list(pd.read_csv(saida / "metricas.csv").acerto_documento) == [1, 1]


def test_erros_de_configuracao(modelos: Path, tmp_path: Path) -> None:
    assert _rodar(modelos, tmp_path / "x", "v999") == 2
    assert _rodar(tmp_path / "nada.yaml", tmp_path / "x", "v1") == 2
    assert not (tmp_path / "x").exists()

    modelos.write_text(DOIS_MODELOS.replace("gemini", "outro"), encoding="utf-8")
    with pytest.raises(ErroModelos, match="provedor"):
        carregar_modelos(modelos)
    modelos.write_text("modelos: []", encoding="utf-8")
    with pytest.raises(ErroModelos, match="Nenhum modelo ativo"):
        carregar_modelos(modelos)


def test_configuracao_do_projeto_so_ativa_modelos_gratuitos() -> None:
    ativos = carregar_modelos(RAIZ / "config" / "models.yaml")

    assert {m.provedor for m in ativos} == {"gemini"}


def test_nome_de_modelo_vira_pasta_valida(tmp_path: Path) -> None:
    assert pasta_da_rodada(tmp_path, "org/modelo:v2", "v1") == tmp_path / "v1_org-modelo-v2"
