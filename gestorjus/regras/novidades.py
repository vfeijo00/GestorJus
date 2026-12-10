"""Novidades da última consulta: o que a consulta mais recente trouxe que não estava na tabela antes.

Pouco antes de cada consulta (colar do SEI, sincronizar o Push, consultar DataJud/DJEN...), o app
guarda no próprio item (processo ou CNPJ) as linhas que a tabela tinha. Depois, uma linha que não
estava nessa foto é nova. A foto fica no item, então vai para o banco junto com ele.

Cada item pode ter mais de uma fonte (no DJe, "Movimentações (DataJud)" e "Diário (DJEN)"), cada
uma com a sua foto. Um item que nunca foi consultado depois desta função existir não tem foto, e
então nada é marcado: não dá para saber o que é novo.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

CHAVE = "consulta_anterior"  # no item: {fonte: {"linhas": [chaves], "em": datetime}}
_IGNORAR = {"Origem"}  # links mudam de endereço sem a movimentação mudar


def chave_linha(linha: dict[str, Any]) -> str:
    """Identifica uma movimentação pelo que ela diz (data, unidade, descrição...)."""
    return json.dumps({k: str(v) for k, v in sorted(linha.items()) if k not in _IGNORAR}, ensure_ascii=False)


def registrar_consulta(item: dict, fonte: str, linhas_antes: list[dict], quando: Optional[datetime] = None) -> None:
    """Guarda as linhas que a fonte tinha antes da consulta que acabou de ser feita."""
    item.setdefault(CHAVE, {})[fonte] = {
        "linhas": sorted({chave_linha(linha) for linha in linhas_antes}),
        "em": quando or datetime.now(),
    }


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
    return f"A última consulta ({quando}) trouxe {novas} {plural}, destacada{'s' if novas > 1 else ''} na tabela."
