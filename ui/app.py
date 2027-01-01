"""Interface web: enviar a proposta, conferir os campos extraídos e cotar.

Rodar com ``streamlit run ui/app.py``, com a API no ar.
"""

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import streamlit as st

# O Streamlit põe ``ui/`` no início do path, e lá ``app`` seria este arquivo, não o pacote
RAIZ = str(Path(__file__).resolve().parents[1])
if sys.path[0] != RAIZ:
    sys.path.insert(0, RAIZ)

from app.core.config import get_settings  # noqa: E402
from app.schemas import Modalidade  # noqa: E402
from ui.cliente_api import ErroAPI, cotar, extrair  # noqa: E402

ROTULOS = {
    "tomador_nome": "Tomador (razão social)",
    "tomador_documento": "CNPJ do tomador",
    "numero_processo": "Número do processo (CNJ)",
    "tribunal": "Tribunal",
    "modalidade": "Modalidade",
    "valor_garantia": "Valor da garantia (R$)",
    "vigencia_inicio": "Início da vigência",
    "vigencia_meses": "Prazo (meses)",
}
MODALIDADES = {
    Modalidade.DEPOSITO_RECURSAL_TRABALHISTA: "Depósito recursal trabalhista",
    Modalidade.JUDICIAL_TRIBUTARIO: "Judicial tributário",
    Modalidade.JUDICIAL_CIVEL: "Judicial cível",
}
OBRIGATORIOS = ("modalidade", "valor_garantia", "vigencia_meses")


def em_reais(valor: str) -> str:
    return "R$ " + f"{Decimal(valor):,.2f}".translate(str.maketrans(",.", ".,"))


def formulario(campos: dict, sufixo: str) -> dict:
    """Mostra os campos para edição e devolve os valores atuais, no formato da API."""

    def texto(campo: str) -> str | None:
        chave = f"{campo}_{sufixo}"
        return st.text_input(ROTULOS[campo], value=campos[campo] or "", key=chave).strip() or None

    esquerda, direita = st.columns(2)
    with esquerda:
        nome = texto("tomador_nome")
        documento = texto("tomador_documento")
        processo = texto("numero_processo")
        tribunal = texto("tribunal")
    with direita:
        modalidade = st.selectbox(
            ROTULOS["modalidade"],
            options=[m.value for m in Modalidade],
            index=list(Modalidade).index(campos["modalidade"]) if campos["modalidade"] else None,
            format_func=lambda m: MODALIDADES[Modalidade(m)],
            placeholder="Escolha a modalidade",
            key=f"modalidade_{sufixo}",
        )
        valor = st.number_input(
            ROTULOS["valor_garantia"],
            min_value=0.0,
            value=float(campos["valor_garantia"]) if campos["valor_garantia"] else None,
            step=1000.0,
            format="%.2f",
            key=f"valor_garantia_{sufixo}",
        )
        inicio = st.date_input(
            ROTULOS["vigencia_inicio"],
            value=date.fromisoformat(campos["vigencia_inicio"])
            if campos["vigencia_inicio"]
            else None,
            min_value=date(2000, 1, 1),
            max_value=date(2100, 12, 31),
            format="DD/MM/YYYY",
            key=f"vigencia_inicio_{sufixo}",
        )
        meses = st.number_input(
            ROTULOS["vigencia_meses"],
            min_value=1,
            max_value=120,
            value=campos["vigencia_meses"],
            step=1,
            key=f"vigencia_meses_{sufixo}",
        )
    return {
        "tomador_nome": nome,
        "tomador_documento": documento,
        "numero_processo": processo,
        "modalidade": modalidade,
        "valor_garantia": f"{valor:.2f}" if valor else None,
        "vigencia_inicio": inicio.isoformat() if inicio else None,
        "vigencia_meses": meses,
        "tribunal": tribunal,
    }


def mostrar_extracao(extracao: dict) -> None:
    meta = extracao["meta"]
    st.subheader("2. Confira os dados")
    if extracao["pendencias"]:
        st.warning(
            "Não encontrado ou não confirmado no documento, preencha se souber: "
            + ", ".join(ROTULOS[campo] for campo in extracao["pendencias"])
        )
    else:
        st.success("Todos os campos foram encontrados. Confira antes de cotar.")

    campos = formulario(extracao["campos"], sufixo=st.session_state["id_arquivo"])
    latencia = f"{meta['latencia_ms'] / 1000:.1f}".replace(".", ",")
    st.caption(
        f"Modelo: **{meta['modelo']}** · Prompt: **{meta['prompt_versao']}** · "
        f"Latência: **{latencia} s**"
    )

    st.subheader("3. Cotação ilustrativa")
    faltando = [ROTULOS[campo] for campo in OBRIGATORIOS if not campos[campo]]
    if faltando:
        st.info("Para cotar, preencha: " + ", ".join(faltando))
    if st.button("Conferi os dados, calcular cotação", type="primary", disabled=bool(faltando)):
        st.session_state.pop("cotacao", None)
        try:
            st.session_state["cotacao"] = {"campos": campos, "resultado": cotar(campos)}
        except ErroAPI as exc:
            st.error(str(exc))

    cotacao = st.session_state.get("cotacao")
    if cotacao is None:
        return
    # Uma cotação antiga ao lado de campos já editados induziria a erro
    if cotacao["campos"] != campos:
        st.info("Os dados mudaram depois da última cotação. Calcule de novo.")
        return
    resultado = cotacao["resultado"]
    st.metric("Prêmio", em_reais(resultado["premio"]))
    taxa = f"{Decimal(resultado['taxa_anual']) * 100:.2f}".replace(".", ",")
    st.write(
        f"{em_reais(resultado['valor_garantia'])} × {taxa}% ao ano × "
        f"{resultado['vigencia_meses']} meses ÷ 12"
    )
    st.caption(resultado["aviso"])


def main() -> None:
    st.set_page_config(page_title="GarantiaIA", page_icon="📄")
    st.title("GarantiaIA")
    st.write(
        "Leitura de propostas de Seguro Garantia Judicial com conferência humana e cotação "
        "ilustrativa."
    )
    st.info(
        "Projeto de estudo: envie apenas documentos **sintéticos**, como os de `data/synthetic/`."
    )

    st.subheader("1. Envie a proposta")
    arquivo = st.file_uploader(
        "Proposta em PDF ou texto",
        type=["pdf", "txt"],
        max_upload_size=get_settings().max_upload_mb,
    )
    # Trocar ou remover o arquivo descarta o resultado do anterior
    if arquivo is None or st.session_state.get("id_arquivo") != arquivo.file_id:
        for chave in ("id_arquivo", "extracao", "cotacao"):
            st.session_state.pop(chave, None)
    if arquivo is None:
        return

    if "extracao" not in st.session_state and st.button("Extrair dados", type="primary"):
        try:
            with st.spinner("Lendo a proposta..."):
                extracao = extrair(arquivo.name, arquivo.getvalue())
        except ErroAPI as exc:
            st.error(str(exc))
        else:
            st.session_state["extracao"] = extracao
            st.session_state["id_arquivo"] = arquivo.file_id
            st.rerun()  # esconde o botão, que já foi usado

    if "extracao" in st.session_state:
        mostrar_extracao(st.session_state["extracao"])


main()
