"""Acesso ao banco de dados (Postgres no Supabase).

O banco é acessado só pelo servidor, via DATABASE_URL — o navegador nunca fala com ele. A única
exceção é a extensão do SEI: a Data API do Supabase expõe só o esquema `extensao`, com as duas
funções que recebem os andamentos (migração 0007); as tabelas continuam fechadas. Por usar Postgres padrão, trocar de hospedagem (ou de
provedor de banco) é só apontar a DATABASE_URL para outro lugar.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Callable, Iterable, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from gestorjus.dados.config import ler_config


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
    select p.id::text as id, p.email, p.nome, p.papel, p.cargo, p.prioridade_inicial,
           p.oab_numero, p.oab_uf,
           p.escritorio_id::text as escritorio_id, e.nome as escritorio_nome,
           e.cnpj as escritorio_cnpj, e.uf as escritorio_uf,
           e.areas_atuacao as escritorio_areas, e.sistemas as escritorio_sistemas, e.orgaos as escritorio_orgaos,
           e.faixa_advogados, e.faixa_funcionarios, e.faixa_clientes
      from public.perfis p
      left join public.escritorios e on e.id = p.escritorio_id
     where p.id = cast(:id as uuid)
"""


class EscritorioJaExiste(RuntimeError):
    """O perfil já tem escritório (ex.: o botão de concluir foi clicado duas vezes)."""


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


def _inserir_convites(conn, escritorio_id: Any, emails: Iterable[str], convidado_por: str) -> int:
    """Cria convites pendentes (ignora quem já tem convite pendente neste escritório ou já é
    membro dele). Devolve quantos convites novos foram criados."""
    criados = 0
    for email in emails:
        criados += conn.execute(
            text(
                """
                insert into public.convites (escritorio_id, email, convidado_por)
                select cast(:escritorio_id as uuid), :email, cast(:convidado_por as uuid)
                 where not exists (
                       select 1 from public.perfis
                        where escritorio_id = cast(:escritorio_id as uuid) and lower(email) = :email)
                on conflict (escritorio_id, email) where aceito_em is null do nothing
                """
            ),
            {"escritorio_id": str(escritorio_id), "email": email.strip().lower(), "convidado_por": convidado_por},
        ).rowcount
    return criados


def criar_escritorio_para(usuario_id: str, dados: dict[str, Any]) -> dict[str, Any]:
    """Cria o escritório com os dados do onboarding, torna o usuário o administrador dele e
    registra os convites para a equipe — tudo numa transação só.

    `dados` vem de `onboarding.DadosOnboarding.para_salvar()`."""
    with engine().begin() as conn:
        escritorio_id = conn.execute(
            text(
                """
                insert into public.escritorios
                       (nome, cnpj, uf, faixa_advogados, faixa_funcionarios, faixa_clientes,
                        areas_atuacao, sistemas, orgaos, onboarding_concluido_em, onboarding_pulado)
                values (:nome, :cnpj, :uf, :faixa_advogados, :faixa_funcionarios, :faixa_clientes,
                        cast(:areas_atuacao as text[]), cast(:sistemas as text[]), cast(:orgaos as text[]), now(), :pulado)
                returning id
                """
            ),
            {
                "nome": dados["nome_escritorio"],
                "cnpj": dados["cnpj"],
                "uf": dados["uf"],
                "faixa_advogados": dados["faixa_advogados"],
                "faixa_funcionarios": dados["faixa_funcionarios"],
                "faixa_clientes": dados["faixa_clientes"],
                "areas_atuacao": list(dados["areas_atuacao"]),
                "sistemas": list(dados["sistemas"]),
                "orgaos": list(dados.get("orgaos") or []),
                "pulado": dados["pulado"],
            },
        ).scalar_one()
        atualizados = conn.execute(
            text(
                """
                update public.perfis
                   set escritorio_id = :escritorio_id,
                       papel = 'admin',
                       nome = coalesce(nullif(:nome, ''), nome),
                       cargo = :cargo,
                       oab_numero = :oab_numero,
                       oab_uf = :oab_uf,
                       prioridade_inicial = :prioridade
                 where id = cast(:id as uuid) and escritorio_id is null
                """
            ),
            {
                "escritorio_id": escritorio_id,
                "nome": dados["nome_usuario"],
                "cargo": dados["cargo"],
                "oab_numero": dados["oab_numero"],
                "oab_uf": dados["oab_uf"],
                "prioridade": dados["prioridade"],
                "id": usuario_id,
            },
        ).rowcount
        if not atualizados:
            raise EscritorioJaExiste(usuario_id)  # desfaz a transação: nada de escritório órfão
        _inserir_convites(conn, escritorio_id, dados.get("convites") or [], usuario_id)
        linha = conn.execute(text(_SELECT_PERFIL), {"id": usuario_id}).mappings().one()
    return dict(linha)


