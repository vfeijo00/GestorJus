"""Acesso ao banco de dados (Postgres no Supabase).

O banco é acessado só pelo servidor, via DATABASE_URL — o navegador nunca fala com ele, e a
Data API do Supabase fica desligada. Por usar Postgres padrão, trocar de hospedagem (ou de
provedor de banco) é só apontar a DATABASE_URL para outro lugar.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Iterable, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from config import ler_config


class BancoNaoConfigurado(RuntimeError):
    pass


def _url_sqlalchemy(url: str) -> str:
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            return "postgresql+psycopg://" + url[len(prefixo):]
    return url


@lru_cache(maxsize=1)
def engine() -> Engine:
    """Pool de conexões único por processo (compartilhado entre sessões — ele não guarda
    nenhum dado de usuário, só conexões)."""
    url = ler_config("DATABASE_URL")
    if not url:
        raise BancoNaoConfigurado("DATABASE_URL não configurada.")
    return create_engine(
        _url_sqlalchemy(url),
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=5,
        pool_recycle=1800,
    )


# --------------------------------------------------------------------------- perfis

_SELECT_PERFIL = """
    select p.id::text as id, p.email, p.nome, p.papel,
           p.escritorio_id::text as escritorio_id, e.nome as escritorio_nome
      from public.perfis p
      left join public.escritorios e on e.id = p.escritorio_id
     where p.id = cast(:id as uuid)
"""


def obter_perfil(usuario_id: str) -> Optional[dict[str, Any]]:
    with engine().connect() as conn:
        linha = conn.execute(text(_SELECT_PERFIL), {"id": usuario_id}).mappings().first()
    return dict(linha) if linha else None


def garantir_perfil(usuario_id: str, email: str, nome: str) -> dict[str, Any]:
    """Cria o perfil no primeiro login (ou atualiza o e-mail, se mudou) e devolve o perfil."""
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                insert into public.perfis (id, email, nome)
                values (cast(:id as uuid), :email, :nome)
                on conflict (id) do update set email = excluded.email
                """
            ),
            {"id": usuario_id, "email": email, "nome": nome or ""},
        )
        linha = conn.execute(text(_SELECT_PERFIL), {"id": usuario_id}).mappings().one()
    return dict(linha)


def criar_escritorio_para(usuario_id: str, nome_escritorio: str, nome_usuario: str) -> dict[str, Any]:
    """Cria o escritório e torna o usuário o administrador dele (onboarding do 1º acesso)."""
    with engine().begin() as conn:
        escritorio_id = conn.execute(
            text("insert into public.escritorios (nome) values (:nome) returning id"),
            {"nome": nome_escritorio.strip()},
        ).scalar_one()
        conn.execute(
            text(
                """
                update public.perfis
                   set escritorio_id = :escritorio_id,
                       papel = 'admin',
                       nome = coalesce(nullif(:nome, ''), nome)
                 where id = cast(:id as uuid) and escritorio_id is null
                """
            ),
            {"escritorio_id": escritorio_id, "nome": nome_usuario.strip(), "id": usuario_id},
        )
        linha = conn.execute(text(_SELECT_PERFIL), {"id": usuario_id}).mappings().one()
    return dict(linha)


# --------------------------------------------------------------------------- estado do app

def carregar_estado(escritorio_id: str, donos: Iterable[str]) -> list[dict[str, Any]]:
    with engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select dono, chave, dados::text as dados, dados_cifrados
                  from public.estado_app
                 where escritorio_id = cast(:escritorio_id as uuid)
                   and dono = any(:donos)
                """
            ),
            {"escritorio_id": escritorio_id, "donos": list(donos)},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


def salvar_estado(
    escritorio_id: str,
    dono: str,
    chave: str,
    *,
    dados_json: Optional[str],
    dados_cifrados: Optional[str],
    usuario_id: str,
) -> None:
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                insert into public.estado_app
                       (escritorio_id, dono, chave, dados, dados_cifrados, atualizado_por)
                values (cast(:escritorio_id as uuid), :dono, :chave, cast(:dados as jsonb),
                        :dados_cifrados, cast(:usuario_id as uuid))
                on conflict (escritorio_id, dono, chave) do update
                   set dados = excluded.dados,
                       dados_cifrados = excluded.dados_cifrados,
                       atualizado_em = now(),
                       atualizado_por = excluded.atualizado_por
                """
            ),
            {
                "escritorio_id": escritorio_id,
                "dono": dono,
                "chave": chave,
                "dados": dados_json,
                "dados_cifrados": dados_cifrados,
                "usuario_id": usuario_id,
            },
        )
