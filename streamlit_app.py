from __future__ import annotations

import base64
import functools
import html
import json
import logging
import os
import re
import sys
import time
import urllib.parse
import uuid
import zlib
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path
from typing import Callable, Optional

import pandas as pd
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

# Em hosts como o Streamlit Community Cloud, segredos ficam só em st.secrets,
# não em variáveis de ambiente — repassa para os.environ para o datajud_client usar.
if "DATAJUD_API_KEY" not in os.environ:
    try:
        if "DATAJUD_API_KEY" in st.secrets:
            os.environ["DATAJUD_API_KEY"] = st.secrets["DATAJUD_API_KEY"]
    except Exception:
        pass

# Conectores ativos nesta versão, lidos de GESTORJUS_CONECTORES (variável de ambiente ou
# st.secrets), separados por vírgula — ex.: "SEI" ou "DJe,DET,SEI,TCU". Padrão: só o SEI,
# enquanto o backend é desenvolvido. Os conectores desligados somem da interface e não
# fazem nenhuma chamada externa; o código deles continua no arquivo para religar depois.
CONECTORES_PADRAO = "SEI"


def _ler_conectores_ativos() -> frozenset[str]:
    valor = os.environ.get("GESTORJUS_CONECTORES")
    if valor is None:
        try:
            valor = st.secrets.get("GESTORJUS_CONECTORES")
        except Exception:
            valor = None
    if valor is None:
        valor = CONECTORES_PADRAO
    return frozenset(parte.strip().upper() for parte in str(valor).split(",") if parte.strip())


CONECTORES_ATIVOS = _ler_conectores_ativos()


def conector_ativo(nome: str) -> bool:
    return nome.upper() in CONECTORES_ATIVOS


CONECTOR_DESATIVADO_MSG = "Conector desativado nesta versão."

from gestorjus import identidade  # noqa: E402
from gestorjus.dados import autenticacao, db, persistencia  # noqa: E402
from gestorjus.dados.config import ler_config  # noqa: E402
from gestorjus.integracoes import gmail_oauth  # noqa: E402
from gestorjus.integracoes.comunica_client import ComunicaClient, ComunicaError  # noqa: E402
from gestorjus.integracoes.datajud_client import (  # noqa: E402
    DataJudClient, DataJudConfigError, DataJudError, NumeroProcessoCNJ,
)
from gestorjus.paginas import ajuda, telas_acesso, tutoriais  # noqa: E402
from gestorjus.regras import (  # noqa: E402
    andamentos_sei, caixa_entrada, capturas_sei, conectores, detalhes_processo, documentos, exportacao, extrato_pdf, modelos_email, monitorados,
    novidades, onboarding,
)

logger = logging.getLogger(__name__)


def _salvar_estado(trazer: bool = False) -> None:
    """Grava no banco o que mudou no estado do app (só com usuário logado e estado carregado). Com `trazer`, o
    que os outros mudaram já entra nesta sessão; só ao fim de uma execução completa e sem janela aberta."""
    perfil = st.session_state.get("_perfil")
    if not perfil or st.session_state.get("_estado_carregado") != perfil.get("escritorio_id"):
        return
    falhas = persistencia.salvar_se_mudou(st.session_state, perfil["escritorio_id"], perfil["id"],
                                           trazer=trazer)
    if falhas and not st.session_state.get("_aviso_salvamento"):
        st.toast("Não foi possível salvar algumas alterações agora. Vamos tentar de novo na próxima ação.",
                 icon=":material/cloud_off:")
    st.session_state["_aviso_salvamento"] = bool(falhas)


def _so_o_fragment() -> bool:
    """Se esta execução é só de um fragment ou janela, e não do app inteiro."""
    ctx = get_script_run_ctx()
    return ctx is None or bool(ctx.fragment_ids_this_run)


def _com_salvamento(func: Callable) -> Callable:
    """Diálogos e fragments rodam sem chegar ao fim do script; salva ao final de cada execução deles também
    (inclusive quando terminam com st.rerun). Numa execução do app inteiro, quem salva é o fim do script."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        finally:
            if _so_o_fragment():
                _salvar_estado()

    return wrapper


def dialogo(*args, **kwargs) -> Callable:
    def decorar(func: Callable) -> Callable:
        @functools.wraps(func)
        def marcado(*a, **k):
            # Uma janela aberta some com st.rerun(scope="app"): quem recarrega o app inteiro sozinho
            # (a captura do SEI) espera a janela fechar.
            st.session_state["_dialogo_aberto"] = True
            return func(*a, **k)
        return st.dialog(*args, **kwargs)(_com_salvamento(marcado))
    return decorar


def fragmento(func: Callable) -> Callable:
    return st.fragment(_com_salvamento(func))


st.set_page_config(page_title="gestorjus", page_icon=identidade.simbolo_uri(), layout="wide",
                   initial_sidebar_state="expanded")
st.session_state["_dialogo_aberto"] = False  # execução inteira do app: janelas abertas antes já fecharam

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&family=Newsreader:ital,opsz,wght@0,6..72,200;0,6..72,300;0,6..72,400;0,6..72,500;1,6..72,300;1,6..72,400;1,6..72,500&display=swap');
    :root {
        --ink:#17232b; --muted:#6f7c80; --faint:#9aa6a1; --line:#e1e6e0; --line-strong:#cdd6cf;
        --paper:#F3EEE5; --surface:#ffffff; --teal:#147d72; --teal-dark:#0e5c54; --mint:#e5f2ec;
        --yellow:#efc96f; --coral:#e98770; --navy:#17262e; --navy-soft:#22343d;
        --shadow-sm: 0 1px 2px rgba(23,35,43,.05);
        --shadow-md: 0 6px 18px -8px rgba(23,35,43,.16);
        --radius: 10px;
    }
    html, body, [class*="css"] { font-family: Inter, sans-serif; }
    .stApp { background:var(--paper); color:var(--ink); }
    #MainMenu, footer { visibility:hidden; }
    [data-testid="stHeader"] { background:transparent; height:0; min-height:0; overflow:visible; }
    [data-testid="stHeader"] *:not([data-testid="stExpandSidebarButton"]):not([data-testid="stExpandSidebarButton"] *):not(:has([data-testid="stExpandSidebarButton"])) { display:none; }
    [data-testid="stToolbar"] > *:not(:has([data-testid="stExpandSidebarButton"])) { display:none; }
    [data-testid="stDecoration"] { display:none; }
    [data-testid="stExpandSidebarButton"] {
        position:fixed !important; top:1rem; left:1rem; z-index:999;
    }
    .block-container { padding-top:1.4rem; }
    .block-container { max-width:1360px; padding:2rem 3.5rem 4rem; }

    /* Sidebar */
    [data-testid="stSidebar"] { background:linear-gradient(180deg,var(--sidebar-bg-start) 0%,var(--sidebar-bg-end) 100%); border-right:1px solid var(--sidebar-divider); }
    [data-testid="stSidebar"] * { color:var(--sidebar-text); }
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap:.2rem; }
    [data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"] {
        background-color:var(--surface) !important; border-color:var(--surface) !important; border-radius:8px;
    }
    [data-testid="stSidebar"] [data-testid="stSelectbox"] input {
        color:var(--ink) !important; background-color:transparent !important;
    }
    [data-testid="stSidebar"] [data-testid="stSelectbox"] svg { fill:var(--ink) !important; }
    [data-testid="stSidebar"] .stButton { width:100%; }
    [data-testid="stSidebar"] .stButton > button {
        width:100%; background:var(--sidebar-btn-bg); border:none; border-radius:0; color:var(--sidebar-btn-text) !important;
        font-weight:600; justify-content:flex-start; text-align:left; padding:7px 14px; gap:.6rem;
        box-shadow:none; transition:background .15s ease;
    }
    [data-testid="stSidebar"] .stButton > button > div { justify-content:flex-start !important; }
    [data-testid="stSidebar"] .stButton > button p { text-align:left !important; }
    [data-testid="stSidebar"] .stButton > button:hover { background:var(--sidebar-btn-hover-bg); }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background:var(--sidebar-btn-selected-bg) !important; border:none !important; color:var(--sidebar-btn-selected-text) !important; box-shadow:none;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] p { color:var(--sidebar-btn-selected-text) !important; }
    [data-testid="stSidebar"] .stButton > button span[data-testid="stIconMaterial"],
    [data-testid="stSidebar"] .stButton > button span[role="img"] { color:var(--sidebar-btn-text) !important; }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] span[data-testid="stIconMaterial"],
    [data-testid="stSidebar"] .stButton > button[kind="primary"] span[role="img"] { color:var(--sidebar-btn-selected-text) !important; }
    [data-testid="stSidebar"] hr { width:100%; margin:0; border-color:var(--sidebar-divider); }
    [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(hr) {
        height:auto !important; margin:0; padding:.45rem 0;
    }
    [data-testid="stSidebar"] .stCaption, [data-testid="stSidebar"] small { color:var(--sidebar-text-muted) !important; letter-spacing:.4px; }

    /* Fixed-width sidebar: not resizable, but still collapsible */
    [data-testid="stSidebar"][aria-expanded="true"] {
        width:21rem !important; min-width:21rem !important; max-width:21rem !important;
    }
    [data-testid="stSidebar"] [style*="col-resize"] { display:none !important; pointer-events:none !important; }

    /* Center modal dialogs over the main content area, ignoring the sidebar's width */
    body:has([data-testid="stSidebar"][aria-expanded="true"]) div[data-testid="stDialog"] {
        padding-left:21rem !important; box-sizing:border-box;
    }
    /* Fit any dialog inside the visible area (main region, not under the sidebar), at any desktop size */
    div[data-testid="stDialog"] div[role="dialog"] {
        max-width:calc(100vw - 2rem) !important; max-height:calc(100vh - 2rem) !important; overflow-y:auto;
        position:relative;
    }
    /* O "?" de ajuda da janela: no canto superior direito, ao lado do X, sem contorno */
    div[class*="st-key-ajuda_janela"] { position:absolute; top:1.15rem; right:3.4rem; width:auto !important; z-index:2; }
    div[class*="st-key-ajuda_janela"] button { border:0 !important; background:transparent !important; padding:.25rem .4rem !important;
        min-height:0; color:var(--muted); }
    div[class*="st-key-ajuda_janela"] button:hover { color:var(--teal); background:var(--mint) !important; }
    div[class*="st-key-ajuda_janela"] button [data-testid="stIconMaterial"] { font-size:1.35rem; }
    /* a setinha que o popover põe depois do texto do botão */
    div[class*="st-key-ajuda_janela"] button > div > :nth-child(2) { display:none; }
    body:has([data-testid="stSidebar"][aria-expanded="true"]) div[data-testid="stDialog"] div[role="dialog"] {
        max-width:calc(100vw - 21rem - 2rem) !important;
    }

    /* Brand */
    .brand-title { color:var(--sidebar-title); font:600 16px Inter; line-height:1.15; letter-spacing:-.2px; margin-top:2px; }
    .brand-subtitle { color:var(--sidebar-subtitle); font:10px Inter; letter-spacing:1.2px; text-transform:uppercase; }
    div[class*="st-key-sidebar_brand"] { margin:.2rem 0 0 .1rem; }
    div[class*="st-key-sidebar_brand"] [data-testid="stHorizontalBlock"] { align-items:center; min-height:56px; height:auto !important; }
    div[class*="st-key-sidebar_brand"] [data-testid="stColumn"],
    div[class*="st-key-sidebar_brand"] [data-testid="stVerticalBlock"],
    div[class*="st-key-sidebar_brand"] [data-testid="stElementContainer"] { height:auto !important; min-height:56px; }
    .brand-logo-icon { width:60px; height:40px; min-width:60px; object-fit:contain; background:none; }

    /* Fixed, scrollable notifications-style alerts card, top-right of the screen.
       Always position:fixed (never part of document flow) so it overlays the page
       instead of shifting the panel's layout, at any viewport width. Discreet: same
       tone as the page background, no border, square corners, like a dropdown menu. */
    /* Streamlit wraps each of these in a "stLayoutWrapper" div that stays in normal flow
       (0 height, but still a flex item) — its parent's flex `gap` still reserves space for
       it, which pushed the page content down when the balloon appeared. display:contents
       removes that wrapper from layout entirely so only our position:fixed boxes remain. */
    [data-testid="stLayoutWrapper"]:has(> [class*="st-key-alerts_bell_button"]),
    [data-testid="stLayoutWrapper"]:has(> [class*="st-key-global_alerts_panel"]),
    [data-testid="stLayoutWrapper"]:has(> .st-key-popups) {
        display:contents !important;
    }
    /* Sino: retângulo de linha fina, com a quantidade de avisos. Aberto, fica cheio como o item do menu. */
    div[class*="st-key-alerts_bell_button"] {
        position:fixed !important; top:1.3rem; right:2rem; z-index:80; width:auto !important;
    }
    div[class*="st-key-alerts_bell_button"] button {
        height:36px; min-height:0; padding:0 .75rem; border-radius:0; box-shadow:none;
        border:1px solid var(--line-strong); background:var(--paper); color:var(--ink);
    }
    div[class*="st-key-alerts_bell_button"] button:hover { border-color:var(--teal); background:var(--paper); }
    div[class*="st-key-alerts_bell_button"] button[kind="primary"] { background:var(--ink); border-color:var(--ink); color:var(--paper); }
    div[class*="st-key-alerts_bell_button"] button p { font:400 13px/1 var(--gj-sans) !important; color:inherit !important; }
    div[class*="st-key-alerts_bell_button"] button span[data-testid="stIconMaterial"] { color:inherit !important; font-size:18px !important; }
    /* Lista de avisos: só existe aberta, presa embaixo do sino */
    div[class*="st-key-global_alerts_panel"] {
        position:fixed !important; top:calc(1.3rem + 35px); right:2rem; width:340px; gap:0 !important;
        z-index:70; background:var(--surface); border:1px solid var(--line-strong);
    }
    /* As duas listas do balão (atualizações e links), cada uma com a sua rolagem; o título fica parado. */
    div[class*="st-key-avisos_lista_"] { gap:0 !important; padding:0 1.1rem; overflow-y:auto; flex-wrap:nowrap !important; }
    div[class*="st-key-avisos_lista_"] > * { flex:none !important; }
    .st-key-avisos_lista_atualizacoes { max-height:144px; margin-bottom:.6rem; scroll-snap-type:y mandatory; }
    .st-key-avisos_lista_links { max-height:210px; padding-bottom:.6rem; border-top:1px solid var(--line-strong); }
    .avisos-titulo { margin:0; padding:.9rem 1.1rem .4rem; font:italic 500 16px/1.2 var(--gj-serifa); color:var(--teal); }
    .st-key-avisos_lista_links .avisos-titulo { padding:.8rem 0 .3rem; }
    .avisos-vazio { margin:0; padding:0 1.1rem .9rem; color:var(--muted); font:400 13px/1.4 var(--gj-sans); }
    /* Cada aviso é clicável inteiro: um botão invisível (st-key-aviso_abrir_) cobre a linha. */
    div[class*="st-key-aviso_linha_"] { position:relative; gap:0 !important; scroll-snap-align:start;
        border-top:1px solid var(--line); }
    div[class*="st-key-aviso_linha_"]:hover { background:var(--paper); }
    div[class*="st-key-aviso_linha_"]:hover .aviso b { text-decoration:underline; text-underline-offset:3px; }
    div[class*="st-key-aviso_linha_"]:has(button:focus-visible) { outline:2px solid var(--btn-primary); outline-offset:-2px; }
    div[class*="st-key-aviso_linha_"] [data-testid="stHtml"] { margin:0 !important; padding:0 !important; }
    div[class*="st-key-aviso_abrir_"] { position:absolute !important; inset:0; z-index:2; margin:0 !important;
        width:100% !important; height:100% !important; }
    div[class*="st-key-aviso_abrir_"] > div { width:100% !important; height:100% !important; }
    div[class*="st-key-aviso_abrir_"] button { width:100% !important; height:100% !important; min-height:0 !important;
        opacity:0; cursor:pointer; border:0 !important; padding:0 !important; }
    .aviso { display:flex; align-items:center; gap:.7rem; height:47px; box-sizing:border-box; color:var(--ink); }
    .aviso::before { content:""; flex:none; width:7px; height:7px; background:var(--yellow); }
    .aviso.vencido::before { background:var(--coral); }
    .aviso.nova::before { background:var(--teal); }
    .aviso.conferida::before { background:var(--line-strong); }
    .aviso p { display:flex; flex-direction:column; gap:.05rem; margin:0; min-width:0; }
    .aviso b, .aviso small { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .aviso b { font:500 12.5px/1.3 var(--gj-sans); }
    .aviso small { color:var(--muted); font:400 11px/1.3 var(--gj-sans); }
    .aviso span { margin-left:auto; color:var(--muted); font:400 11px/1.3 var(--gj-sans); white-space:nowrap; }
    /* Pop-ups do que chegou da extensão: embaixo do sino, por cima do balão. Somem sozinhos; o mouse ou o foco
       em cima segura. O botão invisível cobre o aviso todo, e o de fechar fica por cima dele. */
    .st-key-popups { position:fixed !important; top:calc(1.3rem + 46px); right:2rem; width:340px !important;
        z-index:90; gap:.5rem !important; pointer-events:none; }
    div[class*="st-key-popup_item_"] { position:relative; gap:0 !important; pointer-events:auto; background:var(--surface);
        border:1px solid var(--line-strong); border-left:3px solid var(--teal); box-shadow:var(--shadow-md);
        animation:popup-some .4s ease 14s forwards; }
    div[class*="st-key-popup_item_"]:hover, div[class*="st-key-popup_item_"]:focus-within { animation:none; }
    @keyframes popup-some { to { opacity:0; visibility:hidden; } }
    div[class*="st-key-popup_item_"]:has([class*="st-key-popup_abrir_"] button:focus-visible) {
        outline:2px solid var(--btn-primary); outline-offset:2px; }
    div[class*="st-key-popup_item_"] [data-testid="stHtml"] { margin:0 !important; padding:0 !important; }
    .popup-aviso { padding:.75rem 2.4rem .75rem .9rem; color:var(--ink); }
    .popup-aviso p { margin:0 0 .25rem; font:400 13px/1.45 var(--gj-sans); overflow-wrap:anywhere; }
    .popup-aviso span { color:var(--teal); font:500 12px/1.3 var(--gj-sans); }
    div[class*="st-key-popup_item_"]:hover .popup-aviso span { text-decoration:underline; text-underline-offset:3px; }
    div[class*="st-key-popup_abrir_"] { position:absolute !important; inset:0; z-index:2; margin:0 !important;
        width:100% !important; height:100% !important; }
    div[class*="st-key-popup_abrir_"] > div { width:100% !important; height:100% !important; }
    div[class*="st-key-popup_abrir_"] button { width:100% !important; height:100% !important; min-height:0 !important;
        opacity:0; cursor:pointer; border:0 !important; padding:0 !important; }
    div[class*="st-key-popup_fechar_"] { position:absolute !important; top:.3rem; right:.3rem; z-index:3;
        width:auto !important; margin:0 !important; }
    div[class*="st-key-popup_fechar_"] button { width:28px; height:28px; min-height:0; padding:0; border:0 !important;
        background:transparent !important; box-shadow:none; color:var(--muted); }
    div[class*="st-key-popup_fechar_"] button span[data-testid="stIconMaterial"] { font-size:16px !important; color:inherit !important; }
    /* Rodapé do balão: um link discreto, não um botão cheio. */
    div[class*="st-key-alerts_panel_footer"] { padding:.45rem 1.1rem .6rem; border-top:1px solid var(--line); }
    div[class*="st-key-alerts_panel_footer"] button {
        min-height:0; height:auto; padding:.2rem 0; border:0 !important; background:transparent !important;
        box-shadow:none; color:var(--teal);
    }
    div[class*="st-key-alerts_panel_footer"] button p {
        font:500 12px/1.3 var(--gj-sans) !important; letter-spacing:0 !important; text-transform:none !important;
        color:inherit !important;
    }
    div[class*="st-key-alerts_panel_footer"] button span[data-testid="stIconMaterial"] { font-size:15px !important; color:inherit !important; }
    div[class*="st-key-alerts_panel_footer"] button:hover { color:var(--teal-dark); text-decoration:underline; transform:none; }

    /* Compact send-options row below each (collapsed) process card in "Solicitar novo link" */
    div[class*="st-key-solicitar_send_options_"] { margin:0 0 .5rem; }
    div[class*="st-key-solicitar_send_options_"] [data-testid="stHorizontalBlock"] { gap:.3rem !important; }
    div[class*="st-key-solicitar_send_options_"] a[data-testid^="stBaseLinkButton"] {
        min-height:0 !important; height:32px !important; padding:0 .35rem !important;
    }
    div[class*="st-key-solicitar_send_options_"] a[data-testid^="stBaseLinkButton"] p { font-size:10px !important; margin:0 !important; }

    /* Profile "carteirinha" card + logout on the Home screen */
    div[class*="st-key-home_profile_panel"] {
        position:fixed; bottom:2rem; right:3rem; width:280px; z-index:50;
        display:flex; flex-direction:column; gap:.9rem; height:auto !important;
    }
    div[class*="st-key-profile_id_card"] { position:relative; width:100%; }
    div[class*="st-key-profile_id_card"] .id-card {
        position:relative; display:flex; align-items:center; gap:.85rem;
        background:var(--surface); border:1px solid var(--line); border-radius:0;
        padding:.8rem .95rem; box-shadow:var(--shadow-md); cursor:pointer;
        transition:box-shadow .15s ease, transform .15s ease;
    }
    div[class*="st-key-profile_id_card"]:hover .id-card {
        box-shadow:0 10px 28px -10px rgba(23,35,43,.28); transform:translateY(-2px); border-color:var(--line-strong);
    }
    div[class*="st-key-profile_id_card"] .id-card-photo {
        width:52px; height:52px; min-width:52px; border-radius:0;
        background:linear-gradient(135deg,var(--yellow),#e0a94a); color:var(--navy) !important;
        display:flex; align-items:center; justify-content:center; font:600 17px Inter;
    }
    div[class*="st-key-profile_id_card"] img.id-card-photo { background:var(--surface); object-fit:cover; }
    div[class*="st-key-profile_id_card"] .id-card-info { min-width:0; flex:1; }
    div[class*="st-key-profile_id_card"] .id-card-username {
        color:var(--ink) !important; font:600 15px Inter; line-height:1.2;
        white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
    }
    div[class*="st-key-profile_id_card"] .id-card-office {
        color:var(--teal-dark) !important; font:500 11px Inter; margin:.08rem 0 .3rem;
        white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
    }
    div[class*="st-key-profile_id_card"] .id-card-contact {
        color:var(--faint) !important; font:9.5px Inter; line-height:1.5;
        white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
    }
    div[class*="st-key-profile_id_card"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {
        position:absolute !important; inset:0 !important; margin:0 !important; width:100% !important; height:100% !important;
    }
    div[class*="st-key-profile_id_card"] [data-testid="stButton"] {
        width:100% !important; height:100% !important; margin:0 !important;
    }
    div[class*="st-key-profile_id_card"] [data-testid="stButton"] > button {
        width:100% !important; height:100% !important; min-height:100% !important;
        opacity:0; cursor:pointer; padding:0; border:none; background:transparent; box-shadow:none;
    }
    div[class*="st-key-profile_id_card"] [data-testid="stMarkdown"] > div { display:block !important; height:auto !important; }
    div[class*="st-key-logout_button_wrap"] { width:100%; }
    div[class*="st-key-logout_button_wrap"] button {
        background:var(--surface); border:1px solid var(--line-strong); color:var(--muted) !important; font-weight:600;
    }
    div[class*="st-key-logout_button_wrap"] button:disabled { opacity:.7; cursor:not-allowed; }

    div[class*="st-key-equipe_button_wrap"] { width:100%; }
    div[class*="st-key-equipe_button_wrap"] button {
        background:var(--surface); border:1px solid var(--line-strong); color:var(--ink) !important; font-weight:600;
    }

    /* Primeiros passos (Home) */
    .block-container:has(.st-key-primeiros_passos) .welcome-screen,
    .block-container:has(.st-key-pp_reexibir) .welcome-screen { min-height:0; margin-top:3.5rem; }
    .st-key-primeiros_passos { max-width:640px; margin:1.6rem 0 0; padding:1.2rem 1.3rem 1rem; background:var(--surface);
        border:1px solid var(--line); border-radius:18px;
        box-shadow:0 1px 2px rgba(23,35,43,.04), 0 18px 40px -28px rgba(23,35,43,.28); animation:pp-subir .45s ease both; }
    .st-key-pp_topo { justify-content:space-between; }
    .st-key-pp_reexibir { margin-top:1.4rem; }
    .st-key-pp_reexibir button p { color:var(--muted) !important; }
    .st-key-pp_reexibir button:hover p { color:var(--teal-dark) !important; }
    .pp-contagem { font:600 17px Inter; color:var(--ink); margin-top:.2rem; }
    .pp-barra { height:6px; border-radius:99px; background:#EDE7DC; overflow:hidden; margin:.1rem 0 .6rem; }
    .pp-barra > div { height:100%; border-radius:99px; background:linear-gradient(90deg, var(--teal), var(--teal));
        transition:width .5s cubic-bezier(.2,.8,.2,1); }
    [class*="st-key-pp_item_"] { justify-content:space-between; padding:.55rem .65rem; border-radius:12px;
        transition:background .15s ease; }
    [class*="st-key-pp_item_"]:hover { background:#F3EEE5; }
    .pp-item { display:flex; align-items:center; gap:.75rem; }
    .pp-bolinha { width:26px; height:26px; border-radius:50%; flex:none; display:grid; place-items:center;
        background:#EDE7DC; color:var(--muted); font:500 12px Inter; }
    .pp-item.atual .pp-bolinha { background:var(--teal); color:#fff; box-shadow:0 0 0 4px var(--mint); }
    .pp-item.feito .pp-bolinha { background:var(--mint); color:var(--teal-dark); }
    .pp-titulo { font:500 14px Inter; color:var(--ink); }
    .pp-texto { font:12.5px/1.45 Inter; color:var(--muted); }
    .pp-item.feito .pp-titulo { color:var(--faint); text-decoration:line-through; text-decoration-color:var(--line-strong); }
    .pp-item.feito .pp-texto { display:none; }
    [class*="st-key-pp_item_"] button { white-space:nowrap; }

    [class*="st-key-config_paleta_"] { justify-content:space-between; border-bottom:1px solid var(--line); padding-bottom:.6rem; }
    .paleta { display:flex; align-items:center; gap:.35rem; }
    .paleta i { width:22px; height:22px; border:1px solid var(--line-strong); }
    .paleta span { margin-left:.6rem; }
    @keyframes pp-subir { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:none; } }

    [data-testid="stButtonGroup"] button[data-selected="true"] { background:var(--mint) !important;
        border-color:var(--teal) !important; }
    [data-testid="stButtonGroup"] button[data-selected="true"] p,
    [data-testid="stButtonGroup"] button[data-selected="true"] span { color:var(--teal-dark) !important; font-weight:700; }

    /* Equipe (diálogo) */
    [class*="st-key-equipe_membro_"], [class*="st-key-equipe_convite_"] { justify-content:space-between;
        padding:.55rem .75rem; border:1px solid var(--line); border-radius:12px; margin-bottom:.35rem; }
    .equipe-linha { font:13.5px Inter; color:var(--ink); }
    .equipe-linha div { color:var(--muted); font-size:12px; }
    .equipe-selo { margin-left:.45rem; font:600 10px Inter; letter-spacing:.6px; text-transform:uppercase;
        color:var(--teal-dark); background:var(--mint); border-radius:99px; padding:.1rem .5rem; }

    /* Typography helpers */
    .eyebrow { color:var(--teal); font:600 10.5px Inter; letter-spacing:1.2px; text-transform:uppercase; }

    /* Hero */
    .hero { display:flex; justify-content:space-between; gap:2.5rem; align-items:flex-start; margin:.4rem 0 2.2rem; }
    .hero h1 { color:var(--ink); font:600 clamp(30px,3.6vw,46px) Inter; letter-spacing:-1.6px; line-height:1.08; margin:.5rem 0 .7rem; }
    .lede { color:var(--muted); font:15px/1.65 Inter; max-width:640px; }
    .source-list { color:var(--muted); font:13px Inter; margin-top:.9rem; display:flex; align-items:center; gap:.6rem; }
    .source-list .eyebrow { color:var(--faint); }

    /* Welcome screen (no source selected) */
    @keyframes welcomeFadeIn { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }
    .welcome-screen {
        min-height:calc(100vh - 8rem); display:flex; flex-direction:column; justify-content:center; align-items:flex-start;
    }
    .welcome-screen h1 {
        color:var(--ink); font:600 clamp(30px,3.6vw,46px) Inter; letter-spacing:-1.6px; line-height:1.08; margin:0 0 .8rem;
        opacity:0; animation:welcomeFadeIn 1s ease .3s forwards;
    }
    .welcome-screen .lede {
        font-size:17px; max-width:520px;
        opacity:0; animation:welcomeFadeIn 1s ease 1.6s forwards;
    }

    /* Metric cards */
    .metric-card { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); padding:1.1rem 1.25rem; min-height:104px; box-shadow:var(--shadow-sm); transition:box-shadow .15s ease, transform .15s ease; }
    .metric-card:hover { box-shadow:var(--shadow-md); transform:translateY(-1px); }
    .metric-card.green { background:var(--mint); border-color:#D9DEC6; }
    .metric-label { color:var(--faint); font:600 9.5px Inter; letter-spacing:1px; }
    .metric-value { color:var(--ink); font:600 28px Inter; margin:.5rem 0 0; letter-spacing:-.6px; }
    .metric-hint { color:var(--muted); font:11.5px Inter; margin-top:.15rem; }

    /* Panels */
    .panel { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); padding:1.5rem 1.65rem; margin-top:1.2rem; box-shadow:var(--shadow-sm); }
    .panel-title { color:var(--ink); font:500 19px Inter; letter-spacing:-.3px; margin:.4rem 0 1.1rem; }

    /* Flat table (background matches page, only horizontal lines) */
    .flat-table { width:100%; border-collapse:collapse; background:transparent; margin-top:0; }
    .flat-table th {
        text-align:left; color:var(--faint) !important; font:600 10px Inter; letter-spacing:1px; text-transform:uppercase;
        padding:.55rem .5rem; border-bottom:1px solid var(--line-strong);
    }
    .flat-table td {
        text-align:left; color:var(--ink) !important; font:14px Inter; padding:.7rem .5rem; border-bottom:1px solid var(--line);
    }
    .flat-table tr:last-child td { border-bottom:none; }

    /* Row-based table with an action button per row (Painel Geral / Cadastro) */
    .painel-row-th {
        color:var(--faint) !important; font:600 10px Inter; letter-spacing:1px; text-transform:uppercase; padding:.3rem 0;
    }
    .painel-row-td { color:var(--ink) !important; font:14px Inter; padding:.4rem 0; }
    [data-testid="stHorizontalBlock"]:has(.painel-row-td) { border-bottom:1px solid var(--line); align-items:center; min-height:2.4rem !important; }
    [data-testid="stHorizontalBlock"]:has(.painel-row-th) { border-bottom:1px solid var(--line-strong); align-items:center; min-height:1.7rem !important; }
    [data-testid="stVerticalBlock"]:has(> [data-testid="stHorizontalBlock"] .painel-row-th),
    [data-testid="stVerticalBlock"]:has(> [data-testid="stHorizontalBlock"] .painel-row-td) { gap:.1rem !important; }
    [data-testid="stMarkdown"]:has(.painel-row-th) > div,
    [data-testid="stMarkdown"]:has(.painel-row-td) > div { display:block !important; height:auto !important; }
    [data-testid="stMarkdown"]:has(.painel-row-th) [data-testid="stMarkdownContainer"],
    [data-testid="stMarkdown"]:has(.painel-row-td) [data-testid="stMarkdownContainer"] { height:auto !important; }
    [data-testid="stElementContainer"]:has(.painel-row-th),
    [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .painel-row-th),
    [data-testid="stColumn"]:has(.painel-row-th) { height:auto !important; min-height:1.7rem !important; }
    [data-testid="stElementContainer"]:has(.painel-row-td),
    [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .painel-row-td),
    [data-testid="stColumn"]:has(.painel-row-td) { height:auto !important; min-height:2.4rem !important; }
    div[class*="st-key-painel_mov_"] button,
    div[class*="st-key-edit_processo_"] button,
    div[class*="st-key-edit_cnpj_"] button,
    div[class*="st-key-edit_sei_"] button,
    div[class*="st-key-sei_hist_"] button {
        width:30px; height:30px; padding:0; display:flex; align-items:center; justify-content:center;
        border-radius:6px; border:none; background:transparent; box-shadow:none;
    }
    div[class*="st-key-painel_mov_"] button:hover,
    div[class*="st-key-edit_processo_"] button:hover,
    div[class*="st-key-edit_cnpj_"] button:hover,
    div[class*="st-key-edit_sei_"] button:hover,
    div[class*="st-key-sei_hist_"] button:hover { background:var(--mint); }
    div[class*="st-key-painel_mov_"] button span[data-testid="stIconMaterial"],
    div[class*="st-key-edit_processo_"] button span[data-testid="stIconMaterial"],
    div[class*="st-key-edit_cnpj_"] button span[data-testid="stIconMaterial"],
    div[class*="st-key-edit_sei_"] button span[data-testid="stIconMaterial"],
    div[class*="st-key-sei_hist_"] button span[data-testid="stIconMaterial"] { color:var(--ink) !important; font-size:18px !important; }
    div[class*="st-key-sei_link_"] a[data-testid="stBaseLinkButton"] {
        width:30px; height:30px; padding:0; display:flex; align-items:center; justify-content:center;
        border-radius:6px; border:none; background:transparent; box-shadow:none;
    }
    div[class*="st-key-sei_link_"] a[data-testid="stBaseLinkButton"]:hover { background:var(--mint); }
    div[class*="st-key-sei_link_"] a[data-testid="stBaseLinkButton"] span[data-testid="stIconMaterial"] { color:var(--ink) !important; font-size:18px !important; }


    /* No clique, a dica some na hora: a ação já foi feita e a janela que ela abre não fica atrás da dica.
       As dicas presas (o mouse saiu, mas o Streamlit não viu) são tratadas em assets/dicas.js. */
    .st-key-gj_dicas { display:none !important; }
    html:has([data-testid="stTooltipHoverTarget"]:active)
        :is([data-testid="stTooltipContent"], [data-testid="stTooltipErrorContent"]) {
        visibility:hidden !important; pointer-events:none !important; }

    /* Small toolbar buttons (filter / add / delete): compact, flat, no border, top-left above table */
    div[class*="_toolbar"][data-testid="stVerticalBlock"] {
        flex-direction:row !important; align-items:center !important; gap:.15rem !important; margin-top:.2rem; margin-bottom:0;
    }
    div[data-testid="stLayoutWrapper"]:has(> [class*="_toolbar"]) { margin-bottom:-1rem !important; }
    div[class*="_toolbar"][data-testid="stVerticalBlock"] [data-testid="stElementContainer"] { width:fit-content !important; }
    div[class*="st-key-toolbar_"] [data-testid="stTooltipHoverTarget"] { width:auto !important; }
    div[class*="st-key-toolbar_"] button {
        width:30px; height:30px; padding:0; display:flex; align-items:center; justify-content:center;
        border-radius:6px; border:none; background:var(--paper); box-shadow:none;
    }
    div[class*="st-key-toolbar_"] button:hover { background:var(--mint); }
    div[class*="st-key-toolbar_"] button p { margin:0 !important; font:16px Inter !important; }
    div[class*="st-key-toolbar_"] button span[data-testid="stIconMaterial"] { color:var(--ink) !important; font-size:18px !important; }

    /* Janelas de filtro: opções à vista, marcadas na cor primária (st.pills) */
    button[kind="pills"], button[kind="pillsActive"] { border-radius:999px; }
    button[kind="pills"] { background:var(--paper); border-color:var(--line-strong); color:var(--ink); }
    button[kind="pills"]:hover { background:var(--mint); border-color:var(--btn-primary); color:var(--ink); }
    button[kind="pillsActive"], button[kind="pillsActive"]:hover {
        background:var(--btn-primary); border-color:var(--btn-primary); color:var(--on-btn-primary);
    }
    button[kind="pillsActive"] p { color:var(--on-btn-primary) !important; }
    /* Funil com filtro aplicado: preenchido, com o ícone claro */
    div[class*="st-key-toolbar_"] button[kind="primary"] { background:var(--btn-primary); }
    div[class*="st-key-toolbar_"] button[kind="primary"] span[data-testid="stIconMaterial"] { color:var(--on-btn-primary) !important; }
    /* Ações do item, acima da caixa de fontes: só os ícones, sem fundo */
    div.st-key-toolbar_item_acoes button, div.st-key-toolbar_fontes_cabeca button { background:transparent !important; }
    div.st-key-toolbar_item_acoes button:hover:not(:disabled),
    div.st-key-toolbar_fontes_cabeca button:hover:not(:disabled) { background:var(--mint) !important; }
    div.st-key-toolbar_item_acoes button:disabled, div.st-key-toolbar_fontes_cabeca button:disabled { opacity:.4; }

    /* Processos e CNPJ › Itens monitorados: a lista e a página de cada item */
    /* O card inteiro é clicável: um botão invisível (st-key-pc_abrir_) cobre o card todo. O espaço interno
       fica no próprio card (.item-card), igual nos quatro lados, e o Streamlit não põe margem nenhuma. */
    div[class*="st-key-pc_linha_"] {
        position:relative; cursor:pointer; gap:0 !important; padding:0 !important; overflow:hidden;
        background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
        box-shadow:var(--shadow-sm); transition:box-shadow .15s ease, border-color .15s ease; }
    div[class*="st-key-pc_linha_"]:hover { box-shadow:var(--shadow-md); border-color:var(--line-strong); }
    div[class*="st-key-pc_linha_"]:has(button:focus-visible) { outline:2px solid var(--btn-primary); outline-offset:2px; }
    div[class*="st-key-pc_linha_"] > div, div[class*="st-key-pc_linha_"] [data-testid="stHtml"] { margin:0 !important; padding:0 !important; }
    div[class*="st-key-pc_abrir_"] { position:absolute !important; inset:0; z-index:2; margin:0 !important;
        width:100% !important; height:100% !important; }
    div[class*="st-key-pc_abrir_"] > div, div[class*="st-key-pc_abrir_"] [data-testid="stTooltipHoverTarget"] {
        width:100% !important; height:100% !important; }
    div[class*="st-key-pc_abrir_"] button { width:100% !important; height:100% !important; min-height:0 !important;
        opacity:0; cursor:pointer; border:0 !important; padding:0 !important; }
    .item-card { display:grid; grid-template-columns:minmax(0, 1.15fr) minmax(0, 1fr) 1.25rem; gap:.5rem 2rem;
        align-items:center; padding:1.25rem 1.5rem; min-height:118px; box-sizing:border-box; }
    .item-card-esq, .item-card-dir { min-width:0; display:flex; flex-direction:column; justify-content:center; }
    .item-card-dir { align-self:stretch; border-left:1px solid var(--line); padding-left:1.75rem; }
    .item-card-seta { color:var(--faint); font:300 26px/1 var(--gj-sans); text-align:right; transition:transform .15s ease, color .15s ease; }
    div[class*="st-key-pc_linha_"]:hover .item-card-seta { color:var(--ink); transform:translateX(3px); }
    .item-linha-cabeca, .item-linha-rotulo { color:var(--teal); font:600 10px/1.4 Inter; letter-spacing:1px; text-transform:uppercase; }
    .item-linha-rotulo { color:var(--faint); }
    .item-linha-titulo { color:var(--ink); font:400 21px/1.3 var(--gj-serifa); margin:.2rem 0 .15rem; overflow-wrap:anywhere; }
    .item-linha-mov { color:var(--ink); font:400 13px/1.5 var(--gj-sans); margin:.35rem 0 .2rem;
        display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
    .item-linha-sub { color:var(--muted); font:300 12.5px/1.55 var(--gj-sans); }
    .item-linha-nome { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
    .item-linha-resp { margin-top:.6rem; line-height:1; }
    .item-resp { display:inline-block; border-radius:999px; padding:.15rem .65rem; color:var(--ink);
        background:var(--paper); font:500 11.5px/1.5 var(--gj-sans); white-space:nowrap; max-width:100%;
        overflow:hidden; text-overflow:ellipsis; vertical-align:middle; }
    .item-novas { display:inline-block; margin-left:.45rem; padding:.05rem .55rem; border-radius:999px;
        background:#ECEEDF; color:var(--btn-primary); font:600 11px/1.6 Inter; }
    @media (max-width: 760px) {
        .item-card { grid-template-columns:minmax(0, 1fr) 1rem; }
        .item-card-dir { grid-column:1; grid-row:2; border-left:0; padding-left:0; border-top:1px solid var(--line);
            padding-top:.6rem; }
        .item-card-seta { grid-column:2; grid-row:1 / span 2; }
    }
    /* A página do item: à direita do título, a caixa de fontes com as ações no alto */
    .st-key-item_fontes { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius);
        padding:1rem 1.15rem 1.1rem; box-shadow:var(--shadow-sm); gap:.35rem !important; }
    .fontes-titulo { color:var(--ink); font:400 20px/1.2 var(--gj-serifa); }
    .fonte-conta { display:inline-block; margin-left:.3rem; padding:.05rem .5rem; border-radius:999px; vertical-align:3px;
        background:var(--paper); color:var(--muted); font:500 11px/1.5 var(--gj-sans); }
    .fontes-vazio { color:var(--muted); font:300 13px/1.55 var(--gj-sans); padding:1.1rem 1rem; margin:.4rem 0 .3rem;
        border:1px dashed var(--line-strong); border-radius:8px; text-align:center; }
    div[class*="st-key-fonte_linha_"] { gap:0 !important; border-top:1px solid var(--line); padding:.45rem 0 .5rem; }
    div[class*="st-key-fonte_linha_"] .stButton,
    div[class*="st-key-fonte_linha_"] [data-testid="stTooltipHoverTarget"] { width:100% !important; justify-content:flex-start !important; }
    div[class*="st-key-fonte_linha_"] .stButton > button { width:100% !important; justify-content:flex-start !important;
        padding:0 !important; min-height:0; text-align:left; }
    div[class*="st-key-fonte_linha_"] .stButton > button > div,
    div[class*="st-key-fonte_linha_"] .stButton > button [data-testid="stMarkdownContainer"] {
        justify-content:flex-start !important; text-align:left !important; min-width:0; }
    div[class*="st-key-fonte_linha_"] .stButton > button[kind="tertiary"] p { font:500 13.5px/1.4 var(--gj-sans) !important;
        color:var(--ink); text-align:left; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    div[class*="st-key-fonte_linha_"] .stButton > button[kind="tertiary"]:hover p { color:var(--btn-primary); }
    div[class*="st-key-fonte_linha_"] .fonte-meta { padding-left:0; text-align:left; }
    div[class*="st-key-fonte_linha_"] { gap:.55rem !important; }
    div[class*="st-key-fonte_linha_"] [data-testid="stCheckbox"] { min-height:0; padding-top:1px; }
    div[class*="st-key-fonte_linha_"] [data-testid="stElementContainer"]:has([data-testid="stCheckbox"]) {
        width:auto !important; flex:0 0 auto; }
    div[class*="st-key-fonte_corpo_"] { gap:0 !important; flex:1 1 auto; min-width:0; }
    .fontes-a-excluir { margin:.2rem 0 .6rem 1.1rem; padding:0; color:var(--ink); font:400 13.5px/1.6 var(--gj-sans); }
    .fonte-meta { color:var(--faint); font:400 11.5px/1.5 var(--gj-sans); }
    .fonte-titulo { color:var(--ink); font:400 22px/1.3 var(--gj-serifa); overflow-wrap:anywhere; }
    .fonte-obs { color:var(--muted); font:300 13.5px/1.5 var(--gj-sans); margin-top:.3rem; }
    .st-key-item_mov_titulo { margin-top:1.6rem; }
    .item-mov-titulo { color:var(--ink); font:400 22px/1.2 var(--gj-serifa); }
    .item-mov-resumo { color:var(--muted); font:300 13.5px/1.55 var(--gj-sans); margin-top:.15rem; }
    .item-secao { margin:1.4rem 0 .6rem; }
    .item-dados { display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:1rem 1.6rem; margin:0;
        background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); padding:1.1rem 1.25rem; }
    .item-dados dt { color:var(--faint); font:600 9.5px Inter; letter-spacing:1px; text-transform:uppercase; }
    .item-dados dd { color:var(--ink); font:400 14px/1.45 var(--gj-sans); margin:.25rem 0 0; white-space:pre-line;
        overflow-wrap:anywhere; }
    .item-dados .largo { grid-column:1 / -1; }
    .st-key-dados_cabeca .item-secao { margin:0; }
    .st-key-dados_cabeca { margin:1.4rem 0 .6rem; }
    .st-key-pc_editar_detalhes, .st-key-pc_editar_detalhes button { width:auto; flex-shrink:0; white-space:nowrap; }


    /* Status chips */
    .status-ok, .status-warn, .status-neutral { border-radius:8px; padding:.8rem 1.05rem; font:500 12.5px/1.5 Inter; margin:.3rem 0; }
    .status-ok { color:var(--teal-dark); background:var(--mint); border:1px solid #D9DEC6; }
    .status-warn { color:#8a6d1f; background:#fdf6e3; border:1px solid #f1e0ad; border-left:3px solid var(--yellow); }
    .status-neutral { color:var(--muted); background:#EFE9DE; border:1px solid var(--line); }
    .status-info { border-radius:8px; padding:.8rem 1.05rem; font:500 12.5px/1.6 Inter; margin:.3rem 0; color:#1d4e6b; background:#eaf3fa; border:1px solid #c9dced; border-left:3px solid #3f8fcf; }
    .status-info strong { font-weight:700; }
    .process-code { color:var(--teal-dark); font:500 12px Inter; background:var(--mint); border-radius:6px; padding:.45rem .7rem; margin:.3rem 0; }

    /* Streamlit widget polish */
    .stButton > button, .stFormSubmitButton > button, .stLinkButton > a { border-radius:8px; font-weight:700; letter-spacing:-.1px; transition:transform .1s ease, box-shadow .15s ease; }
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"], .stLinkButton > a[kind="primary"] {
        background:var(--btn-primary); border:1px solid var(--btn-primary); color:var(--on-btn-primary) !important;
        box-shadow:0 4px 12px -4px rgba(20,125,114,.3);
    }
    .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover, .stLinkButton > a[kind="primary"]:hover {
        background:var(--btn-primary-dark); border-color:var(--btn-primary-dark); color:var(--on-btn-primary) !important; transform:translateY(-1px);
    }
    .stButton > button[kind="primary"] p, .stFormSubmitButton > button[kind="primaryFormSubmit"] p, .stLinkButton > a[kind="primary"] p { color:var(--on-btn-primary) !important; }
    /* Desativado: a mesma cor, apagada, sem sombra nem resposta ao mouse. */
    .stButton > button[kind="primary"]:disabled, .stFormSubmitButton > button[kind="primaryFormSubmit"]:disabled {
        background:var(--btn-primary); border-color:var(--btn-primary); opacity:.45; box-shadow:none;
        transform:none; cursor:not-allowed;
    }
    .stButton > button:not([kind="primary"]) { border-color:var(--line-strong); }
    .stFormSubmitButton > button:not([kind="primaryFormSubmit"]) { border-color:var(--line-strong); }
    .stLinkButton > a[disabled], .stLinkButton > a[aria-disabled="true"] {
        background:var(--btn-primary); border-color:var(--btn-primary); color:var(--on-btn-primary) !important; opacity:.5; pointer-events:none;
    }
    div[data-testid="stForm"] { border:1px dashed var(--line-strong); border-radius:8px; padding:1.1rem; background:var(--surface); }
    .stTextInput input, .stSelectbox [data-baseweb="select"] { border-radius:7px !important; }
    .stTextInput input:focus { border-color:var(--teal) !important; box-shadow:0 0 0 1px var(--teal) !important; }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] { gap:4px; border-bottom:1px solid var(--line); }
    .stTabs [data-baseweb="tab"] { height:44px; border-radius:8px 8px 0 0; padding:0 18px; font-weight:700; color:var(--muted); background:transparent; }
    .stTabs [aria-selected="true"] { color:var(--teal-dark) !important; background:var(--mint); }
    .stTabs [data-baseweb="tab-highlight"] { background-color:var(--teal); }
    .stTabs [data-baseweb="tab-border"] { display:none; }

    /* Square link button (SEI access link) */
    div[class*="st-key-sei_dialog_link_"] a[data-testid="stBaseLinkButton"] {
        display:flex; align-items:center; justify-content:center;
        width:48px; height:48px; padding:0; font-size:18px; border-radius:8px;
    }

    /* Subjanela "Novo link de acesso" dentro do cadastro de processo */
    div[class*="st-key-novo_link_"] {
        background:var(--paper); border-color:var(--line-strong) !important; border-radius:8px;
        margin:-.35rem 0 .6rem; box-shadow:inset 3px 0 0 var(--teal);
    }
    .subjanela-titulo { font-family:Newsreader,serif; font-style:italic; font-weight:500; font-size:19px; color:var(--teal); }


    /* Expander & dataframe */
    div[data-testid="stExpander"] { border:1px solid var(--line); border-radius:8px; background:var(--surface); }
    div[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:8px; overflow:hidden; }

    h2,h3,p { font-family:Inter,sans-serif; }
    @media (max-width:900px) { .block-container { padding:1.5rem 1.5rem 3rem; } .hero { display:block; } }

    /* ================= identidade gestorjus (veja DESIGN.md) =================
       Vem por último para valer sobre as regras acima: Inter no texto, Newsreader nos títulos,
       cantos retos, linhas finas no lugar de sombras e botões retangulares em caixa alta. */
    :root { --gj-serifa:'Newsreader', Georgia, serif; --gj-sans:'Inter', 'Helvetica Neue', Arial, sans-serif;
        --radius:2px; --shadow-sm:none; --shadow-md:0 14px 34px -22px rgba(47,52,47,.4); }
    html, body, [class*="css"], .stApp, button, input, textarea, select, h2, h3, p { font-family:var(--gj-sans); }
    [data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3 {
        font-family:var(--gj-serifa) !important; font-weight:400 !important; letter-spacing:-.01em; }

    /* Marca na barra lateral: o símbolo e "gestorjus" na Newsreader */
    .brand { display:flex; align-items:center; gap:.8rem; padding:.4rem 0 .3rem .2rem; }
    .brand-logo-icon { width:auto; height:42px; min-width:0; }
    .brand-title { font:400 28px/1 var(--gj-serifa); letter-spacing:-.025em; margin:0; }
    .brand-subtitle { font:italic 400 14px/1.3 var(--gj-serifa); letter-spacing:0; text-transform:none; margin-top:.25rem; }

    /* Barra lateral: itens em caixa alta pequena, como o menu do site */
    [data-testid="stSidebar"] .stButton > button { border-radius:0 !important; padding:9px 14px; }
    [data-testid="stSidebar"] .stButton > button p { font:400 12.5px/1.2 var(--gj-sans) !important; letter-spacing:.07em;
        text-transform:uppercase; }
    [data-testid="stSidebar"] .stCaption, [data-testid="stSidebar"] small { font-family:var(--gj-sans); letter-spacing:.04em; }

    /* Rótulos */
    .eyebrow { font:400 11px/1.4 var(--gj-sans); letter-spacing:.08em; color:var(--teal); }
    [data-testid="stMarkdownContainer"] > .eyebrow:only-child { margin-bottom:.45rem; }
    .rotulo-pagina { font:italic 500 19px/1.2 var(--gj-serifa); color:var(--teal); margin-bottom:.1rem; }
    .metric-label, .flat-table th, .painel-row-th { font-weight:400 !important; letter-spacing:.08em; }

    /* Títulos em serifa fina, como no site */
    .hero h1, .welcome-screen h1 { font:200 clamp(36px,4.2vw,60px)/1.05 var(--gj-serifa); letter-spacing:-.015em;
        font-variation-settings:'opsz' 72; color:var(--ink); }
    .lede { font:300 17px/1.5 var(--gj-sans); color:var(--muted); }
    /* Janela de movimentações do SEI: a dica da extensão sob o botão e, sem card, os menus de colar e cadastrar */
    .dica-sei { text-align:center; font:300 13px/1.5 var(--gj-sans); color:var(--muted); margin-top:-.4rem; }
    .dica-sei a { color:var(--teal); }
    .st-key-andamentos_sem_extensao div[data-testid="stExpander"],
    .st-key-andamentos_sem_extensao div[data-testid="stExpander"] details,
    .st-key-andamentos_sem_extensao div[data-testid="stForm"] {
        border:none !important; background:transparent !important; box-shadow:none !important; }
    .st-key-andamentos_sem_extensao summary { padding:.2rem 0 !important; min-height:0 !important; width:fit-content;
        background:transparent !important; }
    .st-key-andamentos_sem_extensao summary p { font:400 13px/1.5 var(--gj-sans) !important; color:var(--muted); }
    .st-key-andamentos_sem_extensao summary:hover p { color:var(--ink); }
    .st-key-andamentos_sem_extensao div[data-testid="stExpanderDetails"] { padding:.3rem 0 .8rem !important; }
    .st-key-andamentos_sem_extensao div[data-testid="stForm"] { padding:0 !important; }

    /* Painel Geral: as pendências do resumo, logo abaixo da situação do dia */
    .lede b { font-weight:500; color:var(--ink); }
    .hero.hero-resumo { margin-bottom:.4rem; }
    .st-key-painel_resumo { margin-bottom:1.4rem; }
    .st-key-painel_resumo button { border-radius:999px !important; padding:.3rem .95rem; min-height:0; }
    .st-key-painel_resumo button p { font:400 13px/1.5 var(--gj-sans) !important; letter-spacing:0 !important;
        text-transform:none !important; }
    .panel-title { font:300 26px/1.15 var(--gj-serifa); letter-spacing:-.01em; }
    .metric-value { font:300 36px/1.05 var(--gj-serifa); letter-spacing:-.01em; }
    .metric-hint { font:300 12px/1.4 var(--gj-sans); }
    .pp-contagem { font:300 22px var(--gj-serifa); }

    /* Superfícies: sem sombra, cantos retos, linhas finas */
    .metric-card, .panel, div[data-testid="stExpander"], div[data-testid="stDataFrame"], div[data-testid="stForm"],
    .status-ok, .status-warn, .status-neutral, .status-info, .process-code, .st-key-primeiros_passos,
    [class*="st-key-pp_item_"], [class*="st-key-equipe_membro_"], [class*="st-key-equipe_convite_"] {
        border-radius:2px !important; box-shadow:none !important; }
    .metric-card:hover { box-shadow:none; transform:none; border-color:var(--line-strong); }
    .metric-card.green { border-color:#D9DEC6; }
    div[data-testid="stForm"] { border:1px solid var(--line); background:var(--surface); }
    .pp-barra, .pp-barra > div, .equipe-selo { border-radius:0 !important; }
    .pp-barra > div { background:var(--teal); }
    .status-info { color:#3E4A3F; background:#E6EAE3; border-color:#CFD6CB; border-left-color:#7D8A7A; }
    div[class*="st-key-profile_id_card"] .id-card, div[class*="st-key-profile_id_card"]:hover .id-card {
        box-shadow:none; transform:none; }
    div[class*="st-key-profile_id_card"] .id-card-photo { background:var(--teal); color:var(--paper) !important;
        font:400 22px var(--gj-serifa); }
    div[class*="st-key-profile_id_card"] .id-card-username { font:500 15px var(--gj-sans); }
    div[class*="st-key-profile_id_card"] .id-card-office { font:italic 400 14px var(--gj-serifa); }

    /* Botões: retângulo, caixa alta pequena (como no site) */
    .stButton > button, .stFormSubmitButton > button, .stLinkButton > a, .stDownloadButton > button {
        border-radius:0 !important; box-shadow:none !important; }
    .stButton > button p, .st-key-painel_proc_ver button p, .st-key-painel_cnpj_ver button p,
    .st-key-painel_cnpj_atualizar button p, .st-key-painel_proc_atualizar button p, .stFormSubmitButton > button p, .stLinkButton a p, .stDownloadButton > button p {
        font:400 12.5px/1.2 var(--gj-sans) !important; letter-spacing:.07em; text-transform:uppercase; }
    .stButton > button:hover, .stFormSubmitButton > button:hover, .stLinkButton > a:hover { transform:none !important; }
    .stButton > button[kind="tertiary"] p { font-size:14px !important; letter-spacing:0; text-transform:none; }

    /* Menu do topo de Links e E-mails e de Processos e CNPJ: as partes em texto grande, sem contorno. O da parte aberta fica preenchido,
       na cor do botão principal; o outro só ganha um fundo leve com o mouse em cima. */
    div[class*="st-key-menu_secoes_"] { margin:.2rem 0 1.1rem; }
    div[class*="st-key-menu_secoes_"] .stButton > button {
        width:100%; justify-content:center; background:transparent !important; border:0 !important;
        padding:.5rem 1rem !important; min-height:0; transform:none !important; }
    div[class*="st-key-menu_secoes_"] .stButton > button p {
        font:300 34px/1.2 var(--gj-serifa) !important; letter-spacing:-.01em !important; text-transform:none !important;
        color:var(--ink) !important; }
    div[class*="st-key-menu_secoes_"] .stButton > button:hover { background:var(--mint) !important; }
    div[class*="st-key-menu_secoes_"] .stButton > button[kind="primary"],
    div[class*="st-key-menu_secoes_"] .stButton > button[kind="primary"]:hover { background:var(--btn-primary) !important; }
    div[class*="st-key-menu_secoes_"] .stButton > button[kind="primary"] p { color:var(--on-btn-primary) !important; }

    /* Texto no meio da altura. O <p> dos botões é inline numa linha mais alta que ele, e o Markdown tem
       margem de baixo negativa, que só serve a parágrafos: os dois empurravam o texto para baixo. */
    button [data-testid="stMarkdownContainer"] p, a[data-testid^="stBaseLinkButton"] [data-testid="stMarkdownContainer"] p {
        display:block; margin:0; }
    [data-testid="stHorizontalBlock"]:not(:has(> [data-testid="stColumn"])) [data-testid="stMarkdownContainer"]:has(> div:last-child) {
        margin-bottom:0; }

    .email-previa { white-space:pre-wrap; border:1px solid var(--line); background:var(--surface); padding:.9rem 1rem;
        font:300 14px/1.5 var(--gj-sans); color:var(--ink); }
    .email-previa b { display:block; font-weight:500; padding-bottom:.6rem; margin-bottom:.6rem; border-bottom:1px solid var(--line); }

    /* Abas: só um traço embaixo da selecionada */
    .stTabs [data-baseweb="tab"] { border-radius:0; background:transparent; }
    .stTabs [data-baseweb="tab"] p { font:400 12.5px var(--gj-sans); letter-spacing:.07em; text-transform:uppercase; }
    .stTabs [aria-selected="true"] { background:transparent; color:var(--ink) !important; }

    /* Campos e janelas */
    .stTextInput input, .stSelectbox [data-baseweb="select"], .stTextArea textarea, .stNumberInput input,
    .stDateInput input, [data-baseweb="input"], [data-baseweb="textarea"] { border-radius:0 !important; }
    [role="dialog"] { border-radius:2px !important; }
    [role="dialog"] h2, [role="dialog"] h2 p { font-family:var(--gj-serifa) !important; font-weight:300 !important;
        font-size:30px !important; line-height:1.1 !important; letter-spacing:-.01em; }
    .gj-google { display:inline-flex; align-items:center; gap:.65rem; min-height:2.5rem;
        padding:.45rem 1rem; box-sizing:border-box; background:var(--surface);
        border:1px solid var(--line-strong); color:var(--ink) !important; font:400 14px/1.2 var(--gj-sans);
        text-decoration:none !important; transition:border-color .15s; }
    a.gj-google:hover { border-color:var(--teal); }
    a.gj-google:focus-visible { outline:2px solid var(--teal); outline-offset:2px; }
    a.gj-google.gj-largo { display:flex; justify-content:center; width:100%; }
    .gj-google svg, .gj-google-conta svg { flex:none; }
    .gj-google-conta { display:flex; align-items:center; gap:.65rem; color:var(--ink); font:14px Inter; }
    .gj-google-conta b { font-weight:600; }
    .gj-google.gj-desligado { opacity:.55; cursor:not-allowed; }
    .gj-google.gj-desligado em { font:500 11px Inter; font-style:normal; color:var(--muted);
        text-transform:uppercase; letter-spacing:.6px; }
    .gj-provedores { display:flex; flex-wrap:wrap; gap:.6rem; margin:.2rem 0 .4rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@functools.lru_cache(maxsize=1)
def _componente_dicas():
    return st.components.v2.component(
        "gestorjus_dicas", html="<span></span>",
        js=(Path(__file__).parent / "assets" / "dicas.js").read_text(encoding="utf-8"),
    )


_componente_dicas()(key="gj_dicas")  # fecha as dicas (help=) que o Streamlit deixa presas na tela


PALETA_PADRAO = "gestorjus"
COLOR_PALETTES = {
    # A identidade do site (DESIGN.md): papel claro, barra lateral sálvia, chumbo e verde-oliva.
    # Substitui a antiga "Grafite": quem tinha ela salva passa para esta (paleta que deixou de existir).
    "gestorjus": {
        "ink": "#2F342F", "muted": "#5F665D", "faint": "#8E968B",
        "line": "#E4DED3", "line-strong": "#D3CCBF",
        "paper": "#F7F2EA", "surface": "#FCFAF5",
        "teal": "#5E6B43", "teal-dark": "#46512F", "mint": "#ECEEDF",
        "yellow": "#C99A2E", "coral": "#C26B55",
        "navy": "#2F342F", "navy-soft": "#3B423B",
        "btn-primary": "#5E6B43", "btn-primary-dark": "#46512F", "on-btn-primary": "#F7F2EA",
        "sidebar-bg-start": "#D3D8D1", "sidebar-bg-end": "#CDD3CB",
        "sidebar-text": "#2F342F", "sidebar-text-muted": "rgba(47,52,47,.62)",
        "sidebar-title": "#2F342F", "sidebar-subtitle": "rgba(47,52,47,.66)",
        "sidebar-border": "rgba(47,52,47,.14)", "sidebar-border-strong": "rgba(47,52,47,.24)",
        "sidebar-hover": "rgba(47,52,47,.06)", "sidebar-divider": "rgba(47,52,47,.16)",
        "sidebar-btn-bg": "transparent", "sidebar-btn-hover-bg": "rgba(47,52,47,.07)",
        "sidebar-btn-border": "rgba(47,52,47,.2)", "sidebar-btn-text": "#2F342F",
        "sidebar-btn-selected-bg": "#2F342F", "sidebar-btn-selected-text": "#F2ECE1",
    },
    "Zero": {
        "ink": "#000000", "muted": "#545b6c", "faint": "#8990a1",
        "line": "#e3e3e1", "line-strong": "#cfcfcd",
        "paper": "#f7f6f2", "surface": "#ffffff",
        "teal": "#12264A", "teal-dark": "#0c1a33", "mint": "#eef1f6",
        "yellow": "#FFC400", "coral": "#e98770",
        "navy": "#12264A", "navy-soft": "#1c355e",
        "btn-primary": "#FFC400", "btn-primary-dark": "#E6B000", "on-btn-primary": "#000000",
        "sidebar-bg-start": "#ffffff", "sidebar-bg-end": "#ffffff",
        "sidebar-text": "#000000", "sidebar-text-muted": "rgba(0,0,0,.6)",
        "sidebar-title": "#000000", "sidebar-subtitle": "rgba(0,0,0,.65)",
        "sidebar-border": "rgba(0,0,0,.12)", "sidebar-border-strong": "rgba(18,38,74,.4)",
        "sidebar-hover": "rgba(18,38,74,.06)", "sidebar-divider": "rgba(0,0,0,.1)",
        "sidebar-btn-bg": "transparent", "sidebar-btn-hover-bg": "rgba(18,38,74,.06)",
        "sidebar-btn-border": "#12264A", "sidebar-btn-text": "#12264A",
        "sidebar-btn-selected-bg": "#12264A", "sidebar-btn-selected-text": "#ffffff",
    },
}

if "color_palette" not in st.session_state:
    st.session_state.color_palette = PALETA_PADRAO

_active_palette = COLOR_PALETTES[st.session_state.color_palette]
st.markdown(
    "<style>:root {"
    + "".join(f"--{var}:{value};" for var, value in _active_palette.items())
    + "}</style>",
    unsafe_allow_html=True,
)


def card(label: str, value: str, hint: str, green: bool = False) -> None:
    tone = " green" if green else ""
    st.markdown(
        f'<div class="metric-card{tone}"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-hint">{hint}</div></div>',
        unsafe_allow_html=True,
    )


def status(message: str, kind: str = "neutral") -> None:
    st.markdown(f'<div class="status-{kind}">{message}</div>', unsafe_allow_html=True)


def find_credencial_for_processo(numero: str):
    for item in st.session_state.credenciais:
        if item.get("processo") == numero:
            return item
    return None


def dias_desde(momento: datetime) -> int:
    """Quantos dias de calendário se passaram: ontem às 23h é "ontem" mesmo às 8h de hoje (não "0 dias")."""
    return (date.today() - momento.date()).days


def ultima_consulta_label(momento: datetime | None) -> str:
    """ "Hoje às 14:32", "Ontem às 09:10" ou "05/12/2026 às 16:20"."""
    if not momento:
        return "Nunca consultado"
    dias = dias_desde(momento)
    dia = "Hoje" if dias <= 0 else "Ontem" if dias == 1 else f"{momento:%d/%m/%Y}"
    return f"{dia} às {momento:%H:%M}"


def _cor_ultima_consulta(momento: datetime | None) -> str:
    """Verde se consultado hoje; amarelo até o prazo de Configurações › Alertas; vermelho depois."""
    if not momento:
        return ""
    dias = dias_desde(momento)
    if dias <= 0:
        return "background-color:#e5f2ec"
    return "background-color:#fdf6e3" if dias <= st.session_state.prazo_sem_consulta_dias else "background-color:#fbe4de"


def estilo_ultima_consulta(momentos: list[datetime | None]):
    """Para Styler.apply(axis=None): pinta a coluna "Última consulta" pelos momentos, na ordem das linhas
    (o rótulo traz a data, e não dá mais para tirar dele os dias)."""
    def estilo(tabela: pd.DataFrame) -> pd.DataFrame:
        cores = pd.DataFrame("", index=tabela.index, columns=tabela.columns)
        cores["Última consulta"] = [_cor_ultima_consulta(momento) for momento in momentos]
        return cores
    return estilo


CORES_RESPONSAVEL = ("#ece1f7", "#dff1e8", "#fde8d3", "#e1ecf7", "#f7e1ea", "#eef2d8", "#e4f3f2", "#f3e9dc")


def _cor_responsavel(valor: str) -> str:
    """Cor fixa por pessoa, derivada do nome (a mesma pessoa tem sempre a mesma cor)."""
    if not valor or valor == "não informado":
        return ""
    cor = CORES_RESPONSAVEL[zlib.crc32(valor.strip().lower().encode("utf-8")) % len(CORES_RESPONSAVEL)]
    return f"background-color:{cor};"


def colunas_uniformes(linhas: list[dict]) -> dict:
    """Todas as colunas da tabela com a mesma largura: um texto longo não empurra as outras para fora da tela.

    A largura de partida é pequena para todas caberem; com use_container_width a tabela estica
    cada coluna por igual até ocupar o espaço, então elas ficam iguais e sem rolagem lateral.
    """
    return {coluna: st.column_config.Column(width="small") for coluna in (linhas[0] if linhas else {})}


ESTILO_ABRIR_ITEM = "color: #5E6B43; font-weight: 600"  # o número que abre a página do item (destaque)


def linhas_escolhidas(selecao) -> list[int]:
    """A linha escolhida numa tabela que aceita escolher a linha ou uma célula: a célula também vale pela linha."""
    escolha = (selecao or {}).get("selection") or {}
    if escolha.get("rows"):
        return list(escolha["rows"])
    return [escolha["cells"][0][0]] if escolha.get("cells") else []


def chave_da_tabela(nome: str, itens: list[tuple[str, dict]]) -> str:
    """A seleção de uma tabela é pela posição da linha. A chave muda com os itens mostrados (filtro, exclusão,
    processo novo), para a seleção ser desfeita em vez de passar para outro item."""
    return f"{nome}_{zlib.crc32('|'.join(ref_do_item(*par) for par in itens).encode())}"


def estilizar_responsavel(df: pd.DataFrame):
    """Devolve um Styler que colore a coluna 'Responsável' com uma cor fixa por pessoa, se a coluna existir."""
    styler = df.style
    if "Responsável" in df.columns:
        styler = styler.map(_cor_responsavel, subset=["Responsável"])
    return styler


def credencial_status(validade):
    if not validade:
        return ("Sem prazo de validade informado", "neutral")
    dias = (validade - date.today()).days
    if dias < 0:
        return (f"Vencido há {abs(dias)} dia(s)", "warn")
    if dias <= st.session_state.get("alerta_vencimento_dias", 10):
        return (f"Vence em {dias} dia(s)", "warn")
    return (f"Válido até {validade.strftime('%d/%m/%Y')}", "ok")


def credencial_link_label(item: dict) -> str:
    nome = (item.get("nome") or "").strip()
    if nome:
        label = nome
    else:
        link = item.get("link") or ""
        label = link if len(link) <= 60 else f"{link[:57]}..."
    validade = item.get("validade")
    return f"{label} (até {validade.strftime('%d/%m/%Y')})" if validade else label


def credenciais_com_link_do_orgao(org: str) -> list[dict]:
    return [c for c in st.session_state.credenciais if c["org"] == org and c.get("link")]


NOVO_LINK = "+ Cadastrar novo link"

# As duas partes da página Links e E-mails, escolhidas no menu do topo (st.session_state.le_secao).
LE_SECOES = ("Links de acesso", "E-mails padrão")


def campo_link_de_acesso(org: str, chave: str, link_atual: str = "") -> dict:
    """O campo "Link de acesso" do cadastro de um processo restrito: nenhum, um link já cadastrado do
    órgão ou um novo. O novo é preenchido numa subjanela logo abaixo (o Streamlit não abre uma janela
    sobre outra) e só é guardado em Links e E-mails quando o processo é salvo, por `link_escolhido`."""
    credenciais = credenciais_com_link_do_orgao(org)
    links = [c["link"] for c in credenciais]
    rotulos = [credencial_link_label(c) for c in credenciais]
    if link_atual and link_atual not in links:
        # O link guardado só no processo (o que a extensão do SEI manda): sem esta opção, salvar o apagaria.
        links.insert(0, link_atual)
        rotulos.insert(0, f"Link atual · {_curto(link_atual, 60)}")
        st.caption("Ao salvar, o link atual é guardado em Links e E-mails: restrito é o processo com link cadastrado lá.")
    opcoes = ["(nenhum)"] + rotulos + [NOVO_LINK]
    inicial = links.index(link_atual) + 1 if link_atual in links else 0
    escolha = st.selectbox("Link de acesso", opcoes, index=inicial, key=f"{chave}_escolha")
    if escolha != NOVO_LINK:
        if not links:
            st.caption(f"Nenhum link cadastrado para {org} ainda. Escolha \"{NOVO_LINK}\" para cadastrar um aqui mesmo.")
        posicao = opcoes.index(escolha)
        return {"link": links[posicao - 1] if posicao else ""}
    with st.container(border=True, key=f"novo_link_{chave}"):
        st.markdown('<div class="subjanela-titulo">Novo link de acesso</div>', unsafe_allow_html=True)
        nome = st.text_input("Identificador", placeholder="Ex.: Link licitação 06/2026", key=f"{chave}_novo_nome")
        link = st.text_input("Link", placeholder="https://sei.orgao.gov.br/...", key=f"{chave}_novo_link")
        validade = st.date_input("Prazo de validade", value=None, format="DD/MM/YYYY", key=f"{chave}_novo_validade")
        emails = st.text_input("E-mail(s) do órgão para pedir renovação (separados por vírgula)",
                               placeholder="ex.: protocolo@orgao.gov.br", key=f"{chave}_novo_emails")
        st.caption(f"O link fica guardado em Links e E-mails, vinculado a este processo e a {org}.")
    return {"novo": {
        "nome": nome.strip(),
        "link": link.strip(),
        "validade": validade,
        "emails": [e.strip() for e in emails.split(",") if e.strip()],
    }}


def link_escolhido(escolha: dict, org: str, numero: str) -> str:
    """O link a guardar num processo restrito. Se ainda não está em Links e E-mails, entra lá, vinculado a ele."""
    novo = escolha.get("novo")
    if novo is None:
        link = escolha["link"]
        if link and not any(c.get("link") == link for c in st.session_state.credenciais):
            st.session_state.credenciais.append({"nome": "", "link": link, "validade": None, "emails": [],
                                                 "org": org, "processo": numero})
        return link
    st.session_state.credenciais.append({**novo, "org": org, "processo": numero})
    return novo["link"]


SEI_LINK_STATUS_CATEGORIES = ["Ativo", "Em vencimento", "Vencido"]


def forma_de_acesso(proc: dict) -> str:
    return capturas_sei.forma_de_acesso(proc, st.session_state.credenciais)


def sei_link_status(proc) -> tuple[str, str | None]:
    """Retorna (rótulo exibido, categoria) para o status do link de acesso do processo SEI.

    Categoria é uma de SEI_LINK_STATUS_CATEGORIES, ou None quando não se aplica
    (consulta pública ou link não cadastrado)."""
    if forma_de_acesso(proc) != "Restrito":
        return "Consulta pública", None
    credencial = capturas_sei.credencial_do_processo(proc, st.session_state.credenciais)
    if credencial:
        validade = credencial.get("validade")
        if not validade:
            return "Ativo (sem prazo informado)", "Ativo"
        dias = (validade - date.today()).days
        if dias < 0:
            return f"Vencido há {abs(dias)} dia(s)", "Vencido"
        if dias <= st.session_state.get("alerta_vencimento_dias", 10):
            return f"Vence em {dias} dia(s)", "Em vencimento"
        return f"Válido até {validade.strftime('%d/%m/%Y')}", "Ativo"
    return "Link não cadastrado", None


def sei_consultar_link(proc: dict) -> str | None:
    """Retorna o link a abrir para consultar o processo: o link de acesso cadastrado
    diretamente no processo, o link da credencial vinculada, ou o portal de consulta
    pública do órgão quando a forma de acesso for consulta pública."""
    if proc.get("link"):
        return proc["link"]
    if forma_de_acesso(proc) == "Consulta pública":
        return SEI_CONSULTA_PUBLICA_URLS.get(proc["org"])
    return (find_credencial_for_processo(proc["number"]) or {}).get("link")


def link_do_processo(kind: str, item: dict) -> str | None:
    """Onde abrir o processo no sistema de origem: o mesmo endereço do botão Consultar da janela."""
    if kind == "SEI":
        return sei_consultar_link(item)
    if kind == "TCU":
        return item.get("conecta_url") or tcu_conecta_url(item["number"])
    return item.get("link") or None


def credencial_alert_category(item: dict) -> str | None:
    """Retorna 'Vencido', 'Em vencimento' (dentro do prazo configurado em Configurações) ou None
    para uma credencial/link."""
    validade = item.get("validade")
    if not validade:
        return None
    dias = (validade - date.today()).days
    if dias < 0:
        return "Vencido"
    if dias <= st.session_state.get("alerta_vencimento_dias", 10):
        return "Em vencimento"
    return None


def collect_link_alerts() -> list[dict]:
    alerts = []
    for idx, item in enumerate(st.session_state.credenciais):
        categoria = credencial_alert_category(item)
        if categoria:
            alerts.append({"index": idx, "item": item, "categoria": categoria, "dias": (item["validade"] - date.today()).days})
    return alerts


def _prazo_text(alert: dict) -> str:
    dias = alert["dias"]
    if dias is None:
        return "sem prazo informado"
    return f"vencido há {abs(dias)} dia(s)" if dias < 0 else f"vence em {dias} dia(s)"


def _assinatura() -> dict[str, str]:
    perfil = st.session_state.firm_profile
    return {"usuario": perfil.get("usuario") or "", "escritorio": perfil.get("nome") or ""}


def redigir_pedido_link(modelo: dict, alerta: dict) -> tuple[str, str]:
    item = alerta["item"]
    return modelos_email.preencher(modelo, {
        **_assinatura(),
        "processo": item.get("processo") or "Geral",
        "orgao": item.get("org"),
        "link": item.get("link"),
        "validade": f"{item['validade']:%d/%m/%Y}" if item.get("validade") else "",
        "status": _prazo_text(alerta),
    })


def escolher_modelo(lista_chave: str, item: dict, itens: list[dict], chave: str,
                    rotulo: str = "E-mail padrão") -> Optional[dict]:
    """Escolha de um e-mail da lista. O app lembra o último usado com o item ou com o órgão dele."""
    modelos = {modelo["nome"]: modelo for modelo in st.session_state[lista_chave]}
    if st.session_state.get(chave) not in modelos:
        st.session_state[chave] = modelos_email.lembrado(item, itens, list(modelos))
    nome = st.selectbox(rotulo, list(modelos), index=None, key=chave, placeholder="Escolha um e-mail da lista")
    if nome:
        item["modelo_email"] = nome
    return modelos.get(nome)


def _previa_email(assunto: str, corpo: str) -> None:
    st.html(f'<div class="email-previa"><b>{html.escape(assunto)}</b>{html.escape(corpo)}</div>')


def collect_alert_recipients(alerts: list[dict]) -> list[str]:
    recipients: list[str] = []
    for alert in alerts:
        for email in alert["item"].get("emails") or []:
            email = email.strip()
            if email and email not in recipients:
                recipients.append(email)
    return recipients


_LINKS_GMAIL = "_gmail_links"  # {modo: {"url", "state", "criado_em"}} desta sessão
_MODOS_GOOGLE = {"conta": {"envio": False}, "envio": {"envio": True},
                 "envio+leitura": {"envio": True, "ler_caixa": True}}
_RENOVAR_LINK_GMAIL_SEGUNDOS = 20 * 60  # antes de o fluxo expirar no servidor (30 min)


def _link_conectar_gmail(modo: str) -> Optional[str]:
    """URL do consentimento do Google para esta sessão, reaproveitada enquanto o fluxo vale.
    modo: "conta" (só conectar a conta), "envio" ou "envio+leitura" (ativar o envio automático)."""
    links = st.session_state.setdefault(_LINKS_GMAIL, {})
    link = links.get(modo)
    if link and time.time() - link["criado_em"] < _RENOVAR_LINK_GMAIL_SEGUNDOS:
        return link["url"]
    perfil = st.session_state.get("_perfil") or {}
    try:
        url, state = gmail_oauth.iniciar(
            telas_acesso.endereco_app(), perfil["escritorio_id"], perfil["id"], **_MODOS_GOOGLE[modo],
            email_sugerido=st.session_state.email_sender_config.get("conta")
            or (st.session_state.get("_usuario") or {}).get("email") or None,
        )
    except Exception as exc:
        logger.warning("Não foi possível preparar a conexão com o Gmail: %s", exc)
        return None
    links[modo] = {"url": url, "state": state, "criado_em": time.time()}
    return url


def _buscar_conexao_gmail_concluida() -> bool:
    """Traz para esta sessão a conexão concluída na aba que voltou do Google."""
    for link in list((st.session_state.get(_LINKS_GMAIL) or {}).values()):
        config = gmail_oauth.resultado(link["state"])
        if config:
            st.session_state.email_sender_config = {**st.session_state.email_sender_config, **config}
            st.session_state.pop(_LINKS_GMAIL, None)
            return True
    return False


@st.fragment(run_every=3)
def _aguardar_conexao_gmail() -> None:
    """Enquanto há uma ida ao Google em aberto, confere a cada 3 s se a autorização chegou na outra aba."""
    envio_antes = email_sender_ready()
    if _buscar_conexao_gmail_concluida():
        st.toast("Envio automático ativado." if email_sender_ready() and not envio_antes
                 else "Conta Google conectada.", icon=":material/check_circle:")
        st.rerun(scope="app")


def desativar_envio_automatico() -> None:
    """Revoga no Google a permissão de enviar; a conta continua conectada."""
    gmail_oauth.revogar(st.session_state.email_sender_config.get("oauth_account"))
    st.session_state.email_sender_config = {**st.session_state.email_sender_config, "oauth_account": None}


def desconectar_conta_google() -> None:
    desativar_envio_automatico()
    st.session_state.email_sender_config = {**st.session_state.email_sender_config, "conta": None}
    st.session_state.pop(_LINKS_GMAIL, None)


_CHAVE_ENVIO_AUTO = "gj_envio_automatico"  # checkbox "Enviar e-mails automáticos"
_ABRIR_JANELA_ENVIO = "_gj_abrir_janela_envio"


# Logo da Microsoft (quatro quadrados), como nos botões "Entrar com a Microsoft".
_LOGO_MICROSOFT = (
    '<svg viewBox="0 0 21 21" width="18" height="18" aria-hidden="true">'
    '<rect x="1" y="1" width="9" height="9" fill="#F25022"/><rect x="11" y="1" width="9" height="9" fill="#7FBA00"/>'
    '<rect x="1" y="11" width="9" height="9" fill="#00A4EF"/><rect x="11" y="11" width="9" height="9" fill="#FFB900"/>'
    "</svg>"
)


def _botao_google(url: Optional[str], rotulo: str, *, largo: bool = False) -> None:
    """Botão com o "G" do Google. Abre numa aba nova: o Google não aceita autorizar dentro do iframe."""
    if not url:
        st.button(rotulo, disabled=True, key=f"gj_google_off_{rotulo}",
                  help="A conexão com o Google não está disponível no momento.")
        return
    classe = "gj-google gj-largo" if largo else "gj-google"
    st.markdown(
        f'<a class="{classe}" href="{html.escape(url)}" target="_blank" rel="noopener">'
        f"{telas_acesso.LOGO_GOOGLE}<span>{html.escape(rotulo)}</span></a>",
        unsafe_allow_html=True,
    )


def _ao_mudar_envio_automatico() -> None:
    if st.session_state.get(_CHAVE_ENVIO_AUTO):
        st.session_state[_ABRIR_JANELA_ENVIO] = True  # a autorização só sai pelo botão da janela
    else:
        desativar_envio_automatico()


@dialogo("Envio automático de e-mails", on_dismiss="rerun")
def _janela_envio_automatico() -> None:
    st.markdown(
        "O gestorjus envia pela sua conta Google os pedidos de novos links e os avisos de "
        "movimentação, sem você precisar abrir o e-mail. O Google vai pedir sua autorização. Dá para desativar quando quiser."
    )
    ler_caixa = conector_ativo("TCU") and st.checkbox(
        "Também ler os e-mails de push do TCU", key="gj_envio_ler_caixa",
        help="Importa as movimentações que o TCU manda por e-mail.",
    )
    _botao_google(_link_conectar_gmail("envio+leitura" if ler_caixa else "envio"), "Autorizar no Google", largo=True)
    st.caption("Depois de autorizar, esta janela fecha sozinha.")


def _secao_conta_google() -> None:
    """Provedor de e-mail: conectar/desconectar a conta Google e ligar o envio automático de e-mails."""
    if not gmail_oauth.configurado():
        status("A conexão com o Google ainda não está disponível.", "neutral")
        return
    config = st.session_state.email_sender_config
    conta = config.get("conta")
    envio_ativo = email_sender_ready()

    if conta or envio_ativo:
        info_col, botao_col = st.columns([4, 1], vertical_alignment="center")
        with info_col:
            st.markdown(
                f'<div class="gj-google-conta">{telas_acesso.LOGO_GOOGLE}'
                f"<span>Conectada: <b>{html.escape(conta or 'conta Google')}</b></span></div>",
                unsafe_allow_html=True,
            )
        with botao_col:
            if st.button("Desconectar", key="gj_google_desconectar", use_container_width=True):
                desconectar_conta_google()
                st.rerun()
    else:
        url = _link_conectar_gmail("conta")
        google = (
            f'<a class="gj-google" href="{html.escape(url)}" target="_blank" rel="noopener">'
            f"{telas_acesso.LOGO_GOOGLE}<span>Conectar conta Google</span></a>"
            if url else
            f'<span class="gj-google gj-desligado">{telas_acesso.LOGO_GOOGLE}<span>Conectar conta Google</span></span>'
        )
        st.markdown(
            f'<div class="gj-provedores">{google}'
            f'<span class="gj-google gj-desligado" title="Integração com a Microsoft em desenvolvimento.">'
            f"{_LOGO_MICROSOFT}<span>Conectar conta Microsoft</span><em>em breve</em></span></div>",
            unsafe_allow_html=True,
        )

    # A caixa mostra o estado real: se a janela for fechada sem autorizar, volta a ficar desmarcada.
    st.session_state[_CHAVE_ENVIO_AUTO] = envio_ativo or bool(st.session_state.get(_ABRIR_JANELA_ENVIO))
    st.checkbox(
        "Enviar e-mails automáticos", key=_CHAVE_ENVIO_AUTO, on_change=_ao_mudar_envio_automatico,
        disabled=not (conta or envio_ativo),
        help="Os pedidos de novos links saem direto pela sua conta Google." if (conta or envio_ativo)
        else "Conecte a conta Google primeiro.",
    )
    if st.session_state.pop(_ABRIR_JANELA_ENVIO, False):
        _janela_envio_automatico()
    if envio_ativo and conector_ativo("TCU") and not gmail_pode_ler_caixa():
        st.caption("Leitura dos e-mails de push do TCU não autorizada. Para ativar, desmarque e marque de novo.")

    if st.session_state.get(_LINKS_GMAIL):  # há uma ida ao Google em aberto (conectar ou autorizar)
        _aguardar_conexao_gmail()


def _processar_retorno_gmail() -> None:
    """Na volta do Google (?state=gmail-...&code=...): conclui a conexão e grava o token no banco.
    Esta aba é uma sessão nova, sem login; a aba original busca o resultado sozinha."""
    state = st.query_params.get("state")
    if not gmail_oauth.e_retorno(state):
        return
    codigo = st.query_params.get("code")
    erro = st.query_params.get("error")
    st.query_params.clear()

    st.markdown("### Conexão com o Google")
    try:
        if not codigo:
            raise gmail_oauth.ErroGmail(
                "A autorização foi cancelada na tela do Google." if erro == "access_denied"
                else f"O Google não concluiu a autorização ({erro or 'sem código de retorno'})."
            )
        with st.spinner("Concluindo a conexão com o Google..."):
            conexao = gmail_oauth.concluir(state, codigo)
    except gmail_oauth.ErroGmail as exc:
        st.error(str(exc))
        st.caption("Feche esta aba, volte ao gestorjus e tente de novo em Links e E-mails.")
        st.stop()

    try:
        persistencia.atualizar_chave(
            conexao.escritorio_id, conexao.usuario_id, "email_sender_config",
            lambda atual: {**(atual if isinstance(atual, dict) else {}), **conexao.config},
        )
    except Exception:
        logger.exception("Falha ao gravar a conexão do Google no banco")
        st.warning("Autorizado, mas não foi possível salvá-la agora. Volte à aba do gestorjus sem "
                   "recarregá-la: ela recebe a conexão em alguns segundos.")
        st.stop()
    conta = conexao.config.get("conta")
    if conexao.config.get("oauth_account"):
        st.success("Envio automático de e-mails ativado.")
    else:
        st.success(f"Conta Google {'(' + conta + ') ' if conta else ''}conectada ao gestorjus.")
    st.caption("Pode fechar esta aba e voltar ao gestorjus: a página atualiza sozinha.")
    st.stop()


def _credenciais_gmail():
    """Credenciais da conta conectada, renovadas se preciso (e a renovação salva na sessão)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token_json = st.session_state.email_sender_config["oauth_account"]
    # Sem passar escopos: usa os que foram concedidos, guardados no próprio token.
    creds = Credentials.from_authorized_user_info(json.loads(token_json))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        st.session_state.email_sender_config = {
            **st.session_state.email_sender_config, "oauth_account": creds.to_json(),
        }
    return creds


def _enviar_email_oauth_google(remetente: str, destinatarios: list[str], assunto: str, corpo: str) -> tuple[bool, str]:
    token_json = st.session_state.email_sender_config.get("oauth_account")
    if not token_json:
        return False, "Ative o envio automático em Links e E-mails › E-mails padrão antes de enviar."
    if not destinatarios:
        return False, "Nenhum destinatário informado."
    try:
        from googleapiclient.discovery import build
    except ImportError:
        return False, "Bibliotecas do Google não instaladas. Rode: pip install -r requirements.txt"

    try:
        creds = _credenciais_gmail()
        msg = MIMEText(corpo, "plain", "utf-8")
        msg["Subject"] = assunto
        # O Gmail só envia como a própria conta conectada.
        msg["From"] = st.session_state.email_sender_config.get("conta") or remetente
        msg["To"] = ", ".join(destinatarios)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        service = build("gmail", "v1", credentials=creds)
        service.users().messages().send(userId="me", body={"raw": raw}).execute()
        return True, f"E-mail enviado para {len(destinatarios)} destinatário(s)."
    except Exception as exc:
        return False, f"Falha ao enviar e-mail: {exc}"


def email_sender_ready() -> bool:
    """O envio automático está ativo: a conta Google conectada autorizou o envio de e-mails."""
    token_json = st.session_state.email_sender_config.get("oauth_account")
    return gmail_oauth.ESCOPO_ENVIO in gmail_oauth.escopos_do_token(token_json)


def enviar_email(destinatarios: list[str], assunto: str, corpo: str) -> tuple[bool, str]:
    """Ponto único de envio automático — usa a conta Google conectada (Gmail ou Google Workspace)."""
    remetente = st.session_state.firm_profile.get("email", "")
    return _enviar_email_oauth_google(remetente, destinatarios, assunto, corpo)


def gmail_compose_url(destinatarios: list[str], assunto: str, corpo: str) -> str:
    params = {"view": "cm", "fs": "1", "to": ", ".join(destinatarios), "su": assunto, "body": corpo}
    return "https://mail.google.com/mail/?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def outlook_compose_url(destinatarios: list[str], assunto: str, corpo: str) -> str:
    params = {"to": ";".join(destinatarios), "subject": assunto, "body": corpo}
    return "https://outlook.office.com/mail/deeplink/compose?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def mailto_compose_url(destinatarios: list[str], assunto: str, corpo: str) -> str:
    """Abre o cliente de e-mail padrão do sistema (ex.: Outlook instalado)."""
    to = urllib.parse.quote(",".join(destinatarios))
    query = urllib.parse.urlencode({"subject": assunto, "body": corpo}, quote_via=urllib.parse.quote)
    return f"mailto:{to}?{query}"


def gmail_pode_ler_caixa() -> bool:
    """A conta conectada autorizou a leitura da caixa (usada pelo push do TCU)?"""
    token_json = st.session_state.email_sender_config.get("oauth_account")
    return gmail_oauth.ESCOPO_LEITURA in gmail_oauth.escopos_do_token(token_json)


# Conectores que pedem credencial própria do escritório (login, certificado, chave), cadastrada em
# Autenticações. Nenhum pede hoje — a conta de e-mail fica em Links e E-mails —, então a aba fica oculta.
CONECTORES_COM_CREDENCIAL: tuple[str, ...] = ()


def _autenticacoes_visivel() -> bool:
    """A aba Autenticações aparece só para admins e só quando algum conector ativo pede credencial."""
    perfil = st.session_state.get("_perfil") or {}
    return perfil.get("papel") == "admin" and any(conector_ativo(c) for c in CONECTORES_COM_CREDENCIAL)


TCU_SEM_LEITURA_MSG = ("Ative o envio automático em Links e E-mails › E-mails padrão marcando \"Também ler os e-mails de push "
                       "do TCU\".")


TCU_PROCESSO_REGEX = re.compile(r"^\s*(\d{3})\.?(\d{3})/(\d{4})-(\d)\s*$")
TCU_PUSH_ASSUNTO_REGEX = re.compile(r"\[TCU\]\s*Acompanhamento Processual\s*-\s*Processo\s*(.+)", re.IGNORECASE)
TCU_PUSH_CADASTRO_URL = (
    "https://contas.tcu.gov.br/jurisSessoes/Web/Juris/ConsultaProcessoPush/ConsultarProcessoPush.faces"
)


def normalizar_numero_tcu(numero: str) -> str:
    """Valida e normaliza um número de processo TCU (formato NNN.NNN/AAAA-D)."""
    match = TCU_PROCESSO_REGEX.match(numero or "")
    if not match:
        raise ValueError("Número de processo TCU inválido. Use o formato NNN.NNN/AAAA-D (ex.: 012.345/2024-3).")
    p1, p2, ano, dv = match.groups()
    return f"{p1}.{p2}/{ano}-{dv}"


def tcu_numero_digits(numero: str) -> str:
    return re.sub(r"\D", "", numero or "")


def tcu_pesquisa_publica_url(numero: str) -> str:
    """Página de documentos do processo na busca pública do TCU, já aberta no processo certo.

    Formato confirmado a partir de uma URL real capturada pelo usuário ao navegar até um
    processo específico em pesquisa.apps.tcu.gov.br. O número do processo vai com a barra
    escapada (%2F) e depois o trecho inteiro é escapado de novo (por isso o %25 duplicado),
    como um segmento de rota do Angular; os demais segmentos (filtro em branco e ordenação)
    são fixos, iguais aos que o próprio site usa por padrão. Não exige login nem credencial.
    """
    numero_barra_escapada = urllib.parse.quote(numero, safe="")
    numero_duplo_escapado = urllib.parse.quote(numero_barra_escapada, safe="")
    return (
        "https://pesquisa.apps.tcu.gov.br/documento/processo/"
        f"{numero_duplo_escapado}/%2520/"
        "DTAUTUACAOORDENACAO%2520desc%252C%2520NUMEROCOMZEROS%2520desc/0"
    )


def tcu_conecta_url(numero: str) -> str:
    """Página do processo no Conecta TCU (histórico completo), já aberta no processo certo.

    Formato confirmado pelo usuário: digitando o número na busca da página inicial do
    usuário credenciado, o Conecta TCU redireciona para /tvp-por-numero/{número só dígitos}.
    Diferente da busca pública, essa página exige estar logado no Conecta TCU (xCPF/senha) —
    sem sessão ativa, o TCU redireciona primeiro para a tela de login antes de mostrar o processo.
    """
    return f"https://conecta-tcu.apps.tcu.gov.br/tvp-por-numero/{tcu_numero_digits(numero)}"


def parse_tcu_push_email(assunto: str, corpo: str) -> dict | None:
    """Extrai os dados estruturados do e-mail de 'Acompanhamento processual (Push)' do TCU.

    Retorna None quando o e-mail não bate com o formato esperado, em vez de levantar erro —
    a sincronização deve ignorar e-mails inesperados, não quebrar por causa deles.
    """
    assunto_match = TCU_PUSH_ASSUNTO_REGEX.search(assunto or "")
    if not assunto_match:
        return None

    def _campo(rotulo: str) -> str:
        # Ancorado no início da linha: o texto de introdução do e-mail também usa a palavra
        # "movimentação" numa frase solta, então sem isso o regex pegaria a frase errada.
        campo_match = re.search(rf"^{rotulo}\s*:\s*(.+)$", corpo or "", re.IGNORECASE | re.MULTILINE)
        return campo_match.group(1).strip() if campo_match else ""

    numero_processo = _campo(r"Processo") or assunto_match.group(1).strip()
    numero_processo = re.sub(r"^TC\s*", "", numero_processo, flags=re.IGNORECASE).strip()
    movimentacao = _campo(r"Movimenta[cç][aã]o")
    if not numero_processo or not movimentacao:
        return None

    data_match = re.search(
        r"^Data do evento\s*:\s*(\d{2}/\d{2}/\d{4})\s*(?:às|as)\s*(\d{2}:\d{2})",
        corpo or "", re.IGNORECASE | re.MULTILINE,
    )
    data_evento = None
    if data_match:
        try:
            data_evento = datetime.strptime(f"{data_match.group(1)} {data_match.group(2)}", "%d/%m/%Y %H:%M").date()
        except ValueError:
            data_evento = None

    return {
        "numero_processo": numero_processo,
        "relator": _campo(r"Redator/Relator"),
        "interessados": _campo(r"Interessado\(s\)/Respons[aá]vel\(is\)"),
        "data_evento": data_evento,
        "descricao": movimentacao,
    }


def _extrair_assunto_corpo_gmail(mensagem_gmail: dict) -> tuple[str, str]:
    payload = mensagem_gmail.get("payload", {})
    headers = payload.get("headers", [])
    assunto = next((h["value"] for h in headers if h.get("name", "").lower() == "subject"), "")

    def _achar_texto_plano(part: dict) -> str | None:
        body_data = part.get("body", {}).get("data")
        if part.get("mimeType") == "text/plain" and body_data:
            padded = body_data + "=" * (-len(body_data) % 4)
            return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
        for sub_part in part.get("parts", []) or []:
            texto = _achar_texto_plano(sub_part)
            if texto:
                return texto
        return None

    return assunto, _achar_texto_plano(payload) or ""


def sincronizar_tcu_push() -> tuple[int, list[str]]:
    """Lê a caixa do Gmail conectado em busca de e-mails de push do TCU e atualiza as
    movimentações dos processos cadastrados. Retorna (quantidade de movimentações novas, avisos)."""
    if not conector_ativo("TCU"):
        return 0, [CONECTOR_DESATIVADO_MSG]
    if not gmail_pode_ler_caixa():
        return 0, [TCU_SEM_LEITURA_MSG]
    try:
        from googleapiclient.discovery import build
    except ImportError:
        return 0, ["Bibliotecas do Google não instaladas. Rode: pip install -r requirements.txt"]

    try:
        creds = _credenciais_gmail()
        service = build("gmail", "v1", credentials=creds)
        resultado_busca = service.users().messages().list(
            userId="me", q='subject:"[TCU] Acompanhamento Processual"', maxResults=50
        ).execute()
        mensagens = resultado_busca.get("messages", [])
    except Exception as exc:
        return 0, [f"Falha ao consultar o Gmail: {exc}"]

    processados = st.session_state.setdefault("tcu_push_processed_ids", set())
    novos = 0
    avisos: list[str] = []
    antes = {id(p): movimentacoes_tcu_processo(p) for p in st.session_state.tcu_processes}

    for msg_ref in mensagens:
        msg_id = msg_ref["id"]
        if msg_id in processados:
            continue
        try:
            mensagem_completa = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
        except Exception as exc:
            avisos.append(f"Falha ao ler um e-mail do TCU: {exc}")
            continue

        processados.add(msg_id)
        assunto, corpo = _extrair_assunto_corpo_gmail(mensagem_completa)
        dados = parse_tcu_push_email(assunto, corpo)
        if not dados:
            continue

        numero_digitos = tcu_numero_digits(dados["numero_processo"])
        processo = next(
            (p for p in st.session_state.tcu_processes if tcu_numero_digits(p["number"]) == numero_digitos), None
        )
        if not processo:
            avisos.append(f"Recebido e-mail do processo TC {dados['numero_processo']}, que não está cadastrado.")
            continue

        ja_existe = any(
            m.get("data") == dados["data_evento"] and m.get("descricao") == dados["descricao"]
            for m in processo["movements"]
        )
        if not ja_existe:
            processo["movements"].append({
                "data": dados["data_evento"],
                "descricao": dados["descricao"],
                "relator": dados["relator"],
                "interessados": dados["interessados"],
            })
            processo["last_query"] = datetime.now()
            novos += 1

    # A sincronização consulta todos os processos de uma vez: cada um ganha a sua foto de antes.
    for processo in st.session_state.tcu_processes:
        novidades.registrar_consulta(processo, "Push", antes.get(id(processo), []))
    return novos, avisos


def movimentacoes_tcu_processo(processo: dict) -> list[dict]:
    """Movimentações capturadas via Push (e-mail de acompanhamento processual do TCU)."""
    return [
        {
            "Data": m.get("data"),
            "Descrição": m.get("descricao"),
            "Relator": m.get("relator") or "não informado",
        }
        for m in processo.get("movements", [])
    ]


CONECTA_TCU_HISTORICO_REGEX = re.compile(
    r"(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2}:\d{2})\s*-\s*(.+?)"
    r"(?=\n\s*\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2}\s*-|\Z)",
    re.DOTALL,
)


def parse_conecta_tcu_historico(texto: str) -> list[dict]:
    """Extrai (data, descrição) das linhas coladas da aba HISTÓRICO do Conecta-TCU.

    O formato de cada linha é "DD/MM/AAAA HH:MM:SS - descrição"; usa lookahead para a
    próxima data em vez de dividir por linha, então descrições que quebraram em mais de
    uma linha ao colar continuam sendo tratadas como uma única movimentação.
    """
    entradas = []
    for match in CONECTA_TCU_HISTORICO_REGEX.finditer(texto or ""):
        data_str, hora_str, descricao_bruta = match.groups()
        try:
            data = datetime.strptime(f"{data_str} {hora_str}", "%d/%m/%Y %H:%M:%S").date()
        except ValueError:
            continue
        descricao = " ".join(descricao_bruta.split())
        if descricao:
            entradas.append({"data": data, "descricao": descricao})
    return entradas


def importar_historico_conecta_tcu(processo: dict, texto: str) -> int:
    """Importa (com deduplicação) as movimentações coladas do Conecta-TCU. Retorna quantas eram novas."""
    entradas = parse_conecta_tcu_historico(texto)
    if entradas:
        novidades.registrar_consulta(processo, "Conecta TCU", movimentacoes_tcu_conecta(processo))
    existentes = processo.setdefault("movements_conecta", [])
    novos = 0
    for entrada in entradas:
        ja_existe = any(
            m.get("data") == entrada["data"] and m.get("descricao") == entrada["descricao"] for m in existentes
        )
        if not ja_existe:
            existentes.append(entrada)
            novos += 1
    existentes.sort(key=lambda m: m.get("data") or date.min, reverse=True)
    if novos:
        processo["last_query"] = datetime.now()
    return novos


def movimentacoes_tcu_conecta(processo: dict) -> list[dict]:
    """Movimentações importadas manualmente do histórico completo do Conecta-TCU."""
    return [
        {"Data": m.get("data"), "Descrição": m.get("descricao")}
        for m in processo.get("movements_conecta", [])
    ]


def _botoes_envio_manual(destinatarios: list[str], assunto: str, corpo: str, chave: str) -> None:
    """Abre o e-mail pronto no programa de e-mail da pessoa."""
    opcoes = (
        ("App padrão", mailto_compose_url, "Abre o cliente de e-mail padrão do seu computador (ex.: Outlook instalado)."),
        ("Gmail", gmail_compose_url, None),
        ("Outlook (web)", outlook_compose_url, None),
    )
    for coluna, (rotulo, montar_url, dica) in zip(st.columns(3), opcoes):
        with coluna:
            st.link_button(rotulo, montar_url(destinatarios, assunto, corpo), use_container_width=True, help=dica,
                           key=f"envio_manual_{chave}_{rotulo}")


@dialogo("Solicitar novo link de acesso", width="large")
def show_solicitar_link_dialog(escolher: bool = False) -> None:
    """Pede novos links para todos os vencidos ou a vencer; com `escolher`, só para um link à escolha."""
    if escolher:
        credenciais = st.session_state.credenciais
        indices = [i for i, item in enumerate(credenciais) if item.get("link")]
        if not indices:
            status("Nenhum link cadastrado ainda.", "neutral")
            return
        indice = st.selectbox(
            "Link", indices, key="solicitar_escolha",
            format_func=lambda i: f"{credenciais[i]['org']} · {credencial_link_label(credenciais[i])}",
        )
        item = credenciais[indice]
        validade = item.get("validade")
        alerts = [{"index": indice, "item": item, "categoria": credencial_alert_category(item),
                   "dias": (validade - date.today()).days if validade else None}]
    else:
        alerts = collect_link_alerts()
        if not alerts:
            status("Nenhum link vencido ou a vencer no momento.", "neutral")
            return
        st.caption(
            "Um e-mail é preparado separadamente para cada processo vencido ou a vencer (até "
            f"{st.session_state.get('alerta_vencimento_dias', 10)} dias), com os destinatários associados àquele link."
        )

    remetente_pronto = email_sender_ready()
    if not remetente_pronto:
        status(
            "O envio automático não está ativo (ative em Links e E-mails › E-mails padrão). Enquanto isso, use as opções abaixo "
            "para enviar manualmente.",
            "neutral",
        )

    prontos, sem_modelo, sem_destinatario = [], [], []
    for alert in sorted(alerts, key=lambda a: (a["categoria"] != "Vencido", a["dias"])):
        item = alert["item"]
        processo = item.get("processo") or "Geral"
        modelo = escolher_modelo(
            "modelos_link", item, st.session_state.credenciais, f"solicitar_modelo_{alert['index']}",
            "E-mail padrão" if escolher else f"{item['org']} · Processo {processo} · {_prazo_text(alert)}",
        )
        destinatarios = collect_alert_recipients([alert])
        if modelo is None:
            sem_modelo.append(processo)
            continue
        assunto, corpo = redigir_pedido_link(modelo, alert)
        with st.expander("Ver a mensagem", expanded=escolher):
            _previa_email(assunto, corpo)
            if destinatarios:
                st.caption("Para: " + ", ".join(destinatarios))
        if not destinatarios:
            sem_destinatario.append(processo)
            status("Este link não tem e-mail do órgão. Informe em Links e E-mails, no lápis.", "warn")
            continue
        prontos.append((processo, destinatarios, assunto, corpo))
        if not remetente_pronto:
            with st.container(key=f"solicitar_send_options_{alert['index']}"):
                _botoes_envio_manual(destinatarios, assunto, corpo, f"link_{alert['index']}")

    if remetente_pronto and st.button(
        "Confirmar e enviar",
        type="primary",
        use_container_width=True,
        disabled=not prontos,
        key="solicitar_confirmar_envio",
    ):
        falhas = []
        for processo, destinatarios, assunto, corpo in prontos:
            ok, msg = enviar_email(destinatarios, assunto, corpo)
            if not ok:
                falhas.append(f"{processo}: {msg}")
        if len(falhas) < len(prontos):
            st.success(f"{len(prontos) - len(falhas)} e-mail(s) enviado(s), um por processo.")
        if sem_modelo:
            st.warning("Sem e-mail padrão escolhido, não enviado: " + ", ".join(sem_modelo))
        if sem_destinatario:
            st.warning("Sem e-mail do órgão, não enviado: " + ", ".join(sem_destinatario))
        if falhas:
            st.error("Falha ao enviar: " + "; ".join(falhas))


def _quando_curto(momento: datetime) -> str:
    dias = (date.today() - momento.date()).days
    if dias <= 0:
        return f"hoje, {momento:%H:%M}"
    if dias == 1:
        return f"ontem, {momento:%H:%M}"
    return f"há {dias} dias" if dias < 7 else f"{momento:%d/%m/%Y}"


def _linha_de_aviso(chave: str, classe: str, titulo: str, detalhe: str, quando: str,
                    ao_clicar: Callable, *args) -> None:
    """Um aviso do balão ou da janela "Ver todas". A linha inteira é clicável (botão invisível, no CSS)."""
    with st.container(key=f"aviso_linha_{chave}"):
        st.html(f'<div class="aviso {classe}"><p><b>{html.escape(titulo)}</b><small>{html.escape(detalhe)}</small></p>'
                f"<span>{html.escape(quando)}</span></div>")
        if st.button(f"Abrir {titulo}", key=f"aviso_abrir_{chave}", on_click=ao_clicar, args=args):
            # O callback já trocou de tela; falta recarregar o app, fora do balão ou da janela. O balão só fecha
            # aqui: fechado no callback, esta linha não seria desenhada e o st.rerun() nunca aconteceria.
            st.session_state[_BALAO_ABERTO] = False
            st.rerun()


def _linhas_de_atualizacoes(atualizacoes: list[dict], onde: str) -> None:
    for desc in atualizacoes:
        novas = novas_por_ver(desc)
        detalhe = [cabecalho_do_item(desc)]
        if novas:
            detalhe.append(f"{novas} movimentaç{'ões novas' if novas != 1 else 'ão nova'}")
        elif novas == 0:
            detalhe.append("nada novo")
        _linha_de_aviso(f"{onde}_{_chave(desc['ref'])}", "nova" if novas else "conferida", desc["titulo"],
                        " · ".join(p for p in detalhe if p), _quando_curto(desc["ultima_consulta"]),
                        _abrir_atualizacao, desc)


def _linhas_de_links(alerts: list[dict], onde: str) -> None:
    for titulo, categoria, classe in (("Links vencidos", "Vencido", "vencido"), ("Links a vencer", "Em vencimento", "")):
        do_grupo = sorted((a for a in alerts if a["categoria"] == categoria), key=lambda a: a["dias"])
        if do_grupo:
            st.html(f'<div class="avisos-titulo">{titulo}</div>')
        for alert in do_grupo:
            dias, item = alert["dias"], alert["item"]
            prazo = "hoje" if dias == 0 else f"{'há' if dias < 0 else 'em'} {abs(dias)} dia{'s' if abs(dias) != 1 else ''}"
            _linha_de_aviso(f"{onde}_link_{alert['index']}", classe, item.get("processo") or item.get("nome") or "Geral",
                            item.get("org") or "", prazo, _abrir_aviso_de_link, item)


def _abrir_atualizacao(desc: dict) -> None:
    """Do aviso direto para a tabela de movimentações do item, aberta sobre o Painel Geral."""
    st.session_state.active_module = "Painel Geral"
    st.session_state[_TABELA_A_ABRIR] = desc["ref"]


def _abrir_aviso_de_link(credencial: dict) -> None:
    """Do link vencido para a tabela do processo dele; sem processo no painel, para a tabela de links de acesso."""
    numero = credencial.get("processo")
    for desc in itens_monitorados() if numero else ():
        if desc["kind"] == "SEI" and desc["item"]["number"] == numero:
            _abrir_atualizacao(desc)
            return
    st.session_state.pop("cred_filters", None)  # um filtro antigo poderia esconder o link
    ir_para(f"Links e E-mails › {LE_SECOES[0]}")


@dialogo("Notificações")
def show_todas_notificacoes_dialog() -> None:
    """Todos os avisos: cada processo e CNPJ já consultado e cada link vencido ou a vencer."""
    alerts = collect_link_alerts()
    atualizacoes = ultimas_atualizacoes(None)
    aba_atualizacoes, aba_links = st.tabs([f"Atualizações ({len(atualizacoes)})", f"Links ({len(alerts)})"])
    with aba_atualizacoes:
        if not atualizacoes:
            status("Nenhum processo consultado ainda.")
        with st.container(key="avisos_todas_atualizacoes", gap=None):
            _linhas_de_atualizacoes(atualizacoes, "todas")
    with aba_links:
        if not alerts:
            status("Nenhum link vencido ou a vencer no momento.")
        with st.container(key="avisos_todas_links", gap=None):
            _linhas_de_links(alerts, "todas")


@dialogo("Processos atualizados")
def show_atualizacoes_do_lote_dialog(refs: list[str]) -> None:
    """Os processos de um aviso de vários (uma consulta automática, por exemplo). Cada um leva à tabela dele."""
    atualizados = [desc for desc in ultimas_atualizacoes(None) if desc["ref"] in refs]
    if not atualizados:
        status("Estes processos não estão mais no painel.")
    with st.container(key="avisos_do_lote", gap=None):
        _linhas_de_atualizacoes(atualizados, "lote")


_TABELA_A_ABRIR = "_tabela_a_abrir"  # ref do item cuja tabela de movimentações abre sobre o Painel Geral
_BALAO_ABERTO = "_balao_notificacoes_aberto"


@fragmento
def render_alerts_panel() -> None:
    """Sino independente, fixo no canto superior direito; o balão de notificações só
    aparece (sobreposto, sem alterar o layout da página) enquanto estiver expandido.
    Roda como fragment para que abrir/fechar o balão não recarregue o resto da página."""
    alerts = collect_link_alerts()
    atualizacoes = ultimas_atualizacoes()
    if not (alerts or atualizacoes):
        return

    # Aberto ou fechado vale só nesta sessão: o app sempre abre com o balão fechado.
    expanded = st.session_state.get(_BALAO_ABERTO, False)

    def alternar() -> None:
        # Callback, e não st.rerun(scope="fragment"): o clique pode chegar numa execução do app
        # inteiro (por exemplo, junto com a recarga da captura do SEI), onde esse rerun não vale.
        st.session_state[_BALAO_ABERTO] = not expanded

    with st.container(key="alerts_bell_button"):
        st.button(
            f":material/notifications: {len(alerts)}" if alerts else ":material/notifications:",
            key="toggle_notifications_button",
            type="primary" if expanded else "secondary",
            help="Fechar avisos" if expanded else "Ver avisos",
            on_click=alternar,
        )

    if not expanded:
        return

    with st.container(key="global_alerts_panel"):
        st.html('<div class="avisos-titulo">Últimas atualizações</div>')
        if atualizacoes:
            with st.container(key="avisos_lista_atualizacoes"):
                _linhas_de_atualizacoes(atualizacoes, "balao")
        else:
            st.html('<p class="avisos-vazio">Nenhum processo consultado ainda.</p>')
        if alerts:
            with st.container(key="avisos_lista_links"):
                _linhas_de_links(alerts, "balao")
        with st.container(key="alerts_panel_footer", horizontal=True, horizontal_alignment="distribute"):
            if st.button("Ver todas", key="alertas_ver_todas", help="Ver a lista com todas as notificações"):
                show_todas_notificacoes_dialog()
            if alerts and st.button(":material/forward_to_inbox: Solicitar novo link", key="alertas_solicitar_link"):
                show_solicitar_link_dialog()


def _tirar_da_lista(lista_chave: str, item: dict) -> bool:
    """Tira `item` de st.session_state[lista_chave] (busca pelo próprio objeto), com os documentos dele."""
    lista = st.session_state[lista_chave]
    posicao = next((i for i, atual in enumerate(lista) if atual is item), None)
    if posicao is None:
        posicao = next((i for i, atual in enumerate(lista) if atual == item), None)
    if posicao is None:
        return False
    lista.pop(posicao)
    if kind := next((k for k, chave in LISTA_DO_ITEM.items() if chave == lista_chave), None):
        _documentos_do_removido(kind, item)
    if lista_chave == "processes" and st.session_state.get("process_number") == item.get("number"):
        st.session_state.process_number = lista[0]["number"] if lista else ""
    return True


@dialogo("Excluir selecionados")
def confirmar_exclusao_do_painel(itens: list[tuple[str, dict]]) -> None:
    """Confirma e exclui os processos ou CNPJs marcados no Painel Geral."""
    varios = len(itens) > 1
    cnpj = itens[0][0] == "CNPJ"
    nome = ("CNPJs" if varios else "CNPJ") if cnpj else ("processos" if varios else "processo")
    st.markdown(f"Excluir **{len(itens)} {nome}**? Não dá para desfazer.")
    with st.container(key="excluir_lista", height=220 if len(itens) > 6 else "content", border=False):
        st.html("<br>".join(
            html.escape(" · ".join(parte for parte in (
                kind, format_cnpj_br(item["cnpj"]) if kind == "CNPJ" else item["number"],
                (item.get("label") if kind in ("CNPJ", "DJe") else item.get("interessado")) or "") if parte))
            for kind, item in itens))
    st.caption(f"Os documentos guardados com {'eles' if varios else 'ele'} também são excluídos.")
    cancelar_col, excluir_col = st.columns(2)
    with cancelar_col:
        if st.button("Cancelar", key="excluir_painel_cancelar", use_container_width=True):
            st.rerun()
    with excluir_col:
        if st.button("Excluir", key="excluir_painel_confirmar", type="primary", use_container_width=True):
            excluidos = sum(_tirar_da_lista(LISTA_DO_ITEM[kind], item) for kind, item in itens)
            st.toast(f"{excluidos} {nome} excluído{'s' if varios else ''}.", icon=":material/delete:")
            st.rerun()


def _botao_selecionar_todos(chave: str, tabela: str, total: int, selecionadas: int) -> None:
    """Marca todas as linhas mostradas na tabela (com o filtro e a busca de agora) ou, com todas marcadas, desmarca."""
    todas = selecionadas == total

    def alternar() -> None:
        st.session_state[tabela] = {"selection": {"rows": [] if todas else list(range(total)), "columns": [], "cells": []}}

    st.button(":material/deselect:" if todas else ":material/select_all:", key=chave, on_click=alternar,
              help="Desmarcar todos" if todas else "Selecionar todos os itens da tabela")


def _botao_excluir_do_painel(chave: str, itens: list[tuple[str, dict]]) -> None:
    if st.button(":material/delete:", key=chave,
                 help="Excluir os itens selecionados" if itens else "Marque uma ou mais linhas para excluir",
                 disabled=not itens):
        confirmar_exclusao_do_painel(itens)


@dialogo("Excluir")
def confirmar_exclusao(descricao: str, lista_chave: str, item: dict, aviso: str) -> None:
    """Confirma e tira `item` de st.session_state[lista_chave] (busca pelo próprio objeto)."""
    st.markdown(f"Excluir **{html.escape(descricao)}**? Não dá para desfazer.")
    if lista_chave in LISTA_DO_ITEM.values():
        st.caption("Os documentos guardados com ele também são excluídos.")
    cancelar_col, excluir_col = st.columns(2)
    with cancelar_col:
        if st.button("Cancelar", key="excluir_cancelar", use_container_width=True):
            st.rerun()
    with excluir_col:
        if st.button("Excluir", key="excluir_confirmar", type="primary", use_container_width=True):
            _tirar_da_lista(lista_chave, item)
            st.toast(aviso, icon=":material/delete:")
            st.rerun()


def _botao_excluir(chave: str, selecionado: Optional[dict], descricao: str, lista_chave: str, aviso: str) -> None:
    if st.button(":material/delete:", key=chave, help="Excluir o item selecionado", disabled=selecionado is None):
        confirmar_exclusao(descricao, lista_chave, selecionado, aviso)


@dialogo("E-mail padrão", width="large")
def show_modelo_email_dialog(lista_chave: str, indice: Optional[int] = None) -> None:
    """Cria um e-mail da lista ou, com `indice`, edita um que já existe."""
    modelos = st.session_state[lista_chave]
    atual = modelos[indice] if indice is not None else {"nome": "", "assunto": "", "corpo": ""}
    with st.form("modelo_email_form", border=False):
        nome = st.text_input("Nome na lista", value=atual["nome"], placeholder="Ex.: Pedido à Secretaria de Justiça")
        assunto = st.text_input("Assunto", value=atual["assunto"])
        corpo = st.text_area("Mensagem", value=atual["corpo"], height=260)
        st.caption("O app preenche estes campos: " + ", ".join("{%s}" % campo for campo in modelos_email.CAMPOS[lista_chave]))
        salvar = st.form_submit_button("Salvar", type="primary", use_container_width=True)
    if not salvar:
        return
    nome = nome.strip()
    if not (nome and assunto.strip() and corpo.strip()):
        st.warning("Informe o nome, o assunto e a mensagem.")
    elif any(i != indice and modelo["nome"] == nome for i, modelo in enumerate(modelos)):
        st.warning("Já existe um e-mail com esse nome na lista.")
    else:
        novo = {"nome": nome, "assunto": assunto.strip(), "corpo": corpo}
        if indice is None:
            modelos.append(novo)
        else:
            modelos[indice] = novo
        st.toast("E-mail padrão salvo.", icon=":material/check_circle:")
        st.rerun()


def render_modelos_email(lista_chave: str) -> None:
    modelos = st.session_state[lista_chave]
    barra = st.container(key=f"{lista_chave}_toolbar")  # preenchida depois da tabela, que diz a linha escolhida
    linhas = [{"Nome": modelo["nome"], "Assunto": modelo["assunto"]} for modelo in modelos]
    tabela = st.dataframe(
        linhas,
        use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"{lista_chave}_tabela",
    )
    indice = next((linha for linha in tabela.selection.rows if linha < len(modelos)), None)
    with barra:
        if st.button(":material/add:", key=f"toolbar_add_{lista_chave}", help="Criar e-mail padrão"):
            show_modelo_email_dialog(lista_chave)
        if st.button(":material/edit:", key=f"toolbar_edit_{lista_chave}", help="Editar e-mail", disabled=indice is None):
            show_modelo_email_dialog(lista_chave, indice)
        # A lista nunca fica vazia: sem nenhum e-mail não haveria o que enviar.
        selecionado = modelos[indice] if indice is not None and len(modelos) > 1 else None
        _botao_excluir(f"toolbar_delete_{lista_chave}", selecionado, selecionado["nome"] if selecionado else "",
                       lista_chave, "E-mail excluído.")


@dialogo("Cadastrar link de acesso")
def show_add_credencial_dialog() -> None:
    sei_process_options = ["(nenhum processo vinculado)"] + [p["number"] for p in st.session_state.sei_processes]
    with st.form("credencial_form", clear_on_submit=True):
        cred_nome = st.text_input("Identificador", placeholder="Ex.: Link licitação 06/2026", key="cred_nome")
        cred_org = st.selectbox("Órgão", st.session_state.sei_orgaos + ["Outro"], key="cred_org")
        cred_processo = st.selectbox("Processo vinculado", sei_process_options, key="cred_processo")
        cred_link = st.text_input("Link de acesso", placeholder="https://sei.orgao.gov.br/...", key="cred_link")
        cred_validade = st.date_input("Prazo de validade", value=None, key="cred_validade")
        cred_emails = st.text_area(
            "E-mail(s) remetente para solicitação de renovação (separados por vírgula)",
            placeholder="ex.: protocolo@orgao.gov.br, contato@orgao.gov.br",
            key="cred_emails",
        )
        cred_add = st.form_submit_button("Cadastrar link", use_container_width=True)
    if cred_add:
        if not cred_link.strip():
            st.warning("Informe o link de acesso.")
        else:
            st.session_state.credenciais.append({
                "nome": cred_nome.strip(),
                "org": cred_org,
                "processo": None if cred_processo == "(nenhum processo vinculado)" else cred_processo,
                "link": cred_link.strip(),
                "validade": cred_validade,
                "emails": [e.strip() for e in cred_emails.split(",") if e.strip()],
            })
            st.success("Link cadastrado.")
            st.rerun()


@dialogo("Editar link de acesso")
def show_edit_credencial_dialog(index: int) -> None:
    item = st.session_state.credenciais[index]
    sei_process_options = ["(nenhum processo vinculado)"] + [p["number"] for p in st.session_state.sei_processes]
    org_options = st.session_state.sei_orgaos + ["Outro"]
    current_org = item.get("org")
    org_index = org_options.index(current_org) if current_org in org_options else len(org_options) - 1
    current_processo = item.get("processo") or "(nenhum processo vinculado)"
    processo_index = sei_process_options.index(current_processo) if current_processo in sei_process_options else 0

    with st.form("credencial_edit_form"):
        cred_nome = st.text_input(
            "Identificador", value=item.get("nome") or "", placeholder="Ex.: Link licitação 06/2026", key="cred_edit_nome"
        )
        cred_org = st.selectbox("Órgão", org_options, index=org_index, key="cred_edit_org")
        cred_processo = st.selectbox("Processo vinculado", sei_process_options, index=processo_index, key="cred_edit_processo")
        cred_link = st.text_input("Link de acesso", value=item.get("link") or "", key="cred_edit_link")
        cred_validade = st.date_input("Prazo de validade", value=item.get("validade"), key="cred_edit_validade")
        cred_emails = st.text_area(
            "E-mail(s) remetente para solicitação de renovação (separados por vírgula)",
            value=", ".join(item.get("emails") or []),
            placeholder="ex.: protocolo@orgao.gov.br, contato@orgao.gov.br",
            key="cred_edit_emails",
        )
        save_col, remove_col = st.columns(2)
        with save_col:
            cred_save = st.form_submit_button("Salvar alterações", use_container_width=True)
        with remove_col:
            cred_remove = st.form_submit_button("Remover credencial", use_container_width=True)

    if cred_save:
        if not cred_link.strip():
            st.warning("Informe o link de acesso.")
        else:
            st.session_state.credenciais[index] = {
                **item,
                "nome": cred_nome.strip(),
                "org": cred_org,
                "processo": None if cred_processo == "(nenhum processo vinculado)" else cred_processo,
                "link": cred_link.strip(),
                "validade": cred_validade,
                "emails": [e.strip() for e in cred_emails.split(",") if e.strip()],
            }
            st.success("Credencial atualizada.")
            st.rerun()
    if cred_remove:
        st.session_state.credenciais.pop(index)
        st.success("Credencial removida.")
        st.rerun()


def orgao_do_processo(sistema: str, item: dict) -> str:
    """O órgão como aparece na coluna Órgão das tabelas. Um CNPJ não é de um órgão."""
    if sistema == "CNPJ":
        return ""
    if sistema == "DJe":
        return resolve_orgao_label(item["number"])
    return "TCU" if sistema == "TCU" else item["org"]


def responsavel_de(item: dict) -> str:
    return item.get("responsavel") or "não informado"


def ultima_consulta_de(sistema: str, item: dict) -> Optional[datetime]:
    """Quando o item foi consultado pela última vez (a coluna Última consulta)."""
    if sistema == "DJe":
        return st.session_state.query_timestamps.get(item["number"])
    if sistema == "CNPJ":
        return st.session_state.cnpj_query_timestamps.get(item["cnpj"])
    return item.get("last_query")


def categoria_do_link(item: dict) -> str:
    """O status de um link de acesso, para o filtro da tabela de links."""
    if not item.get("validade"):
        return "Sem prazo informado"
    return credencial_alert_category(item) or "Válido"


CATEGORIAS_DO_LINK = ["Válido", "Em vencimento", "Vencido", "Sem prazo informado"]


def opcoes_de(itens: list, valor: Callable) -> list[str]:
    return sorted({v for v in map(valor, itens) if v})


def filtro_multiplo(rotulo: str, opcoes, default=(), key: str | None = None, em_lista: bool = False) -> list:
    """Campo das janelas de filtro: as opções ficam à vista e cada clique marca ou desmarca; dá para marcar várias.
    Com em_lista, ficam num menu em que se digita para achar, para os campos que podem ter muitas opções."""
    opcoes = list(opcoes)
    if not opcoes:
        st.caption(f"{rotulo}: nada para filtrar ainda.")
        return []
    if em_lista:
        return st.multiselect(rotulo, opcoes, default=list(default), key=key, placeholder="Digite ou escolha na lista")
    return st.pills(rotulo, opcoes, selection_mode="multi", default=list(default), key=key) or []


CAMPOS_EM_LISTA = {"orgaos"}  # um escritório pode acompanhar dezenas de órgãos


# Um campo de filtro: (chave no estado, rótulo, opções, várias). Com várias=False escolhe-se uma opção só,
# como no período da última atualização (monitorados.PERIODOS).
CampoDeFiltro = tuple[str, str, list, bool]
ULTIMA_ATUALIZACAO: CampoDeFiltro = ("ultima", "Última atualização", list(monitorados.PERIODOS), False)


def _janela_de_filtros(estado: str, campos: list[CampoDeFiltro]) -> None:
    """O miolo de toda janela de filtro. O que foi escolhido fica em st.session_state[estado] e é aplicado
    à tabela por monitorados.filtrar."""
    atuais = st.session_state.get(estado) or {}
    escolhas: dict = {}
    for chave, rotulo, opcoes, varias in campos:
        atual = atuais.get(chave)
        if varias:
            escolhas[chave] = filtro_multiplo(rotulo, opcoes, default=[o for o in atual or [] if o in opcoes],
                                              key=f"{estado}_{chave}", em_lista=chave in CAMPOS_EM_LISTA)
        else:
            escolhas[chave] = st.pills(rotulo, opcoes, default=atual if atual in opcoes else None,
                                       key=f"{estado}_{chave}")
    aplicar_col, limpar_col = st.columns(2)
    with aplicar_col:
        if st.button("Aplicar filtros", key=f"{estado}_aplicar", type="primary", use_container_width=True):
            st.session_state[estado] = escolhas
            st.rerun()
    with limpar_col:
        if st.button("Limpar filtros", key=f"{estado}_limpar", use_container_width=True):
            st.session_state[estado] = {}
            st.rerun()


@dialogo("Filtrar processos")
def show_filtrar_processos_dialog(estado: str, campos: list[CampoDeFiltro]) -> None:
    _janela_de_filtros(estado, campos)


@dialogo("Filtrar CNPJs")
def show_filtrar_cnpjs_dialog(estado: str, campos: list[CampoDeFiltro]) -> None:
    _janela_de_filtros(estado, campos)


@dialogo("Filtrar itens monitorados")
def show_filtrar_itens_dialog(estado: str, campos: list[CampoDeFiltro]) -> None:
    _janela_de_filtros(estado, campos)


@dialogo("Filtrar links")
def show_filtrar_links_dialog(estado: str, campos: list[CampoDeFiltro]) -> None:
    _janela_de_filtros(estado, campos)


def botao_de_filtro(chave: str, janela: Callable, estado: str, campos: list[CampoDeFiltro]) -> None:
    """O funil da barra acima da tabela. Com algum filtro aplicado, ele aparece preenchido."""
    ativo = any((st.session_state.get(estado) or {}).values())
    if st.button(":material/filter_alt:", key=chave, help="Filtrar", type="primary" if ativo else "secondary"):
        janela(estado, campos)


def legenda_de_filtros(estado: str, campos: list[CampoDeFiltro], mostrados: int, total: int) -> None:
    """Embaixo da tabela, o que está filtrado, para ninguém esquecer um filtro ligado."""
    texto = monitorados.descrever_filtros(st.session_state.get(estado), {chave: rotulo for chave, rotulo, *_ in campos})
    if texto:
        st.caption(f"Mostrando {mostrados} de {total} · {texto}")


def format_cnpj_br(digits: str) -> str:
    if len(digits) != 14:
        return digits
    return f"{digits[0:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:14]}"


def resolve_orgao_label(numero: str) -> str:
    try:
        parsed = NumeroProcessoCNJ.parse(numero)
    except ValueError:
        return "—"
    alias = parsed.resolver_alias_datajud()
    if alias:
        return alias.removeprefix("api_publica_").upper()
    return parsed.segmento_nome


DATE_INPUT_FORMATS = ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%Y%m%d%H%M%S")


def parse_date_value(value):
    """Converte datas das APIs para date real, para ordenação correta em tabelas."""
    return _data_do_texto(str(value)) if value else None


@functools.lru_cache(maxsize=50_000)  # as mesmas datas são lidas de novo a cada clique
def _data_do_texto(text: str):
    for fmt in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def format_date_br(value):
    parsed = parse_date_value(value)
    return parsed.strftime("%d/%m/%Y") if parsed else value


# Os sistemas que o app consulta sozinho: com eles, dá para atualizar vários itens de uma vez. O SEI fica de fora:
# é a pessoa que abre cada processo no portal do órgão.
ATUALIZAM_VARIOS = {"DJe", "CNPJ", "TCU"}


def _atualizar_itens(escolhidos: list[tuple[str, dict]]) -> list[str]:
    """Consulta os itens de ATUALIZAM_VARIOS, sem abrir janela, e devolve os erros. No TCU, a leitura dos e-mails de
    push vale para todos os processos de uma vez."""
    erros: list[str] = []
    buscas: dict[str, tuple[Callable, object, Callable, str]] = {}  # chave: (busca, o que buscar, guarda, nome)
    for kind, item in escolhidos:
        if kind == "CNPJ":
            buscas[item["cnpj"]] = (_fetch_dje_cnpj_dados, item, _aplicar_dje_cnpj_dados, format_cnpj_br(item["cnpj"]))
        elif kind == "DJe":
            try:
                numero = NumeroProcessoCNJ.parse(item["number"])
            except ValueError:
                erros.append(f"{item['number']}: número CNJ inválido.")
                continue
            buscas[item["number"]] = (_fetch_dje_processo_dados, numero, _aplicar_dje_processo_dados, item["number"])
    if any(kind == "TCU" for kind, _ in escolhidos):
        with st.spinner("Lendo os e-mails do TCU..."):
            erros += sincronizar_tcu_push()[1]
    if buscas:
        progresso = st.progress(0.0, f"Consultando 0 de {len(buscas)}")
        # Só a busca roda nas threads; guardar mexe em st.session_state e fica na principal.
        with ThreadPoolExecutor(max_workers=DJE_BULK_CONSULTA_CONCORRENCIA) as executor:
            futures = {executor.submit(buscar, alvo): chave for chave, (buscar, alvo, *_) in buscas.items()}
            for feitos, future in enumerate(as_completed(futures), start=1):
                *_, guardar, nome = buscas[futures[future]]
                _, mensagens = guardar(futures[future], future.result())
                if mensagens:
                    erros.append(f"{nome}: {'; '.join(mensagens)}")
                progresso.progress(feitos / len(buscas), f"Consultando {feitos} de {len(buscas)}")
    return erros


def _botoes_do_item(chave: str, escolhidos: list[tuple[str, dict]]) -> None:
    """Os dois botões acima das tabelas do Painel Geral, para o que está selecionado. Ver abre a janela das
    movimentações de um item. Atualizar, com um processo do SEI ou do TCU, vai direto para ele no sistema de origem, em
    outra aba; com itens do DJe ou com vários itens de ATUALIZAM_VARIOS, consulta aqui mesmo."""
    um_so, kinds = len(escolhidos) == 1, {kind for kind, _ in escolhidos}
    kind, item = escolhidos[0] if um_so else (None, {})
    so_um_por_vez = len(escolhidos) > 1 and not kinds <= ATUALIZAM_VARIOS
    pelo_link = not escolhidos or so_um_por_vez or kind in ("SEI", "TCU")
    aviso = "selecione um item" if not escolhidos else "o SEI é atualizado um por vez" if so_um_por_vez else ""
    st.markdown(f'<div class="eyebrow">Movimentações{": " + aviso if aviso else ""}</div>', unsafe_allow_html=True)
    atualizar_col, ver_col = st.columns(2)
    with atualizar_col:
        if pelo_link:
            link = link_do_processo(kind, item) if kind else None
            st.link_button(":material/open_in_new: Atualizar", link or "#", key=f"{chave}_atualizar_link", type="primary",
                           use_container_width=True, disabled=not link,
                           help="Link de acesso não cadastrado para este processo" if kind and not link
                           else "Abre o processo no sistema de origem, em outra aba")
        else:
            sem_gmail = "TCU" in kinds and not gmail_pode_ler_caixa()
            consultar = st.button(
                ":material/sync: Atualizar" + ("" if um_so else f" ({len(escolhidos)})"), key=f"{chave}_atualizar",
                type="primary", use_container_width=True, disabled=sem_gmail,
                help=TCU_SEM_LEITURA_MSG if sem_gmail else "Consulta os itens selecionados agora, sem sair do painel")
    if not pelo_link and consultar:
        erros = _atualizar_itens(escolhidos)
        feito = "Consulta feita." if um_so else f"{len(escolhidos)} itens consultados."
        # Mostrado depois do st.rerun, que apagaria o aviso.
        st.session_state["_aviso_perfil"] = ((" · ".join(erros), ":material/warning:") if erros
                                             else (feito, ":material/check_circle:"))
        st.rerun()
    with ver_col:
        if st.button(":material/table_rows: Ver", key=f"{chave}_ver", use_container_width=True, disabled=not um_so,
                     help="As movimentações de um item, com a opção de colar ou cadastrar andamentos"):
            abrir_movimentacoes_item(kind, item)


# O botão que consulta a fonte de cada sistema, dentro da janela de movimentações.
CONSULTAR_EM = {
    "SEI": "Captura do SEI (Chrome)",
    "TCU": "Consultar no Conecta TCU",
    "DJe": "Consultar no DataJud e DJEN",
    "CNPJ": "Consultar no DJEN",
}

SEI_AJUDA = {
    "atualizar": "**Captura do SEI (Chrome)** abre o processo no SEI do órgão, pelo link de acesso cadastrado ou pelo portal de "
                 "consulta pública. Lá, clique no ícone do gestorjus no Chrome e em **Enviar ao gestorjus**: os "
                 "andamentos chegam aqui sozinhos, em até 10 segundos (a extensão se instala e se conecta em "
                 "Configurações › Extensão do SEI). Sem a extensão, copie a Lista de Andamentos, volte, cole em "
                 "**Colar andamentos** e clique em **Importar**. Cada órgão publica no próprio SEI, por isso "
                 "as movimentações são trazidas para cá assim.",
    "informar": "Escolha um e-mail padrão de movimentações: o texto já vem com as últimas movimentações do processo. "
                "Confira para quem vai, ajuste a mensagem se quiser e envie.",
}


def ajuda_da_janela(texto: str) -> None:
    """O "?" no canto superior direito de uma janela, ao lado do X: clicado, mostra como ela funciona."""
    with st.container(key="ajuda_janela"):
        with st.popover(":material/help:"):
            st.markdown(texto)


def tabela_movimentacoes(rows: list[dict], item: dict | None = None, fonte: str | None = None) -> None:
    """A tabela de movimentações, da mais recente para a mais antiga. Quando se sabe o que havia antes da
    última consulta (veja novidades.py), diz se ela trouxe algo novo e marca cada linha: "Nova", em verde, ou
    "Visto", na cor normal. Abrir a tabela é ver: as novas passam a "Visto" na próxima vez que ela for aberta."""
    rows_sorted = sorted(rows, key=lambda r: r.get("Data") or date.min, reverse=True)
    marcas = novidades.marcar(item, fonte, rows_sorted)
    trazidas, novas = sum(marcas or []), 0
    if marcas is not None:
        foto = novidades.consulta(item, fonte)
        esta = (id(item), fonte, foto["em"])
        nesta_janela = st.session_state.setdefault(_NOVAS_NESTA_JANELA, set())
        if not foto.get("vista"):
            nesta_janela.add(esta)
        if esta not in nesta_janela:
            marcas = [False] * len(marcas)
        novas = sum(marcas)
    frase = novidades.resumo(item, fonte, trazidas, vistas=not novas)
    if frase and novas:
        status(frase, "ok")
    elif frase:
        st.caption(frase)
    column_config = {"Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY")}
    if "Origem" in rows_sorted[0]:
        column_config["Origem"] = st.column_config.LinkColumn("Origem", display_text="Abrir ↗")
    tabela = pd.DataFrame(rows_sorted)
    if marcas is not None:
        tabela.insert(0, "Status", ["Nova" if marca else "Visto" for marca in marcas])
        column_config["Status"] = st.column_config.TextColumn("Status", width="small")
    if novas:
        tabela = tabela.style.apply(
            lambda linha: [f"background-color:{COR_NOVIDADE}" if marcas[linha.name] else "" for _ in linha], axis=1
        )
    st.dataframe(tabela, use_container_width=True, hide_index=True, column_config=column_config)
    novidades.marcar_vista(item, fonte)  # sai dos avisos; aqui, segue "Nova" enquanto esta janela estiver aberta


# As consultas cujas novas foram vistas pela primeira vez na janela aberta agora: trocar de fonte ou clicar em algo
# redesenha a janela, e sem isto as novas virariam "Visto" na frente de quem está lendo.
_NOVAS_NESTA_JANELA = "_novas_nesta_janela"
COR_NOVIDADE = "#ECEEDF"  # destaque_claro do DESIGN.md


def _render_movimentacoes_rows(rows: list[dict], item: dict | None = None, fonte: str | None = None) -> None:
    if not rows:
        status("Nenhuma movimentação registrada ainda.", "warn")
        return
    tabela_movimentacoes(rows, item, fonte)


@dialogo("Movimentações", width="large", on_dismiss="rerun")
def show_movimentacoes_dialog(
    titulo: str,
    rows: list[dict] | None = None,
    ultima_atualizacao=None,
    consultar_link: str | None = None,
    consultar_proc: dict | None = None,
    consultar_action=None,
    refresh=None,
    sources: dict[str, list[dict]] | None = None,
    default_source: str | None = None,
    unavailable_sources: dict[str, str] | None = None,
    source_widgets: dict[str, Callable[[], None]] | None = None,
    sincronizar_action=None,
    sincronizar_disabled: bool = False,
    sincronizar_help: str | None = None,
    busca_publica_url: str | None = None,
    notice: Callable[[], None] | None = None,
    ferramentas: Callable[[], None] | None = None,
    ajuda: str | None = None,
    consultar_rotulo: str = "Consultar",
    novidades_item: dict | None = None,
    fonte_unica: str | None = None,
) -> None:
    if ajuda:
        ajuda_da_janela(ajuda)
    st.markdown(f'<div class="eyebrow">{html.escape(titulo)}</div>', unsafe_allow_html=True)

    if notice is not None:
        notice()

    if consultar_action is not None:
        if st.button(consultar_rotulo, type="primary", use_container_width=True, key="mov_dialog_consultar_action"):
            with st.spinner("Consultando..."):
                consultar_action()
    elif consultar_proc is not None:
        if sincronizar_action is not None:
            consultar_col, sincronizar_col = st.columns([3, 2])
        else:
            consultar_col, sincronizar_col = st.container(), None
        with consultar_col:
            st.link_button(
                consultar_rotulo,
                consultar_link or "#",
                type="primary",
                use_container_width=True,
                disabled=not consultar_link,
                key="mov_dialog_consultar",
            )
        if sincronizar_col is not None:
            with sincronizar_col:
                if st.button(
                    "Sincronizar",
                    use_container_width=True,
                    key="mov_dialog_sincronizar",
                    disabled=sincronizar_disabled,
                    help=sincronizar_help,
                ):
                    with st.spinner("Sincronizando..."):
                        sync_novos, sync_avisos = sincronizar_action()
                    if sync_novos:
                        st.success(f"{sync_novos} nova(s) movimentação(ões) importada(s).")
                    elif not sync_avisos:
                        st.info("Nenhuma movimentação nova encontrada.")
                    for sync_aviso in sync_avisos:
                        st.warning(sync_aviso)
        if not consultar_link:
            status("Link de acesso não cadastrado para este processo.", "warn")
        if busca_publica_url:
            st.caption(
                "Exige login no Conecta TCU (histórico completo). Sem login? "
                f"[Busca pública, sem login ↗]({busca_publica_url})"
            )

    if ferramentas is not None:
        ferramentas()

    if refresh is not None:
        refreshed = refresh()
        rows = refreshed.get("rows", rows)
        sources = refreshed.get("sources", sources)
        ultima_atualizacao = refreshed.get("ultima_atualizacao", ultima_atualizacao)

    def mostrar(linhas: list[dict], fonte: str | None) -> None:
        # A frase da tabela (novidades.resumo) já diz quando foi a última consulta; sem ela, diz-se aqui.
        if not linhas or novidades.consulta(novidades_item, fonte) is None:
            st.caption(f"A última consulta foi em {ultima_atualizacao:%d/%m/%Y às %H:%M}." if ultima_atualizacao
                       else "Nunca consultado.")
        _render_movimentacoes_rows(linhas, novidades_item, fonte)

    if sources is not None:
        source_labels = list(sources.keys())
        default = default_source if default_source in source_labels else source_labels[0]
        chosen_source = st.segmented_control(
            "Fonte", source_labels, default=default, key="mov_dialog_fonte", label_visibility="collapsed"
        ) or default
        if unavailable_sources and chosen_source in unavailable_sources:
            status(unavailable_sources[chosen_source])
        else:
            if source_widgets and chosen_source in source_widgets:
                source_widgets[chosen_source]()
                if refresh is not None:
                    sources = refresh().get("sources", sources)
            mostrar(sources.get(chosen_source, []), chosen_source)
    else:
        mostrar(rows or [], fonte_unica)


def _colar_andamentos_sei(processo: dict, chave: str) -> None:
    """Cola os andamentos copiados do SEI (à mão ou pelo Copiar da extensão) e guarda os novos no processo."""
    st.caption("Abra o processo no SEI, copie as linhas da Lista de Andamentos (ou clique em **Copiar**, na "
               "extensão) e cole aqui. Depois, clique em **Importar**: sem isso, nada é salvo.")
    texto = st.text_area("Andamentos", height=130, key=f"sei_colar_{chave}", label_visibility="collapsed",
                         placeholder="01/12/2026 10:30   UNIDADE   Processo recebido na unidade")
    if st.button("Importar", key=f"sei_importar_{chave}", type="primary"):
        antes = movimentacoes_guardadas(processo)
        lidos, novos = andamentos_sei.importar(processo, texto)
        if lidos:
            novidades.registrar_consulta(processo, "SEI", antes)
        if novos:
            st.success(f"{novos} movimentação(ões) nova(s).")
        elif lidos:
            st.info("Nada novo: essas movimentações já estavam registradas.")
        else:
            st.warning("Nenhuma movimentação reconhecida. Cada linha precisa começar com data e hora.")


def _quadro_colar_andamentos_sei(processo: dict) -> None:
    # O caminho principal é a extensão, que manda os andamentos sozinha; colar fica como alternativa.
    loja = ler_config("EXTENSAO_SEI_URL")
    extensao = (f'<a href="{html.escape(loja)}" target="_blank" rel="noopener noreferrer">extensão do gestorjus para o Chrome</a>'
                if loja else "extensão do gestorjus para o Chrome (<b>Configurações › Extensão do SEI</b>)")
    st.markdown(f'<div class="dica-sei">No SEI, use a {extensao} e clique em <b>Enviar ao gestorjus</b>.</div>',
                unsafe_allow_html=True)
    with st.container(key="andamentos_sem_extensao", gap=None):
        with st.expander("Colar andamentos", expanded=False):
            _colar_andamentos_sei(processo, f"janela_{processo['org']}_{processo['number']}")
        with st.expander("Cadastrar andamento", expanded=False):
            _inserir_andamento(processo, f"janela_{processo['org']}_{processo['number']}")


def _inserir_andamento(processo: dict, chave: str) -> None:
    """Um andamento só, escrito pela pessoa. Não conta como consulta: a data da última consulta não muda."""
    with st.form(f"andamento_{chave}", clear_on_submit=True, border=False):
        data_col, hora_col, unidade_col = st.columns([1, 1, 2])
        data = data_col.date_input("Data", value="today", format="DD/MM/YYYY")
        hora = hora_col.time_input("Hora (opcional)", value=None, step=60)
        unidade = unidade_col.text_input("Unidade (opcional)")
        descricao = st.text_input("Descrição", placeholder="Ex.: Processo recebido na unidade")
        inserir = st.form_submit_button("Cadastrar", type="primary")
    if inserir:
        if not data or not descricao.strip():
            st.warning("Informe a data e a descrição.")
        elif andamentos_sei.inserir(processo, data, descricao, hora=f"{hora:%H:%M}" if hora else "", unidade=unidade):
            st.success("Andamento cadastrado.")
        else:
            st.info("Esse andamento já estava registrado.")


def abrir_movimentacoes_sei(processo: dict) -> None:
    show_movimentacoes_dialog(
        f"{processo['org']} · {processo['number']}",
        consultar_link=sei_consultar_link(processo),
        consultar_proc=processo,
        ferramentas=lambda: _quadro_colar_andamentos_sei(processo),
        ajuda=SEI_AJUDA["atualizar"],
        consultar_rotulo=CONSULTAR_EM["SEI"],
        novidades_item=processo,
        fonte_unica="SEI",
        refresh=lambda: {"rows": movimentacoes_guardadas(processo),
                         "ultima_atualizacao": processo.get("last_query")},
    )


def dje_datajud_rows(numero: str) -> list[dict]:
    datajud_result = st.session_state.datajud_results.get(numero)
    if not datajud_result:
        return []
    return [
        {
            "Data": parse_date_value(item.get("data_hora")),
            "Unidade": item.get("bruto", {}).get("orgaoJulgador", {}).get("nome") or "não informado",
            "Descrição": item.get("nome") or "não informada",
        }
        for item in datajud_result["movements"]
    ]


def dje_djen_rows(numero: str) -> list[dict]:
    djen_response = st.session_state.djen_results.get(numero)
    if not djen_response:
        return []
    return [
        {
            "Data": parse_date_value(item.get("data_disponibilizacao")),
            "Unidade/Órgão": item.get("nomeOrgao") or "não informado",
            "Descrição": item.get("tipoComunicacao") or item.get("tipoDocumento") or "Publicação",
            "Origem": item.get("link"),
        }
        for item in djen_response.get("items", [])
    ]


def movimentacoes_guardadas(processo: dict) -> list[dict]:
    """As linhas da tabela de um processo que guarda as próprias movimentações (SEI e os próximos conectores)."""
    return [
        {"Data": parse_date_value(m.get("data")), "Unidade": m.get("unidade"), "Descrição": m.get("descricao")}
        for m in processo.get("movements", [])
    ]


def movimentacoes_cnpj(cnpj_key: str) -> list[dict]:
    djen_response = st.session_state.djen_cnpj_results.get(cnpj_key)
    if not djen_response:
        return []
    return [
        {
            "Data": parse_date_value(i.get("data_disponibilizacao")),
            "Processo": i.get("numeroprocessocommascara") or i.get("numero_processo"),
            "Unidade/Órgão": i.get("nomeOrgao") or "não informado",
            "Descrição": i.get("tipoComunicacao") or i.get("tipoDocumento") or "Publicação",
            "Origem": i.get("link"),
        }
        for i in djen_response.get("items", [])
    ]


DJEN_ORGAOS_EXEMPLO = [
    "1ª Vara Cível", "2ª Vara Cível", "Vara de Fazenda Pública", "1ª Turma Recursal", "Secretaria Judicial",
]
DJEN_TIPOS_COMUNICACAO_EXEMPLO = ["Intimação", "Citação", "Publicação de Ato Ordinatório"]
DJEN_TIPOS_DOCUMENTO_EXEMPLO = ["Despacho", "Decisão Interlocutória", "Sentença", "Certidão de Publicação"]
DJEN_LINK_EXEMPLO = "https://comunica.pje.jus.br/consulta"

DJEN_INDISPONIVEL_TITULO = "Não foi possível consultar o DJEN"
MOTIVO_NAO_IDENTIFICADO = "motivo não identificado"


def _render_aviso_ilustrativo(titulo: str, motivo: Optional[str], o_que: str) -> None:
    st.markdown(
        f'<div class="status-info"><strong>{titulo}:</strong> {html.escape(motivo or MOTIVO_NAO_IDENTIFICADO)}.<br/>'
        f"{o_que} abaixo são <strong>ilustrativas</strong>.</div>",
        unsafe_allow_html=True,
    )


def render_djen_indisponivel_notice(motivo: Optional[str] = None) -> None:
    _render_aviso_ilustrativo(DJEN_INDISPONIVEL_TITULO, motivo, "As publicações")


def _djen_notice_for(response: Optional[dict]) -> Optional[Callable[[], None]]:
    """Aviso (sem argumentos) para uma resposta ilustrativa do DJEN; None se a resposta é real."""
    if not response or not response.get("_mock"):
        return None
    motivo = response.get("_mock_motivo")
    return lambda: render_djen_indisponivel_notice(motivo)


def _gerar_djen_items_exemplo(
    numero_processo: Optional[str] = None, quantidade: int = 4
) -> list[dict]:
    """Publicações ilustrativas no formato do DJEN, usadas quando a API real está indisponível
    (falha de rede, limite de requisições, erro do servidor etc.)."""
    hoje = date.today()
    itens = []
    for i in range(quantidade):
        dias_atras = 3 + i * 6
        itens.append(
            {
                "data_disponibilizacao": (hoje - timedelta(days=dias_atras)).isoformat(),
                "nomeOrgao": DJEN_ORGAOS_EXEMPLO[i % len(DJEN_ORGAOS_EXEMPLO)],
                "tipoComunicacao": DJEN_TIPOS_COMUNICACAO_EXEMPLO[i % len(DJEN_TIPOS_COMUNICACAO_EXEMPLO)],
                "tipoDocumento": DJEN_TIPOS_DOCUMENTO_EXEMPLO[i % len(DJEN_TIPOS_DOCUMENTO_EXEMPLO)],
                "link": DJEN_LINK_EXEMPLO,
                "numeroprocessocommascara": numero_processo,
                "numero_processo": numero_processo,
            }
        )
    return itens


def _gerar_djen_response_exemplo(
    numero_processo: Optional[str] = None, quantidade: int = 4, motivo: Optional[str] = None
) -> dict:
    itens = _gerar_djen_items_exemplo(numero_processo=numero_processo, quantidade=quantidade)
    return {"items": itens, "count": len(itens), "_mock": True, "_mock_motivo": motivo}


DATAJUD_MOVIMENTOS_EXEMPLO = [
    "Distribuição", "Juntada de Petição", "Conclusão para decisão", "Decisão", "Expedição de intimação",
]
DATAJUD_CLASSE_EXEMPLO = "Procedimento Comum Cível"
DATAJUD_ASSUNTO_EXEMPLO = "Responsabilidade Civil"
DATAJUD_SISTEMA_EXEMPLO = "PJe"

DATAJUD_INDISPONIVEL_TITULO = "Não foi possível consultar o DataJud"


def render_datajud_indisponivel_notice(motivo: Optional[str] = None) -> None:
    _render_aviso_ilustrativo(DATAJUD_INDISPONIVEL_TITULO, motivo, "As movimentações")


DATAJUD_CONFIG_PENDENTE_TITULO = "Consulta ao DataJud não configurada neste ambiente."


def render_datajud_config_pendente_notice(motivo: str) -> None:
    """Ao contrário de render_datajud_indisponivel_notice, este aviso é para uma falha de
    configuração (chave ausente, tribunal sem alias mapeado) — não tem relação com a localização
    do servidor, então não deve citar hospedagem fora do Brasil."""
    st.markdown(
        f'<div class="status-info"><strong>{DATAJUD_CONFIG_PENDENTE_TITULO}</strong><br/>{html.escape(motivo)} '
        "As movimentações abaixo são <strong>ilustrativas</strong>, exibidas apenas para demonstrar como o "
        "histórico real apareceria nesta tela.</div>",
        unsafe_allow_html=True,
    )


def _render_datajud_notice_for(datajud_result: dict | None) -> None:
    if not datajud_result or not datajud_result.get("_mock"):
        return
    motivo_config = datajud_result.get("_mock_motivo_config")
    if motivo_config:
        render_datajud_config_pendente_notice(motivo_config)
    else:
        render_datajud_indisponivel_notice(datajud_result.get("_mock_motivo"))


def _render_dje_dialog_notices(numero_processo: str) -> None:
    """Mostra os avisos de dados ilustrativos (DJEN e/ou DataJud) para o diálogo de histórico do Painel Geral."""
    notice = _djen_notice_for(st.session_state.djen_results.get(numero_processo))
    if notice:
        notice()
    _render_datajud_notice_for(st.session_state.datajud_results.get(numero_processo))


def _gerar_datajud_result_exemplo(
    numero_processo: str, quantidade: int = 5, motivo_config: Optional[str] = None, motivo: Optional[str] = None
) -> dict:
    """Movimentações e dados de capa ilustrativos no formato do DataJud, usados quando a API real não pôde
    ser consultada — seja por falha de rede/hospedagem (motivo_config=None) seja por um problema de
    configuração local (motivo_config preenchido, ex.: chave ausente ou tribunal sem alias mapeado)."""
    hoje = date.today()
    movimentos = []
    for i in range(quantidade):
        dias_atras = (quantidade - i) * 12
        movimentos.append(
            {
                "numero_processo": numero_processo,
                "data_hora": (hoje - timedelta(days=dias_atras)).isoformat(),
                "nome": DATAJUD_MOVIMENTOS_EXEMPLO[i % len(DATAJUD_MOVIMENTOS_EXEMPLO)],
                "complementos": None,
                "bruto": {"orgaoJulgador": {"nome": DJEN_ORGAOS_EXEMPLO[i % len(DJEN_ORGAOS_EXEMPLO)]}},
            }
        )
    source = {
        "classe": {"nome": DATAJUD_CLASSE_EXEMPLO},
        "assuntos": [{"nome": DATAJUD_ASSUNTO_EXEMPLO}],
        "grau": "1º Grau",
        "sistema": {"nome": DATAJUD_SISTEMA_EXEMPLO},
        "dataAjuizamento": (hoje - timedelta(days=quantidade * 12 + 30)).isoformat(),
    }
    return {
        "response": None,
        "source": source,
        "movements": movimentos,
        "_mock": True,
        "_mock_motivo_config": motivo_config,
        "_mock_motivo": motivo,
    }


def _fetch_dje_processo_dados(parsed: NumeroProcessoCNJ) -> dict:
    """Só faz as chamadas de rede (sem tocar em st.session_state) — pode rodar em outra thread."""
    process_number = parsed.bruto
    dados: dict = {"djen_response": None, "datajud_result": None, "erros": []}
    try:
        dados["djen_response"] = ComunicaClient().buscar_todos(numero_processo=process_number)
    except ComunicaError as exc:
        dados["djen_response"] = _gerar_djen_response_exemplo(numero_processo=process_number, motivo=exc.motivo)
    try:
        client = DataJudClient()
        response = client.buscar_por_numero_processo(parsed)
        hits = response.get("hits", {}).get("hits", [])
        source = hits[0].get("_source", {}) if hits else {}
        movements = client.extrair_movimentacoes(response)
        dados["datajud_result"] = {"response": response, "source": source, "movements": movements}
    except DataJudConfigError as exc:
        dados["datajud_result"] = _gerar_datajud_result_exemplo(process_number, motivo_config=str(exc))
    except DataJudError as exc:
        dados["datajud_result"] = _gerar_datajud_result_exemplo(process_number, motivo=exc.motivo)
    return dados


def _aplicar_dje_processo_dados(process_number: str, dados: dict) -> tuple[bool, list[str]]:
    """Grava em st.session_state o resultado de `_fetch_dje_processo_dados` — só na thread principal."""
    obteve_dados = False
    item = next((p for p in st.session_state.processes if p["number"] == process_number), None)
    if dados["djen_response"] is not None:
        if item is not None:
            novidades.registrar_consulta(item, "Diário (DJEN)", dje_djen_rows(process_number))
        st.session_state.djen_results[process_number] = dados["djen_response"]
        obteve_dados = True
    if dados["datajud_result"] is not None:
        if item is not None:
            novidades.registrar_consulta(item, "Movimentações (DataJud)", dje_datajud_rows(process_number))
        st.session_state.datajud_results[process_number] = dados["datajud_result"]
        obteve_dados = True
    if obteve_dados:
        st.session_state.query_timestamps[process_number] = datetime.now()
    return obteve_dados, dados["erros"]


def consultar_dje_processo(process_number: str, *, silent: bool = False) -> tuple[bool, list[str]]:
    if not conector_ativo("DJe"):
        if not silent:
            st.error(CONECTOR_DESATIVADO_MSG)
        return False, [CONECTOR_DESATIVADO_MSG]
    try:
        parsed = NumeroProcessoCNJ.parse(process_number)
    except ValueError:
        parsed = None
    if not parsed:
        msg = "Informe um número CNJ válido."
        if not silent:
            st.error(msg)
        return False, [msg]
    dados = _fetch_dje_processo_dados(parsed)
    obteve_dados, erros = _aplicar_dje_processo_dados(process_number, dados)
    if not silent:
        for erro in erros:
            st.error(erro)
    return obteve_dados, erros


DJE_CNPJ_NOT_IMPLEMENTED_MSG = (
    "A API própria do DJe ainda não tem integração implementada, então não é possível "
    "exibir uma tabela de movimentações por processo aqui. Use a aba \"Diário (DJEN)\" "
    "para ver as publicações já disponíveis, ou consulte cada processo individualmente "
    "na aba Processos."
)


DJEN_PROCESSOS_EXEMPLO_CNPJ = [  # números fictícios, só para a visualização ilustrativa
    "0000001-00.2025.8.00.0000",
    "0000002-00.2025.8.00.0000",
    "0000003-00.2025.8.00.0000",
]


def _gerar_djen_response_exemplo_cnpj(quantidade: int = 3, motivo: Optional[str] = None) -> dict:
    """Como `_gerar_djen_response_exemplo`, mas com um processo fictício diferente por item —
    a busca por CNPJ/razão social costuma reunir publicações de mais de um processo."""
    hoje = date.today()
    itens = []
    for i in range(quantidade):
        dias_atras = 4 + i * 9
        numero = DJEN_PROCESSOS_EXEMPLO_CNPJ[i % len(DJEN_PROCESSOS_EXEMPLO_CNPJ)]
        itens.append(
            {
                "data_disponibilizacao": (hoje - timedelta(days=dias_atras)).isoformat(),
                "nomeOrgao": DJEN_ORGAOS_EXEMPLO[i % len(DJEN_ORGAOS_EXEMPLO)],
                "tipoComunicacao": DJEN_TIPOS_COMUNICACAO_EXEMPLO[i % len(DJEN_TIPOS_COMUNICACAO_EXEMPLO)],
                "tipoDocumento": DJEN_TIPOS_DOCUMENTO_EXEMPLO[i % len(DJEN_TIPOS_DOCUMENTO_EXEMPLO)],
                "link": DJEN_LINK_EXEMPLO,
                "numeroprocessocommascara": numero,
                "numero_processo": numero,
            }
        )
    return {"items": itens, "count": len(itens), "_mock": True, "_mock_motivo": motivo}


def _fetch_dje_cnpj_dados(cnpj_item: dict) -> dict:
    """Só faz a chamada de rede (sem tocar em st.session_state) — pode rodar em outra thread."""
    dados: dict = {"djen_response": None, "erro": None}
    try:
        dados["djen_response"] = ComunicaClient().buscar_todos(nome_parte=cnpj_item["label"])
    except ComunicaError as exc:
        dados["djen_response"] = _gerar_djen_response_exemplo_cnpj(motivo=exc.motivo)
    return dados


def _aplicar_dje_cnpj_dados(cnpj_key: str, dados: dict) -> tuple[bool, list[str]]:
    """Grava em st.session_state o resultado de `_fetch_dje_cnpj_dados` — só na thread principal."""
    if dados["djen_response"] is not None:
        item = next((c for c in st.session_state.monitored_cnpjs if c["cnpj"] == cnpj_key), None)
        if item is not None:
            novidades.registrar_consulta(item, "Diário (DJEN)", movimentacoes_cnpj(cnpj_key))
        st.session_state.djen_cnpj_results[cnpj_key] = dados["djen_response"]
        st.session_state.cnpj_query_timestamps[cnpj_key] = datetime.now()
        return True, []
    return False, [dados["erro"]] if dados["erro"] else []


def consultar_dje_cnpj(cnpj_item: dict, *, silent: bool = False) -> tuple[bool, list[str]]:
    if not conector_ativo("DJe"):
        if not silent:
            st.error(CONECTOR_DESATIVADO_MSG)
        return False, [CONECTOR_DESATIVADO_MSG]
    cnpj_key = cnpj_item["cnpj"]
    dados = _fetch_dje_cnpj_dados(cnpj_item)
    obteve_dados, erros = _aplicar_dje_cnpj_dados(cnpj_key, dados)
    if not silent:
        for erro in erros:
            st.error(erro)
    return obteve_dados, erros


if "processes" not in st.session_state:
    st.session_state.processes = []
if "monitored_cnpjs" not in st.session_state:
    st.session_state.monitored_cnpjs = []
if "djen_results" not in st.session_state:
    st.session_state.djen_results = {}
if "datajud_results" not in st.session_state:
    st.session_state.datajud_results = {}
if "query_timestamps" not in st.session_state:
    st.session_state.query_timestamps = {}
if "djen_cnpj_results" not in st.session_state:
    st.session_state.djen_cnpj_results = {}
if "cnpj_query_timestamps" not in st.session_state:
    st.session_state.cnpj_query_timestamps = {}
if "sei_processes" not in st.session_state:
    st.session_state.sei_processes = []
if "tcu_processes" not in st.session_state:
    st.session_state.tcu_processes = []
if "tcu_push_processed_ids" not in st.session_state:
    st.session_state.tcu_push_processed_ids = set()
if "credenciais" not in st.session_state:
    st.session_state.credenciais = []
if "email_sender_config" not in st.session_state:
    st.session_state.email_sender_config = {
        "oauth_account": None,  # credenciais OAuth (JSON) depois de conectar a conta Google
    }
if "alerta_vencimento_dias" not in st.session_state:
    st.session_state.alerta_vencimento_dias = 10
if "prazo_sem_consulta_dias" not in st.session_state:
    st.session_state.prazo_sem_consulta_dias = 5
for _lista in modelos_email.CAMPOS:
    if _lista not in st.session_state:
        st.session_state[_lista] = modelos_email.iniciais(_lista)

SEI_ORGAOS_DEFAULT: list[str] = []  # cada escritório cadastra os próprios órgãos
if "sei_orgaos" not in st.session_state:
    st.session_state.sei_orgaos = list(SEI_ORGAOS_DEFAULT)
SEI_FORMAS_ACESSO = ["Restrito", "Consulta pública"]
SEI_CONSULTA_PUBLICA_URLS = {
    "Governo do Distrito Federal": (
        "https://sei.df.gov.br/sei/modulos/pesquisa/md_pesq_processo_pesquisar.php"
        "?acao_externa=protocolo_pesquisar&acao_origem_externa=protocolo_pesquisar&id_orgao_acesso_externo=0"
    ),
}
TCU_TIPOS = ["Sancionador", "Prestação de contas", "Convênio", "Outro"]


@dialogo("Cadastrar processo")
def show_add_process_dialog() -> None:
    with st.form("process_form", clear_on_submit=True):
        new_process_label = st.text_input("Interessado", placeholder="Ex.: Federação X")
        new_process_number = st.text_input("Número CNJ", value="", placeholder="0000000-00.0000.0.00.0000")
        new_process_responsavel = st.text_input("Responsável", placeholder="Ex.: Advogado(a) responsável")
        add_process = st.form_submit_button("Adicionar à lista", use_container_width=True)
    if add_process:
        try:
            normalized = NumeroProcessoCNJ.parse(new_process_number.strip()).bruto
            if any(item["number"] == normalized for item in st.session_state.processes):
                st.warning("Esse processo já está na lista.")
            else:
                st.session_state.processes.append({
                    "number": normalized,
                    "label": new_process_label.strip() or "Processo monitorado",
                    "responsavel": new_process_responsavel.strip(),
                })
                st.session_state.process_number = normalized
                st.success("Processo adicionado à lista.")
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    with st.expander("Importar lista de processos (um número CNJ por linha)"):
        bulk_process_text = st.text_area(
            "Números CNJ",
            placeholder="0000000-00.0000.0.00.0000\n0000001-11.2020.8.26.0100",
            height=120,
            key="bulk_process_text",
        )
        if st.button("Importar lista", key="bulk_process_import", use_container_width=True):
            lines = [line.strip() for line in bulk_process_text.splitlines() if line.strip()]
            added, duplicated, invalid = 0, 0, []
            for line in lines:
                try:
                    normalized = NumeroProcessoCNJ.parse(line).bruto
                except ValueError:
                    invalid.append(line)
                    continue
                if any(item["number"] == normalized for item in st.session_state.processes):
                    duplicated += 1
                    continue
                st.session_state.processes.append({"number": normalized, "label": "Processo importado", "responsavel": ""})
                added += 1
            if added:
                st.success(f"{added} processo(s) importado(s).")
            if duplicated:
                st.warning(f"{duplicated} número(s) já estavam na lista.")
            if invalid:
                st.error("Linhas inválidas: " + "; ".join(invalid))
            if added:
                st.rerun()


@dialogo("Cadastrar CNPJ")
def show_add_cnpj_dialog() -> None:
    with st.form("cnpj_form", clear_on_submit=True):
        cnpj = st.text_input("CNPJ", placeholder="00.000.000/0000-00")
        cnpj_label = st.text_input("Razão Social", placeholder="Empresa monitorada")
        cnpj_interessado = st.text_input("Interessado", placeholder="Ex.: Federação X")
        add_cnpj = st.form_submit_button("Adicionar CNPJ", use_container_width=True)
    if add_cnpj:
        digits = "".join(char for char in cnpj if char.isdigit())
        if len(digits) != 14 or not cnpj_label.strip():
            st.warning("Informe um CNPJ válido e a Razão Social.")
        elif any(item["cnpj"] == digits for item in st.session_state.monitored_cnpjs):
            st.warning("Esse CNPJ já está monitorado.")
        else:
            st.session_state.monitored_cnpjs.append(
                {"cnpj": digits, "label": cnpj_label.strip(), "interessado": cnpj_interessado.strip()}
            )
            st.success("CNPJ adicionado ao monitoramento.")
            st.rerun()

    with st.expander("Importar lista de CNPJs (um por linha, formato CNPJ;Nome opcional)"):
        bulk_cnpj_text = st.text_area(
            "CNPJs",
            placeholder="00.000.000/0000-00;Empresa A\n11.111.111/0001-11;Empresa B",
            height=120,
            key="bulk_cnpj_text",
        )
        if st.button("Importar lista", key="bulk_cnpj_import", use_container_width=True):
            lines = [line.strip() for line in bulk_cnpj_text.splitlines() if line.strip()]
            added, duplicated, invalid = 0, 0, []
            for line in lines:
                parts = re.split(r"[;,\t]", line, maxsplit=1)
                raw_cnpj = parts[0]
                raw_label = parts[1].strip() if len(parts) > 1 else ""
                digits = "".join(char for char in raw_cnpj if char.isdigit())
                if len(digits) != 14:
                    invalid.append(line)
                    continue
                if any(item["cnpj"] == digits for item in st.session_state.monitored_cnpjs):
                    duplicated += 1
                    continue
                st.session_state.monitored_cnpjs.append(
                    {"cnpj": digits, "label": raw_label or "Empresa importada", "interessado": "", "responsavel": ""}
                )
                added += 1
            if added:
                st.success(f"{added} CNPJ(s) importado(s).")
            if duplicated:
                st.warning(f"{duplicated} CNPJ(s) já estavam na lista.")
            if invalid:
                st.error("Linhas inválidas: " + "; ".join(invalid))
            if added:
                st.rerun()


@dialogo("Editar processo")
def show_edit_process_dialog(index: int) -> None:
    item = st.session_state.processes[index]
    with st.form("process_edit_form"):
        edit_label = st.text_input("Interessado", value=item["label"])
        edit_number = st.text_input("Número CNJ", value=item["number"])
        edit_responsavel = st.text_input("Responsável", value=item.get("responsavel") or "")
        save_col, remove_col = st.columns(2)
        with save_col:
            save = st.form_submit_button("Salvar alterações", use_container_width=True)
        with remove_col:
            remove = st.form_submit_button("Remover processo", use_container_width=True)
    if save:
        try:
            normalized = NumeroProcessoCNJ.parse(edit_number.strip()).bruto
            if any(
                i != index and other["number"] == normalized for i, other in enumerate(st.session_state.processes)
            ):
                st.warning("Esse processo já está na lista.")
            else:
                if st.session_state.process_number == item["number"]:
                    st.session_state.process_number = normalized
                st.session_state.processes[index] = {
                    **item,
                    "number": normalized,
                    "label": edit_label.strip() or "Processo monitorado",
                    "responsavel": edit_responsavel.strip(),
                }
                st.success("Processo atualizado.")
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if remove:
        removed = st.session_state.processes.pop(index)
        _documentos_do_removido("DJe", removed)
        if st.session_state.process_number == removed["number"]:
            st.session_state.process_number = (
                st.session_state.processes[0]["number"] if st.session_state.processes else ""
            )
        st.success("Processo removido.")
        st.rerun()


@dialogo("Editar CNPJ")
def show_edit_cnpj_dialog(index: int) -> None:
    item = st.session_state.monitored_cnpjs[index]
    with st.form("cnpj_edit_form"):
        edit_cnpj = st.text_input("CNPJ", value=format_cnpj_br(item["cnpj"]))
        edit_label = st.text_input("Razão Social", value=item["label"])
        edit_interessado = st.text_input("Interessado", value=item.get("interessado") or "")
        edit_responsavel = st.text_input("Responsável", value=item.get("responsavel") or "")
        save_col, remove_col = st.columns(2)
        with save_col:
            save = st.form_submit_button("Salvar alterações", use_container_width=True)
        with remove_col:
            remove = st.form_submit_button("Remover CNPJ", use_container_width=True)
    if save:
        digits = "".join(char for char in edit_cnpj if char.isdigit())
        if len(digits) != 14 or not edit_label.strip():
            st.warning("Informe um CNPJ válido e a Razão Social.")
        elif any(i != index and other["cnpj"] == digits for i, other in enumerate(st.session_state.monitored_cnpjs)):
            st.warning("Esse CNPJ já está monitorado.")
        else:
            st.session_state.monitored_cnpjs[index] = {
                **item,
                "cnpj": digits,
                "label": edit_label.strip(),
                "interessado": edit_interessado.strip(),
                "responsavel": edit_responsavel.strip(),
            }
            st.success("CNPJ atualizado.")
            st.rerun()
    if remove:
        _documentos_do_removido("CNPJ", st.session_state.monitored_cnpjs.pop(index))
        st.success("CNPJ removido.")
        st.rerun()


@dialogo("Cadastrar processo administrativo")
def show_add_sei_process_dialog() -> None:
    key_suffix = "todos"
    if not st.session_state.sei_orgaos:
        status("Adicione primeiro o órgão do processo, no botão Adicionar órgão acima da tabela.", "warn")
        return
    sei_org_selected = st.selectbox("Órgão", st.session_state.sei_orgaos, key=f"sei_org_{key_suffix}")
    sei_forma_acesso = st.selectbox("Forma de acesso", SEI_FORMAS_ACESSO, key=f"sei_forma_{key_suffix}")

    link_escolha: dict = {}
    sei_link_text = ""
    if sei_forma_acesso == "Restrito":
        link_escolha = campo_link_de_acesso(sei_org_selected, f"sei_link_{key_suffix}")
    else:
        sei_link_text = st.text_input(
            "Link de acesso", placeholder="https://sei.orgao.gov.br/... (opcional)", key=f"sei_link_text_{key_suffix}"
        )

    with st.form(f"sei_form_{key_suffix}", clear_on_submit=True):
        sei_number = st.text_input("Número do processo", placeholder="Ex.: 58000.012345/2026-11", key=f"sei_number_{key_suffix}")
        sei_interessado = st.text_input("Interessado", placeholder="Ex.: Federação X", key=f"sei_interessado_{key_suffix}")
        sei_responsavel = st.text_input("Responsável", placeholder="Ex.: Advogado(a) responsável", key=f"sei_responsavel_{key_suffix}")
        sei_tipo = st.text_input("Tipo de processo", placeholder="Ex.: Licitação, Recurso administrativo (opcional)",
                                 key=f"sei_tipo_{key_suffix}")
        sei_sistema_origem = st.text_input("Sistema de origem", value="SEI", placeholder="Ex.: SEI", key=f"sei_sistema_{key_suffix}")
        sei_add = st.form_submit_button("Cadastrar processo", use_container_width=True)
    if sei_add:
        if not sei_number.strip():
            st.warning("Informe o número do processo.")
        elif any(p["number"] == sei_number.strip() and p["org"] == sei_org_selected for p in st.session_state.sei_processes):
            st.warning("Esse processo já está cadastrado para este órgão.")
        elif "novo" in link_escolha and not link_escolha["novo"]["link"]:
            st.warning("Informe o link de acesso do novo link, ou escolha outra opção em Link de acesso.")
        else:
            if sei_forma_acesso == "Restrito":
                resolved_link = link_escolhido(link_escolha, sei_org_selected, sei_number.strip())
            else:
                resolved_link = sei_link_text.strip()
            st.session_state.sei_processes.append({
                "number": sei_number.strip(),
                "org": sei_org_selected,
                "interessado": sei_interessado.strip(),
                "responsavel": sei_responsavel.strip(),
                "sistema_origem": sei_sistema_origem.strip() or "SEI",
                "tipo": sei_tipo.strip(),
                "forma_acesso": sei_forma_acesso,
                "link": resolved_link,
                "movements": [],
                "last_query": None,
            })
            st.success("Processo cadastrado.")
            st.rerun()


@dialogo("Adicionar órgão")
def show_add_sei_orgao_dialog() -> None:
    with st.form("sei_add_orgao_form", clear_on_submit=True):
        new_sei_orgao = st.text_input(
            "Nome do órgão", placeholder="Ex.: Ministério da Justiça", key="sei_new_orgao_input"
        )
        add_sei_orgao_submit = st.form_submit_button("Adicionar órgão", use_container_width=True)
    if add_sei_orgao_submit:
        new_orgao_name = new_sei_orgao.strip()
        if not new_orgao_name:
            st.warning("Informe o nome do órgão.")
        elif new_orgao_name in st.session_state.sei_orgaos:
            st.warning("Esse órgão já está cadastrado.")
        else:
            st.session_state.sei_orgaos.append(new_orgao_name)
            st.success("Órgão adicionado.")
            st.rerun()


@dialogo("Editar processo administrativo")
def show_edit_sei_process_dialog(index: int) -> None:
    item = st.session_state.sei_processes[index]

    edit_org_options = st.session_state.sei_orgaos
    edit_org = st.selectbox(
        "Órgão",
        edit_org_options,
        index=edit_org_options.index(item["org"]) if item["org"] in edit_org_options else 0,
        key=f"sei_edit_org_{index}",
    )

    forma_atual = forma_de_acesso(item)
    edit_forma_acesso = st.selectbox(
        "Forma de acesso",
        SEI_FORMAS_ACESSO,
        index=SEI_FORMAS_ACESSO.index(forma_atual) if forma_atual in SEI_FORMAS_ACESSO else 0,
        key=f"sei_edit_forma_{index}",
    )

    edit_link_escolha: dict = {}
    edit_link_text = ""
    if edit_forma_acesso == "Restrito":
        edit_link_escolha = campo_link_de_acesso(edit_org, f"sei_edit_link_{index}", item.get("link") or "")
    else:
        if capturas_sei.credencial_do_processo(item, st.session_state.credenciais):
            st.caption("O link deste processo está em Links e E-mails. Enquanto estiver vinculado lá, ele continua Restrito.")
        edit_link_text = st.text_input(
            "Link de acesso", value="" if forma_atual == "Restrito" else item.get("link") or "", placeholder="https://sei.orgao.gov.br/... (opcional)",
            key=f"sei_edit_link_text_{index}",
        )

    with st.form("sei_edit_form"):
        edit_number = st.text_input("Número do processo", value=item["number"])
        edit_interessado = st.text_input("Interessado", value=item.get("interessado") or "")
        edit_responsavel = st.text_input("Responsável", value=item.get("responsavel") or "")
        edit_tipo = st.text_input("Tipo de processo", value=item.get("tipo") or "",
                                  placeholder="Ex.: Licitação, Recurso administrativo (opcional)")
        edit_sistema_origem = st.text_input("Sistema de origem", value=item.get("sistema_origem") or "SEI")
        save_col, remove_col = st.columns(2)
        with save_col:
            save = st.form_submit_button("Salvar alterações", use_container_width=True)
        with remove_col:
            remove = st.form_submit_button("Remover processo", use_container_width=True)
    if save:
        if not edit_number.strip():
            st.warning("Informe o número do processo.")
        elif any(
            i != index and p["number"] == edit_number.strip() and p["org"] == edit_org
            for i, p in enumerate(st.session_state.sei_processes)
        ):
            st.warning("Esse processo já está cadastrado para este órgão.")
        elif "novo" in edit_link_escolha and not edit_link_escolha["novo"]["link"]:
            st.warning("Informe o link de acesso do novo link, ou escolha outra opção em Link de acesso.")
        else:
            if edit_forma_acesso == "Restrito":
                edit_resolved_link = link_escolhido(edit_link_escolha, edit_org, edit_number.strip())
            else:
                edit_resolved_link = edit_link_text.strip()
            st.session_state.sei_processes[index] = {
                **item,
                "number": edit_number.strip(),
                "org": edit_org,
                "interessado": edit_interessado.strip(),
                "responsavel": edit_responsavel.strip(),
                "sistema_origem": edit_sistema_origem.strip() or "SEI",
                "tipo": edit_tipo.strip(),
                "forma_acesso": edit_forma_acesso,
                "link": edit_resolved_link,
            }
            st.success("Processo atualizado.")
            st.rerun()
    if remove:
        _documentos_do_removido("SEI", st.session_state.sei_processes.pop(index))
        st.success("Processo removido.")
        st.rerun()


DJE_BULK_CONSULTA_CONCORRENCIA = 5  # nº de consultas simultâneas — bem abaixo do limite de 120/min do DataJud


@dialogo("Consultar todos os processos (DJe)")
def show_painel_consultar_todos_proc_dialog(numeros: list[str]) -> None:
    total = len(numeros)
    resultado_key = "painel_consultar_todos_proc_resultado"

    def _mostrar_resultado(sucesso: int, erros: list[tuple[str, str]]) -> None:
        if sucesso:
            st.success(f"{sucesso} de {total} processo(s) consultado(s) com sucesso.")
        for numero, motivo in erros:
            st.warning(f"{numero}: {motivo}")
        if st.button("Fechar", use_container_width=True, key="fechar_consultar_todos_proc"):
            st.session_state.pop(resultado_key, None)
            st.rerun()

    resultado = st.session_state.get(resultado_key)
    if resultado is not None:
        _mostrar_resultado(*resultado)
        return

    st.markdown(
        f"Isso vai consultar **{total} processo(s)** no DataJud e no DJEN, até "
        f"{DJE_BULK_CONSULTA_CONCORRENCIA} de cada vez (dentro do limite de 120 requisições/min do "
        "DataJud). Pode levar alguns minutos, dependendo da resposta das APIs."
    )
    if st.button("Consultar todos", type="primary", use_container_width=True, key="confirmar_consultar_todos_proc"):
        progress = st.progress(0.0)
        status_placeholder = st.empty()
        erros: list[tuple[str, str]] = []
        sucesso = 0
        concluidos = 0
        parsed_por_numero: dict[str, NumeroProcessoCNJ] = {}
        for numero in numeros:
            try:
                parsed_por_numero[numero] = NumeroProcessoCNJ.parse(numero)
            except ValueError:
                erros.append((numero, "Número CNJ inválido."))
                concluidos += 1

        # Só a busca (sem tocar em st.session_state) roda nas threads; a gravação do
        # resultado acontece aqui embaixo, sempre na thread principal.
        with ThreadPoolExecutor(max_workers=DJE_BULK_CONSULTA_CONCORRENCIA) as executor:
            futures = {
                executor.submit(_fetch_dje_processo_dados, parsed): numero
                for numero, parsed in parsed_por_numero.items()
            }
            for future in as_completed(futures):
                numero = futures[future]
                dados = future.result()
                obteve_dados, mensagens_erro = _aplicar_dje_processo_dados(numero, dados)
                if obteve_dados:
                    sucesso += 1
                if mensagens_erro:
                    erros.append((numero, "; ".join(mensagens_erro)))
                concluidos += 1
                status_placeholder.caption(f"Consultando... {concluidos} de {total} concluído(s).")
                progress.progress(concluidos / total)
        status_placeholder.empty()
        st.session_state[resultado_key] = (sucesso, erros)
        _mostrar_resultado(sucesso, erros)


@dialogo("Consultar todos os CNPJs (DJe)")
def show_painel_consultar_todos_cnpj_dialog(items: list[dict]) -> None:
    total = len(items)
    resultado_key = "painel_consultar_todos_cnpj_resultado"

    def _mostrar_resultado(sucesso: int, erros: list[tuple[str, str]]) -> None:
        if sucesso:
            st.success(f"{sucesso} de {total} CNPJ(s) consultado(s) com sucesso.")
        for cnpj_label, motivo in erros:
            st.warning(f"{cnpj_label}: {motivo}")
        if st.button("Fechar", use_container_width=True, key="fechar_consultar_todos_cnpj"):
            st.session_state.pop(resultado_key, None)
            st.rerun()

    resultado = st.session_state.get(resultado_key)
    if resultado is not None:
        _mostrar_resultado(*resultado)
        return

    st.markdown(
        f"Isso vai consultar **{total} CNPJ(s)** no DJEN, até {DJE_BULK_CONSULTA_CONCORRENCIA} de cada "
        "vez. Pode levar alguns minutos, dependendo da resposta da API."
    )
    if st.button("Consultar todos", type="primary", use_container_width=True, key="confirmar_consultar_todos_cnpj"):
        progress = st.progress(0.0)
        status_placeholder = st.empty()
        erros: list[tuple[str, str]] = []
        sucesso = 0
        concluidos = 0
        # Só a busca (sem tocar em st.session_state) roda nas threads; a gravação do
        # resultado acontece aqui embaixo, sempre na thread principal.
        with ThreadPoolExecutor(max_workers=DJE_BULK_CONSULTA_CONCORRENCIA) as executor:
            futures = {executor.submit(_fetch_dje_cnpj_dados, item): item for item in items}
            for future in as_completed(futures):
                item = futures[future]
                dados = future.result()
                obteve_dados, mensagens_erro = _aplicar_dje_cnpj_dados(item["cnpj"], dados)
                if obteve_dados:
                    sucesso += 1
                if mensagens_erro:
                    erros.append((format_cnpj_br(item["cnpj"]), "; ".join(mensagens_erro)))
                concluidos += 1
                status_placeholder.caption(f"Consultando... {concluidos} de {total} concluído(s).")
                progress.progress(concluidos / total)
        status_placeholder.empty()
        st.session_state[resultado_key] = (sucesso, erros)
        _mostrar_resultado(sucesso, erros)


@dialogo("Cadastrar processo TCU")
def show_add_tcu_process_dialog() -> None:
    with st.form("tcu_form", clear_on_submit=True):
        tcu_number = st.text_input("Número do processo (TC)", placeholder="Ex.: 012.345/2024-3", key="tcu_number")
        tcu_interessado = st.text_input("Interessado", placeholder="Ex.: Federação X", key="tcu_interessado")
        tcu_responsavel = st.text_input("Responsável", placeholder="Ex.: Advogado(a) responsável", key="tcu_responsavel")
        tcu_tipo = st.selectbox("Tipo", TCU_TIPOS, key="tcu_tipo")
        tcu_conecta_url_input = st.text_input(
            "Link do Conecta TCU (opcional, só se precisar sobrepor o link padrão)",
            placeholder="Ex.: https://conecta-tcu.apps.tcu.gov.br/tvp/12345678",
            help=(
                "Por padrão o botão \"Consultar\" já monta o link do Conecta TCU sozinho a partir do número do "
                "processo. Preencha aqui só se precisar apontar para uma URL diferente."
            ),
            key="tcu_conecta_url_field",
        )
        tcu_add = st.form_submit_button("Cadastrar processo", use_container_width=True)
    if tcu_add:
        try:
            numero_normalizado = normalizar_numero_tcu(tcu_number)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            if any(p["number"] == numero_normalizado for p in st.session_state.tcu_processes):
                st.warning("Esse processo já está cadastrado.")
            else:
                st.session_state.tcu_processes.append({
                    "number": numero_normalizado,
                    "tipo": tcu_tipo,
                    "interessado": tcu_interessado.strip(),
                    "responsavel": tcu_responsavel.strip(),
                    "conecta_url": tcu_conecta_url_input.strip(),
                    "movements": [],
                    "movements_conecta": [],
                    "last_query": None,
                })
                st.success("Processo cadastrado.")
                st.rerun()


@dialogo("Editar processo TCU")
def show_edit_tcu_process_dialog(index: int) -> None:
    item = st.session_state.tcu_processes[index]
    with st.form("tcu_edit_form"):
        edit_number = st.text_input("Número do processo (TC)", value=item["number"])
        edit_interessado = st.text_input("Interessado", value=item.get("interessado") or "")
        edit_responsavel = st.text_input("Responsável", value=item.get("responsavel") or "")
        edit_tipo = st.selectbox(
            "Tipo", TCU_TIPOS, index=TCU_TIPOS.index(item["tipo"]) if item.get("tipo") in TCU_TIPOS else 0
        )
        edit_conecta_url = st.text_input(
            "Link do Conecta TCU (opcional, só se precisar sobrepor o link padrão)",
            value=item.get("conecta_url") or "",
            placeholder="Ex.: https://conecta-tcu.apps.tcu.gov.br/tvp/12345678",
            help=(
                "Por padrão o botão \"Consultar\" já monta o link do Conecta TCU sozinho a partir do número do "
                "processo. Preencha aqui só se precisar apontar para uma URL diferente."
            ),
        )
        save_col, remove_col = st.columns(2)
        with save_col:
            save = st.form_submit_button("Salvar alterações", use_container_width=True)
        with remove_col:
            remove = st.form_submit_button("Remover processo", use_container_width=True)
    if save:
        try:
            numero_normalizado = normalizar_numero_tcu(edit_number)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            if any(
                i != index and p["number"] == numero_normalizado for i, p in enumerate(st.session_state.tcu_processes)
            ):
                st.warning("Esse processo já está cadastrado.")
            else:
                st.session_state.tcu_processes[index] = {
                    **item,
                    "number": numero_normalizado,
                    "interessado": edit_interessado.strip(),
                    "responsavel": edit_responsavel.strip(),
                    "tipo": edit_tipo,
                    "conecta_url": edit_conecta_url.strip(),
                }
                st.success("Processo atualizado.")
                st.rerun()
    if remove:
        _documentos_do_removido("TCU", st.session_state.tcu_processes.pop(index))
        st.success("Processo removido.")
        st.rerun()


PLATAFORMAS = ["DJe", "DET", "SEI", "TCU"]

if "active_module" not in st.session_state:
    st.session_state.active_module = None


MONITORAMENTO_INFO = {
    "DJe": (
        "A consulta usa APIs públicas oficiais e não exige autenticação nem credencial. Na aba Processos, "
        "busca movimentações no DataJud (CNJ) e publicações no Diário de Justiça Eletrônico Nacional (DJEN) a "
        "partir do número CNJ do processo. Na aba CNPJ, a busca é feita **apenas no DJEN**, pela razão social "
        "do CNPJ monitorado — a API própria do DJe ainda não tem integração implementada."
    ),
    "DET": (
        "O Domicílio Eletrônico Trabalhista (DET) não tem API pública, então a consulta é por monitoramento "
        "assistido: acesso manual ao portal do DET, como já acontece com o SEI. A interface para cadastrar o "
        "acesso e registrar as movimentações ainda não foi implementada nesta versão."
    ),
    "SEI": (
        "A consulta abre o link de acesso externo cadastrado para o processo administrativo no portal do órgão "
        "emissor (Sistema Eletrônico de Informações). O histórico de movimentações é capturado manualmente a "
        "partir dessa consulta, já que cada órgão publica em seu próprio SEI."
    ),
    "TCU": (
        "Não exige credencial: a consulta usa a busca pública do TCU por número de processo. As movimentações "
        "são preenchidas automaticamente a partir dos e-mails do serviço \"Acompanhamento processual (Push)\" do "
        "próprio TCU, na conta Google conectada em Links e E-mails — o cadastro do processo no Push, porém, precisa "
        "ser feito uma vez pelo usuário no site do TCU, com login gov.br, apontando para esse mesmo e-mail."
    ),
}




if "firm_profile" not in st.session_state:
    st.session_state.firm_profile = {
        "usuario": "",
        "nome": "",
        "cnpj": "",
        "endereco": "",
        "area_atuacao": "",
        "telefone": "",
        "email": "",
        "logo": None,
    }


def _sou_admin() -> bool:
    return (st.session_state.get("_perfil") or {}).get("papel") == "admin"


def _salvar_perfil(dados: onboarding.DadosOnboarding, contato: dict, logo: Optional[str]) -> None:
    perfil = st.session_state.get("_perfil") or {}
    pacote = dados.para_salvar(pulado=False)
    st.session_state.firm_profile = {
        "usuario": pacote["nome_usuario"],
        "nome": pacote["nome_escritorio"],
        "cnpj": onboarding.formatar_cnpj(pacote["cnpj"] or ""),
        "area_atuacao": ", ".join(pacote["areas_atuacao"]) or st.session_state.firm_profile.get("area_atuacao", ""),
        "logo": logo,
        **contato,
    }
    aviso, icone = "Perfil atualizado.", ":material/check_circle:"
    if perfil.get("id"):
        try:
            if _sou_admin():
                db.atualizar_escritorio(perfil["escritorio_id"], pacote)
            db.atualizar_dados_pessoais(perfil["id"], pacote)
            st.session_state["_perfil"] = db.obter_perfil(perfil["id"]) or perfil
        except Exception:
            logger.exception("Falha ao salvar o perfil do escritório no banco")
            aviso = "O perfil foi atualizado aqui, mas não foi possível salvar tudo no banco agora."
            icone = ":material/cloud_off:"
    st.session_state["_aviso_perfil"] = (aviso, icone)  # mostrado depois do rerun, que apagaria o toast
    st.rerun()


@dialogo("Perfil do escritório", width="medium")
def _janela_perfil() -> None:
    telas_acesso.render_edicao_perfil(admin=_sou_admin(), salvar=_salvar_perfil)


def show_profile_dialog() -> None:
    telas_acesso.preparar_edicao_perfil(st.session_state.get("_perfil") or {}, st.session_state.firm_profile)
    _janela_perfil()


_EQUIPE_RESUMO = "_equipe_resumo"  # {"membros": n, "convites": n}, para a lista de primeiros passos


@dialogo("Equipe do escritório", width="large")
def show_equipe_dialog() -> None:
    perfil = st.session_state.get("_perfil") or {}
    admin = perfil.get("papel") == "admin"
    try:
        equipe = db.listar_equipe(perfil["escritorio_id"])
    except Exception:
        logger.exception("Falha ao carregar a equipe")
        st.error("Não foi possível carregar a equipe agora. Tente de novo em instantes.")
        return
    st.session_state[_EQUIPE_RESUMO] = {"membros": len(equipe["membros"]), "convites": len(equipe["convites"])}

    st.markdown('<div class="eyebrow">QUEM JÁ ESTÁ NO ESCRITÓRIO</div>', unsafe_allow_html=True)
    for membro in equipe["membros"]:
        with st.container(key=f"equipe_membro_{membro['id']}", horizontal=True, vertical_alignment="center"):
            nome_membro = membro["nome"] or membro["email"]
            detalhes = [membro["email"]] if membro["nome"] else []
            if membro.get("cargo") in onboarding.CARGOS:
                detalhes.append(onboarding.CARGOS[membro["cargo"]])
            selo = '<span class="equipe-selo">admin</span>' if membro["papel"] == "admin" else ""
            voce = " (você)" if membro["id"] == perfil.get("id") else ""
            st.markdown(
                f'<div class="equipe-linha"><b>{html.escape(nome_membro)}{voce}</b>{selo}'
                f'<div>{html.escape(" · ".join(detalhes))}</div></div>',
                unsafe_allow_html=True,
            )
            if admin and membro["id"] != perfil.get("id"):
                if st.button("Remover", key=f"equipe_remover_{membro['id']}", type="tertiary",
                             icon=":material/person_remove:"):
                    db.remover_membro(perfil["escritorio_id"], membro["id"])
                    st.rerun(scope="fragment")

    if equipe["convites"]:
        st.markdown('<div class="eyebrow" style="margin-top:1rem">CONVITES PENDENTES</div>', unsafe_allow_html=True)
        for convite in equipe["convites"]:
            with st.container(key=f"equipe_convite_{convite['id']}", horizontal=True, vertical_alignment="center"):
                st.markdown(
                    f'<div class="equipe-linha"><b>{html.escape(convite["email"])}</b>'
                    f'<div>Convidado em {convite["criado_em"]:%d/%m/%Y}</div></div>',
                    unsafe_allow_html=True,
                )
                if admin and st.button("Cancelar", key=f"equipe_cancelar_{convite['id']}", type="tertiary",
                                       icon=":material/close:"):
                    db.cancelar_convite(perfil["escritorio_id"], convite["id"])
                    st.rerun(scope="fragment")

    st.markdown('<div class="eyebrow" style="margin-top:1rem">CONVIDAR</div>', unsafe_allow_html=True)
    if not admin:
        st.caption("Só quem administra o escritório pode convidar pessoas.")
        return
    with st.form("equipe_convidar_form", border=False, clear_on_submit=True):
        texto = st.text_area("E-mails", placeholder="maria@escritorio.com.br, joao@gmail.com", height=80,
                             help="Separe por vírgula ou um por linha.")
        enviar = st.form_submit_button("Convidar", type="primary", icon=":material/person_add:")
    if enviar:
        validos, invalidos = onboarding.ler_emails(texto)
        if invalidos:
            st.warning("E-mail inválido: " + ", ".join(invalidos[:3]))
        elif not validos:
            st.warning("Informe pelo menos um e-mail.")
        elif len(validos) > onboarding.MAX_CONVITES:
            st.warning(f"Convide até {onboarding.MAX_CONVITES} pessoas por vez.")
        else:
            criados = db.convidar(perfil["escritorio_id"], validos, perfil["id"])
            st.session_state["_equipe_ultimo_convite"] = criados
            st.rerun(scope="fragment")
    criados = st.session_state.pop("_equipe_ultimo_convite", None)
    if criados is not None:
        if criados:
            st.success(f"{criados} convite(s) criado(s).")
        else:
            st.info("Essas pessoas já estavam convidadas ou já fazem parte do escritório.")
    st.caption("O gestorjus não manda e-mail: avise a pessoa. Mensagem pronta para copiar:")
    st.code(f"Oi! Te convidei para o escritório {st.session_state.firm_profile.get('nome') or ''} no gestorjus. "
            f"Entre em {telas_acesso.endereco_app()} com este e-mail para participar.", language=None, wrap_lines=True)


# ---------------------------------------------------------------------------
# Primeiros passos (Home): lista curta do que falta para o escritório tirar proveito do app.
# Some quando tudo estiver feito ou quando a pessoa ocultar (fica salvo por usuário).
# ---------------------------------------------------------------------------

def _resumo_equipe(perfil: dict) -> dict:
    if _EQUIPE_RESUMO not in st.session_state:
        try:
            equipe = db.listar_equipe(perfil["escritorio_id"])
            st.session_state[_EQUIPE_RESUMO] = {"membros": len(equipe["membros"]),
                                                "convites": len(equipe["convites"])}
        except Exception:
            logger.exception("Falha ao contar a equipe")
            return {"membros": 1, "convites": 0}
    return st.session_state[_EQUIPE_RESUMO]


def _primeiros_passos(perfil: dict) -> list[dict]:
    admin = perfil.get("papel") == "admin"
    sistemas = perfil.get("escritorio_sistemas") or []
    passos = []

    if admin:
        completo = bool(perfil.get("faixa_advogados") and perfil.get("escritorio_areas"))
        passos.append({"chave": "perfil", "titulo": "Completar o perfil do escritório",
                       "texto": "Porte, áreas de atuação, sistemas, tribunais e órgãos.", "feito": completo,
                       "acao": "perfil"})
    else:
        passos.append({"chave": "perfil", "titulo": "Completar o seu perfil",
                       "texto": "Informe o seu cargo no escritório.", "feito": bool(perfil.get("cargo")), "acao": "perfil"})

    # O conector destacado é o de um sistema que o escritório disse usar, se estiver ativo.
    cadastraveis = [c for c in ("SEI", "DJe", "TCU") if conector_ativo(c)]
    usados = [onboarding.CONECTOR_DO_SISTEMA[s] for s in sistemas if s in onboarding.CONECTOR_DO_SISTEMA]
    alvo = next((c for c in usados if c in cadastraveis), cadastraveis[0] if cadastraveis else None)
    if alvo:
        tem_processo = bool(st.session_state.get("sei_processes") or st.session_state.get("processes")
                            or st.session_state.get("tcu_processes"))
        passos.append({"chave": "processo", "titulo": f"Cadastrar o primeiro processo do {alvo}",
                       "texto": "O gestorjus passa a acompanhar as movimentações para você.",
                       "feito": tem_processo, "acao": f"{PROCESSOS_CNPJ} › Cadastro", "sistema": alvo})
    if conector_ativo("DJe"):
        passos.append({"chave": "cnpj", "titulo": "Monitorar um CNPJ no Diário (DJEN)",
                       "texto": "Publicações em nome do escritório ou de clientes.",
                       "feito": bool(st.session_state.get("monitored_cnpjs")), "acao": f"{PROCESSOS_CNPJ} › Cadastro",
                       "sistema": "DJe"})
    passos.append({"chave": "gmail", "titulo": "Ativar o envio automático de e-mails",
                   "texto": "Envie os pedidos de renovação de links direto pelo app.",
                   "feito": email_sender_ready(),
                   "acao": "Links e E-mails › E-mails padrão"})
    if admin:
        resumo = _resumo_equipe(perfil)
        passos.append({"chave": "equipe", "titulo": "Convidar um colega",
                       "texto": "Todos do escritório veem os mesmos processos e prazos.",
                       "feito": resumo["membros"] > 1 or resumo["convites"] > 0, "acao": "equipe"})

    return passos


def _executar_passo(passo: dict) -> None:
    if passo["acao"] == "perfil":
        show_profile_dialog()
    elif passo["acao"] == "equipe":
        st.session_state.pop(_EQUIPE_RESUMO, None)
        show_equipe_dialog()
    else:
        ir_para(passo["acao"])
        if passo.get("sistema"):
            st.session_state.cadastro_sistema = passo["sistema"]
        st.rerun()


def render_primeiros_passos(perfil: dict) -> None:
    passos = _primeiros_passos(perfil)
    feitos = sum(passo["feito"] for passo in passos)
    if feitos == len(passos):
        return
    if st.session_state.get("primeiros_passos_ocultos"):
        # Oculto: fica só um link discreto para trazer de volta (também dá em Configurações).
        with st.container(key="pp_reexibir"):
            if st.button(f"Mostrar primeiros passos ({feitos} de {len(passos)} concluídos)", key="pp_mostrar",
                         type="tertiary", icon=":material/visibility:"):
                st.session_state.primeiros_passos_ocultos = False
                st.rerun()
        return
    pendente_atual = next(passo["chave"] for passo in passos if not passo["feito"])
    with st.container(key="primeiros_passos"):
        with st.container(key="pp_topo", horizontal=True, vertical_alignment="center"):
            st.markdown(
                f'<div class="pp-cabecalho"><div class="eyebrow">PRIMEIROS PASSOS</div>'
                f'<div class="pp-contagem">{feitos} de {len(passos)} concluídos</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Ocultar", key="pp_ocultar", type="tertiary", icon=":material/visibility_off:"):
                st.session_state.primeiros_passos_ocultos = True
                st.rerun()
        st.markdown(
            f'<div class="pp-barra"><div style="width:{round(100 * feitos / len(passos))}%"></div></div>',
            unsafe_allow_html=True,
        )
        for indice, passo in enumerate(passos, start=1):
            classe = "feito" if passo["feito"] else ("atual" if passo["chave"] == pendente_atual else "")
            with st.container(key=f"pp_item_{passo['chave']}", horizontal=True, vertical_alignment="center"):
                marca = "✓" if passo["feito"] else str(indice)
                st.markdown(
                    f'<div class="pp-item {classe}"><span class="pp-bolinha">{marca}</span><div>'
                    f'<div class="pp-titulo">{html.escape(passo["titulo"])}</div>'
                    f'<div class="pp-texto">{html.escape(passo["texto"])}</div></div></div>',
                    unsafe_allow_html=True,
                )
                if not passo["feito"] and st.button(
                    "Fazer agora", key=f"pp_fazer_{passo['chave']}",
                    type="primary" if passo["chave"] == pendente_atual else "secondary",
                ):
                    _executar_passo(passo)


# ---------------------------------------------------------------------------
# Configurações
# ---------------------------------------------------------------------------

def _dados_exportacao() -> dict[str, tuple]:
    """Tudo o que o escritório cadastrou e consultou, pronto para virar planilha."""
    processos, movimentacoes = [], []

    def incluir(sistema: str, processo: dict, orgao: str, consulta, *fontes: list[dict]) -> None:
        processos.append((sistema, orgao, processo["number"], processo.get("interessado"), processo.get("responsavel"),
                          consulta, processo.get("link")))
        for movimento in (m for fonte in fontes for m in fonte):
            movimentacoes.append((sistema, orgao, processo["number"], movimento.get("Data"),
                                  movimento.get("Unidade") or movimento.get("Unidade/Órgão"), movimento.get("Descrição")))

    for p in st.session_state.sei_processes:
        incluir("SEI", p, p["org"], p.get("last_query"), movimentacoes_guardadas(p))
    for p in st.session_state.processes:
        incluir("DJe", p, resolve_orgao_label(p["number"]), st.session_state.query_timestamps.get(p["number"]),
                dje_datajud_rows(p["number"]), dje_djen_rows(p["number"]))
    for p in st.session_state.tcu_processes:
        incluir("TCU", p, "TCU", p.get("last_query"), movimentacoes_tcu_processo(p), movimentacoes_tcu_conecta(p))

    abas = {
        "Processos": (("Sistema", "Órgão", "Processo", "Interessado", "Responsável", "Última consulta", "Link"), processos),
        "Links": (("Identificador", "Órgão", "Processo", "Link", "Validade", "E-mails do órgão"), [
            (c.get("nome"), c["org"], c.get("processo"), c.get("link"), c.get("validade"), ", ".join(c.get("emails") or []))
            for c in st.session_state.credenciais
        ]),
        "Movimentações": (("Sistema", "Órgão", "Processo", "Data", "Unidade", "Descrição"), movimentacoes),
    }
    if st.session_state.monitored_cnpjs:
        abas["CNPJs"] = (("CNPJ", "Razão Social"), [(c["cnpj"], c.get("label")) for c in st.session_state.monitored_cnpjs])
    return abas


@dialogo("Excluir conta")
def confirmar_exclusao_conta() -> None:
    admin = _sou_admin()
    if admin:
        escritorio = st.session_state.firm_profile.get("nome") or "seu escritório"
        st.markdown(f"Você administra **{html.escape(escritorio)}**. A exclusão apaga a sua conta e o escritório inteiro: "
                    "processos, links, movimentações e e-mails padrão, para toda a equipe. Não dá para desfazer.")
    else:
        st.markdown("A exclusão apaga a sua conta. Os dados do escritório continuam com a equipe. Não dá para desfazer.")
    with st.form("excluir_conta_form", border=False):
        palavra = st.text_input("Digite EXCLUIR para confirmar")
        confirmar = st.form_submit_button("Excluir escritório e conta" if admin else "Excluir minha conta",
                                          type="primary", use_container_width=True)
    if not confirmar:
        return
    if palavra.strip().upper() != "EXCLUIR":
        st.warning("Digite EXCLUIR para confirmar.")
        return
    try:
        db.excluir_conta(st.session_state["_perfil"]["id"], excluir_escritorio=admin)
    except Exception:
        logger.exception("Falha ao excluir a conta")
        st.error("Não foi possível excluir agora. Nada foi apagado. Tente de novo em instantes.")
        return
    gmail_oauth.revogar(st.session_state.email_sender_config.get("oauth_account"))
    st.session_state.clear()
    st.rerun()


def _config_conta() -> None:
    email = st.session_state["_usuario"]["email"]
    st.markdown('<div class="eyebrow">TROCAR A SENHA</div>', unsafe_allow_html=True)
    with st.form("trocar_senha_form", border=False, clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password", autocomplete="current-password")
        nova = st.text_input("Nova senha", type="password", autocomplete="new-password", help=autenticacao.DESCRICAO_SENHA)
        repetida = st.text_input("Repita a nova senha", type="password", autocomplete="new-password")
        trocar = st.form_submit_button("Trocar senha", type="primary")
    if trocar:
        if not (atual and nova):
            st.warning("Informe a senha atual e a nova.")
        elif nova != repetida:
            st.warning("As duas senhas novas estão diferentes.")
        else:
            try:
                autenticacao.trocar_senha(email, atual, nova)
                st.success("Senha trocada.")
            except autenticacao.ErroAutenticacao as exc:
                st.error(str(exc))
    st.caption("Entra com o Google e não tem senha? Saia e use \"Esqueci minha senha\" na tela de login para criar uma.")

    st.markdown('<div class="eyebrow">DOCUMENTOS</div>', unsafe_allow_html=True)
    with st.container(horizontal=True):
        endereco = telas_acesso.endereco_app().rstrip("/")
        st.link_button("Termos de uso", f"{endereco}/?pagina=termos")
        st.link_button("Política de privacidade", f"{endereco}/?pagina=privacidade")

    st.markdown('<div class="eyebrow">EXCLUIR CONTA</div>', unsafe_allow_html=True)
    st.caption("Apaga a sua conta e o escritório, com todos os dados." if _sou_admin()
               else "Apaga a sua conta. Só quem administra pode excluir o escritório.")
    if st.button("Excluir escritório e conta" if _sou_admin() else "Excluir minha conta", key="excluir_conta"):
        confirmar_exclusao_conta()


def _config_escritorio() -> None:
    st.markdown('<div class="eyebrow">DADOS E EQUIPE</div>', unsafe_allow_html=True)
    with st.container(horizontal=True):
        if st.button("Editar perfil do escritório", key="config_perfil"):
            show_profile_dialog()
        if st.button("Equipe do escritório", key="config_equipe"):
            show_equipe_dialog()

    st.markdown('<div class="eyebrow">EXPORTAR DADOS</div>', unsafe_allow_html=True)
    st.caption("Uma planilha com os processos, os links e as movimentações do escritório.")
    st.download_button("Baixar planilha", functools.partial(exportacao.planilha, _dados_exportacao()),
                       file_name=f"gestorjus-{date.today():%Y-%m-%d}.xlsx", on_click="ignore", key="exportar_dados",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _config_dias(rotulo: str, chave: str) -> None:
    st.session_state[chave] = int(st.number_input(rotulo, min_value=1, max_value=90, value=st.session_state[chave], step=1,
                                                  key=f"{chave}_input"))


def _config_alertas() -> None:
    st.markdown('<div class="eyebrow">LINKS DE ACESSO</div>', unsafe_allow_html=True)
    antes = st.session_state.alerta_vencimento_dias
    _config_dias("Avisar quantos dias antes de um link vencer?", "alerta_vencimento_dias")
    if st.session_state.alerta_vencimento_dias != antes:
        st.rerun()  # o sino foi desenhado antes, com o prazo antigo
    st.markdown('<div class="eyebrow">PROCESSOS SEM CONSULTA</div>', unsafe_allow_html=True)
    _config_dias("Depois de quantos dias sem consulta o processo fica vermelho no Painel Geral?", "prazo_sem_consulta_dias")


def _config_aparencia() -> None:
    st.markdown('<div class="eyebrow">PALETA DE CORES</div>', unsafe_allow_html=True)
    for nome, cores in COLOR_PALETTES.items():
        amostras = "".join(f'<i style="background:{cores[cor]}"></i>' for cor in ("surface", "ink", "teal", "teal-dark", "yellow"))
        em_uso = st.session_state.color_palette == nome
        with st.container(key=f"config_paleta_{nome}", horizontal=True, vertical_alignment="center"):
            st.markdown(f'<div class="paleta">{amostras}<span>{nome}</span></div>', unsafe_allow_html=True)
            if st.button("Em uso" if em_uso else "Usar", key=f"apply_palette_{nome}", disabled=em_uso):
                st.session_state.color_palette = nome
                st.rerun()

    st.markdown('<div class="eyebrow">HOME</div>', unsafe_allow_html=True)
    st.session_state.primeiros_passos_ocultos = not st.toggle(
        "Mostrar os primeiros passos na Home", value=not st.session_state.get("primeiros_passos_ocultos"),
        key="pp_mostrar_config", help="A lista some sozinha quando todos os passos estiverem feitos.")


# ---------------------------------------------------------------------------
# Caixa de entrada (caixa_entrada.py): a extensão do SEI e, no futuro, as consultas automáticas deixam nela as
# movimentações, e o app as importa sozinho, a cada 10 s, no processo de mesmo número (conectores.py).
# ---------------------------------------------------------------------------

_LOTE_A_ABRIR = "_lote_a_abrir"  # refs dos processos de um aviso de vários, para a janela com a lista deles
_POPUPS = "_popups_captura"  # os avisos do que chegou na caixa de entrada, clicáveis, no alto à direita
_BUSCA = "_busca_da_caixa"  # a conferência da caixa que corre à parte, enquanto a página é desenhada
_BUSCA_EM = "_busca_da_caixa_em"  # quando a última conferência começou
POPUP_SEGUNDOS = 60  # quando o aviso sai da lista; na tela ele some antes, pelo CSS (.st-key-popups)


def _plural_andamentos(n: int) -> str:
    return f"{n} andamento{'s' if n != 1 else ''} novo{'s' if n != 1 else ''}"


def _conferir_caixa() -> Optional[list[dict]]:
    """O que há na caixa de entrada. Nunca segura um clique: só o fragment, que roda sozinho de tempos em tempos,
    espera o banco. Na execução do app inteiro, a conferência (se já passou da hora, porque cada clique recomeça
    a contagem do fragment) corre à parte, e o resultado entra na execução seguinte."""
    def consulta() -> tuple:
        st.session_state[_BUSCA_EM] = time.time()
        return (st.session_state["_perfil"]["escritorio_id"], [c.sistema for c in _conectores_ativos()],
                st.session_state.setdefault("_capturas_desde", datetime.now(timezone.utc)),
                set(st.session_state.get("_capturas_vistas") or ()))

    if _so_o_fragment():
        st.session_state.pop(_BUSCA, None)
        return caixa_entrada.buscar(*consulta())
    busca = st.session_state.get(_BUSCA)
    if busca is not None and busca.done():
        del st.session_state[_BUSCA]
        return busca.result()
    if busca is None and time.time() - st.session_state.get(_BUSCA_EM, 0) >= caixa_entrada.INTERVALO_SEGUNDOS:
        st.session_state[_BUSCA] = caixa_entrada.buscar_a_parte(*consulta())
    return None


def _importar_capturas() -> list[dict]:
    """Importa o que chegou na caixa de entrada, de todos os sistemas ativos, e devolve os avisos, já agrupados
    (caixa_entrada.agrupar_avisos). Uma captura com cadastro rápido cria o processo, se ele ainda não estiver no
    painel. As outras de um processo não cadastrado ficam esperando: entram sozinhas quando ele for cadastrado
    (ou são descartadas em Configurações › Extensão do SEI)."""
    escritorio_id = st.session_state["_perfil"]["escritorio_id"]
    try:
        capturas = _conferir_caixa()
    except Exception:
        logger.warning("Não foi possível ler a caixa de entrada.", exc_info=True)
        return []
    if capturas is None:  # sem conferência nova nesta execução: o que esperava continua esperando
        return []
    vistas = st.session_state.setdefault("_capturas_vistas", set())
    avisadas = st.session_state.setdefault("_capturas_avisadas", set())
    avisos, importadas, esperando = [], [], []
    for captura in capturas:
        if captura["id"] in vistas:
            continue
        conector = conectores.CONECTORES[captura["sistema"]]
        aviso = {"sistema": conector.sistema, "lote": captura["lote"], "automatica": captura["origem"] == "api",
                 "ref": None, "novos": 0}
        cadastrados = st.session_state[conector.lista]
        processos = caixa_entrada.processos_do_numero(cadastrados, captura["processo"])
        cadastrado_agora = None
        if not processos and conector.cadastrar and (cadastrado_agora := conector.cadastrar(captura)):
            # Cadastro rápido pela extensão: o processo entra no painel (e o órgão, se for novo) antes dos andamentos.
            cadastrados.append(cadastrado_agora)
            if conector.lista_orgaos and cadastrado_agora["org"] not in st.session_state[conector.lista_orgaos]:
                st.session_state[conector.lista_orgaos].append(cadastrado_agora["org"])
            processos = [cadastrado_agora]
        if not processos:
            esperando.append({chave: captura[chave]
                              for chave in ("id", "sistema", "processo", "orgao", "total", "recebida_em")})
            if captura["id"] not in avisadas:
                avisadas.add(captura["id"])
                avisos.append({**aviso, "texto":
                               f"Chegaram andamentos do processo {captura['processo'] or 'sem número'}, que não está "
                               "cadastrado. Cadastre o processo e eles entram sozinhos."})
            continue
        movimentos = conector.ler(captura)
        novos, link_guardado = 0, False
        for processo in processos:
            # Um link já cadastrado em Links e E-mails para o processo também conta: não é coberto pelo da página.
            if conector.completar and not (find_credencial_for_processo(processo["number"]) or {}).get("link"):
                link_guardado = conector.completar(processo, captura) or link_guardado
            antes = movimentacoes_guardadas(processo)
            novos = max(novos, caixa_entrada.aplicar(processo, movimentos, captura["recebida_em"]))
            novidades.registrar_consulta(processo, conector.fonte, antes, quando=processo["last_query"])
        vistas.add(captura["id"])
        if captura["importada_em"] is None:
            importadas.append(captura["id"])
        numero = processos[0]["number"]
        if cadastrado_agora:
            por = (cadastrado_agora.get("cadastro_extensao") or {}).get("por")
            texto = (f"Processo {numero} cadastrado pela extensão do {conector.sistema}" + (f" por {por}" if por else "")
                     + (f", com {novos} andamento{'s' if novos != 1 else ''}." if novos else "."))
        else:
            texto = ((f"{_plural_andamentos(novos).capitalize()} do {conector.sistema} no processo {numero}." if novos
                      else f"Andamentos do processo {numero} conferidos: nada novo.")
                     + (" O link de acesso foi guardado." if link_guardado else ""))
        avisos.append({**aviso, "ref": ref_do_item(conector.sistema, processos[0]), "novos": novos, "texto": texto})
    st.session_state["_capturas_esperando"] = esperando
    if importadas:
        # O processo vai para o banco antes de a captura sair da caixa: se a gravação falhar, ela continua lá.
        _salvar_estado()
        if st.session_state.get("_aviso_salvamento"):
            return caixa_entrada.agrupar_avisos(avisos)
        try:
            caixa_entrada.marcar_importadas(escritorio_id, importadas)
        except Exception:
            logger.warning("Não foi possível marcar as capturas como importadas.", exc_info=True)
    return caixa_entrada.agrupar_avisos(avisos)


def _conectores_ativos() -> list[conectores.Conector]:
    return [conector for conector in conectores.CONECTORES.values() if conector_ativo(conector.sistema)]


def _abrir_popup(ref: Optional[str], refs: list[str]) -> None:
    """Do pop-up para a tabela do processo; de um aviso de vários, para a lista deles; sem processo, para o
    Cadastro."""
    if refs:
        # A janela abre na execução completa: presa a este fragment, fecharia na próxima conferência da caixa.
        st.session_state[_LOTE_A_ABRIR] = refs
    elif desc := achar_item(ref):
        _abrir_atualizacao(desc)
    else:
        ir_para(f"{PROCESSOS_CNPJ} › Cadastro")


def _fechar_popup(popup_id: str) -> None:
    st.session_state[_POPUPS] = [p for p in st.session_state.get(_POPUPS) or () if p["id"] != popup_id]


def _render_popups() -> None:
    """Os avisos do que acabou de chegar. O st.toast não aceita clique, por isso são desenhados aqui."""
    agora = time.time()
    popups = [p for p in st.session_state.get(_POPUPS) or () if agora - p["em"] < POPUP_SEGUNDOS]
    st.session_state[_POPUPS] = popups
    if not popups:
        return
    with st.container(key="popups"):
        for popup in popups[-4:]:
            with st.container(key=f"popup_item_{popup['id']}"):
                st.html(f'<div class="popup-aviso" role="status"><p>{html.escape(popup["texto"])}</p>'
                        f'<span>{"Ver processos" if popup["refs"] else "Abrir processo" if popup["ref"] else "Abrir cadastro"}</span></div>')
                if st.button(popup["texto"], key=f"popup_abrir_{popup['id']}", on_click=_abrir_popup,
                             args=(popup["ref"], popup["refs"])):
                    # Só sai da lista aqui: tirado no callback, o botão não seria desenhado nem o app recarregado.
                    _fechar_popup(popup["id"])
                    st.session_state[_BALAO_ABERTO] = False
                    st.rerun()
                st.button(":material/close:", key=f"popup_fechar_{popup['id']}", on_click=_fechar_popup,
                          args=(popup["id"],))


@st.fragment(run_every=caixa_entrada.INTERVALO_SEGUNDOS)
@_com_salvamento
def _receber_capturas() -> None:
    """Confere a caixa de entrada e mostra os avisos. Com algo importado, recarrega o app para as
    tabelas mostrarem os andamentos novos, menos com uma janela aberta, que fecharia."""
    importados_antes = len(st.session_state.get("_capturas_vistas") or ())
    avisos = _importar_capturas()
    chegou = len(st.session_state.get("_capturas_vistas") or ()) > importados_antes
    if avisos:
        st.session_state[_POPUPS] = [*(st.session_state.get(_POPUPS) or ()),
                                     *({**aviso, "id": uuid.uuid4().hex[:8], "em": time.time()} for aviso in avisos)]
    if chegou and not st.session_state.get("_dialogo_aberto"):
        st.rerun(scope="app")
    _render_popups()


@functools.lru_cache(maxsize=1)
def _componente_codigo_extensao():
    pasta = Path(__file__).parent / "assets"
    return st.components.v2.component(
        "gestorjus_codigo_extensao",
        html='<div class="codigo-extensao"><div class="linha"><span class="codigo"></span>'
             '<div class="relogio"><span class="tempo" role="timer"></span><div class="barra"><span></span></div></div>'
             '<button class="copiar" type="button"></button></div><p class="aviso" aria-live="polite"></p></div>',
        css=(pasta / "codigo_extensao.css").read_text(encoding="utf-8"),
        js=(pasta / "codigo_extensao.js").read_text(encoding="utf-8"),
    )


def _config_extensao_sei() -> None:
    st.markdown('<div class="eyebrow">ENVIAR DO SEI COM UM CLIQUE</div>', unsafe_allow_html=True)
    st.caption("Com a extensão do gestorjus no Chrome, você abre o processo no SEI, clica em **Enviar ao gestorjus** "
               f"e os andamentos entram aqui sozinhos, em até {caixa_entrada.INTERVALO_SEGUNDOS} segundos. É o jeito "
               "mais fácil de manter os processos do SEI em dia.")
    escritorio_id = st.session_state["_perfil"]["escritorio_id"]
    try:
        conexoes = capturas_sei.listar_conexoes(escritorio_id)
    except Exception:
        logger.warning("Não foi possível listar as conexões da extensão.", exc_info=True)
        status("Não foi possível ler as conexões da extensão agora. Tente de novo em instantes.", "warn")
        return

    st.markdown("**1. Instale a extensão no Chrome**")
    loja = ler_config("EXTENSAO_SEI_URL")
    if loja:
        # A extensão é "não listada" na loja: não aparece na busca, só abre por este link.
        st.caption("A extensão não aparece na busca da Chrome Web Store: instale por este botão.")
        st.link_button(":material/extension: Abrir na Chrome Web Store", loja)
    else:
        st.caption("A extensão ainda não está na Chrome Web Store. Peça o arquivo ao administrador do gestorjus.")

    st.markdown("**2. Conecte a extensão ao escritório**")
    gerado = st.session_state.get("_codigo_extensao")
    codigo = gerado.get("codigo") if isinstance(gerado, dict) else None
    if codigo:
        st.caption("Clique no ícone do gestorjus no Chrome, em **Conectar ao gestorjus**, e digite o código abaixo. "
                   f"Ele vale por {capturas_sei.CODIGO_SEGUNDOS} segundos e uma vez só; se vencer, gere outro.")
        # Os segundos que restam, pelo relógio do servidor; a contagem segue no navegador.
        restante = capturas_sei.CODIGO_SEGUNDOS - (time.monotonic() - gerado["gerado_em"])
        _componente_codigo_extensao()(
            data={"codigo": codigo, "restante": round(restante, 1), "total": capturas_sei.CODIGO_SEGUNDOS},
            key="extensao_codigo",
        )
    else:
        st.caption("Gere um código e digite na extensão. Cada pessoa da equipe conecta a sua.")
    if st.button(":material/key: Gerar código de conexão" if not codigo else ":material/refresh: Gerar outro código",
                 key="extensao_gerar_codigo", type="secondary" if codigo else "primary"):
        # A hora é marcada antes de gravar: o banco conta os 60 s a partir da gravação, então o contador
        # da tela zera um pouco antes do código vencer de fato, nunca depois.
        gerado_em = time.monotonic()
        st.session_state["_codigo_extensao"] = {
            "codigo": capturas_sei.criar_codigo(escritorio_id, st.session_state["_perfil"].get("id")),
            "gerado_em": gerado_em,
        }
        st.rerun()

    if conexoes:
        st.markdown('<div class="eyebrow">EXTENSÕES CONECTADAS</div>', unsafe_allow_html=True)
        for conexao in conexoes:
            usado = (f"último envio em {_hora_local(conexao['usado_em']):%d/%m/%Y %H:%M}" if conexao["usado_em"]
                     else "nenhum envio ainda")
            with st.container(key=f"extensao_conexao_{conexao['id']}", horizontal=True, vertical_alignment="center"):
                st.markdown(f"Conectada em {_hora_local(conexao['criado_em']):%d/%m/%Y} "
                            f"por {html.escape(conexao['criado_por_nome'] or 'alguém da equipe')} · {usado}")
                if st.button("Desconectar", key=f"extensao_revogar_{conexao['id']}",
                             help="A extensão com este código para de enviar. Para voltar, gere um código novo."):
                    capturas_sei.revogar_conexao(escritorio_id, conexao["id"])
                    st.session_state.pop("_codigo_extensao", None)
                    st.toast("Extensão desconectada.", icon=":material/link_off:")
                    st.rerun()

    esperando = [c for c in st.session_state.get("_capturas_esperando") or [] if c["sistema"] == "SEI"]
    if esperando:
        st.markdown('<div class="eyebrow">ESPERANDO O PROCESSO SER CADASTRADO</div>', unsafe_allow_html=True)
        st.caption("Andamentos enviados de processos que não estão cadastrados. Cadastre o processo e eles entram "
                   "sozinhos; ou descarte.")
        for captura in esperando:
            with st.container(key=f"extensao_esperando_{captura['id']}", horizontal=True, vertical_alignment="center"):
                st.markdown(f"**{html.escape(captura['processo'] or 'Sem número')}** · "
                            f"{html.escape(captura['orgao'] or 'órgão não informado')} · {captura['total']} andamentos · "
                            f"{_hora_local(captura['recebida_em']):%d/%m/%Y %H:%M}")
                if st.button(":material/delete:", key=f"extensao_descartar_{captura['id']}", help="Descartar"):
                    caixa_entrada.descartar(escritorio_id, captura["id"])
                    st.session_state["_capturas_esperando"] = [
                        c for c in st.session_state["_capturas_esperando"] if c["id"] != captura["id"]]
                    st.rerun()


def _hora_local(momento: datetime) -> datetime:
    return momento.astimezone() if momento.tzinfo else momento


def render_configuracoes() -> None:
    secoes = {"Conta": _config_conta, "Escritório": _config_escritorio, "Alertas": _config_alertas,
              "Aparência": _config_aparencia}
    if conector_ativo("SEI"):
        secoes["Extensão do SEI"] = _config_extensao_sei
    for aba, secao in zip(st.tabs(list(secoes)), secoes.values()):
        with aba, st.container(width=560):
            secao()


# ---------------------------------------------------------------------------
# Ajuda: tutoriais animados (tutoriais.py) e guia das ferramentas (textos em ajuda.py).
# ---------------------------------------------------------------------------

def render_tutoriais() -> None:
    destino = tutoriais.render(CONECTORES_ATIVOS)
    if destino:
        ir_para(destino)
        st.rerun()


def render_documentacao() -> None:
    janelas = {"perfil": show_profile_dialog, "equipe": show_equipe_dialog}
    for ferramenta in ajuda.FERRAMENTAS:
        with st.expander(f"**{ferramenta.nome}** · {ferramenta.resumo}", icon=ferramenta.icone):
            st.markdown("\n".join(
                f"- **{recurso.titulo}:** {recurso.como}" for recurso in ferramenta.recursos
                if recurso.conector is None or conector_ativo(recurso.conector)
            ))
            rotulo = ferramenta.nome if ferramenta.abrir in janelas else ferramenta.abrir
            if st.button(f"Abrir {rotulo}", key=f"ajuda_ir_{ferramenta.nome}"):
                if ferramenta.abrir in janelas:
                    janelas[ferramenta.abrir]()
                else:
                    ir_para(ferramenta.abrir)
                    st.rerun()


# ---------------------------------------------------------------------------
# Acesso: login, cadastro do escritório (1º acesso) e carregamento do estado salvo.
# Nada do app aparece antes disso; os dados de exemplo inicializados acima são
# substituídos pelos dados salvos do escritório (ou por valores vazios, numa conta nova).
# ---------------------------------------------------------------------------

def _padroes_estado(perfil: dict, usuario: dict) -> dict[str, Callable]:
    extras = st.session_state.get(telas_acesso.EXTRAS_PRIMEIRO_ACESSO) or {}

    def _cnpjs_iniciais() -> list[dict]:
        cnpj = perfil.get("escritorio_cnpj")
        if not (extras.get("monitorar_cnpj") and cnpj):
            return []
        return [{"cnpj": cnpj, "label": perfil.get("escritorio_nome") or "Escritório", "interessado": ""}]

    return {
        "sei_processes": list,
        "sei_orgaos": list,
        "credenciais": list,
        "processes": list,
        "monitored_cnpjs": _cnpjs_iniciais,
        "djen_results": dict,
        "datajud_results": dict,
        "query_timestamps": dict,
        "djen_cnpj_results": dict,
        "cnpj_query_timestamps": dict,
        "tcu_processes": list,
        "tcu_push_processed_ids": set,
        "firm_profile": lambda: {
            "usuario": perfil.get("nome") or usuario.get("nome") or "",
            "nome": perfil.get("escritorio_nome") or "",
            "cnpj": onboarding.formatar_cnpj(perfil.get("escritorio_cnpj") or ""),
            "endereco": "",
            "area_atuacao": ", ".join(perfil.get("escritorio_areas") or []),
            "telefone": "",
            "email": usuario["email"],
            "logo": extras.get("logo"),
        },
        "email_template": lambda: None,
        "modelos_link": lambda: modelos_email.iniciais("modelos_link", st.session_state.email_template),
        "modelos_movimentacao": lambda: modelos_email.iniciais("modelos_movimentacao"),
        "alerta_vencimento_dias": lambda: 10,
        "prazo_sem_consulta_dias": lambda: 5,
        "email_sender_config": lambda: {"oauth_account": None},
        "color_palette": lambda: PALETA_PADRAO,
        "primeiros_passos_ocultos": lambda: False,
    }


def _logo_acesso() -> str:
    # O símbolo da logo em chumbo, o mesmo do site.
    return identidade.simbolo_uri()


def sair_da_conta() -> None:
    _salvar_estado()
    st.session_state.clear()
    st.rerun()


_processar_retorno_gmail()  # aba que voltou do Google ao conectar o Gmail (sem login)

_usuario_logado = st.session_state.get("_usuario")
if _usuario_logado is None:
    telas_acesso.render_pagina_acesso(_logo_acesso())
    st.stop()

_perfil_logado = st.session_state.get("_perfil") or {}
if not _perfil_logado.get("escritorio_id"):
    telas_acesso.render_cadastro_escritorio(_logo_acesso(), djen_ativo=conector_ativo("DJe"))
    st.stop()

if st.session_state.get("_estado_carregado") != _perfil_logado["escritorio_id"]:
    try:
        _chaves_ilegiveis = persistencia.carregar_sessao(
            st.session_state,
            _perfil_logado["escritorio_id"],
            _perfil_logado["id"],
            _padroes_estado(_perfil_logado, _usuario_logado),
        )
    except Exception:
        st.error("Não foi possível carregar os dados do seu escritório agora. Recarregue a página em instantes.")
        st.stop()
    st.session_state["_estado_carregado"] = _perfil_logado["escritorio_id"]
    st.session_state["_capturas_desde"] = datetime.now(timezone.utc)
    for _chave_captura in ("_capturas_vistas", "_capturas_avisadas", "_capturas_esperando", "_codigo_extensao", _POPUPS,
                           _BUSCA, _BUSCA_EM):
        st.session_state.pop(_chave_captura, None)
    st.session_state.pop(telas_acesso.EXTRAS_PRIMEIRO_ACESSO, None)
    st.session_state.pop("process_number", None)
    if _chaves_ilegiveis:
        st.toast("Alguns dados salvos não puderam ser lidos e foram mantidos sem alteração no banco.",
                 icon=":material/warning:")
    if st.session_state.color_palette not in COLOR_PALETTES:  # paleta salva que deixou de existir
        st.session_state.color_palette = PALETA_PADRAO
    if COLOR_PALETTES.get(st.session_state.color_palette) is not _active_palette:
        st.rerun()  # a paleta salva é diferente da aplicada no topo desta execução

if "_aviso_perfil" in st.session_state:
    _texto_aviso, _icone_aviso = st.session_state.pop("_aviso_perfil")
    st.toast(_texto_aviso, icon=_icone_aviso)
_boas_vindas = st.session_state.pop("_boas_vindas", None)
if _boas_vindas == "concluido":
    st.toast("Tudo pronto! O seu escritório foi criado.", icon=":material/celebration:")
elif _boas_vindas == "convite":
    st.toast(f"Você entrou no escritório {_perfil_logado.get('escritorio_nome') or ''}.", icon=":material/group:")
elif _boas_vindas == "pulado":
    st.toast("Escritório criado. Complete o perfil quando quiser em Home › Editar perfil do escritório.",
             icon=":material/check_circle:")


def _tcu_paste_import_widget(proc: dict) -> None:
    with st.expander(
        "Colar histórico do Conecta TCU",
        expanded=not proc.get("movements_conecta"),
    ):
        st.caption(
            "Na aba HISTÓRICO do Conecta TCU, selecione e copie as linhas do processo e cole abaixo. "
            "Formato esperado por linha: \"DD/MM/AAAA HH:MM:SS - descrição\"."
        )
        tcu_conecta_texto = st.text_area(
            "Colar histórico",
            height=150,
            key=f"painel_tcu_conecta_paste_{proc['number']}",
            label_visibility="collapsed",
        )
        if st.button("Importar", key=f"painel_tcu_conecta_import_{proc['number']}"):
            tcu_conecta_novos = importar_historico_conecta_tcu(proc, tcu_conecta_texto)
            if tcu_conecta_novos:
                st.success(f"{tcu_conecta_novos} movimentação(ões) nova(s) importada(s).")
            else:
                st.warning("Nenhuma movimentação nova reconhecida nesse texto.")

def abrir_movimentacoes_item(kind: str, item: dict, fonte: Optional[str] = None) -> None:
    """Abre a janela "Movimentações" de um processo (DJe, SEI, TCU) ou CNPJ, na fonte pedida."""
    st.session_state.pop(_NOVAS_NESTA_JANELA, None)
    if kind == "DJe":
        show_movimentacoes_dialog(
            f"{item['label']} · {item['number']}",
            ultima_atualizacao=st.session_state.query_timestamps.get(item["number"]),
            consultar_action=lambda numero=item["number"]: consultar_dje_processo(numero),
            refresh=lambda numero=item["number"]: {
                "sources": {
                    "Movimentações (DataJud)": dje_datajud_rows(numero),
                    "Diário (DJEN)": dje_djen_rows(numero),
                },
                "ultima_atualizacao": st.session_state.query_timestamps.get(numero),
            },
            sources={
                "Movimentações (DataJud)": dje_datajud_rows(item["number"]),
                "Diário (DJEN)": dje_djen_rows(item["number"]),
            },
            default_source=fonte or "Movimentações (DataJud)",
            notice=lambda numero=item["number"]: _render_dje_dialog_notices(numero),
            ajuda=MONITORAMENTO_INFO["DJe"],
            consultar_rotulo=CONSULTAR_EM["DJe"],
            novidades_item=item,
        )
    elif kind == "TCU":
        _tcu_conectado_painel = gmail_pode_ler_caixa()
        show_movimentacoes_dialog(
            f"TCU · {item['number']}",
            ultima_atualizacao=item.get("last_query"),
            consultar_link=item.get("conecta_url") or tcu_conecta_url(item["number"]),
            consultar_proc=item,
            refresh=lambda proc=item: {
                "sources": {
                    "Push": movimentacoes_tcu_processo(proc),
                    "Conecta TCU": movimentacoes_tcu_conecta(proc),
                },
                "ultima_atualizacao": proc.get("last_query"),
            },
            sources={
                "Push": movimentacoes_tcu_processo(item),
                "Conecta TCU": movimentacoes_tcu_conecta(item),
            },
            default_source=fonte or "Push",
            source_widgets={"Conecta TCU": lambda proc=item: _tcu_paste_import_widget(proc)},
            sincronizar_action=sincronizar_tcu_push,
            sincronizar_disabled=not _tcu_conectado_painel,
            sincronizar_help=(
                "Lê a caixa do Gmail conectado em busca de e-mails de push do TCU."
                if _tcu_conectado_painel else TCU_SEM_LEITURA_MSG
            ),
            busca_publica_url=tcu_pesquisa_publica_url(item["number"]),
            ajuda=MONITORAMENTO_INFO["TCU"],
            consultar_rotulo=CONSULTAR_EM["TCU"],
            novidades_item=item,
        )
    elif kind == "CNPJ":
        show_movimentacoes_dialog(
            item["label"],
            ultima_atualizacao=st.session_state.cnpj_query_timestamps.get(item["cnpj"]),
            consultar_action=lambda cnpj_item=item: consultar_dje_cnpj(cnpj_item),
            ajuda=MONITORAMENTO_INFO["DJe"],
            consultar_rotulo=CONSULTAR_EM["CNPJ"],
            novidades_item=item,
            refresh=lambda cnpj_item=item: {
                "sources": {
                    "Movimentações (DJe)": [],
                    "Diário (DJEN)": movimentacoes_cnpj(cnpj_item["cnpj"]),
                },
                "ultima_atualizacao": st.session_state.cnpj_query_timestamps.get(cnpj_item["cnpj"]),
            },
            sources={
                "Movimentações (DJe)": [],
                "Diário (DJEN)": movimentacoes_cnpj(item["cnpj"]),
            },
            default_source="Diário (DJEN)",
            unavailable_sources={"Movimentações (DJe)": DJE_CNPJ_NOT_IMPLEMENTED_MSG},
            notice=_djen_notice_for(st.session_state.djen_cnpj_results.get(item["cnpj"])),
        )
    else:
        abrir_movimentacoes_sei(item)


# ---------------------------------------------------------------------------
# Processos e CNPJ: o Cadastro e os Itens monitorados, com a página de cada item.
# ---------------------------------------------------------------------------

PROCESSOS_CNPJ = "Processos e CNPJ"
PC_SECOES = ("Itens monitorados", "Cadastro")
LISTA_DO_ITEM = {"DJe": "processes", "CNPJ": "monitored_cnpjs", "SEI": "sei_processes", "TCU": "tcu_processes"}
ITENS_POR_VEZ = 25


def ir_para(destino: str) -> None:
    """Abre uma tela pelo nome do menu. "Processos e CNPJ › Cadastro" abre também a parte de cima."""
    modulo, _, secao = destino.partition(" › ")
    st.session_state.active_module = None if modulo == "Home" else modulo
    if secao:
        st.session_state["pc_secao" if modulo == PROCESSOS_CNPJ else "le_secao"] = secao
    if modulo == PROCESSOS_CNPJ:
        _fechar_item()


def _fechar_item() -> None:
    st.session_state.pop("pc_item", None)
    st.session_state.pop("pc_item_origem", None)


def _trocar_secao(estado: str, nome: str) -> None:
    st.session_state[estado] = nome
    if estado == "pc_secao":
        _fechar_item()  # o menu sempre volta para a lista


def menu_de_secoes(estado: str, secoes: tuple[str, ...]) -> str:
    """O menu do topo das páginas com partes (Links e E-mails, Processos e CNPJ): os nomes em texto grande,
    lado a lado, a parte aberta preenchida."""
    if st.session_state.get(estado) not in secoes:
        st.session_state[estado] = secoes[0]
    secao = st.session_state[estado]
    with st.container(key=f"menu_secoes_{estado}"):
        for i, (coluna, nome) in enumerate(zip(st.columns(len(secoes), gap="small"), secoes)):
            with coluna:
                st.button(nome, key=f"{estado}_menu_{i}", type="primary" if nome == secao else "tertiary",
                          use_container_width=True, on_click=_trocar_secao, args=(estado, nome))
    return secao


def ref_do_item(kind: str, item: dict) -> str:
    """Como o app reconhece um item entre as telas e os documentos guardados com ele. A identificação nasce
    na primeira vez que o item aparece e fica nele: trocar o número na edição não solta os documentos."""
    return f"{kind}:{item.setdefault('id', uuid.uuid4().hex[:12])}"


def _chave(ref: str) -> str:
    """Um pedaço de chave de widget (e de classe CSS) sem os dois-pontos."""
    return ref.replace(":", "_")


def _dados_datajud(numero: str) -> dict:
    return (st.session_state.datajud_results.get(numero) or {}).get("source") or {}


def descrever_item(kind: str, item: dict) -> dict:
    """Um processo (DJe, SEI, TCU) ou CNPJ do jeito que a lista, a página do item e o extrato usam."""
    if kind == "CNPJ":
        fontes = {"Diário (DJEN)": movimentacoes_cnpj(item["cnpj"])}
        titulo, nome, tipo = format_cnpj_br(item["cnpj"]), item.get("label") or "", None
    elif kind == "DJe":
        fontes = {"Movimentações (DataJud)": dje_datajud_rows(item["number"]), "Diário (DJEN)": dje_djen_rows(item["number"])}
        titulo, nome = item["number"], item.get("label") or ""
        tipo = (_dados_datajud(item["number"]).get("classe") or {}).get("nome") or item.get("tipo")
    elif kind == "SEI":
        fontes = {"SEI": movimentacoes_guardadas(item)}
        titulo, nome, tipo = item["number"], item.get("interessado") or "", item.get("tipo")
    else:
        fontes = {"Push": movimentacoes_tcu_processo(item), "Conecta TCU": movimentacoes_tcu_conecta(item)}
        titulo, nome, tipo = item["number"], item.get("interessado") or "", item.get("tipo")
    return {
        "ref": ref_do_item(kind, item), "kind": kind, "item": item,
        "sistema": "DJe" if kind == "CNPJ" else kind,
        "tipo_item": "CNPJ" if kind == "CNPJ" else "Processo",
        "titulo": titulo,
        "nome": nome,  # a razão social do CNPJ; o interessado do processo
        "interessado": (item.get("interessado") if kind == "CNPJ" else nome) or "não informado",
        "orgao": orgao_do_processo(kind, item),
        "responsavel": responsavel_de(item),
        "tipo_processo": tipo,
        "fontes": fontes,
        "ultima_consulta": ultima_consulta_de(kind, item),
        "metricas": monitorados.metricas(fontes),
    }


def _grupos_monitorados() -> list[tuple[str, list[dict]]]:
    grupos = []
    if conector_ativo("DJe"):
        grupos += [("DJe", st.session_state.processes), ("CNPJ", st.session_state.monitored_cnpjs)]
    if conector_ativo("SEI"):
        grupos.append(("SEI", st.session_state.sei_processes))
    if conector_ativo("TCU"):
        grupos.append(("TCU", st.session_state.tcu_processes))
    return grupos


def itens_monitorados() -> list[dict]:
    return [descrever_item(kind, item) for kind, itens in _grupos_monitorados() for item in itens]


ULTIMAS_ATUALIZACOES = 10  # itens na lista de cima das notificações


def ultimas_atualizacoes(limite: Optional[int] = ULTIMAS_ATUALIZACOES) -> list[dict]:
    """Os processos e CNPJs consultados ou atualizados por último, o mais recente primeiro. Sem limite, todos."""
    consultados = [(ultima_consulta_de(kind, item), kind, item)
                   for kind, itens in _grupos_monitorados() for item in itens]
    consultados = sorted((c for c in consultados if isinstance(c[0], datetime)), key=lambda c: c[0], reverse=True)
    return [descrever_item(kind, item) for _, kind, item in consultados[:limite]]


def achar_item(ref: Optional[str]) -> Optional[dict]:
    return next((descrever_item(kind, item) for kind, itens in _grupos_monitorados() for item in itens
                 if ref_do_item(kind, item) == ref), None) if ref else None


def rotulo_do_item(desc: dict) -> str:
    """"SEI · 00400-1/2026 · Federação X", nas listas de escolha."""
    partes = ["CNPJ" if desc["kind"] == "CNPJ" else desc["sistema"], desc["titulo"], desc["nome"]]
    return " · ".join(parte for parte in partes if parte)


def cabecalho_do_item(desc: dict) -> str:
    """"SEI · Secretaria de Justiça · Licitação": sistema, órgão (quando não é o próprio sistema) e tipo."""
    partes = ["CNPJ" if desc["kind"] == "CNPJ" else desc["sistema"], desc["orgao"], desc["tipo_processo"]]
    vistas: list[str] = []
    for parte in partes:
        if parte and parte not in vistas:
            vistas.append(parte)
    return " · ".join(vistas)


def novas_por_ver(desc: dict) -> Optional[int]:
    """Quantas movimentações novas ninguém viu ainda, somando as fontes. None se nunca se soube (novidades.py)."""
    contagens = [novidades.por_ver(desc["item"], fonte, linhas) for fonte, linhas in desc["fontes"].items()]
    conhecidas = [n for n in contagens if n is not None]
    return sum(conhecidas) if conhecidas else None


_PENDENCIA = "_painel_pendencia"  # a pendência do resumo que está filtrando o Painel Geral: "novidade" ou "sem_consulta"


def _tem_novidade_por_ver(item: dict) -> bool:
    """Se vale a pena contar as novas do item: sem foto de antes, ou já vistas, não há o que contar."""
    return any(not foto.get("vista") for foto in (item.get(novidades.CHAVE) or {}).values())


def _filtrar_por_pendencia(pendencia: str, refs: set[str]) -> None:
    """Liga ou desliga o filtro de uma pendência. Ao ligar, tira os outros, que poderiam esconder algum item."""
    if st.session_state.get(_PENDENCIA) == pendencia:
        st.session_state.pop(_PENDENCIA)
        return
    st.session_state[_PENDENCIA] = pendencia
    for tabela in ("proc", "cnpj"):
        st.session_state.pop(f"painel_{tabela}_filters", None)
        st.session_state[f"painel_{tabela}_search"] = ""
    _mostrar_aba_do_painel("CNPJ" if all(ref.startswith("CNPJ:") for ref in refs) else "Processos")


def _mostrar_aba_do_painel(aba: str) -> None:
    # Chave nova a cada vez: as abas são redesenhadas já na pedida. Sem on_change, trocar de aba não recarrega.
    st.session_state["_painel_aba"] = (aba, st.session_state.get("_painel_aba", ("", 0))[1] + 1)


def _abrir_links_a_vencer() -> None:
    st.session_state["cred_filters"] = {"status": ["Vencido", "Em vencimento"]}
    ir_para(f"Links e E-mails › {LE_SECOES[0]}")


def render_resumo_do_painel() -> Optional[set[str]]:
    """O topo do Painel Geral: o que chegou e ninguém viu, e o que precisa ser feito. Devolve os refs dos itens
    da pendência escolhida, para filtrar as tabelas, ou None se nenhuma está escolhida."""
    prazo = st.session_state.prazo_sem_consulta_dias
    novas, novidade, sem_consulta = 0, set(), set()
    for kind, itens in _grupos_monitorados():
        for item in itens:
            ref, momento = ref_do_item(kind, item), ultima_consulta_de(kind, item)
            if _tem_novidade_por_ver(item) and (n := novas_por_ver(descrever_item(kind, item))):
                novas += n
                novidade.add(ref)
            if momento is None or dias_desde(momento) > prazo:
                sem_consulta.add(ref)
    links = collect_link_alerts()
    sei = {item["number"]: ref_do_item("SEI", item) for item in st.session_state.sei_processes}
    dos_links = {sei.get(alerta["item"].get("processo")) or f"link:{alerta['index']}" for alerta in links}
    cnpjs = sum(ref.startswith("CNPJ:") for ref in novidade)
    if any(itens for _, itens in _grupos_monitorados()):
        data, situacao = monitorados.resumo_do_dia(novas, len(novidade) - cnpjs, cnpjs,
                                                   len(novidade | sem_consulta | dos_links))
    else:
        data, situacao = "", "Cadastre um processo para acompanhar aqui as novidades e o que precisa ser feito."
    st.markdown(
        '<div class="hero hero-resumo"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        '<h1>Painel Geral</h1>'
        f'<div class="lede"><b>{data}</b> {situacao}</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    pendencias = {"novidade": novidade, "sem_consulta": sem_consulta}
    if not pendencias.get(st.session_state.get(_PENDENCIA)):
        st.session_state.pop(_PENDENCIA, None)  # a última foi resolvida: volta a mostrar todos
    escolhida = st.session_state.get(_PENDENCIA)
    dias = f"{prazo} dia{'s' if prazo != 1 else ''}"
    with st.container(key="painel_resumo", horizontal=True, gap="small"):
        for pendencia, texto, ajuda_do_botao in (
            ("novidade", f"{len(novidade)} com novidade para ver",
             "Movimentações novas que ninguém do escritório abriu ainda"),
            ("sem_consulta", f"{len(sem_consulta)} sem consulta há mais de {dias}",
             "Inclui os que nunca foram consultados. O prazo está em Configurações › Alertas"),
        ):
            refs, ligada = pendencias[pendencia], pendencia == escolhida
            if refs:
                st.button(f":material/close: {texto}" if ligada else texto, key=f"painel_resumo_{pendencia}",
                          type="primary" if ligada else "secondary", on_click=_filtrar_por_pendencia,
                          args=(pendencia, refs), help="Mostrar todos de novo" if ligada else ajuda_do_botao)
        if links:
            st.button(f"{len(links)} link{'s' if len(links) != 1 else ''} vencido{'s' if len(links) != 1 else ''} "
                      "ou a vencer", key="painel_resumo_links", on_click=_abrir_links_a_vencer,
                      help="Abre os links de acesso, para pedir a renovação")
    return pendencias.get(escolhida)


def _consultado(momento: Optional[datetime]) -> str:
    """ "consultado hoje às 14:32", "consultado ontem às 09:10" ou "consultado em 05/12/2026 às 16:20"."""
    if not momento:
        return "nunca consultado"
    rotulo = ultima_consulta_label(momento)
    return f"consultado {rotulo.lower()}" if dias_desde(momento) <= 1 else f"consultado em {rotulo}"


def _quando(momento: Optional[datetime]) -> str:
    return f"{momento:%d/%m/%Y} às {momento:%H:%M}" if momento else "nunca consultado"


def _curto(texto: Optional[str], tamanho: int = 80) -> str:
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= tamanho else texto[:tamanho - 1].rstrip() + "…"


def detalhes_automaticos(desc: dict) -> dict:
    """Os detalhes do processo que vêm sozinhos (detalhes_processo.automaticos)."""
    m, item = desc["metricas"], desc["item"]
    return detalhes_processo.automaticos(
        item, numero=desc["titulo"], datajud=_dados_datajud(item["number"]) if desc["kind"] == "DJe" else None,
        ultima_data=m["ultima_data"], ultima_descricao=m["ultima_descricao"], total=m["total"])


def campos_do_item(desc: dict) -> list[tuple[str, str]]:
    """Os dados do item, na janela de dados e no extrato. Num processo, primeiro os detalhes que o escritório
    acompanha (detalhes_processo.CAMPOS), depois os do cadastro."""
    item = desc["item"]
    if desc["kind"] == "CNPJ":
        return [("CNPJ", desc["titulo"]), ("Razão social", desc["nome"] or "não informada"),
                ("Interessado", desc["interessado"]), ("Responsável", desc["responsavel"]),
                ("Fonte", "Diário de Justiça Eletrônico Nacional (DJEN)")]
    campos = detalhes_processo.linhas(item, detalhes_automaticos(desc))
    campos += [("Sistema", desc["sistema"]), ("Órgão", desc["orgao"] or "—"), ("Interessado", desc["interessado"]),
               ("Responsável", desc["responsavel"])]
    if desc["kind"] == "SEI":
        campos += [("Forma de acesso", forma_de_acesso(item) or "—"), ("Link de acesso", sei_link_status(item)[0])]
    if desc["kind"] == "DJe" and (fonte := _dados_datajud(item["number"])):
        campos.append(("Grau", fonte.get("grau") or "não informado"))
    return campos


def resumo_do_item(desc: dict) -> list[tuple[str, str]]:
    """Os números da checagem, no extrato."""
    m = desc["metricas"]
    novas = novas_por_ver(desc)
    ultima = (f"{m['ultima_data']:%d/%m/%Y} · {m['ultima_descricao'] or 'sem descrição'}" if m["ultima_data"]
              else "nenhuma registrada")
    resumo = [("Movimentações registradas", str(m["total"])), ("Nos últimos 30 dias", str(m["ultimos_30"])),
              ("Última movimentação", ultima), ("Última consulta", _quando(desc["ultima_consulta"]))]
    if novas is not None:
        resumo.append(("Novas na última consulta", str(novas)))
    if m["media_dias_entre"] is not None:
        resumo.append(("Intervalo médio entre movimentações", f"{m['media_dias_entre']} dia(s)"))
    return resumo


def nome_de_quem_usa() -> str:
    return (_perfil_logado.get("nome") or st.session_state.firm_profile.get("usuario")
            or (_usuario_logado or {}).get("email") or "")


def gerador_de_extrato(desc: dict) -> Callable[[], bytes]:
    """O PDF é feito no clique do botão, com a hora do clique. Tudo o mais já vai pronto: o Streamlit chama
    o gerador fora da execução da tela, onde não dá para ler o estado do app."""
    dados = {
        "titulo": f"{desc['tipo_item']} {desc['titulo']}",
        "escritorio": st.session_state.firm_profile.get("nome") or "",
        "emitido_por": nome_de_quem_usa(),
        "campos": campos_do_item(desc),
        "resumo": resumo_do_item(desc),
        "fontes": desc["fontes"],
    }
    return lambda: extrato_pdf.gerar(**dados, emitido_em=datetime.now())


def _registrar_extrato(ref: str) -> None:
    """Guarda no item quem baixou o extrato e quando (os 20 últimos)."""
    desc = achar_item(ref)
    if desc:
        codigo = extrato_pdf.codigo_conferencia(f"{desc['tipo_item']} {desc['titulo']}", desc["fontes"])
        extratos = desc["item"].setdefault("extratos", [])
        extratos.insert(0, {"em": datetime.now(), "por": nome_de_quem_usa(), "codigo": codigo})
        del extratos[20:]


def _aviso_por_email(desc: dict, chave: str) -> None:
    """Escolhe o e-mail padrão de movimentações, confere o texto e envia o aviso."""
    item = desc["item"]
    modelo = escolher_modelo("modelos_movimentacao", item, st.session_state[LISTA_DO_ITEM[desc["kind"]]],
                             f"aviso_modelo_{chave}")
    if modelo is None:
        return
    processo = desc["titulo"] + (f" ({desc['nome']})" if desc["kind"] == "CNPJ" and desc["nome"] else "")
    campos = monitorados.campos_aviso({
        "processo": processo, "orgao": desc["orgao"] or "Diário (DJEN)",
        "interessado": item.get("interessado") or (desc["nome"] if desc["kind"] != "CNPJ" else ""),
        "responsavel": item.get("responsavel") or "",
    }, monitorados.unicas(desc["fontes"]))
    assunto, corpo_padrao = modelos_email.preencher(modelo, {**_assinatura(), **campos})
    para = st.text_input("Para", value=st.session_state.firm_profile.get("email") or "", key=f"aviso_para_{chave}",
                         help="Começa com o seu e-mail. Para mais de um, separe por vírgula.")
    # A chave muda com o texto pronto, para os campos acompanharem o e-mail escolhido e as movimentações.
    versao = zlib.crc32(f"{assunto}{corpo_padrao}".encode("utf-8"))
    assunto = st.text_input("Assunto", value=assunto, key=f"aviso_assunto_{chave}_{versao}")
    corpo = st.text_area("Mensagem", value=corpo_padrao, height=240, key=f"aviso_corpo_{chave}_{versao}")
    destinatarios, invalidos = onboarding.ler_emails(para)
    if invalidos or not destinatarios:
        st.caption("Informe um e-mail válido para enviar.")
    elif not email_sender_ready():
        with st.container(key=f"solicitar_send_options_{chave}"):
            _botoes_envio_manual(destinatarios, assunto, corpo, chave)
    elif st.button("Enviar e-mail", key=f"aviso_enviar_{chave}", type="primary"):
        ok, mensagem = enviar_email(destinatarios, assunto, corpo)
        if ok:
            st.success("E-mail enviado.")
        else:
            st.error(f"Falha ao enviar: {mensagem}")


@dialogo("Informar por e-mail", width="large")
def show_informar_dialog(ref: str) -> None:
    ajuda_da_janela(SEI_AJUDA["informar"])
    desc = achar_item(ref)
    if desc is None:
        status("Este item não está mais cadastrado.", "warn")
        return
    st.markdown(f'<div class="eyebrow">{html.escape(rotulo_do_item(desc))}</div>', unsafe_allow_html=True)
    _aviso_por_email(desc, _chave(ref))


def _editar_item(desc: dict) -> None:
    lista = st.session_state[LISTA_DO_ITEM[desc["kind"]]]
    indice = next((i for i, item in enumerate(lista) if item is desc["item"]), None)
    if indice is None:
        return
    {"DJe": show_edit_process_dialog, "CNPJ": show_edit_cnpj_dialog, "SEI": show_edit_sei_process_dialog,
     "TCU": show_edit_tcu_process_dialog}[desc["kind"]](indice)


def _abrir_item(ref: str, origem: Optional[str] = None) -> None:
    """Abre a página do item. A origem é a tela para onde o botão de voltar leva (Painel Geral); sem ela,
    volta para a lista de itens monitorados."""
    st.session_state.pc_item = ref
    st.session_state.pc_item_origem = origem
    st.session_state.pop(f"_documentos_{ref}", None)  # relê os documentos (alguém da equipe pode ter anexado)


def abrir_do_painel(tabela: str, coluna: str, itens: list[tuple[str, dict]]) -> Callable[[], None]:
    """O clique numa célula da tabela do Painel Geral: na coluna do número, abre a página do item em
    Processos e CNPJ. As outras células só escolhem a linha, para atualizar as movimentações."""
    def ao_clicar() -> None:
        celulas = ((st.session_state.get(tabela) or {}).get("selection") or {}).get("cells") or []
        if not celulas:
            return
        linha, nome = celulas[0][0], celulas[0][1]
        if nome != coluna or not 0 <= linha < len(itens):
            return
        st.session_state.active_module = PROCESSOS_CNPJ
        st.session_state.pc_secao = PC_SECOES[0]
        _abrir_item(ref_do_item(*itens[linha]), origem="Painel Geral")
    return ao_clicar


def _voltar_do_item() -> None:
    if st.session_state.get("pc_item_origem") == "Painel Geral":
        st.session_state.active_module = "Painel Geral"
    _fechar_item()


def _linha_do_item(posicao: int, desc: dict) -> None:
    """Um card da lista de itens monitorados. O card inteiro abre o item: um botão invisível o cobre (CSS)."""
    m = desc["metricas"]
    novas = novas_por_ver(desc)
    responsavel = desc["responsavel"]
    resp = (f'<span class="item-resp" style="{_cor_responsavel(responsavel)}">Responsável: {html.escape(responsavel)}</span>'
            if responsavel != "não informado" else '<span class="item-resp">Sem responsável</span>')
    ultima = (f"{m['ultima_data']:%d/%m/%Y} · {_curto(m['ultima_descricao'], 90)}" if m["ultima_data"]
              else "Nenhuma movimentação registrada")
    contagem = f"{m['total']} movimentaç{'ão' if m['total'] == 1 else 'ões'} · {_consultado(desc['ultima_consulta'])}"
    selo = f'<span class="item-novas">{novas} nova{"s" if novas > 1 else ""}</span>' if novas else ""
    with st.container(key=f"pc_linha_{posicao}"):
        st.html(
            '<div class="item-card">'
            '<div class="item-card-esq">'
            f'<div class="item-linha-cabeca">{html.escape(cabecalho_do_item(desc))}</div>'
            f'<div class="item-linha-titulo">{html.escape(desc["titulo"])}</div>'
            f'<div class="item-linha-sub item-linha-nome">{html.escape(desc["nome"] or desc["interessado"])}</div>'
            f'<div class="item-linha-resp">{resp}</div>'
            '</div>'
            '<div class="item-card-dir">'
            '<div class="item-linha-rotulo">Última movimentação</div>'
            f'<div class="item-linha-mov">{html.escape(ultima)}</div>'
            f'<div class="item-linha-sub">{html.escape(contagem)}{selo}</div>'
            '</div>'
            '<div class="item-card-seta" aria-hidden="true">›</div>'
            '</div>'
        )
        st.button(f"Abrir {desc['tipo_item'].lower()} {desc['titulo']}", key=f"pc_abrir_{_chave(desc['ref'])}",
                  on_click=_abrir_item, args=(desc["ref"],))


def render_lista_de_itens() -> None:
    itens = itens_monitorados()
    if not itens:
        status("Nenhum processo ou CNPJ cadastrado ainda. Abra Cadastro, no menu acima, para começar.", "warn")
        return

    busca_col, _ = st.columns([3, 2])
    with busca_col:
        st.markdown('<div class="eyebrow">Buscar item:</div>', unsafe_allow_html=True)
        termo = st.text_input("Buscar item", placeholder="Buscar por número, CNPJ, interessado, órgão ou tipo",
                              key="pc_busca", label_visibility="collapsed").strip().lower()
    barra = st.container(key="pc_itens_toolbar")

    valores = {
        "itens": lambda d: d["tipo_item"], "sistemas": lambda d: d["sistema"], "orgaos": lambda d: d["orgao"],
        "responsaveis": lambda d: d["responsavel"], "ultima": lambda d: d["ultima_consulta"],
    }
    campos: list[CampoDeFiltro] = [
        ("itens", "Item", opcoes_de(itens, valores["itens"]), True),
        ("sistemas", "Sistema", opcoes_de(itens, valores["sistemas"]), True),
        ("orgaos", "Órgão", opcoes_de(itens, valores["orgaos"]), True),
        ("responsaveis", "Responsável", opcoes_de(itens, valores["responsaveis"]), True),
        ULTIMA_ATUALIZACAO,
    ]
    filtrados = monitorados.filtrar(itens, st.session_state.get("pc_itens_filters"), valores)
    if termo:
        filtrados = [d for d in filtrados if termo in " ".join(
            [d["titulo"], d["item"].get("cnpj", ""), d["nome"], d["interessado"], d["orgao"], d["sistema"],
             d["tipo_processo"] or "", d["item"].get("descricao") or ""]).lower()]
    # Quem se mexeu por último vem primeiro.
    filtrados.sort(key=lambda d: d["metricas"]["ultima_data"] or date.min, reverse=True)

    with barra:
        botao_de_filtro("toolbar_filter_pc_itens", show_filtrar_itens_dialog, "pc_itens_filters", campos)

    if not filtrados:
        status("Nenhum item encontrado para os filtros selecionados.")
    limite = st.session_state.get("pc_itens_limite", ITENS_POR_VEZ)
    for posicao, desc in enumerate(filtrados[:limite]):
        _linha_do_item(posicao, desc)
    legenda_de_filtros("pc_itens_filters", campos, len(filtrados), len(itens))
    if len(filtrados) > limite:
        st.button(f"Mostrar mais ({len(filtrados) - limite} restantes)", key="pc_mostrar_mais", type="tertiary",
                  on_click=st.session_state.__setitem__, args=("pc_itens_limite", limite + ITENS_POR_VEZ))


def titulo_padrao(desc: dict) -> str:
    """"Processo 0000…" ou "CNPJ 00.000…, Razão Social"."""
    if desc["kind"] == "CNPJ":
        return f"CNPJ {desc['titulo']}" + (f", {desc['nome']}" if desc["nome"] else "")
    return f"Processo {desc['titulo']}"


@functools.lru_cache(maxsize=1)
def _componente_cabecalho():
    pasta = Path(__file__).parent / "assets"
    return st.components.v2.component(
        "gestorjus_cabecalho_item",
        html='<div class="cabeca"><div class="titulo"></div><div class="descricao"></div><div class="dica"></div></div>',
        css=(pasta / "cabecalho_item.css").read_text(encoding="utf-8"),
        js=(pasta / "cabecalho_item.js").read_text(encoding="utf-8"),
    )


def cabecalho_editavel(desc: dict) -> None:
    """O título e a descrição do item: aparecem sendo escritos quando o item abre e se editam com um clique
    (assets/cabecalho_item.js). O que a pessoa escreve fica no próprio item."""
    item, padrao = desc["item"], titulo_padrao(desc)
    editada = item.get("descricao_editada") or {}
    dica = (f"Descrição editada em {_quando(editada['em'])}" + (f" por {editada['por']}" if editada.get("por") else "")
            if editada.get("em") else "Clique no título ou na descrição para editar.")
    resultado = _componente_cabecalho()(
        data={
            "ref": desc["ref"],
            "titulo": item.get("titulo_pagina") or padrao,
            "descricao": item.get("descricao") or "",
            "vazio_titulo": padrao,
            "vazio_descricao": "Clique para descrever este " + ("CNPJ" if desc["kind"] == "CNPJ" else "processo")
                               + ": do que se trata, o que está em jogo, os próximos passos.",
            "dica": dica,
        },
        key=f"cabecalho_{_chave(desc['ref'])}",
        on_salvo_change=lambda: None,
    )
    salvo = getattr(resultado, "salvo", None)
    if not salvo:
        return
    texto = (salvo.get("texto") or "").strip()
    if salvo.get("campo") == "titulo":
        item["titulo_pagina"] = "" if texto == padrao else texto  # vazio volta ao título de sempre
    elif salvo.get("campo") == "descricao":
        item["descricao"] = texto
        item["descricao_editada"] = {"em": datetime.now(), "por": nome_de_quem_usa()}
    st.rerun()


def _metricas_do_item(desc: dict) -> None:
    m = desc["metricas"]
    novas = novas_por_ver(desc)
    consulta = desc["ultima_consulta"]
    if consulta and novas is not None:
        dica_consulta = f"às {consulta:%H:%M} · " + (f"{novas} nova{'s' if novas > 1 else ''}" if novas else "nada novo")
    else:
        dica_consulta = f"às {consulta:%H:%M}" if consulta else "nunca consultado"
    cartoes = (
        ("MOVIMENTAÇÕES REGISTRADAS", str(m["total"]),
         " · ".join(f"{fonte}: {len(linhas)}" for fonte, linhas in desc["fontes"].items())),
        ("NOS ÚLTIMOS 30 DIAS", str(m["ultimos_30"]), "movimentações"),
        ("ÚLTIMA MOVIMENTAÇÃO", f"{m['ultima_data']:%d/%m/%Y}" if m["ultima_data"] else "—",
         _curto(m["ultima_descricao"], 60) if m["ultima_data"] else "nenhuma registrada"),
        ("ÚLTIMA CONSULTA", f"{consulta:%d/%m/%Y}" if consulta else "—", dica_consulta),
    )
    with st.container(key="item_metricas"):
        for coluna, (rotulo, valor, dica) in zip(st.columns(4), cartoes):
            with coluna:
                card(rotulo, html.escape(valor), html.escape(dica), green=rotulo == "ÚLTIMA CONSULTA" and bool(novas))
    ritmo = []
    if m["media_dias_entre"] is not None:
        ritmo.append(f"Em média, {m['media_dias_entre']} dia(s) entre uma movimentação e outra")
    if m["dias_sem_movimentacao"] is not None:
        ritmo.append(f"{m['dias_sem_movimentacao']} dia(s) desde a última movimentação")
    if ritmo:
        st.caption(". ".join(ritmo) + ".")


_EDITANDO_DETALHES = "_editando_detalhes"  # o ref do processo com o formulário de detalhes aberto
_REABRIR_DADOS = "_reabrir_dados"  # depois de salvar, a janela de dados volta aberta com os valores novos
_ROTULOS_LARGOS = {detalhes_processo.ROTULOS[chave] for chave in detalhes_processo.TEXTOS_LONGOS}


def _lista_de_dados(campos: list[tuple[str, str]]) -> str:
    return '<dl class="item-dados">' + "".join(
        f'<div class="{"largo" if nome in _ROTULOS_LARGOS else ""}"><dt>{html.escape(nome)}</dt>'
        f"<dd>{html.escape(str(valor))}</dd></div>" for nome, valor in campos
    ) + "</dl>"


def _formulario_detalhes(desc: dict) -> None:
    """Os detalhes do processo para editar. Nenhum campo é obrigatório; em branco, vale o valor automático,
    que aparece apagado dentro do campo."""
    item, ref = desc["item"], desc["ref"]
    escritos, auto = item.get("detalhes") or {}, detalhes_automaticos(desc)
    rotulos = detalhes_processo.ROTULOS

    def dica(chave: str, exemplo: str = "") -> str:
        valor = auto.get(chave)
        return f"Automático: {detalhes_processo.exibir(valor)}" if valor else exemplo

    with st.form(f"detalhes_form_{_chave(ref)}", border=False):
        novos: dict = {}
        esquerda, direita = st.columns(2)
        with esquerda:
            novos["cliente"] = st.text_input(rotulos["cliente"], value=escritos.get("cliente", ""))
            novos["vara"] = st.text_input(rotulos["vara"], value=escritos.get("vara", ""),
                                          placeholder=dica("vara", "Ex.: 3ª Vara Cível de Brasília"))
            novos["classe"] = st.text_input(rotulos["classe"], value=escritos.get("classe", ""),
                                            placeholder=dica("classe", "Ex.: Procedimento comum cível"))
            novos["distribuicao"] = st.date_input(
                rotulos["distribuicao"], value=escritos.get("distribuicao"), format="DD/MM/YYYY",
                min_value=date(1900, 1, 1), max_value=date.today() + timedelta(days=365),
                help=(f"Em branco, vale a data do DataJud: {detalhes_processo.exibir(auto['distribuicao'])}."
                      if auto.get("distribuicao") else None))
        with direita:
            novos["parte_contraria"] = st.text_input(rotulos["parte_contraria"],
                                                     value=escritos.get("parte_contraria", ""))
            novos["materia"] = st.text_input(rotulos["materia"], value=escritos.get("materia", ""),
                                             placeholder=dica("materia", "Ex.: Direito administrativo"))
            novos["valor_causa"] = st.text_input(rotulos["valor_causa"], value=escritos.get("valor_causa", ""),
                                                 placeholder="R$ 0,00")
            st.text_input(rotulos["processo"], value=desc["titulo"], disabled=True,
                          help="O número se edita no lápis, na página do processo.")
        novos["andamentos"] = st.text_area(
            rotulos["andamentos"], value=escritos.get("andamentos", ""), height=90,
            placeholder=dica("andamentos", "Em que pé o processo está."))
        novos["observacoes"] = st.text_area(rotulos["observacoes"], value=escritos.get("observacoes", ""), height=90)
        resumo = st.text_area(rotulos["resumo"], value=item.get("descricao") or "", height=110,
                              help="É a descrição que aparece abaixo do título do processo.")
        salvar_col, cancelar_col, _ = st.columns([1, 1, 2])
        salvar = salvar_col.form_submit_button("Salvar", type="primary", use_container_width=True)
        cancelar = cancelar_col.form_submit_button("Cancelar", use_container_width=True)
    if cancelar:
        st.session_state.pop(_EDITANDO_DETALHES, None)
        st.rerun(scope="fragment")
    if salvar:
        item["detalhes"] = detalhes_processo.limpar(novos)
        item["detalhes_editados"] = {"em": datetime.now(), "por": nome_de_quem_usa()}
        if resumo.strip() != (item.get("descricao") or "").strip():
            item["descricao"] = resumo.strip()
            item["descricao_editada"] = {"em": datetime.now(), "por": nome_de_quem_usa()}
        st.session_state.pop(_EDITANDO_DETALHES, None)
        st.session_state[_REABRIR_DADOS] = ref  # a página atrás também muda (o resumo é a descrição)
        st.toast("Dados do processo salvos.", icon=":material/check:")
        st.rerun()


@dialogo("Dados e estatísticas", width="large")
def show_dados_item_dialog(ref: str) -> None:
    desc = achar_item(ref)
    if desc is None:
        status("Este item não está mais cadastrado.", "warn")
        return
    st.markdown(f'<div class="eyebrow">{html.escape(rotulo_do_item(desc))}</div>', unsafe_allow_html=True)
    _metricas_do_item(desc)
    if desc["kind"] == "CNPJ":
        st.markdown('<div class="eyebrow item-secao">Dados do CNPJ</div>', unsafe_allow_html=True)
        st.html(_lista_de_dados(campos_do_item(desc)))
    else:
        editando = st.session_state.get(_EDITANDO_DETALHES) == ref
        with st.container(key="dados_cabeca", horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown('<div class="eyebrow item-secao">Dados do processo</div>', unsafe_allow_html=True,
                        width="content")
            st.space("stretch")
            if not editando:
                st.button("Editar", key="pc_editar_detalhes", icon=":material/edit:", type="tertiary",
                          help="Cliente, parte contrária, vara, valor da causa e os outros detalhes (todos opcionais)",
                          on_click=st.session_state.__setitem__, args=(_EDITANDO_DETALHES, ref))
        if editando:
            _formulario_detalhes(desc)
        else:
            st.html(_lista_de_dados(campos_do_item(desc)))
            if editados := desc["item"].get("detalhes_editados"):
                st.caption(f"Dados editados em {_quando(editados['em'])}"
                           + (f" por {editados['por']}" if editados.get("por") else ""))
    if extratos := desc["item"].get("extratos"):
        ultimo = extratos[0]
        st.caption(f"Último extrato baixado em {_quando(ultimo['em'])}"
                   + (f" por {ultimo['por']}" if ultimo.get("por") else "") + f" · código {ultimo['codigo']}")


# --------------------------------------------------------------------------- fontes do item

def _documentos_do_removido(kind: str, item: dict) -> None:
    """Quando o item sai do cadastro, as fontes dele saem junto (só tem fonte quem já tem id)."""
    if not item.get("id"):
        return
    ref = f"{kind}:{item['id']}"
    if st.session_state.get("pc_item") == ref:
        st.session_state.pop("pc_item", None)
    try:
        documentos.excluir_do_item(_perfil_logado["escritorio_id"], ref)
    except Exception:
        logger.exception("Falha ao excluir as fontes de %s", ref)
    st.session_state.pop(f"_documentos_{ref}", None)


def _documentos_em_cache(ref: str) -> Optional[list[dict]]:
    """As fontes do item, lidas do banco uma vez por abertura do item. None se o banco não respondeu."""
    chave = f"_documentos_{ref}"
    if chave not in st.session_state:
        try:
            st.session_state[chave] = documentos.listar(_perfil_logado["escritorio_id"], ref)
        except Exception:
            logger.exception("Falha ao listar as fontes de %s", ref)
            return None
    return st.session_state[chave]


def _guardar_arquivos(ref: str, arquivos: list, categoria: str, observacao: str) -> tuple[int, list[str]]:
    guardados, avisos = 0, []
    for arquivo in arquivos:
        conteudo = arquivo.getvalue()
        if erro := documentos.validar(arquivo.name, len(conteudo), conteudo):
            avisos.append(erro)
            continue
        try:
            novo = documentos.guardar(
                _perfil_logado["escritorio_id"], ref, nome=arquivo.name, tipo_mime=arquivo.type or "",
                conteudo=conteudo, categoria=categoria, observacao=observacao, usuario_id=_perfil_logado["id"],
            )
        except Exception:
            logger.exception("Falha ao guardar a fonte %s de %s", arquivo.name, ref)
            avisos.append(f"{arquivo.name}: não foi possível guardar agora. Tente de novo em instantes.")
            continue
        if novo:
            guardados += 1
        else:
            avisos.append(f"{arquivo.name}: este arquivo já está nas fontes deste item.")
    return guardados, avisos


def _plural_fontes(n: int) -> str:
    return f"{n} fonte{'s' if n > 1 else ''} adicionada{'s' if n > 1 else ''}."


@dialogo("Adicionar fonte", width="large")
def show_adicionar_fonte_dialog(ref: str) -> None:
    """Uma fonte nova para o item: PDFs de peças, decisões, contratos."""
    desc = achar_item(ref)
    if desc is None:
        status("Este item não está mais cadastrado.", "warn")
        return
    st.markdown(f'<div class="eyebrow">{html.escape(rotulo_do_item(desc))}</div>', unsafe_allow_html=True)
    with st.form("fonte_arquivos", border=False):
        arquivos = st.file_uploader(
            "Arquivos PDF", accept_multiple_files=True, type=list(documentos.EXTENSOES), key="fonte_arquivos_lista",
            help=f"Só PDF, até {documentos.tamanho_legivel(documentos.TAMANHO_MAXIMO)} por arquivo.",
        )
        tipo_col, obs_col = st.columns([1, 2])
        categoria = tipo_col.selectbox("Tipo", documentos.CATEGORIAS, key="fonte_arquivos_tipo")
        observacao = obs_col.text_input("Observação (opcional)", key="fonte_arquivos_obs",
                                        placeholder="Ex.: petição inicial protocolada em 02/12")
        enviar = st.form_submit_button("Adicionar", type="primary", use_container_width=True)
    if not enviar:
        return
    if not arquivos:
        st.warning("Escolha ao menos um PDF.")
        return
    guardados, avisos = _guardar_arquivos(ref, arquivos, categoria, observacao.strip())
    st.session_state.pop(f"_documentos_{ref}", None)
    for aviso in avisos:
        st.warning(aviso)
    if guardados:
        st.toast(_plural_fontes(guardados), icon=":material/check_circle:")
        if not avisos:
            st.rerun()


def _meta_da_fonte(doc: dict, completa: bool = False) -> str:
    partes = [doc["categoria"]]
    if doc.get("origem") != "texto":
        partes.append(documentos.tamanho_legivel(doc["tamanho"]))
    if doc.get("palavras"):
        partes.append(f"{doc['palavras']:,} palavras".replace(",", "."))
    if completa:
        partes.append(f"adicionada em {_quando(doc['enviado_em'])}"
                      + (f" por {doc['enviado_por_nome']}" if doc.get("enviado_por_nome") else ""))
    return " · ".join(partes)


@dialogo("Fonte", width="large")
def show_fonte_dialog(ref: str, doc_id: str) -> None:
    """Uma fonte aberta: os dados dela, o PDF na tela e as ações de baixar e excluir."""
    doc = next((d for d in _documentos_em_cache(ref) or [] if d["id"] == doc_id), None)
    if doc is None:
        status("Esta fonte não está mais guardada.", "warn")
        return
    escritorio_id = _perfil_logado["escritorio_id"]
    st.markdown(f'<div class="fonte-titulo">{html.escape(doc["nome"])}</div>'
                f'<div class="fonte-meta">{html.escape(_meta_da_fonte(doc, completa=True))}</div>'
                + (f'<div class="fonte-obs">{html.escape(doc["observacao"])}</div>' if doc["observacao"] else ""),
                unsafe_allow_html=True)
    try:
        arquivo = documentos.conteudo(escritorio_id, doc_id)
    except Exception:
        logger.exception("Falha ao abrir a fonte %s", doc_id)
        arquivo = None
    if arquivo is None:
        status("Esta fonte não pôde ser aberta agora. Tente de novo em instantes.", "warn")
    elif documentos.e_pdf(doc):
        st.pdf(arquivo, height=620, key="fonte_pdf")
    else:
        st.caption("Esta fonte não é um PDF, então não dá para mostrá-la aqui. Ela pode ser baixada.")
    baixar_col, excluir_col = st.columns(2)
    with baixar_col:
        st.download_button(
            "Baixar", key="fonte_baixar", icon=":material/download:", use_container_width=True,
            file_name=doc["nome"] if doc.get("origem") != "texto" else f"{doc['nome']}.txt",
            mime=doc["tipo_mime"] or None, on_click="ignore", disabled=arquivo is None,
            data=arquivo or b"",
        )
    with excluir_col, st.popover("Excluir", icon=":material/delete:", use_container_width=True):
        st.caption("Excluir esta fonte? Não dá para desfazer.")
        if st.button("Excluir fonte", key="fonte_excluir", type="primary", use_container_width=True):
            try:
                documentos.excluir(escritorio_id, doc_id)
            except Exception:
                logger.exception("Falha ao excluir a fonte %s", doc_id)
                st.error("Não foi possível excluir agora. Tente de novo em instantes.")
            else:
                st.session_state.pop(f"_documentos_{ref}", None)
                st.toast("Fonte excluída.", icon=":material/delete:")
                st.rerun()


def _acoes_do_item(desc: dict) -> None:
    """Os ícones das ações do item, acima da caixa de fontes: editar, extrato, e-mail e dados."""
    ref, m = desc["ref"], desc["metricas"]
    numero = re.sub(r"[^0-9A-Za-z]+", "-", desc["titulo"]).strip("-")
    with st.container(key="toolbar_item_acoes", horizontal=True, horizontal_alignment="right", gap="small"):
        if st.button(":material/edit:", key="pc_editar", help="Editar dados"):
            _editar_item(desc)
        st.download_button(":material/download:", data=gerador_de_extrato(desc), help="Baixar extrato (PDF)",
                           file_name=f"extrato_{numero}_{date.today():%Y-%m-%d}.pdf", mime="application/pdf",
                           key="pc_extrato", on_click=_registrar_extrato, args=(ref,))
        if st.button(":material/mail:", key="pc_informar", disabled=not m["total"],
                     help="Informar por e-mail" if m["total"] else "Sem movimentações para informar ainda."):
            show_informar_dialog(ref)
        if st.button(":material/insights:", key="pc_dados", help="Dados e estatísticas"):
            st.session_state.pop(_EDITANDO_DETALHES, None)
            show_dados_item_dialog(ref)
    if st.session_state.get(_REABRIR_DADOS) == ref:
        st.session_state.pop(_REABRIR_DADOS)
        show_dados_item_dialog(ref)


@dialogo("Excluir fontes")
def show_excluir_fontes_dialog(ref: str, ids: tuple[str, ...]) -> None:
    """Confirma a exclusão das fontes marcadas na caixa, mostrando quais são."""
    nomes = [doc["nome"] for doc in _documentos_em_cache(ref) or [] if doc["id"] in ids]
    if not nomes:
        status("Estas fontes não estão mais guardadas.", "warn")
        return
    n = len(nomes)
    st.markdown(f"Excluir {'esta fonte' if n == 1 else f'estas {n} fontes'}? Não dá para desfazer.")
    st.html('<ul class="fontes-a-excluir">' + "".join(f"<li>{html.escape(nome)}</li>" for nome in nomes) + "</ul>")
    excluir_col, cancelar_col = st.columns(2)
    if excluir_col.button("Excluir", key="fontes_excluir_marcadas", type="primary", icon=":material/delete:",
                          use_container_width=True):
        _excluir_fontes_marcadas(ref, list(ids))
    if cancelar_col.button("Cancelar", key="fontes_excluir_cancelar", use_container_width=True):
        st.rerun()


def _excluir_fontes_marcadas(ref: str, ids: list[str]) -> None:
    try:
        saiu = documentos.excluir_varios(_perfil_logado["escritorio_id"], ids)
    except Exception:
        logger.exception("Falha ao excluir as fontes de %s", ref)
        st.error("Não foi possível excluir agora. Tente de novo em instantes.")
        return
    st.session_state.pop(f"_documentos_{ref}", None)
    for documento_id in ids:
        st.session_state.pop(f"fonte_sel_{documento_id}", None)
    st.toast(f"{saiu} fonte{'s' if saiu != 1 else ''} excluída{'s' if saiu != 1 else ''}.", icon=":material/delete:")
    st.rerun()


def _fontes_do_item(desc: dict) -> None:
    """A caixa à direita do título: as fontes do item, cada uma com a caixa de marcar (as marcadas são as
    que a lixeira exclui), e o clipe para adicionar mais."""
    ref = desc["ref"]
    alvo = "deste CNPJ" if desc["kind"] == "CNPJ" else "deste processo"
    with st.container(key="item_fontes"):
        lista = _documentos_em_cache(ref)
        marcadas = [doc["id"] for doc in lista or [] if st.session_state.get(f"fonte_sel_{doc['id']}")]
        with st.container(key="toolbar_fontes_cabeca", horizontal=True, vertical_alignment="center", gap="small"):
            total = f' <span class="fonte-conta">{len(lista)}</span>' if lista else ""
            st.markdown(f'<div class="fontes-titulo">Fontes{total}</div>', unsafe_allow_html=True)
            st.space("stretch")
            if lista:
                n = len(marcadas)
                if st.button(":material/delete:", key="pc_excluir_fontes", disabled=not n,
                             help=(f"Excluir {n} fonte{'s' if n != 1 else ''} marcada{'s' if n != 1 else ''}"
                                   if n else "Marque as fontes que quer excluir")):
                    show_excluir_fontes_dialog(ref, tuple(marcadas))
            if st.button(":material/attach_file:", key="pc_anexar", help="Adicionar fonte"):
                show_adicionar_fonte_dialog(ref)
        if lista is None:
            status("As fontes não puderam ser carregadas agora. Tente de novo em instantes.", "warn")
            return
        if not lista:
            st.html(f'<div class="fontes-vazio">Os PDFs de peças, decisões e contratos {alvo} ficam aqui, '
                    "guardados com ele para toda a equipe.</div>")
            if st.button("Adicionar fonte", key="pc_anexar_vazio", icon=":material/attach_file:",
                         use_container_width=True):
                show_adicionar_fonte_dialog(ref)
            return
        for doc in lista:
            with st.container(key=f"fonte_linha_{doc['id']}", horizontal=True, wrap=False, gap="small"):
                st.checkbox(f"Marcar {doc['nome']}", key=f"fonte_sel_{doc['id']}", label_visibility="collapsed")
                with st.container(key=f"fonte_corpo_{doc['id']}"):
                    if st.button(doc["nome"], key=f"fonte_abrir_{doc['id']}", icon=documentos.icone(doc),
                                 type="tertiary", use_container_width=True, help="Abrir a fonte"):
                        show_fonte_dialog(ref, doc["id"])
                    st.markdown(f'<div class="fonte-meta">{html.escape(_meta_da_fonte(doc))}</div>',
                                unsafe_allow_html=True)


def _movimentacoes_do_item(desc: dict) -> None:
    """O título "Movimentações" com o botão que abre a tabela, e uma linha com a última."""
    m = desc["metricas"]
    with st.container(key="item_mov_titulo", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown('<div class="item-mov-titulo">Movimentações</div>', unsafe_allow_html=True)
        if st.button("Abrir tabela", key="pc_atualizar", icon=":material/table_rows:",
                     help="A tabela das movimentações recentes, com a consulta para atualizar"):
            abrir_movimentacoes_item(desc["kind"], desc["item"])
    if m["ultima_data"]:
        resumo = (f"{m['total']} registrada{'s' if m['total'] != 1 else ''} · última em {m['ultima_data']:%d/%m/%Y}: "
                  f"{_curto(m['ultima_descricao'], 110)} · {_consultado(desc['ultima_consulta'])}")
    else:
        resumo = f"Nenhuma movimentação registrada ainda · {_consultado(desc['ultima_consulta'])}"
    novas = novas_por_ver(desc)
    selo = f'<span class="item-novas">{novas} nova{"s" if novas > 1 else ""}</span>' if novas else ""
    st.markdown(f'<div class="item-mov-resumo">{html.escape(resumo)}{selo}</div>', unsafe_allow_html=True)


def render_item(desc: dict) -> None:
    """A página de um item monitorado: título e descrição editáveis e as movimentações à esquerda; à direita,
    a caixa de fontes. Os ícones das ações do item ficam acima da caixa, na linha do botão de voltar."""
    voltar_col, acoes_col = st.columns([5, 3], gap="large", vertical_alignment="center")
    with voltar_col:
        destino = st.session_state.get("pc_item_origem") or PC_SECOES[0]
        st.button(f":material/arrow_back: {destino}", key="pc_voltar", type="tertiary", on_click=_voltar_do_item)
    with acoes_col:
        _acoes_do_item(desc)
    cabeca_col, fontes_col = st.columns([5, 3], gap="large")
    with cabeca_col:
        st.markdown(f'<div class="eyebrow">{html.escape(cabecalho_do_item(desc))}</div>', unsafe_allow_html=True)
        cabecalho_editavel(desc)
        _movimentacoes_do_item(desc)
    with fontes_col:
        _fontes_do_item(desc)


def render_processos_e_cnpj() -> None:
    if "pc_secao" not in st.session_state:
        tem_itens = any(st.session_state.get(lista) for lista in LISTA_DO_ITEM.values())
        st.session_state.pc_secao = "Itens monitorados" if tem_itens else "Cadastro"
    # Com um item aberto, a tela é só dele: sem o título da página e sem o menu de cima.
    desc = achar_item(st.session_state.get("pc_item")) if st.session_state.pc_secao == PC_SECOES[0] else None
    if desc is not None:
        with st.container(key="pagina_item"):
            render_item(desc)
        return
    _fechar_item()
    st.markdown(
        '<div class="hero"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        f'<h1>{PROCESSOS_CNPJ}</h1>'
        '<div class="lede">Cadastre o que o escritório acompanha e entre em cada item para ver os detalhes, as '
        'métricas, as notas e o extrato das movimentações.</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    secao = menu_de_secoes("pc_secao", PC_SECOES)
    if secao == "Cadastro":
        render_cadastro()
    else:
        render_lista_de_itens()


def render_cadastro() -> None:
    """A parte Cadastro de Processos e CNPJ: escolhe o sistema e mostra as tabelas para cadastrar, editar
    e excluir."""
    CADASTRO_SISTEMAS = [s for s in ["DJe", "SEI", "TCU"] if conector_ativo(s)]

    def _on_cadastro_sistema_change() -> None:
        st.session_state.cadastro_sistema = st.session_state.cadastro_sistema_select

    st.markdown('<div class="eyebrow">Selecionar sistema:</div>', unsafe_allow_html=True)
    st.session_state.setdefault("cadastro_sistema", None)
    current_cadastro_sistema = st.session_state.cadastro_sistema if st.session_state.cadastro_sistema in CADASTRO_SISTEMAS else None
    st.selectbox(
        "Selecionar sistema",
        CADASTRO_SISTEMAS,
        index=CADASTRO_SISTEMAS.index(current_cadastro_sistema) if current_cadastro_sistema else None,
        placeholder="Selecione o sistema",
        key="cadastro_sistema_select",
        on_change=_on_cadastro_sistema_change,
        label_visibility="collapsed",
    )
    cadastro_sistema = current_cadastro_sistema

    if cadastro_sistema == "DJe":
        cad_tab_cnpj, cad_tab_cnj = st.tabs(["CNPJ", "Processos"])

        with cad_tab_cnj:
            processo_toolbar = st.container(key="processo_toolbar")
            processo_selected_rows: list[int] = []

            processo_valores = {"orgaos": lambda p: resolve_orgao_label(p["number"]), "responsaveis": responsavel_de}
            processo_campos = [
                ("orgaos", "Órgão", opcoes_de(st.session_state.processes, processo_valores["orgaos"]), True),
                ("responsaveis", "Responsável", opcoes_de(st.session_state.processes, responsavel_de), True),
            ]
            filtered_processes = monitorados.filtrar(
                st.session_state.processes, st.session_state.get("processo_filters"), processo_valores)

            if not st.session_state.processes:
                status("Nenhum processo cadastrado ainda.")
            elif not filtered_processes:
                status("Nenhum processo encontrado para os filtros selecionados.")
            else:
                processo_table_rows = [
                    {
                        "Número do processo": p["number"],
                        "Órgão": resolve_orgao_label(p["number"]),
                        "Interessado": p["label"],
                        "Responsável": p.get("responsavel") or "não informado",
                    }
                    for p in filtered_processes
                ]
                processo_selection = st.dataframe(
                    estilizar_responsavel(pd.DataFrame(processo_table_rows)),
                    use_container_width=True,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    key="processo_table",
                )
                st.caption("Selecione uma linha para editar ou excluir.")
                processo_selected_rows = (
                    processo_selection.get("selection", {}).get("rows", []) if processo_selection else []
                )
            legenda_de_filtros("processo_filters", processo_campos, len(filtered_processes),
                               len(st.session_state.processes))

            with processo_toolbar:
                botao_de_filtro("toolbar_filter_processo", show_filtrar_processos_dialog, "processo_filters",
                                processo_campos)
                if st.button(":material/add:", key="toolbar_add_processo", help="Cadastrar processo"):
                    show_add_process_dialog()
                if st.button(
                    ":material/edit:", key="toolbar_edit_processo", help="Editar processo",
                    disabled=not processo_selected_rows,
                ):
                    p = filtered_processes[processo_selected_rows[0]]
                    orig_index_by_number = {item["number"]: i for i, item in enumerate(st.session_state.processes)}
                    show_edit_process_dialog(orig_index_by_number[p["number"]])
                _sel = filtered_processes[processo_selected_rows[0]] if processo_selected_rows else None
                _botao_excluir("toolbar_delete_processo", _sel,
                               f"{_sel['label']} · {_sel['number']}" if _sel else "", "processes", "Processo excluído.")

        with cad_tab_cnpj:

            cnpj_toolbar = st.container(key="cnpj_toolbar")
            cnpj_selected_rows: list[int] = []
            cnpj_campos = [("responsaveis", "Responsável", opcoes_de(st.session_state.monitored_cnpjs, responsavel_de), True)]
            filtered_cnpjs = monitorados.filtrar(
                st.session_state.monitored_cnpjs, st.session_state.get("cnpj_filters"), {"responsaveis": responsavel_de})

            if not st.session_state.monitored_cnpjs:
                status("Nenhum CNPJ cadastrado.", "warn")
            elif not filtered_cnpjs:
                status("Nenhum CNPJ encontrado para os filtros selecionados.")
            else:
                cnpj_table_rows = [
                    {
                        "CNPJ": format_cnpj_br(item["cnpj"]),
                        "Razão Social": item["label"],
                        "Interessado": item.get("interessado") or "não informado",
                        "Responsável": item.get("responsavel") or "não informado",
                    }
                    for item in filtered_cnpjs
                ]
                cnpj_selection = st.dataframe(
                    estilizar_responsavel(pd.DataFrame(cnpj_table_rows)),
                    use_container_width=True,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    key="cnpj_table",
                )
                st.caption("Selecione uma linha para editar ou excluir.")
                cnpj_selected_rows = cnpj_selection.get("selection", {}).get("rows", []) if cnpj_selection else []
            legenda_de_filtros("cnpj_filters", cnpj_campos, len(filtered_cnpjs), len(st.session_state.monitored_cnpjs))

            with cnpj_toolbar:
                botao_de_filtro("toolbar_filter_cnpj", show_filtrar_cnpjs_dialog, "cnpj_filters", cnpj_campos)
                if st.button(":material/add:", key="toolbar_add_cnpj", help="Cadastrar CNPJ"):
                    show_add_cnpj_dialog()
                if st.button(
                    ":material/edit:", key="toolbar_edit_cnpj", help="Editar CNPJ", disabled=not cnpj_selected_rows,
                ):
                    item = filtered_cnpjs[cnpj_selected_rows[0]]
                    orig_index_by_cnpj = {c["cnpj"]: i for i, c in enumerate(st.session_state.monitored_cnpjs)}
                    show_edit_cnpj_dialog(orig_index_by_cnpj[item["cnpj"]])
                _sel = filtered_cnpjs[cnpj_selected_rows[0]] if cnpj_selected_rows else None
                _botao_excluir("toolbar_delete_cnpj", _sel,
                               f"{_sel['label']} · {format_cnpj_br(_sel['cnpj'])}" if _sel else "",
                               "monitored_cnpjs", "CNPJ excluído.")

    elif cadastro_sistema == "SEI":
        sei_toolbar_todos = st.container(key="sei_toolbar_todos")
        sei_selected_rows_todos: list[int] = []

        sei_todos = st.session_state.sei_processes
        sei_campos_todos = [
            ("orgaos", "Órgão", opcoes_de(sei_todos, lambda p: p["org"]), True),
            ("formas_acesso", "Forma de acesso", SEI_FORMAS_ACESSO, True),
            ("responsaveis", "Responsável", opcoes_de(sei_todos, responsavel_de), True),
        ]
        filtered_processes_todos = monitorados.filtrar(sei_todos, st.session_state.get("sei_filters_todos"), {
            "orgaos": lambda p: p["org"], "formas_acesso": forma_de_acesso,
            "responsaveis": responsavel_de,
        })

        if not filtered_processes_todos:
            status("Nenhum processo encontrado.")
        else:
            sei_table_rows_todos = [
                {
                    "Número do processo": proc["number"],
                    "Órgão": proc["org"],
                    "Interessado": proc.get("interessado") or "não informado",
                    "Responsável": proc.get("responsavel") or "não informado",
                    "Forma de acesso": forma_de_acesso(proc) or "—",
                    "Link de acesso": sei_consultar_link(proc),
                    "Status do link": sei_link_status(proc)[0],
                }
                for proc in filtered_processes_todos
            ]
            sei_selection_todos = st.dataframe(
                estilizar_responsavel(pd.DataFrame(sei_table_rows_todos)),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="sei_table_todos",
                column_config={
                    "Link de acesso": st.column_config.LinkColumn("Link de acesso", display_text="Abrir ↗", width="small"),
                },
            )
            st.caption("Selecione uma linha para editar ou excluir.")
            sei_selected_rows_todos = sei_selection_todos.get("selection", {}).get("rows", []) if sei_selection_todos else []
        legenda_de_filtros("sei_filters_todos", sei_campos_todos, len(filtered_processes_todos), len(sei_todos))

        with sei_toolbar_todos:
            botao_de_filtro("toolbar_filter_sei_todos_cad", show_filtrar_processos_dialog, "sei_filters_todos",
                            sei_campos_todos)
            if st.button(":material/add:", key="toolbar_add_sei_todos_cad", help="Cadastrar processo administrativo"):
                show_add_sei_process_dialog()
            if st.button(":material/domain_add:", key="toolbar_add_sei_orgao", help="Adicionar órgão"):
                show_add_sei_orgao_dialog()
            if st.button(
                ":material/edit:", key="toolbar_edit_sei_todos_cad", help="Editar processo",
                disabled=not sei_selected_rows_todos,
            ):
                proc = filtered_processes_todos[sei_selected_rows_todos[0]]
                orig_index_by_id = {id(p): i for i, p in enumerate(st.session_state.sei_processes)}
                show_edit_sei_process_dialog(orig_index_by_id[id(proc)])
            _sel = filtered_processes_todos[sei_selected_rows_todos[0]] if sei_selected_rows_todos else None
            _botao_excluir("toolbar_delete_sei_todos_cad", _sel,
                           f"{_sel['org']} · {_sel['number']}" if _sel else "", "sei_processes", "Processo excluído.")

    elif cadastro_sistema == "TCU":
        tcu_toolbar = st.container(key="tcu_toolbar")
        tcu_selected_rows: list[int] = []

        st.link_button(
            "Acessar Push do TCU ↗",
            TCU_PUSH_CADASTRO_URL,
            help=(
                "Abre o site do TCU para cadastrar o acompanhamento processual (Push) — feito uma vez por "
                "processo, com login gov.br, apontando para o e-mail conectado em Links e E-mails."
            ),
        )

        tcu_todos = st.session_state.tcu_processes
        tcu_campos = [
            ("tipos", "Tipo", opcoes_de(tcu_todos, lambda p: p.get("tipo")), True),
            ("responsaveis", "Responsável", opcoes_de(tcu_todos, responsavel_de), True),
        ]
        filtered_tcu_processes = monitorados.filtrar(tcu_todos, st.session_state.get("tcu_filters"), {
            "tipos": lambda p: p.get("tipo"), "responsaveis": responsavel_de})

        if not tcu_todos:
            status("Nenhum processo TCU cadastrado ainda.")
        elif not filtered_tcu_processes:
            status("Nenhum processo encontrado para os filtros selecionados.")
        else:
            tcu_table_rows = [
                {
                    "Número do processo": p["number"],
                    "Interessado": p.get("interessado") or "não informado",
                    "Responsável": p.get("responsavel") or "não informado",
                    "Tipo": p.get("tipo") or "—",
                }
                for p in filtered_tcu_processes
            ]
            tcu_selection = st.dataframe(
                estilizar_responsavel(pd.DataFrame(tcu_table_rows)),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="tcu_table",
            )
            st.caption("Selecione uma linha para editar ou excluir.")
            tcu_selected_rows = tcu_selection.get("selection", {}).get("rows", []) if tcu_selection else []

        legenda_de_filtros("tcu_filters", tcu_campos, len(filtered_tcu_processes), len(tcu_todos))
        with tcu_toolbar:
            botao_de_filtro("toolbar_filter_tcu", show_filtrar_processos_dialog, "tcu_filters", tcu_campos)
            if st.button(":material/add:", key="toolbar_add_tcu", help="Cadastrar processo TCU"):
                show_add_tcu_process_dialog()
            if st.button(
                ":material/edit:", key="toolbar_edit_tcu", help="Editar processo", disabled=not tcu_selected_rows,
            ):
                proc = filtered_tcu_processes[tcu_selected_rows[0]]
                orig_index_by_id = {id(p): i for i, p in enumerate(st.session_state.tcu_processes)}
                show_edit_tcu_process_dialog(orig_index_by_id[id(proc)])
            _sel = filtered_tcu_processes[tcu_selected_rows[0]] if tcu_selected_rows else None
            _botao_excluir("toolbar_delete_tcu", _sel, f"Processo {_sel['number']}" if _sel else "",
                           "tcu_processes", "Processo excluído.")


with st.sidebar:
    with st.container(key="sidebar_brand"):
        _cor_marca = COLOR_PALETTES[st.session_state.color_palette]["sidebar-title"]
        st.markdown(
            f'<div class="brand"><img src="{identidade.simbolo_uri(_cor_marca)}" class="brand-logo-icon" alt="" />'
            '<div><div class="brand-title">gestorjus</div><div class="brand-subtitle">central jurídica</div></div></div>',
            unsafe_allow_html=True,
        )

    st.divider()

    if st.session_state.active_module == "Autenticações" and not _autenticacoes_visivel():
        st.session_state.active_module = "Links e E-mails"  # aba oculta: o e-mail fica em Links e E-mails
    # Monitoramento e Cadastro viraram as duas partes de Processos e CNPJ.
    _TELAS_ANTIGAS = {"Monitoramento": "Itens monitorados", "Cadastro": "Cadastro"}
    if st.session_state.active_module in _TELAS_ANTIGAS:
        ir_para(f"{PROCESSOS_CNPJ} › {_TELAS_ANTIGAS[st.session_state.active_module]}")
    _active_module = st.session_state.active_module

    if st.button(
        ":material/home: Home",
        key="nav_home_button",
        type="primary" if _active_module is None else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = None
        st.rerun()

    if st.button(
        ":material/space_dashboard: Painel Geral",
        key="nav_painel_button",
        type="primary" if _active_module == "Painel Geral" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = "Painel Geral"
        st.rerun()

    if st.button(
        f":material/folder_open: {PROCESSOS_CNPJ}",
        key="nav_processos_button",
        type="primary" if _active_module == PROCESSOS_CNPJ else "secondary",
        use_container_width=True,
    ):
        ir_para(PROCESSOS_CNPJ)
        st.rerun()

    module = st.session_state.active_module

    st.divider()

    if st.button(
        ":material/mail: Links e E-mails",
        key="nav_links_button",
        type="primary" if _active_module == "Links e E-mails" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = "Links e E-mails"
        st.rerun()

    if _autenticacoes_visivel() and st.button(
        ":material/key: Autenticações",
        key="nav_auth_button",
        type="primary" if _active_module == "Autenticações" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = "Autenticações"
        st.rerun()

    if st.button(
        ":material/help: Ajuda",
        key="nav_ajuda_button",
        type="primary" if _active_module == "Ajuda" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = "Ajuda"
        st.rerun()

    if st.button(
        ":material/settings: Configurações",
        key="nav_settings_button",
        type="primary" if _active_module == "Configurações" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_module = "Configurações"
        st.rerun()

    st.divider()
    st.caption("AMBIENTE PILOTO")
    st.caption("v0.1 · debug local")
    st.caption("Conectores ativos: " + (", ".join(p for p in PLATAFORMAS if conector_ativo(p)) or "nenhum"))
    st.caption(f"Conectado como {html.escape(_usuario_logado['email'])}")

if "process_number" not in st.session_state:
    st.session_state.process_number = st.session_state.processes[0]["number"] if st.session_state.processes else ""
process_number = st.session_state.process_number

if _conectores_ativos():
    _receber_capturas()  # fora da barra lateral: os avisos ficam no alto à direita da página
render_alerts_panel()
if _refs_do_lote := st.session_state.pop(_LOTE_A_ABRIR, None):
    show_atualizacoes_do_lote_dialog(_refs_do_lote)

if module is None:
    usuario_nome = st.session_state.firm_profile.get("usuario", "").strip()
    welcome_title = f"Bem-vindo ao gestorjus, {html.escape(usuario_nome)}." if usuario_nome else "Bem-vindo ao gestorjus."
    st.markdown(
        '<div class="welcome-screen">'
        f'<h1>{welcome_title}</h1>'
        '<div class="lede">A plataforma que gerencia e automatiza o acompanhamento processual do seu escritório.</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    render_primeiros_passos(_perfil_logado)

    profile = st.session_state.firm_profile
    id_card_office = html.escape(profile.get("nome") or "Escritório")
    id_card_name = html.escape(profile.get("usuario") or "Usuário não informado")
    id_card_email = html.escape(profile.get("email") or "e-mail não informado")

    id_card_photo_html = (
        f'<img src="{profile["logo"]}" class="id-card-photo" />' if profile.get("logo") else '<div class="id-card-photo">gj</div>'
    )

    with st.container(key="home_profile_panel"):
        with st.container(key="profile_id_card"):
            st.markdown(
                '<div class="id-card">'
                f'{id_card_photo_html}'
                '<div class="id-card-info">'
                f'<div class="id-card-username">{id_card_name}</div>'
                f'<div class="id-card-office">{id_card_office}</div>'
                f'<div class="id-card-contact">{id_card_email}</div>'
                '</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Editar perfil do escritório", key="open_profile_card_button"):
                show_profile_dialog()

        with st.container(key="equipe_button_wrap"):
            if st.button("Equipe do escritório", key="equipe_button", icon=":material/group:", use_container_width=True):
                show_equipe_dialog()

        with st.container(key="logout_button_wrap"):
            if st.button("Fazer Logout", key="logout_button", use_container_width=True):
                sair_da_conta()

elif module == "Painel Geral":
    painel_refs_da_pendencia = render_resumo_do_painel()

    _painel_abas = ["Processos", "CNPJ"] if conector_ativo("DJe") else ["Processos"]
    item_do_aviso = achar_item(st.session_state.pop(_TABELA_A_ABRIR, None))
    if item_do_aviso:
        _mostrar_aba_do_painel("CNPJ" if item_do_aviso["kind"] == "CNPJ" else "Processos")
    _painel_aba, _painel_aba_vez = st.session_state.get("_painel_aba", ("Processos", 0))
    _painel_tabs = st.tabs(_painel_abas, default=_painel_aba if _painel_aba in _painel_abas else None,
                           key=f"painel_abas_{_painel_aba_vez}")
    painel_tab_processos = _painel_tabs[0]

    with painel_tab_processos:
        painel_proc_refs = [
            (kind, item)
            for kind, items in (
                ("DJe", st.session_state.processes),
                ("SEI", st.session_state.sei_processes),
                ("TCU", st.session_state.tcu_processes),
            )
            if conector_ativo(kind)
            for item in items
        ]
        if not painel_proc_refs:
            status("Nenhum processo monitorado ainda. Cadastre um processo para começar.", "warn")
        else:

            painel_proc_search_col, painel_proc_hist_col = st.columns([3, 2])
            with painel_proc_search_col:
                st.markdown('<div class="eyebrow">Buscar processo:</div>', unsafe_allow_html=True)
                painel_proc_search = st.text_input(
                    "Buscar processo",
                    placeholder="Buscar por número, interessado, sistema ou órgão",
                    key="painel_proc_search",
                    label_visibility="collapsed",
                )

            painel_proc_toolbar = st.container(key="painel_proc_toolbar")

            painel_proc_valores = {
                "orgaos": lambda ref: orgao_do_processo(*ref),
                "sistemas": lambda ref: ref[0],
                "responsaveis": lambda ref: responsavel_de(ref[1]),
                "ultima": lambda ref: ultima_consulta_de(*ref),
            }
            painel_proc_campos = [
                ("orgaos", "Órgão", opcoes_de(painel_proc_refs, painel_proc_valores["orgaos"]), True),
                ("sistemas", "Sistema", [s for s in ["DJe", "SEI", "TCU"] if conector_ativo(s)], True),
                ("responsaveis", "Responsável", opcoes_de(painel_proc_refs, painel_proc_valores["responsaveis"]), True),
                ULTIMA_ATUALIZACAO,
            ]
            filtered_proc_refs = monitorados.filtrar(
                painel_proc_refs, st.session_state.get("painel_proc_filters"), painel_proc_valores)
            if painel_refs_da_pendencia is not None:
                filtered_proc_refs = [par for par in filtered_proc_refs if ref_do_item(*par) in painel_refs_da_pendencia]
            if painel_proc_search.strip():
                painel_proc_term = painel_proc_search.strip().lower()
                filtered_proc_refs = [
                    (k, item) for k, item in filtered_proc_refs
                    if painel_proc_term in item["number"].lower()
                    or painel_proc_term in (item["label"] if k == "DJe" else (item.get("interessado") or "")).lower()
                    or painel_proc_term in k.lower()
                    or painel_proc_term in orgao_do_processo(k, item).lower()
                ]

            painel_proc_dje_numeros = [item["number"] for k, item in filtered_proc_refs if k == "DJe"]

            with painel_proc_toolbar:
                botao_de_filtro("toolbar_filter_painel_proc", show_filtrar_processos_dialog, "painel_proc_filters",
                                painel_proc_campos)
                if conector_ativo("DJe") and st.button(
                    ":material/sync:",
                    key="toolbar_consultar_todos_painel_proc",
                    help="Consultar todos os processos DJe filtrados no DataJud/DJEN",
                    disabled=not painel_proc_dje_numeros,
                ):
                    st.session_state.pop("painel_consultar_todos_proc_resultado", None)
                    show_painel_consultar_todos_proc_dialog(painel_proc_dje_numeros)

            selected_rows: list[int] = []
            if not filtered_proc_refs:
                status("Nenhum processo encontrado para os filtros selecionados.")
            else:
                painel_proc_momentos = [ultima_consulta_de(kind, item) for kind, item in filtered_proc_refs]
                painel_proc_rows = [
                    {
                        "Número do processo": item["number"],
                        "Sistema": kind,
                        "Órgão": orgao_do_processo(kind, item),
                        "Interessado": item["label"] if kind == "DJe" else (item.get("interessado") or "não informado"),
                        "Responsável": item.get("responsavel") or "não informado",
                        "Última consulta": ultima_consulta_label(momento),
                        "Link": link_do_processo(kind, item),
                    }
                    for (kind, item), momento in zip(filtered_proc_refs, painel_proc_momentos)
                ]
                painel_proc_styler = estilizar_responsavel(pd.DataFrame(painel_proc_rows)).apply(
                    estilo_ultima_consulta(painel_proc_momentos), axis=None
                ).map(lambda _: ESTILO_ABRIR_ITEM, subset=["Número do processo"])
                painel_proc_chave = chave_da_tabela("painel_proc_table", filtered_proc_refs)
                selection = st.dataframe(
                    painel_proc_styler,
                    use_container_width=True,
                    hide_index=True,
                    on_select=abrir_do_painel(painel_proc_chave, "Número do processo", filtered_proc_refs),
                    selection_mode=["multi-row", "single-cell"],
                    key=painel_proc_chave,
                    column_config={
                        **colunas_uniformes(painel_proc_rows),
                        "Número do processo": st.column_config.TextColumn(
                            "Número do processo", help="Clique no número para abrir a página do processo"),
                        "Link": st.column_config.LinkColumn("Link", display_text="Abrir ↗", width="small"),
                    },
                )
                selected_rows = linhas_escolhidas(selection)
            with painel_proc_toolbar:
                if filtered_proc_refs:
                    _botao_selecionar_todos("toolbar_todos_painel_proc", painel_proc_chave,
                                            len(filtered_proc_refs), len(selected_rows))
                _botao_excluir_do_painel("toolbar_delete_painel_proc", [filtered_proc_refs[i] for i in selected_rows])
            legenda_de_filtros("painel_proc_filters", painel_proc_campos, len(filtered_proc_refs), len(painel_proc_refs))

            with painel_proc_hist_col:
                _botoes_do_item("painel_proc", [filtered_proc_refs[i] for i in selected_rows])

    if conector_ativo("DJe"):
        with _painel_tabs[1]:
            if not st.session_state.monitored_cnpjs:
                status("Nenhum CNPJ monitorado ainda. Cadastre um CNPJ para começar.", "warn")
            else:
                painel_cnpj_search_col, painel_cnpj_hist_col = st.columns([3, 2])
                with painel_cnpj_search_col:
                    st.markdown('<div class="eyebrow">Buscar CNPJ:</div>', unsafe_allow_html=True)
                    painel_cnpj_search = st.text_input(
                        "Buscar CNPJ",
                        placeholder="Buscar por CNPJ, razão social ou interessado",
                        key="painel_cnpj_search",
                        label_visibility="collapsed",
                    )

                painel_cnpj_toolbar = st.container(key="painel_cnpj_toolbar")

                painel_cnpj_campos = [
                    ("responsaveis", "Responsável", opcoes_de(st.session_state.monitored_cnpjs, responsavel_de), True),
                    ULTIMA_ATUALIZACAO,
                ]
                filtered_cnpj_items = monitorados.filtrar(
                    st.session_state.monitored_cnpjs, st.session_state.get("painel_cnpj_filters"),
                    {"responsaveis": responsavel_de, "ultima": lambda item: ultima_consulta_de("CNPJ", item)})
                if painel_refs_da_pendencia is not None:
                    filtered_cnpj_items = [item for item in filtered_cnpj_items
                                           if ref_do_item("CNPJ", item) in painel_refs_da_pendencia]
                if painel_cnpj_search.strip():
                    painel_cnpj_term = painel_cnpj_search.strip().lower()
                    filtered_cnpj_items = [
                        item for item in filtered_cnpj_items
                        if painel_cnpj_term in format_cnpj_br(item["cnpj"]).lower()
                        or painel_cnpj_term in item["cnpj"].lower()
                        or painel_cnpj_term in item["label"].lower()
                        or painel_cnpj_term in (item.get("interessado") or "").lower()
                    ]

                with painel_cnpj_toolbar:
                    botao_de_filtro("toolbar_filter_painel_cnpj", show_filtrar_cnpjs_dialog, "painel_cnpj_filters",
                                    painel_cnpj_campos)
                    if st.button(
                        ":material/sync:",
                        key="toolbar_consultar_todos_painel_cnpj",
                        help="Consultar todos os CNPJs filtrados no DJEN",
                        disabled=not filtered_cnpj_items,
                    ):
                        st.session_state.pop("painel_consultar_todos_cnpj_resultado", None)
                        show_painel_consultar_todos_cnpj_dialog(filtered_cnpj_items)

                cnpj_selected_rows: list[int] = []
                if not filtered_cnpj_items:
                    status("Nenhum CNPJ encontrado para os filtros selecionados.")
                else:
                    painel_cnpj_momentos = [st.session_state.cnpj_query_timestamps.get(item["cnpj"])
                                            for item in filtered_cnpj_items]
                    painel_cnpj_rows = [
                        {
                            "CNPJ": format_cnpj_br(item["cnpj"]),
                            "Sistema": "DJe",
                            "Razão Social": item["label"],
                            "Interessado": item.get("interessado") or "não informado",
                            "Responsável": item.get("responsavel") or "não informado",
                            "Última consulta": ultima_consulta_label(momento),
                        }
                        for item, momento in zip(filtered_cnpj_items, painel_cnpj_momentos)
                    ]
                    painel_cnpj_styler = estilizar_responsavel(pd.DataFrame(painel_cnpj_rows)).apply(
                        estilo_ultima_consulta(painel_cnpj_momentos), axis=None
                    ).map(lambda _: ESTILO_ABRIR_ITEM, subset=["CNPJ"])
                    painel_cnpj_refs = [("CNPJ", item) for item in filtered_cnpj_items]
                    painel_cnpj_chave = chave_da_tabela("painel_cnpj_table", painel_cnpj_refs)
                    cnpj_selection = st.dataframe(
                        painel_cnpj_styler,
                        use_container_width=True,
                        hide_index=True,
                        on_select=abrir_do_painel(painel_cnpj_chave, "CNPJ", painel_cnpj_refs),
                        selection_mode=["multi-row", "single-cell"],
                        key=painel_cnpj_chave,
                        column_config={
                            **colunas_uniformes(painel_cnpj_rows),
                            "CNPJ": st.column_config.TextColumn("CNPJ", help="Clique no CNPJ para abrir a página dele"),
                        },
                    )
                    cnpj_selected_rows = linhas_escolhidas(cnpj_selection)
                with painel_cnpj_toolbar:
                    if filtered_cnpj_items:
                        _botao_selecionar_todos("toolbar_todos_painel_cnpj", painel_cnpj_chave,
                                                len(filtered_cnpj_items), len(cnpj_selected_rows))
                    _botao_excluir_do_painel("toolbar_delete_painel_cnpj",
                                             [("CNPJ", filtered_cnpj_items[i]) for i in cnpj_selected_rows])
                legenda_de_filtros("painel_cnpj_filters", painel_cnpj_campos, len(filtered_cnpj_items),
                                   len(st.session_state.monitored_cnpjs))

                with painel_cnpj_hist_col:
                    _botoes_do_item("painel_cnpj", [("CNPJ", filtered_cnpj_items[i]) for i in cnpj_selected_rows])

    if item_do_aviso:
        # Veio de um aviso: a tabela abre na primeira fonte que trouxe novidade, se alguma trouxe.
        com_novas = next((fonte for fonte, linhas in item_do_aviso["fontes"].items()
                          if novidades.por_ver(item_do_aviso["item"], fonte, linhas)), None)
        abrir_movimentacoes_item(item_do_aviso["kind"], item_do_aviso["item"], com_novas)

elif module == PROCESSOS_CNPJ:
    render_processos_e_cnpj()

elif module == "Links e E-mails":
    st.markdown(
        '<div class="hero"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        '<h1>Links e E-mails</h1>'
        '<div class="lede">Links de acesso, prazos de validade e pedidos de renovação.</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    secao = menu_de_secoes("le_secao", LE_SECOES)

    if secao == LE_SECOES[0]:

        st.markdown('<div class="eyebrow">LINKS DE ACESSO</div>', unsafe_allow_html=True)
        st.caption("Guarde cada link com a validade e o e-mail do órgão, para pedir um novo quando vencer.")

        # Container declarado aqui, mas preenchido só depois da tabela (abaixo), para o lápis
        # de editar já nascer sabendo qual linha está selecionada.
        cred_toolbar = st.container(key="cred_toolbar")
        cred_selected_rows: list[int] = []
        filtered_creds: list[tuple[int, dict]] = []
        cred_campos = [
            ("orgaos", "Órgão", opcoes_de(st.session_state.credenciais, lambda item: item["org"]), True),
            ("status", "Status do link", CATEGORIAS_DO_LINK, True),
        ]

        if not st.session_state.credenciais:
            status("Nenhuma credencial cadastrada ainda.", "warn")
        else:
            filtered_creds = monitorados.filtrar(
                enumerate(st.session_state.credenciais), st.session_state.get("cred_filters"),
                {"orgaos": lambda par: par[1]["org"], "status": lambda par: categoria_do_link(par[1])})

            if not filtered_creds:
                status("Nenhuma credencial encontrada para os filtros selecionados.", "warn")
            else:
                cred_table_rows = [
                    {
                        "Identificador": item.get("nome") or "—",
                        "Órgão": item["org"],
                        "Processo vinculado": item.get("processo") or "Geral",
                        "Link": item.get("link") or None,
                        "Validade": item["validade"].strftime("%d/%m/%Y") if item.get("validade") else "—",
                        "Status": credencial_status(item.get("validade"))[0],
                        "E-mail remetente": ", ".join(item.get("emails") or []) or "—",
                    }
                    for _, item in filtered_creds
                ]
                cred_selection = st.dataframe(
                    cred_table_rows,
                    use_container_width=True,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    key="cred_table",
                    column_config={"Link": st.column_config.LinkColumn("Link", display_text="Abrir ↗")},
                )
                cred_selected_rows = cred_selection.get("selection", {}).get("rows", []) if cred_selection else []
            legenda_de_filtros("cred_filters", cred_campos, len(filtered_creds), len(st.session_state.credenciais))

        if st.button(":material/forward_to_inbox: Solicitar novos links", key="abrir_solicitar_link",
                     disabled=not any(item.get("link") for item in st.session_state.credenciais)):
            # Sem link vencendo, o diálogo pede para escolher qual renovar.
            show_solicitar_link_dialog(escolher=not collect_link_alerts())

        with cred_toolbar:
            botao_de_filtro("toolbar_filter_cred", show_filtrar_links_dialog, "cred_filters", cred_campos)
            if st.button(":material/add:", key="toolbar_add_cred", help="Cadastrar link de acesso"):
                show_add_credencial_dialog()
            if st.button(
                ":material/edit:", key="toolbar_edit_cred", help="Editar credencial e e-mail remetente",
                disabled=not cred_selected_rows,
            ):
                show_edit_credencial_dialog(filtered_creds[cred_selected_rows[0]][0])
            _sel = filtered_creds[cred_selected_rows[0]][1] if cred_selected_rows else None
            _botao_excluir("toolbar_delete_cred", _sel,
                           (_sel.get("nome") or f"{_sel['org']} · {_sel.get('processo') or 'Geral'}") if _sel else "",
                           "credenciais", "Link excluído.")
    else:
        st.markdown('<div class="eyebrow">E-MAILS PADRÃO</div>', unsafe_allow_html=True)
        st.caption("Crie um e-mail para cada cliente ou órgão. Na hora de enviar, você escolhe um da lista.")
        modelos_tab_link, modelos_tab_mov = st.tabs(["Pedido de link", "Aviso de movimentações"])
        with modelos_tab_link:
            render_modelos_email("modelos_link")
        with modelos_tab_mov:
            render_modelos_email("modelos_movimentacao")

        st.markdown('<div class="eyebrow">CONTA PARA ENVIO AUTOMÁTICO</div>', unsafe_allow_html=True)
        st.caption("Conecte a conta Google do escritório para que os pedidos de renovação saiam sozinhos, "
                   "pela sua própria conta. A conta Microsoft vem em breve.")
        _secao_conta_google()

elif module == "Autenticações":
    st.markdown(
        '<div class="hero"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        '<h1>Autenticações</h1>'
        '<div class="lede">A conta de e-mail que envia os pedidos de novos links de acesso.</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="eyebrow">PROVEDOR DE E-MAIL</div>', unsafe_allow_html=True)
    _secao_conta_google()

elif module == "Ajuda":
    st.markdown(
        '<div class="hero"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        '<h1>Ajuda</h1>'
        '<div class="lede">Veja cada tarefa passo a passo ou consulte o guia de cada ferramenta.</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    ajuda_tab_tutoriais, ajuda_tab_documentacao = st.tabs(["Tutoriais", "Documentação"])
    with ajuda_tab_tutoriais:
        render_tutoriais()
    with ajuda_tab_documentacao:
        render_documentacao()

elif module == "Configurações":
    st.markdown(
        '<div class="hero"><div>'
        f'<div class="rotulo-pagina">gestorjus · {html.escape(st.session_state.firm_profile["nome"])}</div>'
        '<h1>Configurações</h1>'
        '<div class="lede">A sua conta, os dados do escritório, os alertas e a aparência.</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    render_configuracoes()


# Ao fim de cada execução completa, grava no banco o que mudou.
_salvar_estado(trazer=not st.session_state["_dialogo_aberto"])