def atualizar_escritorio(escritorio_id: str, dados: dict[str, Any]) -> None:
    """Edição posterior dos dados do escritório (Home › Editar perfil do escritório)."""
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                update public.escritorios
                   set nome = :nome, cnpj = :cnpj, uf = :uf,
                       faixa_advogados = :faixa_advogados, faixa_funcionarios = :faixa_funcionarios,
                       faixa_clientes = :faixa_clientes,
                       areas_atuacao = cast(:areas_atuacao as text[]), sistemas = cast(:sistemas as text[]),
                       orgaos = cast(:orgaos as text[])
                 where id = cast(:id as uuid)
                """
            ),
            {
                "id": escritorio_id,
                "nome": dados["nome_escritorio"],
                "cnpj": dados["cnpj"],
                "uf": dados["uf"],
                "faixa_advogados": dados["faixa_advogados"],
                "faixa_funcionarios": dados["faixa_funcionarios"],
                "faixa_clientes": dados["faixa_clientes"],
                "areas_atuacao": list(dados["areas_atuacao"]),
                "sistemas": list(dados["sistemas"]),
                "orgaos": list(dados.get("orgaos") or []),
            },
        )


def atualizar_dados_pessoais(usuario_id: str, dados: dict[str, Any]) -> None:
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                update public.perfis
                   set cargo = :cargo, oab_numero = :oab_numero, oab_uf = :oab_uf
                 where id = cast(:id as uuid)
                """
            ),
            {"id": usuario_id, "cargo": dados["cargo"], "oab_numero": dados["oab_numero"],
             "oab_uf": dados["oab_uf"]},
        )


# --------------------------------------------------------------------------- equipe e convites

def convites_pendentes_para(email: str) -> list[dict[str, Any]]:
    """Convites ainda não aceitos para este e-mail, com o nome do escritório e de quem convidou."""
    with engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select c.id::text as id, c.escritorio_id::text as escritorio_id, e.nome as escritorio_nome,
                       coalesce(nullif(p.nome, ''), p.email) as convidado_por
                  from public.convites c
                  join public.escritorios e on e.id = c.escritorio_id
                  left join public.perfis p on p.id = c.convidado_por
                 where c.email = :email and c.aceito_em is null
                 order by c.criado_em desc
                """
            ),
            {"email": (email or "").strip().lower()},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


def aceitar_convite(convite_id: str, usuario_id: str, email: str) -> Optional[dict[str, Any]]:
    """Coloca o usuário no escritório do convite. Só vale se o convite for para o e-mail dele,
    ainda estiver pendente e ele ainda não tiver escritório. Devolve o perfil atualizado, ou
    None se o convite não valer mais."""
    with engine().begin() as conn:
        convite = conn.execute(
            text(
                """
                update public.convites
                   set aceito_em = now(), aceito_por = cast(:usuario_id as uuid)
                 where id = cast(:id as uuid) and email = :email and aceito_em is null
                returning escritorio_id, papel
                """
            ),
            {"id": convite_id, "usuario_id": usuario_id, "email": (email or "").strip().lower()},
        ).mappings().first()
        if not convite:
            return None
        atualizados = conn.execute(
            text(
                """
                update public.perfis set escritorio_id = :escritorio_id, papel = :papel
                 where id = cast(:id as uuid) and escritorio_id is null
                """
            ),
            {"escritorio_id": convite["escritorio_id"], "papel": convite["papel"], "id": usuario_id},
        ).rowcount
        if not atualizados:
            raise EscritorioJaExiste(usuario_id)
        linha = conn.execute(text(_SELECT_PERFIL), {"id": usuario_id}).mappings().one()
    return dict(linha)


def listar_equipe(escritorio_id: str) -> dict[str, list[dict[str, Any]]]:
    with engine().connect() as conn:
        membros = conn.execute(
            text(
                """
                select id::text as id, email, nome, papel, cargo
                  from public.perfis
                 where escritorio_id = cast(:id as uuid)
                 order by papel, lower(coalesce(nullif(nome, ''), email))
                """
            ),
            {"id": escritorio_id},
        ).mappings().all()
        convites = conn.execute(
            text(
                """
                select id::text as id, email, criado_em
                  from public.convites
                 where escritorio_id = cast(:id as uuid) and aceito_em is null
                 order by criado_em desc
                """
            ),
            {"id": escritorio_id},
        ).mappings().all()
    return {"membros": [dict(m) for m in membros], "convites": [dict(c) for c in convites]}


def convidar(escritorio_id: str, emails: Iterable[str], convidado_por: str) -> int:
    with engine().begin() as conn:
        return _inserir_convites(conn, escritorio_id, emails, convidado_por)


def cancelar_convite(escritorio_id: str, convite_id: str) -> None:
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                delete from public.convites
                 where id = cast(:id as uuid) and escritorio_id = cast(:escritorio_id as uuid)
                   and aceito_em is null
                """
            ),
            {"id": convite_id, "escritorio_id": escritorio_id},
        )


