"""Sobe a API dentro do processo do Streamlit, para hospedagens que rodam um processo só."""

import threading
import time

import streamlit as st
import uvicorn

INICIO_MAXIMO_S = 30


@st.cache_resource(show_spinner="Iniciando o serviço...")
def iniciar_api() -> str:
    """Inicia a API uma vez por processo e devolve o endereço, acessível só nesta máquina."""
    from app.api.main import app

    servidor = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", access_log=False)
    )
    threading.Thread(target=servidor.run, name="api-embutida", daemon=True).start()

    limite = time.monotonic() + INICIO_MAXIMO_S
    while not servidor.started:
        if time.monotonic() > limite:
            raise RuntimeError("A API embutida não iniciou a tempo.")
        time.sleep(0.05)
    porta = servidor.servers[0].sockets[0].getsockname()[1]
    return f"http://127.0.0.1:{porta}"
