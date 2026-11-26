"""Criação de conta e login com e-mail e senha, via Supabase Auth.

Cada operação usa um cliente novo, sem sessão guardada no objeto: o servidor do Streamlit
atende vários usuários ao mesmo tempo, e um cliente compartilhado misturaria as sessões.
O usuário logado fica guardado em `st.session_state` pelo app.

O login com Google vai usar o mesmo Supabase Auth (provedor Google), para que as contas
criadas por e-mail e por Google fiquem no mesmo lugar.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from config import ler_config

logger = logging.getLogger(__name__)

SENHA_MINIMA = 8
# Mesmo conjunto de símbolos que o Supabase Auth aceita como "caractere especial", para o app
# nunca aprovar uma senha que o servidor recusaria.
SIMBOLOS_SENHA = "!@#$%^&*()_+-=[]{};'\\:\"|<>?,./`~"
REGRAS_SENHA = (
    (f"pelo menos {SENHA_MINIMA} caracteres", lambda s: len(s) >= SENHA_MINIMA),
    ("uma letra maiúscula", lambda s: any(c.isupper() for c in s)),
    ("uma letra minúscula", lambda s: any(c.islower() for c in s)),
    ("um número", lambda s: any(c in "0123456789" for c in s)),
    ("um caractere especial (ex.: ! @ # $ % &)", lambda s: any(c in SIMBOLOS_SENHA for c in s)),
)
DESCRICAO_SENHA = (
    f"Mínimo de {SENHA_MINIMA} caracteres, com letra maiúscula, letra minúscula, número e "
    "caractere especial (ex.: ! @ # $ % &)."
)


def problemas_senha(senha: str) -> list[str]:
    """Lista o que falta na senha para cumprir a política (vazia = senha aceita)."""
    return [descricao for descricao, cumpre in REGRAS_SENHA if not cumpre(senha)]


def mensagem_senha_fraca(senha: str) -> str:
    faltando = problemas_senha(senha)
    return "A senha precisa ter " + ", ".join(faltando) + "." if faltando else ""


@dataclass(frozen=True)
class UsuarioAutenticado:
    id: str
    email: str
    nome: str


@dataclass(frozen=True)
class ResultadoCadastro:
    usuario: Optional[UsuarioAutenticado]  # preenchido quando a conta já pode ser usada
    precisa_confirmar_email: bool


class ErroAutenticacao(Exception):
    def __init__(self, mensagem: str, codigo: Optional[str] = None, espera_segundos: Optional[int] = None):
        super().__init__(mensagem)
        self.codigo = codigo
        # Preenchido quando o Supabase recusa um novo código por tempo: quantos segundos faltam.
        self.espera_segundos = espera_segundos


INTERVALO_REENVIO_SEGUNDOS = 60  # o Supabase só manda um código por e-mail a cada 60 s


_MENSAGENS = {
    "invalid_credentials": "E-mail ou senha inválidos.",
    "email_not_confirmed": "Este e-mail ainda não foi confirmado.",
    "otp_expired": "Código inválido ou expirado. Confira o código ou peça um novo.",
    "same_password": "A nova senha precisa ser diferente da atual.",
    "user_not_found": "Não encontramos uma conta com este e-mail.",
    "user_already_exists": "Já existe uma conta com este e-mail. Use a aba Entrar.",
    "email_exists": "Já existe uma conta com este e-mail. Use a aba Entrar.",
    "weak_password": f"Senha fraca. {DESCRICAO_SENHA}",
    "over_email_send_rate_limit": "Muitos e-mails enviados em pouco tempo. Aguarde alguns minutos e tente de novo.",
    "over_request_rate_limit": "Muitas tentativas seguidas. Aguarde um pouco e tente de novo.",
    "signup_disabled": "A criação de contas está desativada no momento.",
    "email_address_invalid": "E-mail inválido.",
    "email_address_not_authorized": (
        "Não foi possível enviar o e-mail de confirmação para este endereço. Fale com o "
        "administrador do sistema."
    ),
    "validation_failed": "Dados inválidos. Confira o e-mail e a senha.",
}


def configurado() -> bool:
    return bool(ler_config("SUPABASE_URL") and _chave_publica())


def _chave_publica() -> Optional[str]:
    return ler_config("SUPABASE_PUBLISHABLE_KEY") or ler_config("SUPABASE_ANON_KEY")


def _cliente():
    from supabase_auth import SyncGoTrueClient

    url = ler_config("SUPABASE_URL")
    chave = _chave_publica()
    if not url or not chave:
        raise ErroAutenticacao(
            "O login ainda não foi configurado pelo administrador (SUPABASE_URL e "
            "SUPABASE_PUBLISHABLE_KEY)."
        )
    return SyncGoTrueClient(
        url=f"{url.rstrip('/')}/auth/v1",
        headers={"apikey": chave},
        persist_session=False,
        auto_refresh_token=False,
    )


def _traduzir(exc: Exception) -> ErroAutenticacao:
    from supabase_auth.errors import AuthApiError, AuthError

    if isinstance(exc, AuthApiError):
        codigo = getattr(exc, "code", None)
        if codigo == "over_email_send_rate_limit":
            # Mesmo e-mail pedido de novo antes do intervalo mínimo (60 s): o Supabase diz quanto falta.
            espera = re.search(r"after (\d+) seconds?", str(exc))
            if espera:
                return ErroAutenticacao(
                    f"Já enviamos um código há pouco. Aguarde {espera.group(1)} segundos para pedir outro — "
                    "o código enviado antes continua valendo.",
                    codigo,
                    espera_segundos=int(espera.group(1)),
                )
        if codigo in _MENSAGENS:
            return ErroAutenticacao(_MENSAGENS[codigo], codigo)
        logger.warning("Erro do Supabase Auth não mapeado: code=%s status=%s msg=%s",
                       codigo, getattr(exc, "status", None), exc)
        return ErroAutenticacao("Não foi possível concluir agora. Tente de novo em instantes.")
    if isinstance(exc, AuthError):
        logger.warning("Erro do Supabase Auth: %s", exc)
        return ErroAutenticacao("Não foi possível concluir agora. Tente de novo em instantes.")
    logger.warning("Falha de comunicação com o Supabase Auth: %s", exc)
    return ErroAutenticacao("Não foi possível falar com o servidor de login. Verifique sua conexão.")


def _usuario(user) -> UsuarioAutenticado:
    metadados = getattr(user, "user_metadata", None) or {}
    return UsuarioAutenticado(id=str(user.id), email=user.email or "", nome=str(metadados.get("nome") or ""))


def entrar(email: str, senha: str) -> UsuarioAutenticado:
    try:
        resposta = _cliente().sign_in_with_password({"email": email.strip(), "password": senha})
    except ErroAutenticacao:
        raise
    except Exception as exc:
        raise _traduzir(exc) from exc
    if not resposta.user:
        raise ErroAutenticacao(_MENSAGENS["invalid_credentials"])
    return _usuario(resposta.user)


def cadastrar(email: str, senha: str, nome: str, redirecionar_para: Optional[str] = None) -> ResultadoCadastro:
    if problemas_senha(senha):
        raise ErroAutenticacao(mensagem_senha_fraca(senha), "weak_password")
    opcoes: dict = {"data": {"nome": nome.strip()}}
    if redirecionar_para:
        opcoes["email_redirect_to"] = redirecionar_para
    try:
        resposta = _cliente().sign_up({"email": email.strip(), "password": senha, "options": opcoes})
    except ErroAutenticacao:
        raise
    except Exception as exc:
        raise _traduzir(exc) from exc

    user = resposta.user
    if user is None:
        raise ErroAutenticacao("Não foi possível criar a conta agora. Tente de novo em instantes.")
    # Com a confirmação de e-mail ligada, o Supabase não revela se o e-mail já existe: devolve
    # um usuário sem identidades. Tratamos como conta existente.
    if getattr(user, "identities", None) == []:
        raise ErroAutenticacao(_MENSAGENS["user_already_exists"])
    if resposta.session is None:
        return ResultadoCadastro(usuario=None, precisa_confirmar_email=True)
    return ResultadoCadastro(usuario=_usuario(user), precisa_confirmar_email=False)


# --------------------------------------------------------------------------- códigos por e-mail
# Como no Zeraí: a confirmação de cadastro e a recuperação de senha usam um código enviado
# por e-mail e digitado no próprio app — sem link, sem depender do endereço do app.

def codigo_valido(codigo: str) -> bool:
    codigo = codigo.strip()
    return codigo.isdigit() and 4 <= len(codigo) <= 10


def _chamar(funcao, *args):
    try:
        return funcao(*args)
    except ErroAutenticacao:
        raise
    except Exception as exc:
        raise _traduzir(exc) from exc


def confirmar_cadastro(email: str, codigo: str) -> UsuarioAutenticado:
    """Confere o código de confirmação do cadastro e já devolve o usuário logado."""
    resposta = _chamar(_cliente().verify_otp, {"email": email.strip(), "token": codigo.strip(), "type": "signup"})
    if not resposta.user:
        raise ErroAutenticacao(_MENSAGENS["otp_expired"], "otp_expired")
    return _usuario(resposta.user)


def reenviar_codigo_cadastro(email: str) -> None:
    _chamar(_cliente().resend, {"type": "signup", "email": email.strip()})


def enviar_codigo_recuperacao(email: str) -> None:
    """Passo 1 do "esqueci minha senha": manda o código para o e-mail (se a conta existir —
    por segurança, o Supabase não revela se o e-mail tem conta)."""
    _chamar(_cliente().reset_password_for_email, email.strip())


def redefinir_senha(email: str, codigo: str, nova_senha: str) -> UsuarioAutenticado:
    """Passo 2: confere o código, troca a senha e devolve o usuário logado."""
    if problemas_senha(nova_senha):
        raise ErroAutenticacao(mensagem_senha_fraca(nova_senha), "weak_password")
    cliente = _cliente()  # o mesmo cliente guarda a sessão do código para trocar a senha
    resposta = _chamar(cliente.verify_otp, {"email": email.strip(), "token": codigo.strip(), "type": "recovery"})
    if not resposta.user:
        raise ErroAutenticacao(_MENSAGENS["otp_expired"], "otp_expired")
    _chamar(cliente.update_user, {"password": nova_senha})
    return _usuario(resposta.user)