def remover_membro(escritorio_id: str, usuario_id: str) -> None:
    """Tira a pessoa do escritório (a conta dela continua existindo, só sem escritório)."""
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                update public.perfis set escritorio_id = null, papel = 'membro'
                 where id = cast(:id as uuid) and escritorio_id = cast(:escritorio_id as uuid)
                """
            ),
            {"id": usuario_id, "escritorio_id": escritorio_id},
        )


class SoAdministrador(RuntimeError):
    """Só quem administra o escritório pode excluí-lo."""


def excluir_conta(usuario_id: str, excluir_escritorio: bool = False) -> None:
    """Apaga a conta da pessoa e o que é só dela. Com `excluir_escritorio`, apaga também o escritório
    com todos os dados; os colegas continuam com conta, sem escritório. Tudo ou nada."""
    with engine().begin() as conn:
        perfil = conn.execute(
            text("select escritorio_id, papel from public.perfis where id = cast(:id as uuid)"), {"id": usuario_id}
        ).mappings().first()
        if excluir_escritorio:
            if not perfil or perfil["papel"] != "admin" or not perfil["escritorio_id"]:
                raise SoAdministrador(usuario_id)
            conn.execute(text("delete from public.escritorios where id = :id"), {"id": perfil["escritorio_id"]})
        conn.execute(text("delete from public.estado_app where dono = :id"), {"id": usuario_id})
        conn.execute(text("delete from auth.users where id = cast(:id as uuid)"), {"id": usuario_id})  # leva o perfil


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


def atualizar_estado(
    escritorio_id: str,
    dono: str,
    chave: str,
    transformar: Callable[[Optional[dict[str, Any]]], Optional[dict[str, Any]]],
    *,
    usuario_id: Optional[str],
) -> None:
    """Lê uma chave e grava o que `transformar` devolver, numa transação só. `transformar` recebe a linha atual
    ({"dados", "dados_cifrados"}, ou None se não há) e devolve {"dados_json", "dados_cifrados"}, ou None para
    não gravar. Outro que queira a mesma chave espera: entre ler e gravar, ninguém passa na frente.
    `usuario_id` None: uma rotina automática."""
    quem = {"escritorio_id": escritorio_id, "dono": dono, "chave": chave}
    with engine().begin() as conn:
        # A trava é pelo nome, e não pela linha, para valer também na primeira gravação (ainda sem linha).
        conn.execute(text("select pg_advisory_xact_lock(hashtextextended(:trava, 0))"),
                     {"trava": f"estado_app:{escritorio_id}:{dono}:{chave}"})
        linha = conn.execute(
            text(
                """
                select dados::text as dados, dados_cifrados
                  from public.estado_app
                 where escritorio_id = cast(:escritorio_id as uuid) and dono = :dono and chave = :chave
                """
            ),
            quem,
        ).mappings().first()
        novo = transformar(dict(linha) if linha else None)
        if novo is None:
            return
        conn.execute(
            text(
                """
                insert into public.estado_app
                       (escritorio_id, dono, chave, dados, dados_cifrados, atualizado_por)
                values (cast(:escritorio_id as uuid), :dono, :chave, cast(:dados_json as jsonb),
                        :dados_cifrados, cast(:usuario_id as uuid))
                on conflict (escritorio_id, dono, chave) do update
                   set dados = excluded.dados,
                       dados_cifrados = excluded.dados_cifrados,
                       atualizado_em = now(),
                       atualizado_por = excluded.atualizado_por
                """
            ),
            {**quem, **novo, "usuario_id": usuario_id},
        )
