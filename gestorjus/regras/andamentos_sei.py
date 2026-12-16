"""Andamentos do SEI: lê a tabela copiada do portal do órgão e prepara o aviso por e-mail.

O SEI não tem API pública. A pessoa abre o processo pelo link de acesso, copia a tabela
"Lista de Andamentos" (data/hora, unidade, descrição) e cola no gestorjus.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

MAX_NO_AVISO = 5  # movimentações que entram no e-mail

# Um andamento começa numa linha com data e hora e vai até o próximo, uma linha vazia ou o fim.
_INICIO = r"^[ \t]*\d{2}/\d{2}/\d{4}[ \t]+\d{2}:\d{2}"
_ANDAMENTO = re.compile(
    r"^[ \t]*(\d{2}/\d{2}/\d{4})[ \t]+(\d{2}:\d{2})(?::\d{2})?(.+?)"
    rf"(?={_INICIO}|\n[ \t]*\n|\Z)",
    re.MULTILINE | re.DOTALL,
)


def ler_andamentos(texto: str) -> list[dict[str, Any]]:
    andamentos = []
    for data_texto, hora, resto in _ANDAMENTO.findall((texto or "").replace("\r\n", "\n")):
        try:
            data = datetime.strptime(data_texto, "%d/%m/%Y").date()
        except ValueError:
            continue
        # Copiadas da tabela, as colunas vêm separadas por tabulação.
        colunas = [" ".join(coluna.split()) for coluna in resto.split("\t")]
        colunas = [coluna for coluna in colunas if coluna]
        unidade = colunas.pop(0) if len(colunas) > 1 else ""
        descricao = " ".join(colunas).lstrip("-– ")
        if descricao:
            andamentos.append({"data": data, "hora": hora, "unidade": unidade, "descricao": descricao})
    return andamentos


def guardar(processo: dict[str, Any], andamentos: list[dict[str, Any]]) -> int:
    """Guarda no processo os andamentos já lidos, sem repetir. Devolve quantos são novos."""
    salvos = processo.setdefault("movements", [])
    novos = 0
    for andamento in andamentos:
        if andamento not in salvos:
            salvos.append(andamento)
            novos += 1
    salvos.sort(key=lambda item: (item["data"], item["hora"]), reverse=True)
    return novos


def importar(processo: dict[str, Any], texto: str) -> tuple[int, int]:
    """Guarda no processo os andamentos colados, sem repetir. Devolve (reconhecidos, novos)."""
    lidos = ler_andamentos(texto)
    novos = guardar(processo, lidos)
    if lidos:
        processo["last_query"] = datetime.now()
    return len(lidos), novos


def inserir(processo: dict[str, Any], data: date, descricao: str, *, hora: str = "", unidade: str = "") -> bool:
    """Guarda um andamento escrito à mão. Devolve se é novo. Não é uma consulta: last_query não muda."""
    limpos = {"unidade": " ".join(unidade.split()), "descricao": " ".join(descricao.split())}
    return bool(guardar(processo, [{"data": data, "hora": hora, **limpos}]))


def campos_aviso(processo: dict[str, Any]) -> dict[str, str]:
    """Os campos que o processo preenche nos e-mails de movimentações."""
    linhas = []
    for item in processo["movements"][:MAX_NO_AVISO]:
        unidade = f"{item['unidade']}: " if item["unidade"] else ""
        linhas.append(f"{item['data']:%d/%m/%Y} – {unidade}{item['descricao']}")
    return {
        "processo": processo["number"],
        "orgao": processo["org"],
        "interessado": processo.get("interessado") or "",
        "responsavel": processo.get("responsavel") or "",
        "movimentacoes": "\n".join(f"- {linha}" for linha in linhas),
        "ultima": linhas[0] if linhas else "",
    }
