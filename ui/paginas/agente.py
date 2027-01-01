"""Página do agente: um pedido em linguagem natural vira leitura e cotação."""

import streamlit as st

from ui.cliente_api import ErroAPI, pedir_ao_agente
from ui.componentes import (
    ROTULOS,
    aviso_de_ocr,
    aviso_de_privacidade,
    em_reais,
    escolher_documento,
)

NOMES_FERRAMENTAS = {
    "ler_proposta": "Leu a proposta",
    "calcular_cotacao": "Calculou a cotação",
}


def mostrar_resposta(resposta: dict) -> None:
    if resposta["ocr"]:
        aviso_de_ocr()
    st.markdown(resposta["texto"].replace("$", r"\$"))  # "$" abriria uma fórmula
    cotacao = resposta["cotacao"]
    if cotacao:
        st.metric("Prêmio", em_reais(cotacao["premio"]))
        if resposta["fora_do_documento"]:
            st.warning(
                "Confira, pois não veio do documento: "
                + ", ".join(ROTULOS[campo] for campo in resposta["fora_do_documento"])
            )
        st.caption(cotacao["aviso"])

    with st.expander(f"O que o agente fez ({len(resposta['passos'])} ferramentas)"):
        for numero, passo in enumerate(resposta["passos"], start=1):
            nome = NOMES_FERRAMENTAS.get(passo["ferramenta"], passo["ferramenta"])
            st.markdown(f"**{numero}. {nome}**" + (" (com erro)" if passo["erro"] else ""))
            st.json({k: passo[k] for k in ("argumentos", "resultado", "erro") if passo[k]})
    meta = resposta["meta"]
    latencia = f"{meta['latencia_ms'] / 1000:.1f}".replace(".", ",")
    st.caption(
        f"Modelo: **{meta['modelo']}** · Prompt: **{meta['prompt_versao']}** · "
        f"Chamadas: **{meta['tentativas']}** · Latência: **{latencia} s**"
    )


def main() -> None:
    st.title("Agente")
    st.write("Peça em linguagem natural. O modelo decide quando ler a proposta e quando cotar.")
    aviso_de_privacidade()

    documento = escolher_documento()
    pedido = st.text_area(
        "Pedido",
        placeholder="Ex.: Quanto fica o seguro desta proposta com prazo de 24 meses?",
        max_chars=1000,
    ).strip()
    atual = (documento.id if documento else None, pedido)
    if st.button("Enviar pedido", type="primary", disabled=len(pedido) < 3):
        st.session_state.pop("agente", None)
        try:
            with st.spinner("O agente está trabalhando..."):
                resposta = pedir_ao_agente(pedido, documento)
        except ErroAPI as exc:
            st.error(str(exc))
        else:
            st.session_state["agente"] = {"pedido": atual, "resposta": resposta}

    # A resposta de um pedido anterior não fica na tela ao lado de outro pedido
    guardada = st.session_state.get("agente")
    if guardada and guardada["pedido"] == atual:
        mostrar_resposta(guardada["resposta"])


main()
