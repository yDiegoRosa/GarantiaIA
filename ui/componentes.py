"""Partes comuns às páginas da interface."""

from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import streamlit as st

from app.core.config import get_settings
from app.schemas import Modalidade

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
PASTA_EXEMPLOS = Path(__file__).resolve().parents[1] / "data" / "synthetic"
EXEMPLOS = {
    "Quadro de cotação": "proposta_011.pdf",
    "Contrato em texto corrido": "proposta_007.pdf",
    "Ficha por e-mail, sem a vigência": "proposta_021.pdf",
}


class Documento(NamedTuple):
    id: str
    nome: str
    conteudo: bytes


def em_reais(valor: str) -> str:
    return "R$ " + f"{Decimal(valor):,.2f}".translate(str.maketrans(",.", ".,"))


def aviso_de_privacidade() -> None:
    st.info(
        "Projeto de estudo: envie apenas documentos **sintéticos**. O texto é processado por um "
        "serviço externo de IA, que no plano gratuito pode usá-lo para melhorar os produtos dele."
    )


def aviso_de_ocr() -> None:
    st.warning("Documento escaneado: o texto foi lido por OCR. Confira cada campo com o original.")


def escolher_documento() -> Documento | None:
    """Arquivo enviado ou, na falta dele, uma das propostas sintéticas do projeto."""
    arquivo = st.file_uploader(
        "Proposta em PDF ou texto",
        type=["pdf", "txt"],
        max_upload_size=get_settings().max_upload_mb,
    )
    if arquivo is not None:
        return Documento(arquivo.file_id, arquivo.name, arquivo.getvalue())

    exemplo = st.selectbox(
        "Ou use uma proposta de exemplo",
        options=list(EXEMPLOS),
        index=None,
        placeholder="Escolha um exemplo",
    )
    if exemplo is None:
        return None
    nome = EXEMPLOS[exemplo]
    documento = Documento(f"exemplo_{nome}", nome, (PASTA_EXEMPLOS / nome).read_bytes())
    st.download_button("Baixar o PDF do exemplo", documento.conteudo, file_name=nome)
    return documento
