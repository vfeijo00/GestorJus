"""Captura do SEI: os andamentos que a extensão do Chrome manda direto para o app.

A extensão lê a Lista de Andamentos na página do SEI e grava na caixa de entrada do escritório
(public.capturas_sei, migração 0007), pela função extensao.receber_andamentos da Data API do
Supabase. O app confere a caixa a cada 30 s e importa cada captura no processo de mesmo número, com
andamentos_sei.importar: o texto é o mesmo que a extensão copia para colar, então os dois caminhos
(enviar e colar) passam pela mesma leitura.

Cada sessão aberta importa as capturas que chegaram depois que ela começou, além das que ninguém
importou ainda. Como importar não repete andamentos, duas pessoas do escritório com o app aberto
chegam ao mesmo resultado, e nenhuma delas grava por cima a importação da outra.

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
from datetime import datetime
from typing import Any, Iterable, Optional

from sqlalchemy import bindparam, text

from gestorjus.dados import db
from gestorjus.regras import andamentos_sei, detalhes_processo

INTERVALO_SEGUNDOS = 30  # de quanto em quanto tempo o app confere a caixa de entrada
GUARDAR_DIAS = 30  # capturas já importadas ficam esse tempo e depois são apagadas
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

def digitos(numero: str) -> str:
    return re.sub(r"\D", "", numero or "")


def processos_do_numero(processos: Iterable[dict], numero: str) -> list[dict]:
    """Os processos cadastrados com o número da captura, comparando só os dígitos
    ("23106.000000/2023-00" é o mesmo que "23106000000202300")."""
    alvo = digitos(numero)
    if not alvo:
        return []
    return [processo for processo in processos if digitos(processo.get("number")) == alvo]


FORMAS_ACESSO = ("Restrito", "Consulta pública")  # as mesmas do cadastro no app (SEI_FORMAS_ACESSO)


def processo_da_captura(captura: dict[str, Any]) -> Optional[dict[str, Any]]:
    """O processo do SEI que o cadastro rápido da extensão pede, do jeito que o cadastro do app guarda.
    None se a captura não traz cadastro ou se falta o número ou o órgão."""
    cadastro = captura.get("cadastro") or {}
    numero = (captura.get("processo") or "").strip()
    orgao = _texto(cadastro.get("orgao")) or _texto(captura.get("orgao"))
    if not cadastro or not digitos(numero) or not orgao:
        return None
    forma = _texto(cadastro.get("forma_acesso"))
    link = _texto(cadastro.get("link"))
    processo: dict[str, Any] = {
        "id": "x" + re.sub(r"[^0-9a-f]", "", str(captura.get("id") or "").lower())[:11],
        "number": numero,
        "org": orgao,
        "interessado": _texto(cadastro.get("interessado")),
        "responsavel": _texto(cadastro.get("responsavel")),
        "sistema_origem": "SEI",
        "tipo": _texto(cadastro.get("tipo")),
        "forma_acesso": forma if forma in FORMAS_ACESSO else "Consulta pública",
        "link": link if re.match(r"https?://", link, re.IGNORECASE) else "",
        "movements": [],
        "last_query": None,
        "cadastro_extensao": {"em": _hora_local(captura["recebida_em"]) if captura.get("recebida_em") else None,
                              "por": _texto(captura.get("enviada_por"))},
    }
    detalhes = detalhes_processo.limpar({"cliente": _texto(cadastro.get("cliente")),
                                         "parte_contraria": _texto(cadastro.get("parte_contraria"))})
    if detalhes:
        processo["detalhes"] = detalhes
    return processo


def _texto(valor: Any) -> str:
    return " ".join(str(valor).split()) if isinstance(valor, str) else ""


def _hora_local(momento: datetime) -> datetime:
    """O app guarda horários sem fuso (datetime.now()); o banco devolve com fuso."""
    return momento.astimezone().replace(tzinfo=None) if momento.tzinfo else momento


def aplicar(processo: dict[str, Any], texto: str, recebida_em: datetime) -> int:
    """Importa a captura no processo e devolve quantos andamentos são novos.

    A última consulta passa a ser a hora em que a captura chegou (não a hora em que esta sessão a
    importou), e nunca volta para trás: reaplicar uma captura antiga não muda nada.
    """
    anterior = processo.get("last_query")
    _, novos = andamentos_sei.importar(processo, texto)
    recebida = _hora_local(recebida_em)
    processo["last_query"] = max(anterior, recebida) if isinstance(anterior, datetime) else recebida
    return novos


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


def buscar_capturas(escritorio_id: str, desde: datetime, excluir: Optional[Iterable[str]] = None) -> list[dict[str, Any]]:
    """As que ninguém importou ainda e as que chegaram desde o início desta sessão, mais antigas primeiro.
    `excluir`: as que esta sessão já importou (não precisam vir de novo, com o texto inteiro)."""
    with db.engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select c.id::text as id, c.processo, c.orgao, c.texto, c.total, c.recebida_em, c.importada_em,
                       c.cadastro, coalesce(nullif(p.nome, ''), p.email, '') as enviada_por
                  from public.capturas_sei c
                  left join public.conexoes_extensao x on x.id = c.conexao_id
                  left join public.perfis p on p.id = x.criado_por
                 where c.escritorio_id = cast(:escritorio_id as uuid)
                   and (c.importada_em is null or c.recebida_em >= :desde)
                   and c.id::text <> all(cast(:excluir as text[]))
                 order by c.recebida_em
                 limit 200
                """
            ),
            {"escritorio_id": escritorio_id, "desde": desde, "excluir": sorted(excluir or ())},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


def marcar_importadas(escritorio_id: str, ids: list[str]) -> None:
    """Marca as capturas como importadas e apaga as importadas há mais de GUARDAR_DIAS dias."""
    if not ids:
        return
    with db.engine().begin() as conn:
        conn.execute(
            text(
                """
                update public.capturas_sei set importada_em = now()
                 where escritorio_id = cast(:escritorio_id as uuid) and id::text in :ids and importada_em is null
                """
            ).bindparams(bindparam("ids", expanding=True)),
            {"escritorio_id": escritorio_id, "ids": ids},
        )
        conn.execute(
            text(
                """
                delete from public.capturas_sei
                 where escritorio_id = cast(:escritorio_id as uuid)
                   and importada_em < now() - make_interval(days => :dias)
                """
            ),
            {"escritorio_id": escritorio_id, "dias": GUARDAR_DIAS},
        )


def descartar(escritorio_id: str, captura_id: str) -> None:
    with db.engine().begin() as conn:
        conn.execute(
            text(
                "delete from public.capturas_sei "
                "where id = cast(:id as uuid) and escritorio_id = cast(:escritorio_id as uuid)"
            ),
            {"id": captura_id, "escritorio_id": escritorio_id},
        )
