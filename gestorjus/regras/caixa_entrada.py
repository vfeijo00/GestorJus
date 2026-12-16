"""A caixa de entrada do escritório: por onde chegam as movimentações de qualquer sistema.

Quem busca as movimentações nunca mexe nos processos. Só deixa uma captura por processo na caixa
(public.capturas_sei, migrações 0007 e 0011), e o app importa:

- a extensão do SEI manda um processo por vez, com o texto da página;
- uma consulta automática manda vários de uma vez, com as movimentações já separadas (`depositar`), e todas
  levam o mesmo lote.

Cada sessão aberta importa as capturas que chegaram depois que ela começou, além das que ninguém importou
ainda. Importar não repete movimentação, e a gravação junta o que cada sessão fez (dados/mesclagem.py): duas
pessoas com o app aberto chegam ao mesmo resultado. Como cada sistema lê a captura: conectores.py.
"""

from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime
from typing import Any, Iterable, Optional

from sqlalchemy import bindparam, text

from gestorjus.dados import db
from gestorjus.regras import andamentos_sei

INTERVALO_SEGUNDOS = 10  # de quanto em quanto tempo o app confere a caixa de entrada
GUARDAR_DIAS = 30  # capturas já importadas ficam esse tempo e depois são apagadas
AVISOS_SEPARADOS = 3  # até aqui, um aviso por processo; acima disso, um aviso só para todos


# --------------------------------------------------------------------------- importação

def digitos(numero: Optional[str]) -> str:
    return re.sub(r"\D", "", numero or "")


def processos_do_numero(processos: Iterable[dict], numero: str) -> list[dict]:
    """Os processos cadastrados com o número da captura, comparando só os dígitos
    ("23106.000000/2023-00" é o mesmo que "23106000000202300")."""
    alvo = digitos(numero)
    if not alvo:
        return []
    return [processo for processo in processos if digitos(processo.get("number")) == alvo]


def hora_local(momento: datetime) -> datetime:
    """O app guarda horários sem fuso (datetime.now()); o banco devolve com fuso."""
    return momento.astimezone().replace(tzinfo=None) if momento.tzinfo else momento


def ler_movimentos(movimentos: Any) -> list[dict[str, Any]]:
    """As movimentações que uma consulta automática deixou na caixa, no formato do app:
    {"data": date, "hora": "HH:MM", "unidade": str, "descricao": str}. Sem data ou descrição, fica de fora."""
    lidos = []
    for movimento in movimentos or ():
        if not isinstance(movimento, dict):
            continue
        descricao = " ".join(str(movimento.get("descricao") or "").split())
        try:
            data = date.fromisoformat(str(movimento.get("data") or "")[:10])
        except ValueError:
            continue
        if descricao:
            lidos.append({"data": data, "hora": str(movimento.get("hora") or "")[:5],
                          "unidade": " ".join(str(movimento.get("unidade") or "").split()), "descricao": descricao})
    return lidos


def aplicar(processo: dict[str, Any], movimentos: list[dict[str, Any]], recebida_em: datetime) -> int:
    """Importa a captura no processo e devolve quantas movimentações são novas.

    A última consulta passa a ser a hora em que a captura chegou (não a hora em que esta sessão a
    importou), e nunca volta para trás: reaplicar uma captura antiga não muda nada.
    """
    novos = andamentos_sei.guardar(processo, movimentos)
    anterior, recebida = processo.get("last_query"), hora_local(recebida_em)
    processo["last_query"] = max(anterior, recebida) if isinstance(anterior, datetime) else recebida
    return novos


# --------------------------------------------------------------------------- avisos

