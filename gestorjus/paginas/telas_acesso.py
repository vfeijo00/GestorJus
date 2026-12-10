"""Telas exibidas antes do app. Quem não entrou vê o site público (site_publico.py) e entra
por uma janela por cima dele: entrar (com e-mail e senha ou com Google), criar conta (com
confirmação por código enviado por e-mail) e esqueci minha senha. Depois vem o onboarding do
1º acesso (cadastro do escritório, em etapas que dá para pular)."""

from __future__ import annotations

import base64
import html
import logging
import math
import re
import time
from typing import Callable, Optional
from urllib.parse import urlsplit

import streamlit as st

from gestorjus.dados import autenticacao
from gestorjus.dados import db
from gestorjus.regras import onboarding
from gestorjus.paginas import site_publico
from gestorjus.dados.config import ler_config

logger = logging.getLogger(__name__)

_EMAIL_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_JANELA = "_acesso_janela"  # janela de acesso aberta: "entrar" ou "criar" (ausente = fechada)
_ETAPA = "_acesso_etapa"  # None (Entrar/Criar conta) ou {"tipo": ..., "email": ...} dentro da janela
_ERRO_GOOGLE = "_acesso_erro_google"  # erro na volta do Google, mostrado na janela de acesso
_NAO_CONFIRMADO = "_acesso_email_nao_confirmado"
_ULTIMO_ENVIO = "_acesso_ultimo_envio"  # {"email": ..., "liberado_em": timestamp}
_AVISO = "_acesso_aviso"  # mensagem de sucesso mostrada uma vez, depois de um rerun
_LINK_GOOGLE = "_acesso_link_google"  # {"url": ..., "criado_em": timestamp}
# Renova o link antes de o segredo guardado no servidor expirar (quem deixa a tela aberta).
_RENOVAR_LINK_GOOGLE_SEGUNDOS = autenticacao.VALIDADE_LOGIN_GOOGLE_SEGUNDOS - 5 * 60

# Logo oficial do Google ("G" colorido), como pedem as diretrizes de marca do botão de login.
LOGO_GOOGLE = (
    '<svg viewBox="0 0 48 48" width="18" height="18" aria-hidden="true">'
    '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 '
    '6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>'
    '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 '
    '7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>'
    '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 '
    '0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>'
    '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 '
    '0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>'
    "</svg>"
)


# --------------------------------------------------------------------------- contador de reenvio

def _registrar_envio(email: str, faltam_segundos: Optional[int] = None) -> None:
    """Marca que um código acabou de ser enviado (ou que o Supabase pediu para esperar
    `faltam_segundos`), para o botão de reenviar só liberar quando o servidor aceitar."""
    espera = autenticacao.INTERVALO_REENVIO_SEGUNDOS if faltam_segundos is None else faltam_segundos
    st.session_state[_ULTIMO_ENVIO] = {"email": email.strip().lower(), "liberado_em": time.time() + espera}


def _segundos_para_reenviar(email: str) -> int:
    envio = st.session_state.get(_ULTIMO_ENVIO)
    if not envio or envio["email"] != email.strip().lower():
        return 0
    return max(0, math.ceil(envio["liberado_em"] - time.time()))


def _enviar_codigo(email: str, enviar: Callable[[str], None]) -> bool:
    """Envia (ou reenvia) um código e liga o contador. Se o Supabase recusar por tempo, o
    contador passa a mostrar quanto falta — o código enviado antes continua valendo."""
    try:
        enviar(email)
    except autenticacao.ErroAutenticacao as exc:
        if exc.espera_segundos is not None:
            _registrar_envio(email, exc.espera_segundos)
            return True
        st.error(str(exc))
        return False
    _registrar_envio(email)
    return True


@st.fragment(run_every=1)
def _contador_reenvio(email: str, chave: str) -> None:
    """Botão desabilitado com a contagem logo abaixo; atualiza a cada segundo só este trecho."""
    restante = _segundos_para_reenviar(email)
    if restante <= 0:
        st.rerun()  # libera o botão "Reenviar código" na página inteira e para o contador
    st.button("Reenviar código", key=chave, disabled=True, width="stretch")
    st.markdown(
        f'<div class="acesso-contador">Você poderá pedir um novo código em <b>{restante} s</b></div>',
        unsafe_allow_html=True,
    )


def _botao_reenviar(email: str, chave: str, enviar: Callable[[str], None]) -> None:
    if _segundos_para_reenviar(email) > 0:
        _contador_reenvio(email, chave)
        return
    if st.button("Reenviar código", key=chave, width="stretch"):
        if _enviar_codigo(email, enviar):
            st.session_state[_AVISO] = "Enviamos um novo código. Ele substitui o anterior."
            st.rerun()


def _mostrar_aviso() -> None:
    aviso = st.session_state.pop(_AVISO, None)
    if aviso:
        st.success(aviso)


