"""Conexão da conta Google (Gmail) para o envio automático de e-mails — fluxo OAuth web.

Como no login com Google (autenticacao.py), a ida ao Google sai do app. O botão abre o
consentimento numa aba nova, e o Google devolve o navegador para o endereço do app com
`?code=...&state=gmail-...`. Essa aba nova é outra sessão do Streamlit, sem login. Por isso
o fluxo fica guardado aqui no servidor, indexado pelo `state`, com o usuário e o escritório
que pediram a conexão. Na volta, o app troca o código pelo token, grava no banco para esse
usuário e deixa o resultado aqui para a aba original buscar.

Duas etapas, cada uma com a sua ida ao Google:
- conectar a conta: só identifica o e-mail (openid + e-mail), sem nenhuma permissão no Gmail;
- ativar o envio automático: pede o envio (`gmail.send`) e, se o usuário quiser, a leitura da
  caixa (`gmail.readonly`, usada só pelo push do TCU).
A leitura É um escopo "restrito" do Google, que exige uma
avaliação de segurança paga para o app sair do modo de teste.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from gestorjus.dados.config import ler_config

ESCOPO_ENVIO = "https://www.googleapis.com/auth/gmail.send"
ESCOPO_LEITURA = "https://www.googleapis.com/auth/gmail.readonly"
# Identifica a conta conectada (o e-mail vem no id_token), para usar como remetente.
ESCOPOS_IDENTIDADE = ("openid", "https://www.googleapis.com/auth/userinfo.email")

PREFIXO_STATE = "gmail-"
VALIDADE_FLUXO_SEGUNDOS = 30 * 60

_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
_TOKEN_URI = "https://oauth2.googleapis.com/token"
_REVOKE_URI = "https://oauth2.googleapis.com/revoke"


class ErroGmail(Exception):
    pass


@dataclass
class _Fluxo:
    verificador: str
    escopos: list[str]
    envio: bool
    endereco_retorno: str
    escritorio_id: str
    usuario_id: str
    expira_em: float
    resultado: Optional[dict] = field(default=None)


@dataclass(frozen=True)
class Conexao:
    escritorio_id: str
    usuario_id: str
    config: dict  # campos de email_sender_config: conta (e-mail) e, no envio, oauth_account (token)


_fluxos: dict[str, _Fluxo] = {}
_trava = threading.Lock()


def configurado() -> bool:
    return bool(ler_config("GOOGLE_OAUTH_CLIENT_ID") and ler_config("GOOGLE_OAUTH_CLIENT_SECRET"))


def endereco_retorno(endereco_app: str) -> str:
    """Endereço para onde o Google devolve o navegador. Precisa estar, exatamente igual, em
    URIs de redirecionamento autorizados no cliente OAuth (tipo Aplicativo da Web)."""
    return endereco_app.rstrip("/")


def escopos_pedidos(envio: bool = True, ler_caixa: bool = False) -> list[str]:
    if not envio:
        return list(ESCOPOS_IDENTIDADE)
    return [*ESCOPOS_IDENTIDADE, ESCOPO_ENVIO, *([ESCOPO_LEITURA] if ler_caixa else [])]


def e_retorno(state: Optional[str]) -> bool:
    return bool(state) and state.startswith(PREFIXO_STATE)


def _flow(escopos: list[str], retorno: str, verificador: Optional[str] = None):
    from google_auth_oauthlib.flow import Flow

    if not configurado():
        raise ErroGmail("Credenciais do app Google não configuradas (GOOGLE_OAUTH_CLIENT_ID e "
                        "GOOGLE_OAUTH_CLIENT_SECRET).")
    config_cliente = {
        "web": {
            "client_id": ler_config("GOOGLE_OAUTH_CLIENT_ID"),
            "client_secret": ler_config("GOOGLE_OAUTH_CLIENT_SECRET"),
            "auth_uri": _AUTH_URI,
            "token_uri": _TOKEN_URI,
            "redirect_uris": [retorno],
        }
    }
    return Flow.from_client_config(config_cliente, scopes=escopos, redirect_uri=retorno, code_verifier=verificador)


def _limpar_expirados(agora: float) -> None:
    for chave, fluxo in list(_fluxos.items()):
        if fluxo.expira_em <= agora:
            del _fluxos[chave]


def iniciar(endereco_app: str, escritorio_id: str, usuario_id: str, *, envio: bool = True,
            ler_caixa: bool = False, email_sugerido: Optional[str] = None) -> tuple[str, str]:
    """Prepara uma ida ao Google e devolve (URL do consentimento, state do fluxo).
    envio=False só conecta a conta; envio=True pede a permissão de enviar e-mails."""
    escopos = escopos_pedidos(envio, ler_caixa)
    retorno = endereco_retorno(endereco_app)
    flow = _flow(escopos, retorno)
    state = PREFIXO_STATE + secrets.token_urlsafe(16)
    if envio:  # token permanente, para enviar mesmo sem a pessoa estar no app
        opcoes = {"access_type": "offline", "prompt": "consent", "state": state}
    else:  # só o e-mail da conta: nada fica guardado além dele
        opcoes = {"access_type": "online", "prompt": "select_account", "state": state}
    if email_sugerido:
        opcoes["login_hint"] = email_sugerido
    url, _ = flow.authorization_url(**opcoes)
    agora = time.time()
    with _trava:
        _limpar_expirados(agora)
        _fluxos[state] = _Fluxo(flow.code_verifier, escopos, envio, retorno, escritorio_id, usuario_id,
                                agora + VALIDADE_FLUXO_SEGUNDOS)
    return url, state


def _email_do_id_token(id_token: Optional[str]) -> str:
    # O id_token veio direto do servidor de tokens do Google (HTTPS), então basta ler o conteúdo.
    try:
        conteudo = id_token.split(".")[1]
        conteudo += "=" * (-len(conteudo) % 4)
        return str(json.loads(base64.urlsafe_b64decode(conteudo)).get("email") or "")
    except Exception:
        return ""


def concluir(state: str, codigo: str) -> Conexao:
    """Na volta do Google: troca o código pelo token. O resultado fica guardado para a aba
    original (ver `resultado`) e é devolvido para quem vai gravá-lo no banco."""
    with _trava:
        fluxo = _fluxos.get(state)
    if fluxo is None or fluxo.expira_em <= time.time():
        raise ErroGmail("A conexão expirou. Volte ao gestorjus e tente de novo em Autenticações.")
    if fluxo.resultado is not None:
        raise ErroGmail("Esta conexão já foi concluída. Pode fechar esta aba.")

    flow = _flow(fluxo.escopos, fluxo.endereco_retorno, fluxo.verificador)
    # O usuário pode desmarcar permissões na tela do Google; sem isto a biblioteca recusa o
    # token. Conferimos abaixo se o envio foi autorizado.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    try:
        flow.fetch_token(code=codigo)
    except Exception as exc:
        raise ErroGmail(f"O Google não confirmou a conexão: {exc}") from exc

    creds = flow.credentials
    conta = _email_do_id_token(creds.id_token)
    if not fluxo.envio:
        if not conta:
            raise ErroGmail("O Google não informou o e-mail da conta. Tente de novo.")
        config = {"conta": conta}
        with _trava:
            fluxo.resultado = config
        return Conexao(fluxo.escritorio_id, fluxo.usuario_id, config)

    concedidos = list(creds.granted_scopes or fluxo.escopos)
    if ESCOPO_ENVIO not in concedidos:
        raise ErroGmail("A permissão de enviar e-mails não foi marcada na tela do Google. Conecte de novo "
                        "e deixe marcada a opção de enviar e-mails em seu nome.")
    if not creds.refresh_token:
        raise ErroGmail("O Google não devolveu uma autorização permanente. Conecte de novo.")
    token = json.loads(creds.to_json())
    token["scopes"] = concedidos  # renovações pedem só o que foi de fato concedido
    conexao = Conexao(
        escritorio_id=fluxo.escritorio_id,
        usuario_id=fluxo.usuario_id,
        config={"oauth_account": json.dumps(token), "conta": conta},
    )
    with _trava:
        fluxo.resultado = conexao.config
    return conexao


def resultado(state: Optional[str]) -> Optional[dict]:
    """Para a aba original: devolve (uma única vez) a conexão concluída na outra aba."""
    if not state:
        return None
    with _trava:
        fluxo = _fluxos.get(state)
        if fluxo is None or fluxo.resultado is None:
            return None
        del _fluxos[state]
    return fluxo.resultado


def escopos_do_token(token_json: Optional[str]) -> set[str]:
    if not token_json:
        return set()
    try:
        escopos = json.loads(token_json).get("scopes") or []
    except (ValueError, AttributeError):
        return set()
    return set(escopos.split() if isinstance(escopos, str) else escopos)


def revogar(token_json: Optional[str]) -> None:
    """Revoga a autorização no Google ao desconectar (melhor esforço: falhas são ignoradas)."""
    try:
        dados = json.loads(token_json or "{}")
        token = dados.get("refresh_token") or dados.get("token")
        if not token:
            return
        import requests

        requests.post(_REVOKE_URI, data={"token": token}, timeout=10)
    except Exception:
        pass
