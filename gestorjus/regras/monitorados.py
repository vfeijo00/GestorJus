"""Itens monitorados (processos e CNPJs): o que vale para todos eles, sem depender da tela.

Aqui ficam as métricas de movimentação, os campos do aviso por e-mail e os filtros das listas. As movimentações chegam como linhas de
tabela ({"Data": date, "Descrição": ..., e a unidade, o relator ou o processo, conforme a fonte}),
agrupadas por fonte ({"Push": [...], "Conecta TCU": [...]}).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Callable, Iterable, Mapping, Optional

# Filtro "Última atualização": Hoje e Ontem são o dia; os outros, os dias até hoje.
PERIODOS = ("Hoje", "Ontem", "1 semana", "1 mês", "1 ano")
_DIAS_DO_PERIODO = {"1 semana": 7, "1 mês": 30, "1 ano": 365}

MAX_NO_AVISO = 5  # movimentações que entram no e-mail de aviso
_SEM_UNIDADE = {"", "não informado", "não informada"}


def dia(valor: Any) -> Optional[date]:
    """A data de uma movimentação ou consulta, sem a hora (as fontes misturam date e datetime)."""
    if isinstance(valor, datetime):
        return valor.date()
    return valor if isinstance(valor, date) else None


# --------------------------------------------------------------------------- filtros

def no_periodo(momento: Any, periodo: str, hoje: Optional[date] = None) -> bool:
    quando = dia(momento)
    if quando is None:
        return False
    hoje = hoje or date.today()
    if periodo == "Hoje":
        return quando == hoje
    if periodo == "Ontem":
        return quando == hoje - timedelta(days=1)
    return hoje - timedelta(days=_DIAS_DO_PERIODO[periodo]) <= quando <= hoje


def filtrar(itens: Iterable, filtros: Optional[Mapping[str, Any]], valores: Mapping[str, Callable[[Any], Any]],
            hoje: Optional[date] = None) -> list:
    """Aplica os filtros de uma janela de filtro. Num campo de várias opções (lista), o item passa com
    qualquer uma delas marcada; num campo de período (texto), quando o valor cai no período."""
    resultado = list(itens)
    for chave, escolha in (filtros or {}).items():
        if not escolha or chave not in valores:
            continue
        valor = valores[chave]
        if isinstance(escolha, str):
            resultado = [item for item in resultado if no_periodo(valor(item), escolha, hoje)]
        else:
            resultado = [item for item in resultado if valor(item) in escolha]
    return resultado


def descrever_filtros(filtros: Optional[Mapping[str, Any]], rotulos: Mapping[str, str]) -> str:
    """"Órgão: TCU, SEI · Última atualização: Hoje", para lembrar o que está filtrado."""
    partes = []
    for chave, rotulo in rotulos.items():
        escolha = (filtros or {}).get(chave)
        if escolha:
            partes.append(f"{rotulo}: {escolha if isinstance(escolha, str) else ', '.join(escolha)}")
    return " · ".join(partes)


# --------------------------------------------------------------------------- resumo do Painel Geral

_SEMANA = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo")
_MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")


def _contar(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def resumo_do_dia(novas: int, processos: int, cnpjs: int, atencao: int, hoje: Optional[date] = None) -> tuple[str, str]:
    """A data por extenso e a situação do escritório. `novas`: movimentações que ninguém viu, em `processos`
    processos e `cnpjs` CNPJs. `atencao`: itens com alguma pendência, cada um contado uma vez."""
    hoje = hoje or date.today()
    data = f"{_SEMANA[hoje.weekday()]}, {hoje.day} de {_MESES[hoje.month - 1]}."
    if not atencao:
        return data, "Tudo em dia. Nenhuma novidade desde a última consulta."
    onde = " e ".join(parte for n, parte in ((processos, _contar(processos, "processo", "processos")),
                                            (cnpjs, _contar(cnpjs, "CNPJ", "CNPJs"))) if n)
    novidades = f"{_contar(novas, 'movimentação nova', 'movimentações novas')} em {onde}." if novas \
        else "Nenhuma movimentação nova."
    return data, f"{novidades} {_contar(atencao, 'item pede', 'itens pedem')} atenção."


# --------------------------------------------------------------------------- movimentações

def unicas(fontes: Mapping[str, list[dict]]) -> list[dict]:
    """As movimentações de todas as fontes, da mais recente para a mais antiga, sem contar duas vezes
    a que aparece em duas fontes (no TCU, o Push e o Conecta trazem as mesmas)."""
    vistas: set[tuple] = set()
    linhas = []
    for rows in fontes.values():
        for linha in rows:
            chave = (dia(linha.get("Data")), " ".join(str(linha.get("Descrição") or "").lower().split()))
            if chave not in vistas:
                vistas.add(chave)
                linhas.append(linha)
    return sorted(linhas, key=lambda linha: dia(linha.get("Data")) or date.min, reverse=True)


def metricas(fontes: Mapping[str, list[dict]], hoje: Optional[date] = None) -> dict:
    """Os números da página do item: total, recentes, a última e o ritmo das movimentações."""
    hoje = hoje or date.today()
    linhas = unicas(fontes)
    datas = sorted({d for d in (dia(linha.get("Data")) for linha in linhas) if d})
    ultima = next((linha for linha in linhas if dia(linha.get("Data"))), linhas[0] if linhas else None)
    return {
        "total": len(linhas),
        "ultimos_30": sum(1 for linha in linhas if (dia(linha.get("Data")) or date.min) >= hoje - timedelta(days=30)),
        "ultima_data": dia(ultima.get("Data")) if ultima else None,
        "ultima_descricao": (ultima.get("Descrição") or None) if ultima else None,
        "dias_sem_movimentacao": (hoje - datas[-1]).days if datas else None,
        "media_dias_entre": round((datas[-1] - datas[0]).days / (len(datas) - 1)) if len(datas) > 1 else None,
    }


def unidade(linha: Mapping[str, Any]) -> str:
    """Onde a movimentação aconteceu: a unidade (SEI, DataJud), o órgão (DJEN) ou o relator (TCU)."""
    for chave in ("Unidade", "Unidade/Órgão", "Relator"):
        valor = str(linha.get(chave) or "").strip()
        if valor.lower() not in _SEM_UNIDADE:
            return valor
    return ""


def campos_aviso(dados: Mapping[str, str], linhas: list[dict], maximo: int = MAX_NO_AVISO) -> dict[str, str]:
    """Os campos que o item preenche nos e-mails de movimentações. `linhas` já vem da mais recente."""
    textos = []
    for linha in linhas[:maximo]:
        quando = dia(linha.get("Data"))
        onde = unidade(linha)
        textos.append(f"{quando:%d/%m/%Y} – " if quando else "sem data – ")
        textos[-1] += (f"{onde}: " if onde else "") + str(linha.get("Descrição") or "")
    return {
        **dados,
        "movimentacoes": "\n".join(f"- {texto}" for texto in textos),
        "ultima": textos[0] if textos else "",
    }