# Visual das etapas: usado no onboarding e na janela de editar o perfil do escritório.
_ESTILO_ETAPAS = """<style>
    .acesso-etapa h3 { font:300 26px/1.15 'Newsreader', Georgia, serif; color:var(--ink); letter-spacing:-.01em;
        margin:0 0 .4rem; padding:0; }
    .acesso-etapa p { color:var(--muted); font:14px/1.6 Inter; margin:0 0 .9rem; }
    [class*="st-key-onb_cartao_"] { background:var(--surface); border:1px solid var(--line);
        border-radius:2px; padding:1.6rem 1.7rem 1.3rem; box-shadow:none; }
    [class*="st-key-onb_cartao_"][class*="_avancar"] { animation:onb-entrar-dir .45s cubic-bezier(.2,.8,.2,1) both; }
    [class*="st-key-onb_cartao_"][class*="_voltar"] { animation:onb-entrar-esq .45s cubic-bezier(.2,.8,.2,1) both; }
    [class*="st-key-onb_cartao_"] > div { animation:onb-subir .45s cubic-bezier(.2,.8,.2,1) both; }
    [class*="st-key-onb_cartao_"] > div:nth-child(2) { animation-delay:.04s; }
    [class*="st-key-onb_cartao_"] > div:nth-child(3) { animation-delay:.08s; }
    [class*="st-key-onb_cartao_"] > div:nth-child(4) { animation-delay:.12s; }
    [class*="st-key-onb_cartao_"] > div:nth-child(5) { animation-delay:.16s; }
    [class*="st-key-onb_cartao_"] > div:nth-child(6) { animation-delay:.2s; }
    [class*="st-key-onb_cartao_"] > div:nth-child(n+7) { animation-delay:.24s; }

    .onb-passos { display:flex; align-items:center; gap:.5rem; margin:0 0 1rem; }
    .onb-passo { display:flex; align-items:center; gap:.45rem; color:var(--faint); font:600 12.5px Inter; white-space:nowrap; }
    .onb-bolinha { width:26px; height:26px; border-radius:50%; display:grid; place-items:center; flex:none;
        background:#EDE7DC; color:var(--muted); font:500 12px Inter; transition:all .3s ease; }
    .onb-passo.atual { color:var(--ink); }
    .onb-passo.atual .onb-bolinha { background:var(--teal); color:#fff; animation:onb-pulso 2.6s ease-in-out infinite; }
    .onb-passo.feito { color:var(--teal-dark); }
    .onb-passo.feito .onb-bolinha { background:var(--mint); color:var(--teal-dark); animation:onb-pop .4s ease both; }
    .onb-elo { flex:1; min-width:10px; height:2px; border-radius:2px; background:var(--line); position:relative; overflow:hidden; }
    .onb-elo.feito::after { content:""; position:absolute; inset:0; background:var(--teal);
        transform-origin:left; animation:onb-elo .55s cubic-bezier(.2,.8,.2,1) both; }

    .onb-progresso { display:flex; align-items:center; gap:.8rem; margin:.1rem 0 1.2rem; }
    .onb-barra { flex:1; height:6px; border-radius:2px; background:#EDE7DC; overflow:hidden; }
    .onb-barra-fill { height:100%; width:var(--para); border-radius:2px;
        background:linear-gradient(90deg, var(--teal), var(--teal)); transition:width .5s cubic-bezier(.2,.8,.2,1);
        animation:onb-encher .7s cubic-bezier(.2,.8,.2,1) both; }
    .onb-progresso .onb-pct { font:600 11.5px Inter; color:var(--muted); white-space:nowrap; }
    .onb-progresso.completo .onb-pct { color:var(--teal-dark); }
    .onb-progresso.completo .onb-barra-fill { background:linear-gradient(90deg, var(--teal), var(--teal), var(--teal));
        background-size:200% 100%; animation:onb-encher .7s cubic-bezier(.2,.8,.2,1) both, onb-brilho 2.4s linear infinite; }

    .onb-rotulo { display:flex; align-items:center; gap:.45rem; font:500 13px Inter; color:var(--ink); margin:.7rem 0 .3rem; }
    .onb-opcional { font:500 10.5px Inter; color:var(--muted); background:#EFE9DE; border-radius:2px; padding:.08rem .5rem; }
    .onb-ok { width:17px; height:17px; border-radius:50%; background:var(--teal); color:#fff; display:inline-grid;
        place-items:center; font:600 10px Inter; animation:onb-pop .32s ease both; }
    .onb-dica { color:var(--muted); font:12px/1.5 Inter; margin:-.15rem 0 .45rem; }
    .onb-erro { color:#b4472f; font:600 12px Inter; margin:-.35rem 0 .3rem; animation:onb-subir .25s ease both; }
    .onb-logo { width:56px; height:56px; border-radius:2px; object-fit:contain; background:#F3EEE5;
        border:1px solid var(--line); animation:onb-pop .35s ease both; }
    [class*="st-key-onb_cartao_"] [data-testid="stFileUploaderDropzone"] { border-radius:2px;
        border:1px dashed transparent; background:#F3EEE5; transition:border-color .15s, background .15s; }
    [class*="st-key-onb_cartao_"] [data-testid="stFileUploaderDropzone"]:hover { border-color:var(--teal); background:var(--mint); }
    .st-key-onb_monitorar_cnpj_wrap { margin-top:.5rem; padding:.7rem .9rem; border-radius:2px; background:var(--mint);
        animation:onb-subir .3s ease both; }
    [class*="st-key-onb_convite_"] { padding:.85rem 1rem; border:1px solid var(--line); border-radius:2px;
        background:var(--surface); justify-content:space-between; transition:border-color .15s, box-shadow .15s; }
    [class*="st-key-onb_convite_"]:hover { border-color:var(--teal); box-shadow:var(--shadow-sm); }
    .onb-convite-nome { font:400 20px/1.15 'Newsreader', Georgia, serif; color:var(--ink); margin-bottom:.2rem; }
    .onb-convite .onb-dica { margin:0; }

    [class*="st-key-onb_cartao_"] [data-testid="stButtonGroup"] button { border-radius:2px !important;
        border:1px solid var(--line-strong) !important; background:var(--surface) !important;
        transition:border-color .18s ease, background .18s ease, transform .18s ease, box-shadow .18s ease; }
    [class*="st-key-onb_cartao_"] [data-testid="stButtonGroup"] button:hover { border-color:var(--teal) !important;
        transform:translateY(-1px); box-shadow:var(--shadow-sm); }
    [class*="st-key-onb_cartao_"] button[data-selected="true"] { background:var(--mint) !important;
        border-color:var(--teal) !important; animation:onb-pop .28s ease both; }
    [class*="st-key-onb_cartao_"] button[data-selected="true"] p,
    [class*="st-key-onb_cartao_"] button[data-selected="true"] span { color:var(--teal-dark) !important; font-weight:700; }

    .st-key-onb_rodape { margin-top:.4rem; }
    .st-key-onb_rodape button p, .st-key-onb_rodape button span { color:var(--muted) !important; font-weight:600; }
    .st-key-onb_rodape button:hover p, .st-key-onb_rodape button:hover span { color:var(--teal-dark) !important; }

    @keyframes onb-entrar-dir { from { opacity:0; transform:translateX(22px); } to { opacity:1; transform:none; } }
    @keyframes onb-entrar-esq { from { opacity:0; transform:translateX(-22px); } to { opacity:1; transform:none; } }
    @keyframes onb-subir { from { opacity:0; transform:translateY(8px); } to { opacity:1; transform:none; } }
    @keyframes onb-pop { 0% { transform:scale(.6); opacity:0; } 60% { transform:scale(1.12); opacity:1; } 100% { transform:scale(1); } }
    @keyframes onb-pulso { 0%,100% { box-shadow:0 0 0 4px var(--mint); } 50% { box-shadow:0 0 0 7px rgba(236,238,223,.5); } }
    @keyframes onb-elo { from { transform:scaleX(0); } to { transform:scaleX(1); } }
    @keyframes onb-encher { from { width:var(--de); } }
    @keyframes onb-brilho { from { background-position:200% 0; } to { background-position:0 0; } }
    .onb-passo:not(.atual) .onb-passo-nome { display:none; }  /* 5 etapas: só o nome da atual cabe */
    @media (prefers-reduced-motion: reduce) {
        [class*="st-key-onb_cartao_"], [class*="st-key-onb_cartao_"] *, .onb-barra-fill { animation:none !important; transition:none !important; }
    }
    /* Na janela de editar o perfil, a própria janela já é o cartão. */
    [role="dialog"] [class*="st-key-onb_cartao_"] { border:none; padding:0; background:transparent; }
    [role="dialog"] [data-testid="stDialogContent"], [role="dialog"] { overflow-x:hidden; }
</style>"""


