"""Página de perguntas sobre as normas de Seguro Garantia, com citação."""

import streamlit as st

from app.rag.documentos import FONTES
from ui.cliente_api import ErroAPI, perguntar

EXEMPLOS = (
    "O que é expectativa de sinistro?",
    "Quais documentos entregar com a apólice no processo trabalhista?",
    "Quando o seguro garantia é extinto?",
)


def mostrar_resposta(resposta: dict) -> None:
    texto = resposta["resposta"].replace("$", r"\$")
    if not resposta["encontrou"]:
        st.warning(texto)
        return
    st.markdown(texto)
    st.subheader("Onde está escrito")
    for citacao in resposta["citacoes"]:
        linhas = citacao["texto"].replace("$", r"\$").splitlines()
        st.markdown("\n>\n".join(f"> {linha}" for linha in linhas))
        st.caption(f"[{citacao['documento']}]({citacao['url']}), {citacao['local']}")


def main() -> None:
    st.title("Perguntas sobre Seguro Garantia")
    st.write("As respostas usam só os documentos abaixo, e cada citação é conferida no original.")
    with st.expander("Documentos consultados"):
        st.markdown("\n".join(f"- [{f.titulo}]({f.url})" for f in FONTES.values()))
    st.info("Projeto de estudo: a resposta não é orientação jurídica. Não inclua dados pessoais.")

    exemplo = st.pills("Exemplos", EXEMPLOS)
    pergunta = st.text_input("Pergunta", value=exemplo or "", max_chars=500).strip()
    if st.button("Perguntar", type="primary", disabled=len(pergunta) < 5):
        st.session_state.pop("perguntas", None)
        try:
            with st.spinner("Procurando nos documentos..."):
                resposta = perguntar(pergunta)
        except ErroAPI as exc:
            st.error(str(exc))
        else:
            st.session_state["perguntas"] = {"pergunta": pergunta, "resposta": resposta}

    guardada = st.session_state.get("perguntas")
    if guardada and guardada["pergunta"] == pergunta:
        mostrar_resposta(guardada["resposta"])


main()
