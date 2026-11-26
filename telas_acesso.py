"""Telas exibidas antes do app: entrar, criar conta (com confirmação por código enviado por
e-mail), esqueci minha senha e cadastro do escritório (1º acesso)."""

from __future__ import annotations

import html
import math
import re
import time
from typing import Callable, Optional

import streamlit as st

import autenticacao
import db
from config import ler_config

_EMAIL_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ETAPA = "_acesso_etapa"  # None (abas Entrar/Criar conta) ou {"tipo": ..., "email": ...}
_NAO_CONFIRMADO = "_acesso_email_nao_confirmado"
_ULTIMO_ENVIO = "_acesso_ultimo_envio"  # {"email": ..., "liberado_em": timestamp}
_AVISO = "_acesso_aviso"  # mensagem de sucesso mostrada uma vez, depois de um rerun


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


def _estilo() -> None:
    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"],
        button[data-testid="stExpandSidebarButton"] { display:none !important; }
        .acesso-marca { text-align:center; margin:3.2rem 0 1.6rem; }
        .acesso-marca img { width:58px; height:58px; border-radius:14px; }
        .acesso-marca h1 { font:800 30px Manrope; color:var(--ink); letter-spacing:-.4px; margin:.7rem 0 .25rem; }
        .acesso-marca .lede { margin:0 auto; text-align:center; }
        .acesso-etapa h3 { font:800 19px Manrope; color:var(--ink); margin:0 0 .3rem; }
        .acesso-etapa p { color:var(--muted); font:14px/1.6 Manrope; margin:0 0 .9rem; }
        .acesso-divisor { display:flex; align-items:center; gap:.75rem; color:var(--faint);
            font:600 10.5px 'DM Mono'; letter-spacing:1.2px; text-transform:uppercase; margin:1.1rem 0 .8rem; }
        .acesso-divisor::before, .acesso-divisor::after { content:""; flex:1; height:1px; background:var(--line); }
        .acesso-rodape { color:var(--faint); font:12px Manrope; text-align:center; margin-top:1.4rem; }
        .acesso-contador { color:var(--muted); font:12.5px Manrope; text-align:center; margin-top:-.4rem; }
        .acesso-contador b { color:var(--ink); font-variant-numeric:tabular-nums; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _marca(logo_uri: str, subtitulo: str) -> None:
    st.markdown(
        f'<div class="acesso-marca"><img src="{logo_uri}" alt="" /><h1>GestorJus</h1>'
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


def _iniciar_sessao(usuario: autenticacao.UsuarioAutenticado) -> None:
    perfil = db.garantir_perfil(usuario.id, usuario.email, usuario.nome)
    st.session_state.pop(_ETAPA, None)
    st.session_state.pop(_NAO_CONFIRMADO, None)
    st.session_state["_usuario"] = {"id": usuario.id, "email": usuario.email, "nome": perfil["nome"] or usuario.nome}
    st.session_state["_perfil"] = perfil
    st.rerun()


# --------------------------------------------------------------------------- Entrar / Criar conta

def _form_entrar() -> None:
    with st.form("acesso_form_entrar", border=False):
        email = st.text_input("E-mail", key="acesso_entrar_email", autocomplete="email")
        senha = st.text_input("Senha", type="password", key="acesso_entrar_senha", autocomplete="current-password")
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

    if st.button("Esqueci minha senha", key="acesso_esqueci", type="tertiary"):
        _ir_para({"tipo": "recuperar"})


def _form_criar_conta() -> None:
    with st.form("acesso_form_criar", border=False):
        nome = st.text_input("Seu nome", key="acesso_criar_nome", autocomplete="name")
        email = st.text_input("E-mail", key="acesso_criar_email", autocomplete="email")
        senha = st.text_input(
            "Senha", type="password", key="acesso_criar_senha", autocomplete="new-password",
            help=autenticacao.DESCRICAO_SENHA,
        )
        confirmar = st.text_input("Confirmar senha", type="password", key="acesso_criar_confirmar",
                                  autocomplete="new-password")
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


# --------------------------------------------------------------------------- etapas com código

def _etapa_confirmar(email: str) -> None:
    _titulo_etapa(
        "Confirme seu e-mail",
        f"Enviamos um código para <b>{html.escape(email)}</b>. Digite-o abaixo para ativar sua conta. "
        "Se não encontrar, confira a caixa de spam.",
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
    _titulo_etapa("Esqueci minha senha", "Informe o e-mail da sua conta. Vamos enviar um código para você "
                                         "criar uma nova senha.")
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
    _titulo_etapa(
        "Crie uma nova senha",
        f"Se houver uma conta com <b>{html.escape(email)}</b>, enviamos um código para ela. Digite o código e "
        "a nova senha.",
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

def render_pagina_acesso(logo_uri: str) -> None:
    _estilo()
    _, centro, _ = st.columns([1, 1.15, 1])
    with centro:
        _marca(logo_uri, "A central jurídica do seu escritório.")
        if not autenticacao.configurado():
            st.warning("O login ainda não foi configurado pelo administrador do sistema.")

        etapa = st.session_state.get(_ETAPA) or {}
        if etapa.get("tipo") == "confirmar":
            _etapa_confirmar(etapa["email"])
            return
        if etapa.get("tipo") == "recuperar":
            _etapa_recuperar()
            return
        if etapa.get("tipo") == "recuperar_codigo":
            _etapa_recuperar_codigo(etapa["email"])
            return

        aba_entrar, aba_criar = st.tabs(["Entrar", "Criar conta"])
        with aba_entrar:
            _form_entrar()
        with aba_criar:
            _form_criar_conta()
        st.markdown('<div class="acesso-divisor">ou</div>', unsafe_allow_html=True)
        st.button(
            "Continuar com Google",
            icon=":material/account_circle:",
            key="acesso_google",
            disabled=True,
            width="stretch",
            help="Em breve.",
        )
        st.markdown('<div class="acesso-rodape">Login com Google disponível em breve.</div>', unsafe_allow_html=True)


def render_cadastro_escritorio(logo_uri: str) -> None:
    """Primeiro acesso: a conta existe, mas ainda não tem escritório."""
    _estilo()
    usuario = st.session_state["_usuario"]
    _, centro, _ = st.columns([1, 1.15, 1])
    with centro:
        primeiro_nome = (usuario.get("nome") or "").split(" ")[0]
        _marca(logo_uri, f"Boas-vindas{', ' + primeiro_nome if primeiro_nome else ''}! Falta só cadastrar o seu escritório.")
        with st.form("acesso_form_escritorio", border=False):
            nome_escritorio = st.text_input("Nome do escritório", key="acesso_escritorio_nome")
            seu_nome = st.text_input("Seu nome", value=usuario.get("nome") or "", key="acesso_escritorio_usuario")
            enviar = st.form_submit_button("Começar a usar", type="primary", width="stretch")
        if enviar:
            if not nome_escritorio.strip():
                st.warning("Informe o nome do escritório.")
            else:
                try:
                    perfil = db.criar_escritorio_para(usuario["id"], nome_escritorio, seu_nome)
                except Exception:
                    st.error("Não foi possível cadastrar o escritório agora. Tente de novo em instantes.")
                else:
                    st.session_state["_perfil"] = perfil
                    st.session_state["_usuario"]["nome"] = perfil["nome"] or usuario.get("nome") or ""
                    st.rerun()
        if st.button("Sair", key="acesso_sair_onboarding", width="stretch"):
            st.session_state.clear()
            st.rerun()
