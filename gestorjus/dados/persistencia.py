"""Salva e restaura o estado do app no banco, para cada escritório.

O app guarda tudo em `st.session_state`. Em vez de reescrever cada tela para gravar no banco,
este módulo salva as chaves de dados listadas abaixo sempre que elas mudam e as restaura no
login. O usuário reencontra o app como deixou: cadastros, links e prazos, configurações e o
resultado das últimas consultas.

- Chaves do escritório são compartilhadas entre os usuários dele; chaves do usuário (token do
  Gmail, paleta, notificações) são só dele.
- Senhas de sistemas e o token do Gmail são gravados criptografados (Fernet, chave em
  ENCRYPTION_KEY, fora do banco).
- Cada chave é gravada só quando muda. Antes de gravar, o app relê a chave do banco, com a linha
  travada, e junta o que os outros mudaram nela (mesclagem.py): ninguém apaga o trabalho de ninguém,
  seja um colega com o app aberto ou uma rotina automática (atualizar_chave).
"""

from __future__ import annotations

import hashlib
import json
import logging
import pickle
from datetime import date, datetime
from typing import Any, Callable, MutableMapping

from gestorjus.dados import db, mesclagem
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
    "primeiros_passos_ocultos",
)
CHAVES_CIFRADAS = frozenset({"email_sender_config"})

_BASE = "_persistencia_base"  # {chave: como ela estava quando esta sessão a leu ou gravou, serializada}
_CONFERIDO = "_persistencia_conferido"  # {chave: (impressão digital do valor, a base que corresponde a ele)}
_A_TRAZER = "_persistencia_a_trazer"  # chaves com mudança dos outros já no banco, mas ainda não nesta sessão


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


def _impressao(valor: Any) -> bytes | None:
    """Uma impressão digital do valor, umas dez vezes mais rápida que serializar. Iguais: o valor é o mesmo.
    Diferentes: pode ter mudado, e aí vale a serialização."""
    try:
        return hashlib.blake2b(pickle.dumps(valor, protocol=5), digest_size=16).digest()
    except Exception:
        return None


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


def _ler(chave: str, linha: dict[str, Any]) -> Any:
    valor = desserializar(_decifrar(linha["dados_cifrados"]) if linha["dados_cifrados"] else linha["dados"])
    mesclagem.garantir_ids(chave, valor)
    return valor


def _colunas(chave: str, texto: str) -> dict[str, Any]:
    cifrar = chave in CHAVES_CIFRADAS
    return {"dados_json": None if cifrar else texto, "dados_cifrados": _cifrar(texto) if cifrar else None}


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
            salvos[chave] = _ler(chave, linha)
        except Exception as exc:  # dado corrompido ou chave de criptografia diferente
            logger.warning("Falha ao ler a chave %s: %s", chave, exc)
            avisos.append(chave)

    base: dict[str, str] = {}
    for chave in CHAVES_ESCRITORIO + CHAVES_USUARIO:
        if chave in salvos:
            estado[chave] = salvos[chave]
        elif chave in padroes:
            estado[chave] = padroes[chave]()
        else:
            continue
        mesclagem.garantir_ids(chave, estado[chave])
        try:
            base[chave] = serializar(estado[chave])
        except TypeError:
            pass
    estado[_BASE] = base
    estado[_A_TRAZER] = set()
    return avisos


def atualizar_chave(
    escritorio_id: str,
    usuario_id: str,
    chave: str,
    atualizar: Callable[[Any], Any],
) -> Any:
    """Lê uma chave do banco, aplica `atualizar` e grava o resultado, sem passar por uma sessão, com a linha
    travada do começo ao fim. Serve para quem não tem o estado carregado: a aba que recebe a volta do Google
    ao conectar o Gmail ou uma rotina automática. Levanta exceção se não conseguir ler ou gravar."""
    resultado: list[Any] = []

    def transformar(linha: dict[str, Any] | None) -> dict[str, Any]:
        novo = atualizar(_ler(chave, linha) if linha else None)
        mesclagem.garantir_ids(chave, novo)
        resultado.append(novo)
        return _colunas(chave, serializar(novo))

    db.atualizar_estado(escritorio_id, _dono(chave, usuario_id), chave, transformar, usuario_id=usuario_id)
    return resultado[-1]


def salvar_se_mudou(estado: MutableMapping[str, Any], escritorio_id: str, usuario_id: str,
                    *, trazer: bool = True) -> list[str]:
    """Grava no banco as chaves que mudaram desde a última gravação, junto com o que os outros mudaram nelas.
    Nunca levanta exceção: devolve as chaves que não puderam ser salvas (ficam para a próxima vez).

    `trazer`: se as mudanças dos outros já entram nesta sessão. Com uma janela aberta, não: ela pode estar
    mexendo num item pela posição na lista. Vão para o banco do mesmo jeito e entram na próxima vez."""
    bases: dict[str, str] = estado.setdefault(_BASE, {})
    a_trazer: set[str] = estado.setdefault(_A_TRAZER, set())
    conferidos: dict[str, tuple[bytes, str]] = estado.setdefault(_CONFERIDO, {})
    falhas: list[str] = []
    for chave in CHAVES_ESCRITORIO + CHAVES_USUARIO:
        if chave not in estado:
            continue
        try:
            mesclagem.garantir_ids(chave, estado[chave])
            base = bases.get(chave)
            impressao = _impressao(estado[chave])
            pendente = trazer and chave in a_trazer
            if base is not None and not pendente and impressao and conferidos.get(chave) == (impressao, base):
                continue  # nada mudou desde a última conferência
            texto = serializar(estado[chave])
        except TypeError as exc:
            logger.warning("Chave %s não pôde ser serializada: %s", chave, exc)
            falhas.append(chave)
            continue
        if base == texto and not pendente:
            if impressao:
                conferidos[chave] = (impressao, base)
            continue
        junto: dict[str, str] = {}

        def transformar(linha: dict[str, Any] | None) -> dict[str, Any] | None:
            junto["texto"] = texto
            if linha and chave in CHAVES_ESCRITORIO:
                deles = _ler(chave, linha)
                antes = desserializar(base) if base is not None else mesclagem.NADA
                # Compara cópias vindas do texto: o estado da sessão não muda enquanto o banco não confirmar.
                junto["texto"] = serializar(mesclagem.mesclar(chave, antes, desserializar(texto), deles))
                if junto["texto"] == serializar(deles):
                    return None  # o banco já está assim
            return _colunas(chave, junto["texto"])

        try:
            db.atualizar_estado(escritorio_id, _dono(chave, usuario_id), chave, transformar, usuario_id=usuario_id)
        except Exception as exc:
            logger.warning("Falha ao salvar a chave %s: %s", chave, exc)
            falhas.append(chave)
            continue
        bases[chave] = texto
        a_trazer.discard(chave)
        if junto["texto"] != texto:
            if trazer:
                estado[chave] = mesclagem.aplicar(estado[chave], desserializar(junto["texto"]))
                bases[chave] = junto["texto"]
            else:
                a_trazer.add(chave)
    return falhas
