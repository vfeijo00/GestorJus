"""Leitura de configuração do GestorJus.

Ordem: variável de ambiente primeiro, depois `st.secrets` (arquivo `.streamlit/secrets.toml`
localmente, ou o campo Secrets no Streamlit Community Cloud). Assim o mesmo código roda em
qualquer hospedagem sem mudanças.
"""

from __future__ import annotations

import os
from typing import Optional


def ler_config(nome: str, padrao: Optional[str] = None) -> Optional[str]:
    valor = os.environ.get(nome)
    if valor:
        return valor
    try:
        import streamlit as st

        if nome in st.secrets:
            valor = str(st.secrets[nome]).strip()
            if valor:
                return valor
    except Exception:
        pass
    return padrao