def agrupar_avisos(avisos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Os pop-ups de uma rodada. Cada aviso traz texto, ref (do processo, ou None se não está cadastrado), novos,
    sistema, lote e automatica. Poucos processos: um aviso para cada. Um lote, ou mais de AVISOS_SEPARADOS
    processos do mesmo sistema: um aviso só, com "refs" dos que têm novidade. Uma consulta automática que não
    trouxe nada não avisa."""
    grupos: dict[tuple, list[dict[str, Any]]] = {}
    for aviso in avisos:
        grupos.setdefault((aviso["sistema"], aviso.get("lote"), aviso["ref"] is None), []).append(aviso)
    resultado = []
    for (sistema, lote, sem_cadastro), grupo in grupos.items():
        automatica = any(aviso.get("automatica") for aviso in grupo)
        com_novas = [aviso for aviso in grupo if aviso["novos"]]
        if automatica and not sem_cadastro and not com_novas:
            continue
        if len(grupo) == 1 or (not lote and len(grupo) <= AVISOS_SEPARADOS):
            resultado += [{"texto": aviso["texto"], "ref": aviso["ref"], "refs": []} for aviso in grupo]
        elif sem_cadastro:
            resultado.append({"ref": None, "refs": [], "texto":
                              f"Chegaram andamentos de {len(grupo)} processos do {sistema} que não estão cadastrados. "
                              "Cadastre os processos e eles entram sozinhos."})
        else:
            total = len({aviso["ref"] for aviso in grupo})
            refs = list(dict.fromkeys(aviso["ref"] for aviso in com_novas))
            texto = (f"{sistema}: {len(refs)} de {total} processos com movimentação nova." if refs
                     else f"{sistema}: {total} processos conferidos, nada novo.")
            resultado.append({"ref": None, "texto": texto,
                              "refs": refs or list(dict.fromkeys(aviso["ref"] for aviso in grupo))})
    return resultado


# --------------------------------------------------------------------------- banco

def depositar(escritorio_id: str, sistema: str, capturas: list[dict[str, Any]]) -> str:
    """Para uma consulta automática: deixa na caixa as movimentações de vários processos, num lote só, e devolve
    o lote. Cada captura: {"processo": número, "orgao": opcional, "movimentos": [...]}, com as movimentações
    no formato de `ler_movimentos` (a data como date ou "AAAA-MM-DD")."""
    lote = str(uuid.uuid4())
    if capturas:
        with db.engine().begin() as conn:
            conn.execute(
                text(
                    """
                    insert into public.capturas_sei
                           (escritorio_id, sistema, origem, lote, processo, orgao, movimentos, total)
                    values (cast(:escritorio_id as uuid), :sistema, 'api', cast(:lote as uuid), :processo, :orgao,
                            cast(:movimentos as jsonb), :total)
                    """
                ),
                [{"escritorio_id": escritorio_id, "sistema": sistema, "lote": lote,
                  "processo": captura["processo"], "orgao": captura.get("orgao") or "",
                  "movimentos": json.dumps(captura["movimentos"], ensure_ascii=False, default=str),
                  "total": len(captura["movimentos"])} for captura in capturas],
            )
    return lote


def buscar(escritorio_id: str, sistemas: Iterable[str], desde: datetime,
           excluir: Optional[Iterable[str]] = None) -> list[dict[str, Any]]:
    """As capturas dos sistemas ativos que ninguém importou ainda e as que chegaram desde o início desta sessão,
    mais antigas primeiro. `excluir`: as que esta sessão já importou (não precisam vir de novo, inteiras)."""
    with db.engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select c.id::text as id, c.sistema, c.origem, c.lote::text as lote, c.processo, c.orgao, c.texto,
                       c.movimentos, c.total, c.recebida_em, c.importada_em, c.cadastro,
                       coalesce(nullif(p.nome, ''), p.email, '') as enviada_por
                  from public.capturas_sei c
                  left join public.conexoes_extensao x on x.id = c.conexao_id
                  left join public.perfis p on p.id = x.criado_por
                 where c.escritorio_id = cast(:escritorio_id as uuid)
                   and c.sistema = any(cast(:sistemas as text[]))
                   and (c.importada_em is null or c.recebida_em >= :desde)
                   and c.id::text <> all(cast(:excluir as text[]))
                 order by c.recebida_em, c.id
                 limit 500
                """
            ),
            {"escritorio_id": escritorio_id, "sistemas": sorted(sistemas), "desde": desde,
             "excluir": sorted(excluir or ())},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


_A_PARTE = ThreadPoolExecutor(max_workers=2, thread_name_prefix="caixa-entrada")


def buscar_a_parte(*args: Any) -> Future:
    """`buscar` sem esperar o banco: quem pediu lê o resultado depois."""
    return _A_PARTE.submit(buscar, *args)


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
