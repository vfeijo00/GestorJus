"""Salva e restaura o estado do app no banco, para cada escritório.

O app guarda tudo em `st.session_state`. Em vez de reescrever cada tela para gravar no banco,
este módulo salva as chaves de dados listadas abaixo sempre que elas mudam e as restaura no
login. O usuário reencontra o app como deixou: cadastros, links e prazos, configurações e o
resultado das últimas consultas.

- Chaves do escritório são compartilhadas entre os usuários dele; chaves do usuário (token do
  Gmail, paleta, notificações) são só dele.
- Senhas de sistemas e o token do Gmail são gravados criptografados (Fernet, chave em
  ENCRYPTION_KEY, fora do banco).
- Cada chave é gravada só quando muda (comparação por hash). Se duas pessoas do mesmo
  escritório alterarem a mesma chave ao mesmo tempo, vale a última gravação.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime
from typing import Any, Callable, MutableMapping

from gestorjus.dados import db
from gestorjus.dados.config import ler_config

logger = logging.getLogger(__name__)

DONO_ESCRITORIO = "escritorio"

CHAVES_ESCRITORIO = (
    # SEI
    "sei_processes",
    "sei_orgaos",
    "credenciais",  # links de acesso, com validade e e-mails
    # DJe (DataJud / DJEN) — processos, CNPJs e resultado das últimas consultas
    "processes",
    "monitored_cnpjs",
    "djen_results",
    "datajud_results",
    "query_timestamps",
    "djen_cnpj_results",
    "cnpj_query_timestamps",
    # TCU
    "tcu_processes",
    "tcu_push_processed_ids",
    # Escritório e configurações
    "firm_profile",
    "email_template",  # o texto único de antes; vira o 1º de modelos_link
    "modelos_link",
    "modelos_movimentacao",
    "alerta_vencimento_dias",
    "prazo_sem_consulta_dias",
)
CHAVES_USUARIO = (
    "email_sender_config",
    "color_palette",
    "notifications_enabled",
    "primeiros_passos_ocultos",
)
CHAVES_CIFRADAS = frozenset({"email_sender_config"})

_HASHES = "_persistencia_hashes"


# --------------------------------------------------------------------------- serialização

def _codificar(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return {"__tipo__": "datetime", "v": valor.isoformat()}
    if isinstance(valor, date):
        return {"__tipo__": "date", "v": valor.isoformat()}
    if isinstance(valor, (set, frozenset)):
        itens = [_codificar(item) for item in valor]
        return {"__tipo__": "set", "v": sorted(itens, key=lambda item: json.dumps(item, sort_keys=True))}
    if isinstance(valor, dict):
        if all(isinstance(chave, str) for chave in valor):
            return {chave: _codificar(item) for chave, item in valor.items()}
        return {"__tipo__": "dict", "v": [[_codificar(k), _codificar(v)] for k, v in valor.items()]}
    if isinstance(valor, (list, tuple)):
        return [_codificar(item) for item in valor]
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    raise TypeError(f"tipo não serializável: {type(valor).__name__}")


def _decodificar(valor: Any) -> Any:
    if isinstance(valor, list):
        return [_decodificar(item) for item in valor]
    if isinstance(valor, dict):
        tipo = valor.get("__tipo__")
        if tipo == "datetime":
            return datetime.fromisoformat(valor["v"])
        if tipo == "date":
            return date.fromisoformat(valor["v"])
        if tipo == "set":
            return {_decodificar(item) for item in valor["v"]}
        if tipo == "dict":
            return {_decodificar(k): _decodificar(v) for k, v in valor["v"]}
        return {chave: _decodificar(item) for chave, item in valor.items()}
    return valor


def serializar(valor: Any) -> str:
    return json.dumps(_codificar(valor), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def desserializar(texto: str) -> Any:
    return _decodificar(json.loads(texto))


# --------------------------------------------------------------------------- criptografia

def _fernet():
    chave = ler_config("ENCRYPTION_KEY")
    if not chave:
        return None
    from cryptography.fernet import Fernet

    return Fernet(chave.encode("ascii"))


def _cifrar(texto: str) -> str:
    fernet = _fernet()
    if fernet is None:
        raise RuntimeError("ENCRYPTION_KEY não configurada; dado sensível não foi salvo.")
    return fernet.encrypt(texto.encode("utf-8")).decode("ascii")


def _decifrar(texto: str) -> str:
    fernet = _fernet()
    if fernet is None:
        raise RuntimeError("ENCRYPTION_KEY não configurada; não é possível ler dados sensíveis.")
    return fernet.decrypt(texto.encode("ascii")).decode("utf-8")


# --------------------------------------------------------------------------- API

def _dono(chave: str, usuario_id: str) -> str:
    return usuario_id if chave in CHAVES_USUARIO else DONO_ESCRITORIO


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def carregar_sessao(
    estado: MutableMapping[str, Any],
    escritorio_id: str,
    usuario_id: str,
    padroes: dict[str, Callable[[], Any]],
) -> list[str]:
    """Substitui as chaves persistidas da sessão pelo que está salvo no banco (ou pelo valor
    padrão, se ainda não houver nada salvo). Devolve avisos de chaves que não puderam ser lidas."""
    avisos: list[str] = []
    salvos: dict[str, Any] = {}
    for linha in db.carregar_estado(escritorio_id, [DONO_ESCRITORIO, usuario_id]):
        chave = linha["chave"]
        if linha["dono"] != _dono(chave, usuario_id):
            continue
        try:
            texto = _decifrar(linha["dados_cifrados"]) if linha["dados_cifrados"] else linha["dados"]
            salvos[chave] = desserializar(texto)
        except Exception as exc:  # dado corrompido ou chave de criptografia diferente
            logger.warning("Falha ao ler a chave %s: %s", chave, exc)
            avisos.append(chave)

    hashes: dict[str, str] = {}
    for chave in CHAVES_ESCRITORIO + CHAVES_USUARIO:
        if chave in salvos:
            estado[chave] = salvos[chave]
        elif chave in padroes:
            estado[chave] = padroes[chave]()
        else:
            continue
        if chave in avisos:
            continue  # não marca como salvo: evita sobrescrever o dado que não conseguimos ler
        try:
            hashes[chave] = _hash(serializar(estado[chave]))
        except TypeError:
            pass
    estado[_HASHES] = hashes
    return avisos


def atualizar_chave(
    escritorio_id: str,
    usuario_id: str,
    chave: str,
    atualizar: Callable[[Any], Any],
) -> Any:
    """Lê uma chave do banco, aplica `atualizar` e grava o resultado, sem passar por uma sessão.
    Serve para quem não tem o estado carregado — ex.: a aba que recebe a volta do Google ao
    conectar o Gmail. Levanta exceção se não conseguir ler ou gravar."""
    dono = _dono(chave, usuario_id)
    atual = None
    for linha in db.carregar_estado(escritorio_id, [dono]):
        if linha["chave"] == chave and linha["dono"] == dono:
            texto = _decifrar(linha["dados_cifrados"]) if linha["dados_cifrados"] else linha["dados"]
            atual = desserializar(texto)
    novo = atualizar(atual)
    texto = serializar(novo)
    if chave in CHAVES_CIFRADAS:
        db.salvar_estado(escritorio_id, dono, chave, dados_json=None, dados_cifrados=_cifrar(texto),
                         usuario_id=usuario_id)
    else:
        db.salvar_estado(escritorio_id, dono, chave, dados_json=texto, dados_cifrados=None, usuario_id=usuario_id)
    return novo


def salvar_se_mudou(estado: MutableMapping[str, Any], escritorio_id: str, usuario_id: str) -> list[str]:
    """Grava no banco as chaves que mudaram desde a última gravação. Nunca levanta exceção:
    devolve a lista de chaves que não puderam ser salvas (ficam pendentes para a próxima vez)."""
    hashes: dict[str, str] = estado.setdefault(_HASHES, {})
    falhas: list[str] = []
    for chave in CHAVES_ESCRITORIO + CHAVES_USUARIO:
        if chave not in estado:
            continue
        try:
            texto = serializar(estado[chave])
        except TypeError as exc:
            logger.warning("Chave %s não pôde ser serializada: %s", chave, exc)
            falhas.append(chave)
            continue
        assinatura = _hash(texto)
        if hashes.get(chave) == assinatura:
            continue
        try:
            if chave in CHAVES_CIFRADAS:
                db.salvar_estado(escritorio_id, _dono(chave, usuario_id), chave,
                                 dados_json=None, dados_cifrados=_cifrar(texto), usuario_id=usuario_id)
            else:
                db.salvar_estado(escritorio_id, _dono(chave, usuario_id), chave,
                                 dados_json=texto, dados_cifrados=None, usuario_id=usuario_id)
        except Exception as exc:
            logger.warning("Falha ao salvar a chave %s: %s", chave, exc)
            falhas.append(chave)
            continue
        hashes[chave] = assinatura
    return falhas