def _estilo() -> None:
    st.markdown(_ESTILO_ETAPAS, unsafe_allow_html=True)
    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"],
        button[data-testid="stExpandSidebarButton"] { display:none !important; }
        .acesso-marca { text-align:center; margin:3.2rem 0 1.6rem; }
        .acesso-marca img { height:64px; width:auto; }
        .acesso-marca h1 { font:400 44px/1 'Newsreader', Georgia, serif; color:var(--ink); letter-spacing:-.025em;
            margin:.9rem 0 .5rem; padding:0; }
        .acesso-marca .lede { margin:0 auto; text-align:center; }
        .acesso-divisor { display:flex; align-items:center; gap:.75rem; color:var(--faint);
            font:600 10.5px Inter; letter-spacing:1.2px; text-transform:uppercase; margin:1.1rem 0 .8rem; }
        .acesso-divisor::before, .acesso-divisor::after { content:""; flex:1; height:1px; background:var(--line); }
        .acesso-contador { color:var(--muted); font:12.5px Inter; text-align:center; margin-top:-.4rem; }
        .acesso-contador b { color:var(--ink); font-variant-numeric:tabular-nums; }
        a.acesso-google { display:flex; align-items:center; justify-content:center; gap:.65rem;
            min-height:2.5rem; padding:.45rem .9rem; border-radius:.5rem; box-sizing:border-box;
            background:var(--surface); border:1px solid var(--line-strong); color:var(--ink) !important;
            font:600 14px Inter; text-decoration:none !important; transition:border-color .15s, box-shadow .15s; }
        a.acesso-google:hover { border-color:var(--teal); box-shadow:var(--shadow-sm); }
        a.acesso-google:focus-visible { outline:2px solid var(--teal); outline-offset:2px; }
        a.acesso-google svg { flex:none; }

        /* ---- Janela de acesso (st.dialog por cima do site) ---- */
        div:has(> [role="dialog"]) { border-radius:2px !important; }
        [role="dialog"] h2 { justify-content:center; }
        [role="dialog"] h2 p { text-align:center; font:300 30px/1.1 'Newsreader', Georgia, serif !important; letter-spacing:-.01em;
            color:var(--ink); }
        .acesso-sub { text-align:center; color:var(--muted); font:500 14.5px/1.55 Inter; margin:-.4rem .4rem 1.3rem; }
        .acesso-sub b { color:var(--ink); }
        [role="dialog"] .stButton > button:not([kind="tertiary"]),
        [role="dialog"] .stFormSubmitButton > button { border-radius:0; min-height:2.9rem; box-shadow:none; }
        [role="dialog"] .stFormSubmitButton > button[kind="primaryFormSubmit"] { background:var(--teal); border-color:var(--teal); }
        [role="dialog"] .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover { background:var(--teal-dark); border-color:var(--teal-dark); }
        [role="dialog"] .stFormSubmitButton > button[kind="primaryFormSubmit"] p { color:var(--paper) !important; }
        [role="dialog"] a.acesso-google { border-radius:0; min-height:2.9rem; }
        [role="dialog"] a.acesso-google:hover { border-color:var(--ink); }
        [role="dialog"] div[data-testid="stForm"] { border:none !important; box-shadow:none !important;
            padding:0 !important; background:transparent !important; }
        /* Campos retos, fundo claro e contorno fino. */
        [role="dialog"] [data-testid="stTextInputRootElement"] { border-radius:0 !important; min-height:2.9rem;
            padding:0 .6rem; background:var(--surface) !important; border:1px solid var(--line-strong) !important; }
        [role="dialog"] [data-testid="stTextInputRootElement"] * { background:transparent !important; }
        [role="dialog"] .stTextInput input { border-radius:0 !important; font:400 15px Inter; }
        [role="dialog"] [data-testid="stTextInputRootElement"]:focus-within { border-color:var(--teal) !important;
            box-shadow:0 0 0 3px var(--mint) !important; }
        .acesso-regra { color:var(--faint); font:500 12px/1.45 Inter; margin:-.4rem .9rem .2rem; }
        .st-key-acesso_trocar_modo { justify-content:center; gap:.3rem; margin-top:.4rem; }
        .st-key-acesso_trocar_modo p { color:var(--muted); font:500 14px Inter; margin:0 !important; }
        .st-key-acesso_trocar_modo [data-testid="stMarkdownContainer"] { margin-bottom:0; }
        .st-key-acesso_trocar_modo button { min-height:0; padding:0; }
        .st-key-acesso_trocar_modo button p { color:var(--ink) !important; font-weight:700; text-decoration:underline; }
        .st-key-acesso_esqueci { margin-top:-.7rem; margin-bottom:-.6rem; }
        .st-key-acesso_esqueci button p { color:var(--muted) !important; font-size:13px; }

        /* Cartões das telas de acesso: linha fina, cantos retos, sem sombra. */
        div[data-testid="stForm"] { border:1px solid var(--line) !important; border-radius:2px !important;
            background:var(--surface) !important; padding:1.3rem 1.3rem .5rem !important; box-shadow:none; }

        /* Foco dos campos na cor do app (o padrão do Streamlit é vermelho). */
        .stTextInput [data-baseweb="input"]:focus-within, .stSelectbox [data-baseweb="select"] > div:focus-within {
            border-color:var(--teal) !important; box-shadow:0 0 0 3px var(--mint) !important; }
        .stTextInput [data-baseweb="input"], .stSelectbox [data-baseweb="select"] > div { transition:border-color .15s, box-shadow .15s; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _marca(logo_uri: str, subtitulo: str) -> None:
    st.markdown(
        f'<div class="acesso-marca"><img src="{logo_uri}" alt="" /><h1>gestorjus</h1>'
        f'<div class="lede">{html.escape(subtitulo)}</div></div>',
        unsafe_allow_html=True,
    )


def _titulo_etapa(titulo: str, texto_html: str) -> None:
    st.markdown(f'<div class="acesso-etapa"><h3>{html.escape(titulo)}</h3><p>{texto_html}</p></div>',
                unsafe_allow_html=True)


def _ir_para(etapa: dict | None) -> None:
    if etapa is None:
        st.session_state.pop(_ETAPA, None)
    else:
        st.session_state[_ETAPA] = etapa
    st.session_state.pop(_NAO_CONFIRMADO, None)
    st.rerun()


def _texto_janela(texto_html: str) -> None:
    st.markdown(f'<div class="acesso-sub">{texto_html}</div>', unsafe_allow_html=True)


def abrir_acesso(modo: str) -> None:
    """Abre a janela de acesso em "entrar" ou "criar" (usado pelos botões do site)."""
    st.session_state[_JANELA] = modo
    st.session_state.pop(_ETAPA, None)
    st.session_state.pop(_NAO_CONFIRMADO, None)


def _fechar_acesso() -> None:
    for chave in (_JANELA, _ETAPA, _NAO_CONFIRMADO, _ERRO_GOOGLE):
        st.session_state.pop(chave, None)


def _iniciar_sessao(usuario: autenticacao.UsuarioAutenticado) -> None:
    perfil = db.garantir_perfil(usuario.id, usuario.email, usuario.nome)
    _fechar_acesso()
    st.session_state["_usuario"] = {"id": usuario.id, "email": usuario.email, "nome": perfil["nome"] or usuario.nome}
    st.session_state["_perfil"] = perfil
    st.rerun()


# --------------------------------------------------------------------------- Entrar / Criar conta

def _form_entrar() -> None:
    with st.form("acesso_form_entrar", border=False):
        email = st.text_input("E-mail", key="acesso_entrar_email", autocomplete="email",
                              placeholder="Endereço de e-mail", label_visibility="collapsed")
        senha = st.text_input("Senha", type="password", key="acesso_entrar_senha", autocomplete="current-password",
                              placeholder="Senha", label_visibility="collapsed")
        enviar = st.form_submit_button("Entrar", type="primary", width="stretch")
    if enviar:
        st.session_state.pop(_NAO_CONFIRMADO, None)
        if not email.strip() or not senha:
            st.warning("Informe o e-mail e a senha.")
        else:
            try:
                with st.spinner("Entrando..."):
                    usuario = autenticacao.entrar(email, senha)
            except autenticacao.ErroAutenticacao as exc:
                if exc.codigo == "email_not_confirmed":
                    st.session_state[_NAO_CONFIRMADO] = email.strip()
                else:
                    st.error(str(exc))
            else:
                _iniciar_sessao(usuario)

    email_pendente = st.session_state.get(_NAO_CONFIRMADO)
    if email_pendente:
        st.warning("Este e-mail ainda não foi confirmado. Enviamos um código no cadastro; se não o encontrar, "
                   "peça um novo.")
        if st.button("Confirmar meu e-mail", key="acesso_ir_confirmar", width="stretch"):
            if _enviar_codigo(email_pendente, autenticacao.reenviar_codigo_cadastro):
                _ir_para({"tipo": "confirmar", "email": email_pendente})

    with st.container(key="acesso_esqueci", horizontal=True, horizontal_alignment="right"):
        if st.button("Esqueci minha senha", key="acesso_esqueci_botao", type="tertiary"):
            _ir_para({"tipo": "recuperar"})


def _form_criar_conta() -> None:
    with st.form("acesso_form_criar", border=False):
        nome = st.text_input("Seu nome", key="acesso_criar_nome", autocomplete="name",
                             placeholder="Seu nome", label_visibility="collapsed")
        email = st.text_input("E-mail", key="acesso_criar_email", autocomplete="email",
                              placeholder="Endereço de e-mail", label_visibility="collapsed")
        senha = st.text_input("Senha", type="password", key="acesso_criar_senha", autocomplete="new-password",
                              placeholder="Senha", label_visibility="collapsed")
        st.markdown(f'<div class="acesso-regra">{html.escape(autenticacao.DESCRICAO_SENHA)}</div>',
                    unsafe_allow_html=True)
        confirmar = st.text_input("Confirmar senha", type="password", key="acesso_criar_confirmar",
                                  autocomplete="new-password", placeholder="Confirmar senha",
                                  label_visibility="collapsed")
        enviar = st.form_submit_button("Criar conta", type="primary", width="stretch")
    if not enviar:
        return
    if not nome.strip():
        st.warning("Informe seu nome.")
        return
    if not _EMAIL_VALIDO.match(email.strip()):
        st.warning("Informe um e-mail válido.")
        return
    if autenticacao.problemas_senha(senha):
        st.warning(autenticacao.mensagem_senha_fraca(senha))
        return
    if senha != confirmar:
        st.warning("As senhas não conferem.")
        return
    try:
        with st.spinner("Criando conta..."):
            resultado = autenticacao.cadastrar(email, senha, nome, redirecionar_para=ler_config("APP_URL"))
    except autenticacao.ErroAutenticacao as exc:
        st.error(str(exc))
        return
    if resultado.precisa_confirmar_email:
        _registrar_envio(email)
        _ir_para({"tipo": "confirmar", "email": email.strip()})
    _iniciar_sessao(resultado.usuario)


# --------------------------------------------------------------------------- login com Google

def endereco_app() -> str:
    """Endereço do app para onde o Google (via Supabase) devolve o usuário."""
    configurado = ler_config("APP_URL")
    if configurado:
        return configurado
    partes = urlsplit(st.context.url or "")
    return f"{partes.scheme}://{partes.netloc}" if partes.netloc else "http://localhost:8501"


def _processar_retorno_google() -> None:
    """Na volta do Google a URL traz ?google=<id>&code=<código>: conclui o login e limpa a URL."""
    parametros = st.query_params
    fluxo = parametros.get(autenticacao.PARAMETRO_RETORNO_GOOGLE)
    codigo = parametros.get("code")
    if not fluxo and not codigo:
        return
    erro = parametros.get("error_description") or parametros.get("error")
    st.query_params.clear()
    st.session_state.pop(_LINK_GOOGLE, None)  # o link usado não vale mais; gera outro se precisar
    if not fluxo or not codigo:
        # Cancelado na tela do Google, ou endereço de retorno fora da lista do Supabase.
        logger.info("Login com Google não concluído (fluxo=%s, código=%s, erro=%s)", bool(fluxo), bool(codigo), erro)
        abrir_acesso("entrar")
        st.session_state[_ERRO_GOOGLE] = "O login com Google não foi concluído. Tente de novo."
        return
    try:
        with st.spinner("Entrando com Google..."):
            usuario = autenticacao.entrar_com_google(fluxo, codigo)
    except autenticacao.ErroAutenticacao as exc:
        abrir_acesso("entrar")
        st.session_state[_ERRO_GOOGLE] = str(exc)
        return
    _iniciar_sessao(usuario)


def _link_google() -> Optional[str]:
    link = st.session_state.get(_LINK_GOOGLE)
    if link and time.time() - link["criado_em"] < _RENOVAR_LINK_GOOGLE_SEGUNDOS:
        return link["url"]
    try:
        url = autenticacao.iniciar_login_google(endereco_app())
    except autenticacao.ErroAutenticacao:
        return None
    st.session_state[_LINK_GOOGLE] = {"url": url, "criado_em": time.time()}
    return url


def _no_streamlit_cloud() -> bool:
    host = urlsplit(st.context.url or "").hostname or ""
    return host.endswith(".streamlit.app")


def _botao_google() -> None:
    url = _link_google() if autenticacao.configurado() else None
    if not url:
        st.button("Continuar com Google", key="acesso_google", disabled=True, width="stretch",
                  help="O login com Google não está disponível no momento.")
        return
    # O Google não aceita login dentro de iframe. Localmente o link troca a própria página
    # (target="_top"). No Streamlit Cloud o app roda num iframe que bloqueia essa troca sem
    # avisar, mas permite abrir outra aba: lá o login segue numa aba nova.
    alvo = "_blank" if _no_streamlit_cloud() else "_top"
    st.markdown(
        f'<a class="acesso-google" href="{html.escape(url)}" target="{alvo}" rel="noopener">'
        f"{LOGO_GOOGLE}<span>Continuar com Google</span></a>",
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- etapas com código

def _etapa_confirmar(email: str) -> None:
    _texto_janela(
        f"Enviamos um código para <b>{html.escape(email)}</b>. Digite-o abaixo para ativar sua conta. "
        "Se não encontrar, confira a caixa de spam."
    )
    _mostrar_aviso()
    with st.form("acesso_form_codigo_cadastro", border=False):
        codigo = st.text_input("Código", max_chars=10, key="acesso_codigo_cadastro", autocomplete="one-time-code")
        enviar = st.form_submit_button("Confirmar", type="primary", width="stretch")
    if enviar:
        if not autenticacao.codigo_valido(codigo):
            st.warning("Digite o código numérico que chegou no seu e-mail.")
        else:
            try:
                with st.spinner("Confirmando..."):
                    usuario = autenticacao.confirmar_cadastro(email, codigo)
            except autenticacao.ErroAutenticacao as exc:
                st.error(str(exc))
            else:
                _iniciar_sessao(usuario)

    reenviar_col, voltar_col = st.columns(2)
    with reenviar_col:
        _botao_reenviar(email, "acesso_reenviar_cadastro", autenticacao.reenviar_codigo_cadastro)
    with voltar_col:
        if st.button("Voltar", key="acesso_voltar_cadastro", width="stretch"):
            _ir_para(None)


def _etapa_recuperar() -> None:
    _texto_janela("Informe o e-mail da sua conta. Vamos enviar um código para você criar uma nova senha.")
    with st.form("acesso_form_recuperar", border=False):
        email = st.text_input("E-mail", key="acesso_recuperar_email", autocomplete="email")
        enviar = st.form_submit_button("Enviar código de recuperação", type="primary", width="stretch")
    if enviar:
        if not _EMAIL_VALIDO.match(email.strip()):
            st.warning("Informe um e-mail válido.")
        else:
            with st.spinner("Enviando código..."):
                enviado = _enviar_codigo(email.strip(), autenticacao.enviar_codigo_recuperacao)
            if enviado:
                _ir_para({"tipo": "recuperar_codigo", "email": email.strip()})
    if st.button("Voltar", key="acesso_voltar_recuperar", width="stretch"):
        _ir_para(None)


def _etapa_recuperar_codigo(email: str) -> None:
    _texto_janela(
        f"Se houver uma conta com <b>{html.escape(email)}</b>, enviamos um código para ela. Digite o código e "
        "a nova senha."
    )
    _mostrar_aviso()
    with st.form("acesso_form_nova_senha", border=False):
        codigo = st.text_input("Código", max_chars=10, key="acesso_codigo_recuperar", autocomplete="one-time-code")
        nova = st.text_input("Nova senha", type="password", key="acesso_nova_senha", autocomplete="new-password",
                             help=autenticacao.DESCRICAO_SENHA)
        confirmar = st.text_input("Confirmar nova senha", type="password", key="acesso_nova_senha_confirmar",
                                  autocomplete="new-password")
        enviar = st.form_submit_button("Trocar senha e entrar", type="primary", width="stretch")
    if enviar:
        if not autenticacao.codigo_valido(codigo):
            st.warning("Digite o código numérico que chegou no seu e-mail.")
        elif autenticacao.problemas_senha(nova):
            st.warning(autenticacao.mensagem_senha_fraca(nova))
        elif nova != confirmar:
            st.warning("As senhas não conferem.")
        else:
            try:
                with st.spinner("Trocando a senha..."):
                    usuario = autenticacao.redefinir_senha(email, codigo, nova)
            except autenticacao.ErroAutenticacao as exc:
                st.error(str(exc))
            else:
                _iniciar_sessao(usuario)

    reenviar_col, voltar_col = st.columns(2)
    with reenviar_col:
        _botao_reenviar(email, "acesso_reenviar_recuperar", autenticacao.enviar_codigo_recuperacao)
    with voltar_col:
        if st.button("Voltar", key="acesso_voltar_nova_senha", width="stretch"):
            _ir_para(None)


# --------------------------------------------------------------------------- telas

_TITULOS_JANELA = {
    "entrar": "Entre na sua conta",
    "criar": "Crie sua conta",
    "confirmar": "Confirme seu e-mail",
    "recuperar": "Esqueci minha senha",
    "recuperar_codigo": "Crie uma nova senha",
}


def _trocar_modo(pergunta: str, rotulo: str, modo: str) -> None:
    with st.container(key="acesso_trocar_modo", horizontal=True, vertical_alignment="center"):
        st.markdown(html.escape(pergunta))
        if st.button(rotulo, key="acesso_trocar_modo_botao", type="tertiary"):
            abrir_acesso(modo)
            st.rerun()  # a página inteira, para a janela trocar de título


def _conteudo_janela(modo: str, etapa: dict) -> None:
    if not autenticacao.configurado():
        st.warning("O login ainda não foi configurado pelo administrador do sistema.")
    if modo == "confirmar":
        _etapa_confirmar(etapa["email"])
        return
    if modo == "recuperar":
        _etapa_recuperar()
        return
    if modo == "recuperar_codigo":
        _etapa_recuperar_codigo(etapa["email"])
        return

    criar = modo == "criar"
    _texto_janela("Comece a organizar o seu escritório em poucos minutos." if criar
                  else "Acompanhe processos, prazos e acessos do escritório em um só lugar.")
    erro_google = st.session_state.pop(_ERRO_GOOGLE, None)
    if erro_google:
        st.error(erro_google)
    _botao_google()
    st.markdown('<div class="acesso-divisor">ou</div>', unsafe_allow_html=True)
    if criar:
        _form_criar_conta()
        _trocar_modo("Já tem uma conta?", "Entrar", "entrar")
    else:
        _form_entrar()
        _trocar_modo("Ainda não tem conta?", "Criar conta", "criar")


def render_pagina_acesso(logo_uri: str) -> None:
    """Site público com a janela de acesso por cima, quando aberta."""
    _estilo()
    _processar_retorno_google()
    site_publico.render(logo_uri, abrir_acesso)

    etapa = st.session_state.get(_ETAPA) or {}
    modo = etapa.get("tipo") or st.session_state.get(_JANELA)
    if modo in _TITULOS_JANELA:
        # Reaberta a cada execução enquanto o estado disser que está aberta; fechar no X ou no
        # Esc limpa o estado (on_dismiss) para ela não voltar.
        janela = st.dialog(_TITULOS_JANELA[modo], width="small", on_dismiss=_fechar_acesso)(_conteudo_janela)
        janela(modo, etapa)


# --------------------------------------------------------------------------- onboarding (1º acesso)
# Etapas curtas, quase tudo opcional e com escolhas de um clique. Os campos guardam o valor
# entre etapas (persist_state="session"), e a pessoa pode pular a qualquer momento: o
# escritório é criado com o que já foi preenchido.

_ONB_ETAPA = "_onb_etapa"
_ONB_DIRECAO = "_onb_direcao"  # "avancar" ou "voltar": decide de que lado o cartão entra
_ONB_PROGRESSO_ANTERIOR = "_onb_progresso_anterior"
_ONB_TENTOU_AVANCAR = "_onb_tentou_avancar"
_ONB_LOGO = "_onb_logo"  # data URL do logo enviado
_ONB_LOGO_ERRO = "_onb_logo_erro"
_ONB_CONVITES = "_onb_convites_recebidos"  # convites para o e-mail de quem está entrando
_ONB_CRIAR_NOVO = "_onb_criar_novo"  # recusou os convites e quer criar o próprio escritório
# Lido pelo app ao montar o estado inicial do escritório novo (logo e CNPJ monitorado).
EXTRAS_PRIMEIRO_ACESSO = "_extras_primeiro_acesso"

_ETAPAS_ONB = (
    ("Escritório", "Comece pelo básico",
     "Só o nome do escritório é necessário. O resto ajuda o gestorjus a se ajustar a vocês."),
    ("Tamanho", "Qual é o tamanho do escritório?",
     "Escolha a faixa mais próxima — não precisa ser exato."),
    ("Atuação", "Em que vocês atuam?",
     "Áreas e estado principal. O CNPJ é opcional."),
    ("Rotina", "Como é o dia a dia de vocês?",
     "Os sistemas do dia a dia, onde estão os processos e o que resolver primeiro."),
    ("Equipe", "Quem mais trabalha com você?",
     "Convide colegas para usar o gestorjus no mesmo escritório. Dá para fazer isso depois."),
)

_ICONES_PRIORIDADE = {
    "carteira": ":material/folder_open:",
    "monitoramento": ":material/gavel:",
    "painel": ":material/space_dashboard:",
    "alertas": ":material/notifications_active:",
    "comprovante": ":material/task_alt:",
}


def _dados_onboarding(usuario: dict) -> onboarding.DadosOnboarding:
    ss = st.session_state
    return onboarding.DadosOnboarding(
        nome_escritorio=ss.get("onb_nome_escritorio") or "",
        nome_usuario=ss.get("onb_nome_usuario", usuario.get("nome") or "") or "",
        cargo=ss.get("onb_cargo"),
        faixa_advogados=ss.get("onb_faixa_advogados"),
        faixa_funcionarios=ss.get("onb_faixa_funcionarios"),
        faixa_clientes=ss.get("onb_faixa_clientes"),
        areas_atuacao=list(ss.get("onb_areas_atuacao") or []),
        uf=ss.get("onb_uf"),
        cnpj=ss.get("onb_cnpj") or "",
        sistemas=list(ss.get("onb_sistemas") or []),
        orgaos=list(ss.get("onb_orgaos") or []),
        oab_numero=ss.get("onb_oab_numero") or "",
        oab_uf=ss.get("onb_oab_uf"),
        prioridade=ss.get("onb_prioridade"),
        convites=ss.get("onb_convites") or "",
    )


def _passos_html(atual: int, etapas: tuple) -> str:
    partes = []
    for indice, (rotulo, *_resto) in enumerate(etapas):
        if indice:
            partes.append(f'<span class="onb-elo{" feito" if indice <= atual else ""}"></span>')
        estado = "feito" if indice < atual else "atual" if indice == atual else ""
        marca = "✓" if indice < atual else str(indice + 1)
        partes.append(f'<div class="onb-passo {estado}"><span class="onb-bolinha">{marca}</span>'
                      f'<span class="onb-passo-nome">{html.escape(rotulo)}</span></div>')
    return '<div class="onb-passos">' + "".join(partes) + "</div>"


def _progresso_html(de: int, para: int) -> str:
    completo = para >= 100
    texto = "Perfil completo ✓" if completo else f"{para}% do perfil"
    return (f'<div class="onb-progresso{" completo" if completo else ""}"><div class="onb-barra">'
            f'<div class="onb-barra-fill" style="--de:{de}%;--para:{para}%"></div></div>'
            f'<span class="onb-pct">{texto}</span></div>')


def _cabecalho_cartao(etapas: tuple, etapa: int, progresso: float) -> None:
    """Passos, barra de progresso e título da etapa."""
    para = round(progresso * 100)
    de = st.session_state.get(_ONB_PROGRESSO_ANTERIOR, para)
    st.session_state[_ONB_PROGRESSO_ANTERIOR] = para
    st.markdown(_passos_html(etapa, etapas) + _progresso_html(de, para), unsafe_allow_html=True)
    _, titulo, texto = etapas[etapa]
    _titulo_etapa(titulo, html.escape(texto))


def _rotulo(texto: str, preenchido: bool, *, opcional: bool = False, dica: str = "") -> None:
    extra = '<span class="onb-opcional">opcional</span>' if opcional else ""
    marca = '<span class="onb-ok">✓</span>' if preenchido else ""
    dica_html = f'<div class="onb-dica">{html.escape(dica)}</div>' if dica else ""
    st.markdown(f'<div class="onb-rotulo">{html.escape(texto)}{extra}{marca}</div>{dica_html}',
                unsafe_allow_html=True)


def _erro_campo(mensagem: Optional[str]) -> None:
    if mensagem:
        st.markdown(f'<div class="onb-erro">{html.escape(mensagem)}</div>', unsafe_allow_html=True)


def _escolha(chave: str, opcoes: dict, *, multipla: bool = False, icones: Optional[dict] = None) -> None:
    def rotulo(codigo):
        texto = opcoes[codigo][0] if isinstance(opcoes[codigo], tuple) else opcoes[codigo]
        return f"{icones[codigo]} {texto}" if icones else texto

    st.pills(
        chave, list(opcoes), selection_mode="multi" if multipla else "single", format_func=rotulo,
        key=chave, label_visibility="collapsed", persist_state="session",
    )


def _receber_logo() -> None:
    """on_change do envio do logo: guarda como data URL (fica no estado do escritório)."""
    arquivo = st.session_state.get("onb_logo_arquivo")
    st.session_state.pop(_ONB_LOGO_ERRO, None)
    if arquivo is None:
        return
    conteudo = arquivo.getvalue()
    if len(conteudo) > onboarding.LOGO_MAX_BYTES:
        st.session_state[_ONB_LOGO_ERRO] = "O logo pode ter até 2 MB."
        return
    tipo = arquivo.type if arquivo.type in ("image/png", "image/jpeg") else "image/png"
    st.session_state[_ONB_LOGO] = f"data:{tipo};base64,{base64.b64encode(conteudo).decode('ascii')}"


def _etapa_onb_escritorio(dados: onboarding.DadosOnboarding, *, editando: bool = False, admin: bool = True) -> None:
    _rotulo("Nome do escritório", bool(dados.nome_escritorio.strip()))
    st.text_input("Nome do escritório", key="onb_nome_escritorio", placeholder="Ex.: Silva & Souza Advogados",
                  label_visibility="collapsed", live="400ms", persist_state="session", disabled=not admin)
    if st.session_state.get(_ONB_TENTOU_AVANCAR) and not dados.nome_escritorio.strip():
        _erro_campo("Informe o nome do escritório." if editando
                    else "Informe o nome do escritório para continuar — ou pule e faça isso depois.")
    _rotulo("Seu nome", bool(dados.nome_usuario.strip()))
    st.text_input("Seu nome", key="onb_nome_usuario",
                  label_visibility="collapsed", live="400ms", persist_state="session", autocomplete="name")
    _rotulo("Seu cargo", dados.cargo is not None)
    _escolha("onb_cargo", onboarding.CARGOS)
    if editando:
        erros = dados.problemas()
        _rotulo("Sua OAB", bool(dados.oab_numero.strip()) and not {"oab_numero", "oab_uf"} & set(erros), opcional=True)
        numero_col, uf_col = st.columns([2, 1])
        with numero_col:
            st.text_input("Número da OAB", key="onb_oab_numero", placeholder="Número", max_chars=10,
                          label_visibility="collapsed", persist_state="session")
        with uf_col:
            st.selectbox("UF da OAB", onboarding.UFS, index=None, placeholder="UF", key="onb_oab_uf",
                         label_visibility="collapsed", persist_state="session")
        _erro_campo(erros.get("oab_numero") or erros.get("oab_uf"))

    logo = st.session_state.get(_ONB_LOGO)
    _rotulo("Logo do escritório", bool(logo), opcional=True)
    if logo:
        with st.container(key="onb_logo_previa", horizontal=True, vertical_alignment="center"):
            st.markdown(f'<img class="onb-logo" src="{logo}" alt="" />', unsafe_allow_html=True)
            if st.button("Remover logo", key="onb_logo_remover", type="tertiary", icon=":material/close:"):
                st.session_state.pop(_ONB_LOGO, None)
                st.rerun(scope="fragment")
    else:
        st.file_uploader("Logo do escritório", type=["png", "jpg", "jpeg"], key="onb_logo_arquivo",
                         on_change=_receber_logo, label_visibility="collapsed", max_upload_size=2)
        _erro_campo(st.session_state.get(_ONB_LOGO_ERRO))


def _etapa_onb_porte(dados: onboarding.DadosOnboarding) -> None:
    _rotulo("Advogados no escritório", dados.faixa_advogados is not None)
    _escolha("onb_faixa_advogados", onboarding.FAIXAS_ADVOGADOS)
    _rotulo("Equipe total", dados.faixa_funcionarios is not None,
            dica="Contando advogados, estagiários e equipe de apoio.")
    _escolha("onb_faixa_funcionarios", onboarding.FAIXAS_FUNCIONARIOS)
    _rotulo("Clientes ativos", dados.faixa_clientes is not None)
    _escolha("onb_faixa_clientes", onboarding.FAIXAS_CLIENTES)


def _etapa_onb_atuacao(dados: onboarding.DadosOnboarding, djen_ativo: bool) -> None:
    erros = dados.problemas()
    _rotulo("Áreas de atuação", bool(dados.areas_atuacao), dica="Escolha quantas quiser.")
    _escolha("onb_areas_atuacao", {area: area for area in onboarding.AREAS_ATUACAO}, multipla=True)
    _rotulo("Estado principal", dados.uf is not None)
    st.selectbox("Estado principal", onboarding.UFS, index=None, placeholder="Selecione a UF", key="onb_uf",
                 label_visibility="collapsed", persist_state="session")
    _rotulo("CNPJ", onboarding.cnpj_valido(dados.cnpj), opcional=True)
    st.text_input("CNPJ", key="onb_cnpj", placeholder="00.000.000/0000-00", label_visibility="collapsed",
                  max_chars=18, persist_state="session")
    _erro_campo(erros.get("cnpj"))
    if djen_ativo and onboarding.cnpj_valido(dados.cnpj):
        with st.container(key="onb_monitorar_cnpj_wrap"):
            st.toggle("Acompanhar as publicações deste CNPJ no Diário (DJEN)", value=True,
                      key="onb_monitorar_cnpj", persist_state="session")


def _etapa_onb_rotina(dados: onboarding.DadosOnboarding, *, editando: bool = False) -> None:
    _rotulo("Quais sistemas fazem parte do seu dia a dia?", bool(dados.sistemas), dica="Escolha quantos quiser.")
    _escolha("onb_sistemas", onboarding.SISTEMAS, multipla=True)
    _rotulo("Em quais tribunais e órgãos vocês têm processos?", bool(dados.orgaos),
            dica="Digite para buscar. Se não estiver na lista, escreva o nome e tecle Enter.")
    st.multiselect("Tribunais e órgãos", onboarding.ORGAOS_SUGERIDOS, key="onb_orgaos",
                   placeholder="Ex.: TJSP, TRT-2, TCU, Receita Federal", accept_new_options=True,
                   max_selections=onboarding.MAX_ORGAOS, label_visibility="collapsed", persist_state="session")
    if editando:
        return  # a prioridade só decide por onde a pessoa começa no primeiro acesso
    _rotulo("O que você quer resolver primeiro?", dados.prioridade is not None)
    _escolha("onb_prioridade", onboarding.PRIORIDADES, icones=_ICONES_PRIORIDADE)


def _etapa_onb_equipe(dados: onboarding.DadosOnboarding) -> None:
    validos, _ = onboarding.ler_emails(dados.convites)
    _rotulo("E-mails dos colegas", bool(validos) and "convites" not in dados.problemas(), opcional=True,
            dica="Separe por vírgula ou um por linha.")
    st.text_area("E-mails dos colegas", key="onb_convites", placeholder="maria@escritorio.com.br, joao@gmail.com",
                 label_visibility="collapsed", height=90, persist_state="session")
    _erro_campo(dados.problemas().get("convites"))
    st.markdown(
        '<div class="onb-dica" style="margin-top:.4rem">Quem entrar no gestorjus com um desses e-mails vai '
        "poder entrar no seu escritório. O gestorjus não manda e-mail: avise a pessoa. Também dá para "
        "convidar depois, em Home › Equipe.</div>",
        unsafe_allow_html=True,
    )
    if validos:
        nome = dados.nome_escritorio.strip() or onboarding.nome_padrao_escritorio(dados.nome_usuario)
        st.caption("Mensagem pronta para mandar aos colegas:")
        st.code(f"Oi! Criei o escritório {nome} no gestorjus. Entre em {endereco_app()} com este "
                "e-mail para participar.", language=None, wrap_lines=True)


def _ir_etapa_onb(etapa: int, direcao: str) -> None:
    st.session_state[_ONB_ETAPA] = etapa
    st.session_state[_ONB_DIRECAO] = direcao
    st.session_state.pop(_ONB_TENTOU_AVANCAR, None)
    st.rerun(scope="fragment")


def _limpar_etapas() -> None:
    for chave in [c for c in st.session_state if str(c).startswith(("onb_", "_onb_"))]:
        del st.session_state[chave]


def _entrar_no_app(perfil: dict, usuario: dict, boas_vindas: str) -> None:
    _limpar_etapas()
    st.session_state["_perfil"] = perfil
    st.session_state["_usuario"]["nome"] = perfil["nome"] or usuario.get("nome") or ""
    st.session_state["_boas_vindas"] = boas_vindas
    st.rerun()  # o app inteiro, não só o cartão


def _concluir_onboarding(usuario: dict, dados: onboarding.DadosOnboarding, *, pulado: bool, djen_ativo: bool) -> None:
    pacote = dados.para_salvar(pulado=pulado)
    try:
        with st.spinner("Criando o seu escritório..."):
            perfil = db.criar_escritorio_para(usuario["id"], pacote)
    except db.EscritorioJaExiste:
        perfil = db.obter_perfil(usuario["id"])  # já foi criado (clique duplo): só segue
    except Exception:
        logger.exception("Falha ao criar o escritório no onboarding")
        st.error("Não foi possível cadastrar o escritório agora. Tente de novo em instantes.")
        return
    st.session_state[EXTRAS_PRIMEIRO_ACESSO] = {
        "logo": st.session_state.get(_ONB_LOGO),
        "monitorar_cnpj": bool(djen_ativo and pacote["cnpj"] and st.session_state.get("onb_monitorar_cnpj", True)),
    }
    if pacote["prioridade"]:
        st.session_state["active_module"] = onboarding.PRIORIDADES[pacote["prioridade"]][1]
    _entrar_no_app(perfil, usuario, "pulado" if pulado else "concluido")


@st.fragment
def _cartao_onboarding(usuario: dict, djen_ativo: bool) -> None:
    st.session_state.setdefault("onb_nome_usuario", usuario.get("nome") or "")
    etapa = min(st.session_state.get(_ONB_ETAPA, 0), len(_ETAPAS_ONB) - 1)
    direcao = st.session_state.get(_ONB_DIRECAO, "avancar")
    ultima = etapa == len(_ETAPAS_ONB) - 1
    dados = _dados_onboarding(usuario)

    # A chave muda a cada troca de etapa: o cartão é montado de novo e a animação de entrada
    # roda (vindo da direita ao avançar, da esquerda ao voltar).
    with st.container(key=f"onb_cartao_{etapa}_{direcao}"):
        _cabecalho_cartao(_ETAPAS_ONB, etapa, dados.progresso())

        if etapa == 0:
            _etapa_onb_escritorio(dados)
        elif etapa == 1:
            _etapa_onb_porte(dados)
        elif etapa == 2:
            _etapa_onb_atuacao(dados, djen_ativo)
        elif etapa == 3:
            _etapa_onb_rotina(dados)
        else:
            _etapa_onb_equipe(dados)

        voltar_col, avancar_col = st.columns([1, 2])
        with voltar_col:
            if etapa > 0 and st.button("Voltar", key="onb_voltar", icon=":material/arrow_back:", width="stretch"):
                _ir_etapa_onb(etapa - 1, "voltar")
        with avancar_col:
            avancar = st.button(
                "Concluir e começar" if ultima else "Continuar", key="onb_avancar", type="primary",
                width="stretch", icon=":material/check:" if ultima else ":material/arrow_forward:",
                icon_position="right",
            )
        if avancar:
            erros = dados.problemas()
            if etapa == 0 and not dados.nome_escritorio.strip():
                st.session_state[_ONB_TENTOU_AVANCAR] = True
                st.rerun(scope="fragment")
            elif etapa == 2 and "cnpj" in erros:
                pass  # o erro já aparece embaixo do campo
            elif etapa == 4 and "convites" in erros:
                pass
            elif ultima:
                _concluir_onboarding(usuario, dados, pulado=False, djen_ativo=djen_ativo)
            else:
                _ir_etapa_onb(etapa + 1, "avancar")

    with st.container(key="onb_rodape", horizontal=True, horizontal_alignment="center", gap="large"):
        if st.button("Pular e configurar depois", key="onb_pular", type="tertiary", icon=":material/fast_forward:"):
            _concluir_onboarding(usuario, dados, pulado=True, djen_ativo=djen_ativo)
        if st.button("Sair", key="acesso_sair_onboarding", type="tertiary"):
            st.session_state.clear()
            st.rerun()


# --------------------------------------------------------------------------- editar o perfil do escritório
# As mesmas etapas do onboarding, já preenchidas, dentro de uma janela do app. Dá para salvar em
# qualquer etapa. No lugar da equipe (que tem janela própria) entra o contato do escritório.

_ETAPAS_PERFIL = (
    ("Escritório", "O básico", "O seu nome e o do escritório assinam os e-mails."),
    _ETAPAS_ONB[1],
    _ETAPAS_ONB[2],
    ("Rotina", "Como é o dia a dia de vocês?", "Os sistemas do dia a dia e onde estão os processos."),
    ("Contato", "Como falar com o escritório?", "Endereço, telefone e e-mail. Tudo opcional."),
)
# Quem não administra o escritório só muda os próprios dados, o logo e o contato.
_ETAPAS_PERFIL_MEMBRO = (
    ("Você", "Os seus dados", "Só quem administra o escritório pode mudar o nome, o porte e a atuação dele."),
    _ETAPAS_PERFIL[-1],
)
_CAMPOS_CONTATO = {"endereco": "onb_endereco", "telefone": "onb_telefone", "email": "onb_email"}


def preparar_edicao_perfil(perfil: dict, escritorio: dict) -> None:
    """Preenche as etapas com o que está salvo. Chamar ao abrir a janela, antes de desenhá-la."""
    _limpar_etapas()
    st.session_state.update({
        "onb_nome_escritorio": escritorio.get("nome") or "",
        "onb_nome_usuario": escritorio.get("usuario") or "",
        "onb_cargo": perfil.get("cargo") if perfil.get("cargo") in onboarding.CARGOS else None,
        "onb_oab_numero": perfil.get("oab_numero") or "",
        "onb_oab_uf": perfil.get("oab_uf") if perfil.get("oab_uf") in onboarding.UFS else None,
        _ONB_LOGO: escritorio.get("logo"),
        "onb_areas_atuacao": [a for a in onboarding.AREAS_ATUACAO if a in (perfil.get("escritorio_areas") or [])],
        "onb_uf": perfil.get("escritorio_uf") if perfil.get("escritorio_uf") in onboarding.UFS else None,
        "onb_cnpj": escritorio.get("cnpj") or "",
        "onb_sistemas": [s for s in onboarding.SISTEMAS if s in (perfil.get("escritorio_sistemas") or [])],
        "onb_orgaos": list(perfil.get("escritorio_orgaos") or []),
        **{f"onb_{campo}": perfil.get(campo) if perfil.get(campo) in opcoes else None for campo, opcoes in (
            ("faixa_advogados", onboarding.FAIXAS_ADVOGADOS),
            ("faixa_funcionarios", onboarding.FAIXAS_FUNCIONARIOS),
            ("faixa_clientes", onboarding.FAIXAS_CLIENTES),
        )},
        **{chave: escritorio.get(campo) or "" for campo, chave in _CAMPOS_CONTATO.items()},
    })


def _etapa_contato() -> None:
    for campo, rotulo, exemplo in (
        ("endereco", "Endereço", "Ex.: Av. Paulista, 1000 · São Paulo/SP"),
        ("telefone", "Telefone", "(00) 00000-0000"),
        ("email", "E-mail", "contato@escritorio.com.br"),
    ):
        chave = _CAMPOS_CONTATO[campo]
        _rotulo(rotulo, bool((st.session_state.get(chave) or "").strip()))
        st.text_input(rotulo, key=chave, placeholder=exemplo, label_visibility="collapsed", persist_state="session")


def render_edicao_perfil(*, admin: bool, salvar: Callable[[onboarding.DadosOnboarding, dict, Optional[str]], None]) -> None:
    """Conteúdo da janela. `salvar` recebe os dados das etapas, o contato e o logo."""
    etapas = _ETAPAS_PERFIL if admin else _ETAPAS_PERFIL_MEMBRO
    nomes = [rotulo for rotulo, *_ in etapas]
    etapa = min(st.session_state.get(_ONB_ETAPA, 0), len(etapas) - 1)
    ultima = etapa == len(etapas) - 1
    dados = _dados_onboarding({})
    campos = tuple(c for c in dados.CAMPOS_PROGRESSO if c != "prioridade") if admin else ("nome_usuario", "cargo")

    st.markdown(_ESTILO_ETAPAS, unsafe_allow_html=True)
    with st.container(key=f"onb_cartao_{etapa}_{st.session_state.get(_ONB_DIRECAO, 'avancar')}"):
        _cabecalho_cartao(etapas, etapa, dados.progresso(campos))
        if nomes[etapa] == "Contato":
            _etapa_contato()
        elif nomes[etapa] == "Tamanho":
            _etapa_onb_porte(dados)
        elif nomes[etapa] == "Atuação":
            _etapa_onb_atuacao(dados, djen_ativo=False)
        elif nomes[etapa] == "Rotina":
            _etapa_onb_rotina(dados, editando=True)
        else:
            _etapa_onb_escritorio(dados, editando=True, admin=admin)

        voltar_col, avancar_col = st.columns([1, 2])
        with voltar_col:
            if etapa > 0 and st.button("Voltar", key="onb_voltar", icon=":material/arrow_back:", width="stretch"):
                _ir_etapa_onb(etapa - 1, "voltar")
        with avancar_col:
            avancar = st.button(
                "Salvar" if ultima else "Continuar", key="onb_avancar", type="primary", width="stretch",
                icon=":material/check:" if ultima else ":material/arrow_forward:", icon_position="right",
            )
    concluir = ultima and avancar
    if not ultima:
        with st.container(key="onb_rodape", horizontal=True, horizontal_alignment="center"):
            concluir = st.button("Salvar e fechar", key="onb_salvar", type="tertiary", icon=":material/check:")
    if not (avancar or concluir):
        return

    # Etapas com algo que não dá para salvar. Continuar só confere a etapa atual; salvar confere todas.
    com_erro = {2 if campo == "cnpj" else 0 for campo in dados.problemas() if admin or campo != "cnpj"}
    if admin and not dados.nome_escritorio.strip():
        com_erro.add(0)
    pendente = min(com_erro, default=None) if concluir else (etapa if etapa in com_erro else None)
    if pendente is not None:
        st.session_state[_ONB_TENTOU_AVANCAR] = True
        st.session_state[_ONB_ETAPA] = pendente
        st.rerun(scope="fragment")  # o erro aparece embaixo do campo
    elif concluir:
        contato = {campo: (st.session_state.get(chave) or "").strip() for campo, chave in _CAMPOS_CONTATO.items()}
        salvar(dados, contato, st.session_state.get(_ONB_LOGO))
    else:
        _ir_etapa_onb(etapa + 1, "avancar")


# --------------------------------------------------------------------------- convites recebidos

def _convites_recebidos(usuario: dict) -> list[dict]:
    if _ONB_CONVITES not in st.session_state:
        try:
            st.session_state[_ONB_CONVITES] = db.convites_pendentes_para(usuario["email"])
        except Exception:
            logger.exception("Falha ao buscar convites")
            st.session_state[_ONB_CONVITES] = []
    return st.session_state[_ONB_CONVITES]


def _tela_convites(usuario: dict, convites: list[dict]) -> None:
    with st.container(key="onb_cartao_convite_avancar"):
        _titulo_etapa(
            "Você foi convidado" if len(convites) == 1 else "Você tem convites",
            "Entre no escritório de quem convidou você para usar o gestorjus com a equipe.",
        )
        for convite in convites:
            with st.container(key=f"onb_convite_{convite['id']}", horizontal=True, vertical_alignment="center"):
                st.markdown(
                    f'<div class="onb-convite"><div class="onb-convite-nome">{html.escape(convite["escritorio_nome"])}</div>'
                    f'<div class="onb-dica">Convite de {html.escape(convite["convidado_por"] or "um colega")}</div></div>',
                    unsafe_allow_html=True,
                )
                if st.button("Entrar", key=f"onb_aceitar_{convite['id']}", type="primary",
                             icon=":material/login:"):
                    try:
                        perfil = db.aceitar_convite(convite["id"], usuario["id"], usuario["email"])
                    except db.EscritorioJaExiste:
                        perfil = db.obter_perfil(usuario["id"])
                    except Exception:
                        logger.exception("Falha ao aceitar convite")
                        st.error("Não foi possível entrar no escritório agora. Tente de novo em instantes.")
                        return
                    if perfil is None:
                        st.session_state.pop(_ONB_CONVITES, None)
                        st.warning("Este convite não vale mais. Peça um novo a quem convidou você.")
                        return
                    _entrar_no_app(perfil, usuario, "convite")
    with st.container(key="onb_rodape", horizontal=True, horizontal_alignment="center", gap="large"):
        if st.button("Criar um escritório novo", key="onb_criar_novo", type="tertiary", icon=":material/add:"):
            st.session_state[_ONB_CRIAR_NOVO] = True
            st.rerun()
        if st.button("Sair", key="acesso_sair_convite", type="tertiary"):
            st.session_state.clear()
            st.rerun()


def render_cadastro_escritorio(logo_uri: str, *, djen_ativo: bool = False) -> None:
    """Primeiro acesso: a conta existe, mas ainda não tem escritório. Se houver convite para o
    e-mail da pessoa, oferece entrar no escritório de quem convidou; senão, o onboarding."""
    _estilo()
    usuario = st.session_state["_usuario"]
    _, centro, _ = st.columns([1, 1.6, 1])
    with centro:
        primeiro_nome = (usuario.get("nome") or "").split(" ")[0]
        saudacao = f"Boas-vindas{', ' + primeiro_nome if primeiro_nome else ''}!"
        convites = [] if st.session_state.get(_ONB_CRIAR_NOVO) else _convites_recebidos(usuario)
        if convites:
            _marca(logo_uri, saudacao)
            _tela_convites(usuario, convites)
            return
        _marca(logo_uri, f"{saudacao} Vamos preparar o seu escritório — leva menos de 2 minutos.")
        _cartao_onboarding(usuario, djen_ativo)
