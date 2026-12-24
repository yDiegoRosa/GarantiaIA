"""Testes do gerador de valores fictícios."""

import random
from datetime import date

import pytest

from app.schemas import Modalidade, Proposta
from app.synthetic.generator import (
    _SUFIXO_JURIDICO_RE,
    FAIXAS_VALOR,
    VIGENCIAS_MESES,
    GeradorSintetico,
    cnj_valido,
    cnpj_valido,
    formatar_cnj,
    gerar_proposta,
)

N_AMOSTRAS = 200


@pytest.fixture(scope="module")
def amostras() -> list[Proposta]:
    return GeradorSintetico(seed=2026).propostas(N_AMOSTRAS)


# Registro completo e reproduzível ------------------------------------
def test_gera_registro_completo() -> None:
    proposta = gerar_proposta(seed=42)

    assert isinstance(proposta, Proposta)
    assert proposta.campos_pendentes() == []


def test_mesma_semente_gera_mesmo_registro() -> None:
    assert gerar_proposta(seed=123) == gerar_proposta(seed=123)
    assert GeradorSintetico(seed=7).propostas(20) == GeradorSintetico(seed=7).propostas(20)


def test_reprodutibilidade_independe_do_random_global() -> None:
    random.seed(1)
    primeira = GeradorSintetico(seed=99).propostas(5)
    random.seed(2)
    random.random()
    segunda = GeradorSintetico(seed=99).propostas(5)

    assert primeira == segunda


def test_sementes_diferentes_geram_registros_diferentes() -> None:
    assert GeradorSintetico(seed=1).propostas(10) != GeradorSintetico(seed=2).propostas(10)


def test_registros_de_uma_sequencia_variam(amostras: list[Proposta]) -> None:
    assert len({p.numero_processo for p in amostras}) == N_AMOSTRAS
    assert len({p.tomador_documento for p in amostras}) == N_AMOSTRAS
    assert {p.modalidade for p in amostras} == set(Modalidade)


def test_nomes_tem_natureza_juridica(amostras: list[Proposta]) -> None:
    assert all(p.tomador_nome and _SUFIXO_JURIDICO_RE.search(p.tomador_nome) for p in amostras)


# CNPJ ---------------------------------------------------------------
def test_cnpjs_gerados_tem_digitos_validos(amostras: list[Proposta]) -> None:
    assert all(p.tomador_documento and cnpj_valido(p.tomador_documento) for p in amostras)


@pytest.mark.parametrize(
    ("cnpj", "esperado"),
    [
        ("11.222.333/0001-81", True),
        ("11222333000181", True),
        ("11.222.333/0001-82", False),
        ("00.000.000/0000-00", False),
        ("11.222.333/0001", False),
    ],
)
def test_validacao_cnpj(cnpj: str, esperado: bool) -> None:
    assert cnpj_valido(cnpj) is esperado


# Número CNJ ---------------------------------------------------------
def test_processos_gerados_tem_digito_valido(amostras: list[Proposta]) -> None:
    assert all(p.numero_processo and cnj_valido(p.numero_processo) for p in amostras)


def test_formatar_cnj() -> None:
    numero = formatar_cnj(sequencial=1234, ano=2025, segmento=5, tribunal=1, origem=21)

    assert numero.startswith("0001234-")
    assert numero.endswith(".2025.5.01.0021")
    assert cnj_valido(numero)


def test_cnj_com_digito_alterado_e_invalido() -> None:
    numero = formatar_cnj(sequencial=1234, ano=2025, segmento=5, tribunal=1, origem=21)
    dv = int(numero[8:10])
    adulterado = f"{numero[:8]}{(dv + 1) % 100:02d}{numero[10:]}"

    assert not cnj_valido(adulterado)
    assert not cnj_valido("123")


# Coerência entre os campos --------------------------------------------
@pytest.mark.parametrize("modalidade", list(Modalidade))
def test_tribunal_e_segmento_coerentes_com_modalidade(modalidade: Modalidade) -> None:
    gerador = GeradorSintetico(seed=10)
    for _ in range(50):
        proposta = gerador.proposta(modalidade)
        assert proposta.numero_processo and proposta.tribunal
        segmento = proposta.numero_processo.split(".")[2]
        codigo_tr = int(proposta.numero_processo.split(".")[3])

        assert proposta.modalidade is modalidade
        if modalidade is Modalidade.DEPOSITO_RECURSAL_TRABALHISTA:
            assert segmento == "5"
            assert proposta.tribunal == f"TRT-{codigo_tr}"
        elif modalidade is Modalidade.JUDICIAL_TRIBUTARIO:
            assert segmento in {"4", "8"}
            assert proposta.tribunal.startswith("TRF-" if segmento == "4" else "TJ")
        else:
            assert segmento == "8"
            assert proposta.tribunal.startswith("TJ")


def test_valores_datas_e_prazos_dentro_das_faixas(amostras: list[Proposta]) -> None:
    for p in amostras:
        assert p.modalidade and p.valor_garantia and p.vigencia_inicio and p.numero_processo
        minimo, maximo = FAIXAS_VALOR[p.modalidade]

        assert minimo <= p.valor_garantia <= maximo
        assert p.valor_garantia.as_tuple().exponent == -2
        assert date(2025, 1, 1) <= p.vigencia_inicio <= date(2026, 12, 31)
        assert p.vigencia_meses in VIGENCIAS_MESES
        assert int(p.numero_processo.split(".")[1]) <= p.vigencia_inicio.year


def test_janela_de_datas_personalizada() -> None:
    gerador = GeradorSintetico(seed=5, data_inicial=date(2030, 3, 1), data_final=date(2030, 3, 31))

    for proposta in gerador.propostas(20):
        assert proposta.vigencia_inicio
        assert date(2030, 3, 1) <= proposta.vigencia_inicio <= date(2030, 3, 31)


def test_parametros_invalidos() -> None:
    with pytest.raises(ValueError):
        GeradorSintetico(data_inicial=date(2026, 1, 2), data_final=date(2026, 1, 1))
    with pytest.raises(ValueError):
        GeradorSintetico().propostas(-1)
