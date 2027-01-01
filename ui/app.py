"""Interface web do GarantiaIA.

Rodar com ``streamlit run ui/app.py``, com a API no ar ou com ``API_BASE_URL=embutida``.
"""

import sys
from pathlib import Path

import streamlit as st

# O Streamlit põe ``ui/`` no início do path, e lá ``app`` seria este arquivo, não o pacote
RAIZ = str(Path(__file__).resolve().parents[1])
if sys.path[0] != RAIZ:
    sys.path.insert(0, RAIZ)

st.set_page_config(page_title="GarantiaIA", page_icon="📄")
st.navigation(
    [
        st.Page("paginas/proposta.py", title="Proposta", icon="📄", default=True),
        st.Page("paginas/agente.py", title="Agente", icon="🤖"),
        st.Page("paginas/perguntas.py", title="Perguntas", icon="❓"),
    ],
    position="top",
).run()
