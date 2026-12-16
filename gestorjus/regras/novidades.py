"""Novidades da última consulta: o que a consulta mais recente trouxe que não estava na tabela antes.

Pouco antes de cada consulta (colar do SEI, sincronizar o Push, consultar DataJud/DJEN...), o app
guarda no próprio item (processo ou CNPJ) as linhas que a tabela tinha. Depois, uma linha que não
estava nessa foto é nova. A foto fica no item, então vai para o banco junto com ele.

Cada item pode ter mais de uma fonte (no DJe, "Movimentações (DataJud)" e "Diário (DJEN)"), cada
uma com a sua foto. Um item que nunca foi consultado depois desta função existir não tem foto, e
então nada é marcado: não dá para saber o que é novo.

Uma movimentação continua nova até alguém do escritório abrir a tabela (marcar_vista). Se ninguém abriu, a
consulta seguinte mantém a foto antiga: com uma consulta automática por dia, o que chegou na segunda
continua marcado na terça.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

# No item: {fonte: {"linhas": [chaves], "em": datetime, "vista": bool, "acumulada": bool}}
CHAVE = "consulta_anterior"
_IGNORAR = {"Origem"}  # links mudam de endereço sem a movimentação mudar


def chave_linha(linha: dict[str, Any]) -> str:
    """Identifica uma movimentação pelo que ela diz (data, unidade, descrição...)."""
    return json.dumps({k: str(v) for k, v in sorted(linha.items()) if k not in _IGNORAR}, ensure_ascii=False)


def registrar_consulta(item: dict, fonte: str, linhas_antes: list[dict], quando: Optional[datetime] = None) -> None:
    """Guarda as linhas que a fonte tinha antes da consulta que acabou de ser feita. Se ainda há novidade que
    ninguém viu, só muda a hora da consulta. Uma consulta mais antiga que a da foto não muda nada."""
    quando = quando or datetime.now()
    anterior = consulta(item, fonte)
    if anterior and quando <= anterior["em"]:
        return
    antes = {chave_linha(linha) for linha in linhas_antes}
    if anterior and not anterior.get("vista") and antes - set(anterior["linhas"]):
        item[CHAVE][fonte] = {**anterior, "em": quando, "acumulada": True}
        return
    item.setdefault(CHAVE, {})[fonte] = {"linhas": sorted(antes), "em": quando, "vista": False}


def marcar_vista(item: Optional[dict], fonte: Optional[str]) -> None:
    """Alguém abriu a tabela: as linhas seguem destacadas nela até a próxima consulta, mas saem dos avisos."""
    anterior = consulta(item, fonte)
    if anterior is not None:
        anterior["vista"] = True


def por_ver(item: Optional[dict], fonte: Optional[str], linhas: list[dict]) -> Optional[int]:
    """Quantas novidades ninguém viu ainda. None quando não há foto de antes."""
    marcas = marcar(item, fonte, linhas)
    if marcas is None:
        return None
    return 0 if consulta(item, fonte).get("vista") else sum(marcas)


def consulta(item: Optional[dict], fonte: Optional[str]) -> Optional[dict]:
    if not item or not fonte:
        return None
    return (item.get(CHAVE) or {}).get(fonte)


def marcar(item: Optional[dict], fonte: Optional[str], linhas: list[dict]) -> Optional[list[bool]]:
    """Para cada linha, se ela veio na última consulta. None quando não há foto de antes."""
    anterior = consulta(item, fonte)
    if anterior is None:
        return None
    vistas = set(anterior["linhas"])
    return [chave_linha(linha) not in vistas for linha in linhas]


def resumo(item: Optional[dict], fonte: Optional[str], novas: int) -> Optional[str]:
    """A frase acima da tabela: quando foi a última consulta e se ela trouxe algo novo."""
    anterior = consulta(item, fonte)
    if anterior is None:
        return None
    quando = anterior["em"].strftime("%d/%m/%Y às %H:%M")
    if not novas:
        return f"A última consulta ({quando}) não trouxe movimentação nova."
    plural = "movimentação nova" if novas == 1 else "movimentações novas"
    if anterior.get("acumulada"):
        return (f"{novas} {plural} desde a última vez que a tabela foi aberta, destacada{'s' if novas > 1 else ''} "
                f"abaixo. Última consulta: {quando}.")
    return f"A última consulta ({quando}) trouxe {novas} {plural}, destacada{'s' if novas > 1 else ''} na tabela."
