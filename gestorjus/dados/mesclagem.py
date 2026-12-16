"""Junta o que duas sessões (ou uma sessão e uma rotina automática) mudaram na mesma chave do estado.

Cada chave do escritório (ex.: sei_processes) é gravada inteira. Sem juntar, quem grava por último apaga o que
o outro fez: uma consulta automática de 50 processos sumiria se alguém salvasse uma lista antiga. Aqui a
comparação é em três partes: a `base` (o que esta sessão leu), o `meu` (como ficou) e o `deles` (o que está no
banco agora). Vale a mudança de cada um; só quando os dois mudaram o mesmo campo fica o meu.

- Lista de itens com "id": item a item. Um item excluído por qualquer um dos lados sai.
- Outras listas (movimentações, órgãos) e conjuntos: entra o que cada um acrescentou, sem repetir.
- Datas com hora mudadas dos dois lados (última consulta): fica a mais recente.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from typing import Any, Callable

NADA = object()  # a chave não existe neste lado

# O que identifica um item que ainda não tem id. Todas as sessões chegam ao mesmo id para o mesmo item.
_IDENTIDADE = {
    "sei_processes": ("org", "number"),
    "processes": ("number",),
    "monitored_cnpjs": ("cnpj",),
    "tcu_processes": ("number",),
    "credenciais": ("org", "processo", "nome", "link"),
}
# {número: resposta inteira da API}: a resposta é uma coisa só, não se mistura metade de cada.
_VALOR_INTEIRO = frozenset({"djen_results", "datajud_results", "djen_cnpj_results"})


def garantir_ids(chave: str, valor: Any) -> None:
    """Dá id aos itens que não têm, sempre o mesmo para o mesmo item."""
    if chave not in _IDENTIDADE or not isinstance(valor, list):
        return
    usados = {item.get("id") for item in valor if isinstance(item, dict)}
    for item in valor:
        if not isinstance(item, dict) or item.get("id"):
            continue
        texto = json.dumps([str(item.get(campo) or "") for campo in _IDENTIDADE[chave]], ensure_ascii=False)
        tentativa = 0
        while (novo := "h" + hashlib.sha256(f"{texto}{tentativa or ''}".encode()).hexdigest()[:11]) in usados:
            tentativa += 1
        item["id"] = novo
        usados.add(novo)


def mesclar(chave: str, base: Any, meu: Any, deles: Any) -> Any:
    """O valor da chave com as mudanças dos dois lados."""
    if chave in _VALOR_INTEIRO:
        return _dicionario(base, meu, deles, _inteiro)
    return _valor(base, meu, deles)


def _inteiro(base: Any, meu: Any, deles: Any) -> Any:
    return deles if meu == base else meu


def _valor(base: Any, meu: Any, deles: Any) -> Any:
    if meu == deles or deles == base:
        return meu
    if meu == base:
        return deles
    if isinstance(meu, dict) and isinstance(deles, dict):
        if _e_foto(meu) and _e_foto(deles):
            return _foto(meu, deles)
        return _dicionario(base, meu, deles, _valor)
    if isinstance(meu, list) and isinstance(deles, list):
        return _lista(base if isinstance(base, list) else [], meu, deles)
    if isinstance(meu, set) and isinstance(deles, set):
        antes = base if isinstance(base, set) else set()
        return (meu | (deles - antes)) - (antes - deles)
    if isinstance(meu, datetime) and isinstance(deles, datetime) and (meu.tzinfo is None) == (deles.tzinfo is None):
        return max(meu, deles)
    return meu


def _dicionario(base: Any, meu: dict, deles: dict, juntar: Callable[[Any, Any, Any], Any]) -> dict:
    antes = base if isinstance(base, dict) else {}
    resultado = {}
    for chave in [*meu, *(c for c in deles if c not in meu)]:
        if chave not in meu:
            if chave not in antes:
                resultado[chave] = deles[chave]  # o outro acrescentou; se estava na base, fui eu que tirei
        elif chave not in deles:
            if chave not in antes:
                resultado[chave] = meu[chave]
        else:
            resultado[chave] = juntar(antes.get(chave, NADA), meu[chave], deles[chave])
    return resultado


def _com_id(*listas: list) -> bool:
    return all(isinstance(item, dict) and item.get("id") for lista in listas for item in lista)


def _lista(base: list, meu: list, deles: list) -> list:
    if _com_id(base, meu, deles):
        por_id = [{item["id"]: item for item in lista} for lista in (base, meu, deles)]
        return list(_dicionario(*por_id, _valor).values())
    antes, minhas, dos_outros = ({_assinatura(x) for x in lista} for lista in (base, meu, deles))
    tirados = antes - dos_outros
    resultado = [x for x in meu if _assinatura(x) not in tirados]
    resultado += [x for x in deles if _assinatura(x) not in antes and _assinatura(x) not in minhas]
    return _por_data(resultado)


def _por_data(lista: list) -> list:
    """Movimentações ficam da mais recente para a mais antiga, como na importação."""
    if lista and all(isinstance(x, dict) and type(x.get("data")) is date for x in lista):
        return sorted(lista, key=lambda x: (x["data"], str(x.get("hora") or "")), reverse=True)
    return lista


def _assinatura(valor: Any) -> str:
    return json.dumps(valor, sort_keys=True, ensure_ascii=False, default=repr)


# A foto de antes da última consulta (novidades.py) é uma coisa só: fica a da consulta mais recente.

def _e_foto(valor: dict) -> bool:
    return "linhas" in valor and isinstance(valor.get("em"), datetime)


def _foto(minha: dict, deles: dict) -> dict:
    if minha["em"] == deles["em"]:
        return minha if minha.get("vista") else deles
    return max(minha, deles, key=lambda foto: foto["em"])


def aplicar(atual: Any, novo: Any) -> Any:
    """Traz `novo` para dentro de `atual` sem trocar os objetos: uma janela aberta guarda o próprio item, e
    precisa continuar mexendo no que está na lista. Devolve o valor a guardar."""
    if isinstance(atual, list) and isinstance(novo, list):
        if _com_id(atual, novo):
            meus = {item["id"]: item for item in atual}
            atual[:] = [aplicar(meus[item["id"]], item) if item["id"] in meus else item for item in novo]
        else:
            atual[:] = novo
        return atual
    if isinstance(atual, dict) and isinstance(novo, dict):
        valores = {chave: aplicar(atual[chave], valor) if chave in atual else valor for chave, valor in novo.items()}
        atual.clear()
        atual.update(valores)
        return atual
    return novo
