"""Os detalhes de um processo que o escritório acompanha: cliente, parte contrária, vara, matéria, valor da causa…

Cada campo pode ser preenchido à mão, e nenhum é obrigatório. O que a pessoa escreve fica no próprio item, em
item["detalhes"]. Alguns campos também têm um valor automático, tirado das fontes (DataJud, tipo cadastrado,
última movimentação). Esse valor aparece enquanto o campo estiver em branco. O resumo é a descrição que aparece
abaixo do título do processo (item["descricao"]): os dois são o mesmo texto.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Optional

# (chave, rótulo), na ordem em que aparecem. "processo" é o número cadastrado e se edita no lápis.
CAMPOS = (
    ("cliente", "Cliente"),
    ("parte_contraria", "Parte contrária"),
    ("processo", "Processo"),
    ("vara", "Vara/Turma"),
    ("materia", "Matéria processual"),
    ("classe", "Classe processual"),
    ("andamentos", "Andamentos"),
    ("observacoes", "Observações"),
    ("resumo", "Resumo"),
    ("valor_causa", "Valor da causa atualizado"),
    ("distribuicao", "Distribuição"),
)
ROTULOS = dict(CAMPOS)
EDITAVEIS = tuple(chave for chave, _ in CAMPOS if chave != "processo")
TEXTOS_LONGOS = ("andamentos", "observacoes", "resumo")
NAO_INFORMADO = "não informado"


def automaticos(item: Mapping[str, Any], *, numero: str, datajud: Optional[Mapping[str, Any]] = None,
                ultima_data: Optional[date] = None, ultima_descricao: Optional[str] = None,
                total: int = 0) -> dict[str, Any]:
    """Os valores que vêm sozinhos: o número, o que o DataJud sabe do processo (vara, assuntos, classe,
    ajuizamento), o tipo cadastrado e a última movimentação."""
    datajud = datajud or {}
    assuntos = ", ".join(a.get("nome", "") for a in datajud.get("assuntos") or [] if a.get("nome"))
    valores: dict[str, Any] = {
        "processo": numero,
        "vara": (datajud.get("orgaoJulgador") or {}).get("nome") or "",
        "materia": assuntos,
        "classe": (datajud.get("classe") or {}).get("nome") or item.get("tipo") or "",
        "resumo": item.get("descricao") or "",
        "distribuicao": _data(datajud.get("dataAjuizamento")),
    }
    if ultima_data:
        plural = "s" if total != 1 else ""
        valores["andamentos"] = (f"{total} movimentaç{'ões' if total != 1 else 'ão'} registrada{plural}; última em "
                                 f"{ultima_data:%d/%m/%Y}" + (f": {ultima_descricao}" if ultima_descricao else ""))
    return {chave: valor for chave, valor in valores.items() if valor}


def valor(item: Mapping[str, Any], chave: str, auto: Mapping[str, Any]) -> Any:
    """O que o escritório escreveu ou, em branco, o valor automático (None se não houver nenhum)."""
    if chave == "resumo":
        return item.get("descricao") or None
    escrito = (item.get("detalhes") or {}).get(chave)
    return escrito if escrito not in (None, "") else auto.get(chave) or None


def exibir(valor_campo: Any) -> str:
    if valor_campo in (None, ""):
        return NAO_INFORMADO
    if isinstance(valor_campo, date):
        return f"{valor_campo:%d/%m/%Y}"
    return str(valor_campo)


def linhas(item: Mapping[str, Any], auto: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(rótulo, texto) de todos os campos, na ordem, para a janela de dados e o extrato."""
    return [(rotulo, exibir(valor(item, chave, auto))) for chave, rotulo in CAMPOS]


def limpar(escritos: Mapping[str, Any]) -> dict[str, Any]:
    """O que vai para item["detalhes"]: só os campos editáveis preenchidos, sem espaços sobrando, e o valor
    da causa no formato de reais quando der para ler o número. O resumo não entra: ele é item["descricao"]."""
    detalhes: dict[str, Any] = {}
    for chave in EDITAVEIS:
        if chave == "resumo":
            continue
        valor_campo = escritos.get(chave)
        if isinstance(valor_campo, str):
            valor_campo = valor_campo.strip()
            if chave == "valor_causa":
                valor_campo = formatar_reais(valor_campo)
        if valor_campo not in (None, ""):
            detalhes[chave] = valor_campo
    return detalhes


def ler_reais(texto: str) -> Optional[Decimal]:
    """"R$ 1.234,56", "1234,56", "1.234" ou "1234.56" viram Decimal; o que não for um valor, None."""
    limpo = re.sub(r"[R$\s]", "", texto or "", flags=re.IGNORECASE)
    if not limpo or not re.fullmatch(r"-?[\d.,]+", limpo):
        return None
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif limpo.count(".") > 1 or re.search(r"\.\d{3}$", limpo):
        limpo = limpo.replace(".", "")  # "1.234" ou "1.234.567": os pontos separam os milhares
    try:
        return Decimal(limpo)
    except InvalidOperation:
        return None


def formatar_reais(texto: str) -> str:
    """"1234,5" → "R$ 1.234,50". O que não der para ler como valor fica como a pessoa escreveu."""
    numero = ler_reais(texto)
    if numero is None:
        return (texto or "").strip()
    inteiro, _, centavos = f"{abs(numero):,.2f}".partition(".")
    return f"{'-' if numero < 0 else ''}R$ {inteiro.replace(',', '.')},{centavos}"


def _data(texto: Any) -> Optional[date]:
    """A data do DataJud ("2024-03-05T10:00:00.000Z", "20240305101500" ou "2024-03-05")."""
    if isinstance(texto, date):
        return texto
    digitos = re.sub(r"\D", "", str(texto or ""))[:8]
    try:
        return date(int(digitos[:4]), int(digitos[4:6]), int(digitos[6:8])) if len(digitos) == 8 else None
    except ValueError:
        return None
