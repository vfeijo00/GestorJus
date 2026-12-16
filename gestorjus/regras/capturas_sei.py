"""Captura do SEI: os andamentos que a extensão do Chrome manda direto para o app.

A extensão lê a Lista de Andamentos na página do SEI e grava na caixa de entrada do escritório
(public.capturas_sei, migração 0007), pela função extensao.receber_andamentos da Data API do
Supabase. Daí em diante o caminho é o de qualquer sistema (caixa_entrada.py e conectores.py): o app confere
a caixa a cada 10 s e importa cada captura no processo de mesmo número. O texto é o mesmo que a extensão
copia para colar, então os dois caminhos (enviar e colar) passam pela mesma leitura (andamentos_sei.py).

Aqui fica só o que é do SEI: a conexão da extensão, o cadastro rápido e o link de acesso.

Cadastro rápido (migração 0010): quando o processo ainda não está no painel, a extensão pode mandar, junto com
os andamentos, os dados do processo (coluna "cadastro"). O app cria o processo com processo_da_captura e
importa os andamentos nele. O id do processo novo vem do id da captura, então cada sessão aberta cria o
mesmo processo e todas gravam a mesma lista.

Para conectar, o app mostra um código curto (ex.: K7MQ-3XPD), que vale por 60 segundos (CODIGO_SEGUNDOS) e
uma vez. A extensão traz o endereço do Supabase e a chave pública (extensao_sei/config.js), gera um token
no navegador e troca o código pela conexão em extensao.parear (migração 0008). O banco guarda só o
sha256 do código e o do token; desconectar no app revoga a conexão.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from typing import Any, Optional

from sqlalchemy import text

from gestorjus.dados import db
from gestorjus.regras import detalhes_processo
from gestorjus.regras.caixa_entrada import digitos, hora_local

CODIGO_SEGUNDOS = 60  # validade do código curto de conexão
# Sem 0/O, 1/I/L e U: nada que se confunda ao ler ou digitar. 30^8 combinações, cada uma por 60 segundos.
ALFABETO_CODIGO = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
TAMANHO_CODIGO = 8


# --------------------------------------------------------------------------- código de conexão

def gerar_codigo() -> str:
    """Um código curto, como K7MQ-3XPD (o hífen é só para ler; a extensão aceita com ou sem)."""
    corpo = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(TAMANHO_CODIGO))
    return f"{corpo[:4]}-{corpo[4:]}"


def normalizar_codigo(codigo: str) -> str:
    """Como o banco compara (extensao.parear): só letras e números, em maiúsculas."""
    return re.sub(r"[^A-Za-z0-9]", "", codigo or "").upper()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- importação

FORMAS_ACESSO = ("Restrito", "Consulta pública")  # as mesmas do cadastro no app (SEI_FORMAS_ACESSO)


def forma_de_acesso(processo: dict[str, Any], credenciais: list[dict[str, Any]]) -> str:
    """Restrito é só o processo acessado por um link cadastrado em Links de acesso. Um processo com outro endereço
    é de consulta pública no SEI. Sem endereço nenhum, vale o que foi escolhido no cadastro."""
    if credencial_do_processo(processo, credenciais):
        return "Restrito"
    if processo.get("link"):
        return "Consulta pública"
    return processo.get("forma_acesso") or ""


def credencial_do_processo(processo: dict[str, Any], credenciais: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """O link de acesso cadastrado que abre o processo: o vinculado ao número dele ou o que foi escolhido nele."""
    com_link = [c for c in credenciais if c.get("link")]
    return (next((c for c in com_link if c.get("processo") and c["processo"] == processo.get("number")), None)
            or next((c for c in com_link if c["link"] == processo.get("link")), None))


def processo_da_captura(captura: dict[str, Any]) -> Optional[dict[str, Any]]:
    """O processo do SEI que o cadastro rápido da extensão pede, do jeito que o cadastro do app guarda.
    None se a captura não traz cadastro ou se falta o número ou o órgão."""
    cadastro = captura.get("cadastro") or {}
    numero = (captura.get("processo") or "").strip()
    orgao = _texto(cadastro.get("orgao")) or _texto(captura.get("orgao"))
    if not cadastro or not digitos(numero) or not orgao:
        return None
    forma, link = _texto(cadastro.get("forma_acesso")), _link(cadastro.get("link"))
    processo: dict[str, Any] = {
        "id": "x" + re.sub(r"[^0-9a-f]", "", str(captura.get("id") or "").lower())[:11],
        "number": numero,
        "org": orgao,
        "interessado": _texto(cadastro.get("interessado")),
        "responsavel": _texto(cadastro.get("responsavel")),
        "sistema_origem": "SEI",
        "tipo": _texto(cadastro.get("tipo")),
        "forma_acesso": forma if forma in FORMAS_ACESSO and not link else "Consulta pública",  # forma_de_acesso
        "link": link,
        "movements": [],
        "last_query": None,
        "cadastro_extensao": {"em": hora_local(captura["recebida_em"]) if captura.get("recebida_em") else None,
                              "por": _texto(captura.get("enviada_por"))},
    }
    detalhes = detalhes_processo.limpar({"cliente": _texto(cadastro.get("cliente")),
                                         "parte_contraria": _texto(cadastro.get("parte_contraria"))})
    if detalhes:
        processo["detalhes"] = detalhes
    return processo


def completar_link(processo: dict[str, Any], captura: dict[str, Any]) -> bool:
    """Guarda no processo já cadastrado o link que veio com a captura, se ele ainda não tiver um. Um link que a
    pessoa escolheu nunca é trocado. Devolve se guardou."""
    link = _link((captura.get("cadastro") or {}).get("link"))
    if not link or processo.get("link"):
        return False
    processo["link"] = link
    return True


def _link(valor: Any) -> str:
    link = _texto(valor)
    return link if re.match(r"https?://", link, re.IGNORECASE) else ""


def _texto(valor: Any) -> str:
    return " ".join(str(valor).split()) if isinstance(valor, str) else ""


# --------------------------------------------------------------------------- banco

def criar_codigo(escritorio_id: str, usuario_id: Optional[str]) -> str:
    """Cria um código curto de conexão e devolve o código (só agora: o banco guarda o hash).
    Os códigos ainda não usados que a mesma pessoa gerou antes deixam de valer."""
    codigo = gerar_codigo()
    with db.engine().begin() as conn:
        conn.execute(
            text(
                """
                delete from public.codigos_extensao
                 where escritorio_id = cast(:escritorio_id as uuid)
                   and (usado_em is not null or expira_em < now()
                        or criado_por is not distinct from cast(:usuario_id as uuid))
                """
            ),
            {"escritorio_id": escritorio_id, "usuario_id": usuario_id},
        )
        conn.execute(
            text(
                """
                insert into public.codigos_extensao (escritorio_id, codigo_sha256, criado_por, expira_em)
                values (cast(:escritorio_id as uuid), :hash, cast(:usuario_id as uuid),
                        now() + make_interval(secs => :segundos))
                """
            ),
            {"escritorio_id": escritorio_id, "hash": hash_token(normalizar_codigo(codigo)),
             "usuario_id": usuario_id, "segundos": CODIGO_SEGUNDOS},
        )
    return codigo


def listar_conexoes(escritorio_id: str) -> list[dict[str, Any]]:
    with db.engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select c.id::text as id, c.criado_em, c.usado_em,
                       coalesce(nullif(p.nome, ''), p.email, '') as criado_por_nome
                  from public.conexoes_extensao c
                  left join public.perfis p on p.id = c.criado_por
                 where c.escritorio_id = cast(:escritorio_id as uuid) and c.revogado_em is null
                 order by c.criado_em desc
                """
            ),
            {"escritorio_id": escritorio_id},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


def revogar_conexao(escritorio_id: str, conexao_id: str) -> None:
    with db.engine().begin() as conn:
        conn.execute(
            text(
                """
                update public.conexoes_extensao set revogado_em = now()
                 where id = cast(:id as uuid) and escritorio_id = cast(:escritorio_id as uuid)
                   and revogado_em is null
                """
            ),
            {"id": conexao_id, "escritorio_id": escritorio_id},
        )
