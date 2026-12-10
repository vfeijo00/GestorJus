"""E-mails padrão do escritório: os prontos para usar e o preenchimento dos campos.

Há duas listas, salvas por escritório: pedido de novo link de acesso e aviso de movimentações.
Cada e-mail tem nome, assunto e corpo, com campos entre chaves que o app preenche no envio.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping, Optional

CAMPOS = {
    "modelos_link": ("processo", "orgao", "link", "validade", "status", "usuario", "escritorio"),
    "modelos_movimentacao": ("processo", "orgao", "interessado", "responsavel", "movimentacoes", "ultima",
                             "usuario", "escritorio"),
}

_ASSINATURA = "\n\nAtenciosamente,\n{usuario}\n{escritorio}"

_PADRAO = {
    "modelos_link": (
        ("Renovação de link",
         "Solicitação de renovação de link de acesso – Processo {processo}",
         "Prezados,\n\nO link de acesso ao processo {processo} está com status: {status}.\n\nLink atual: {link}\n\n"
         "Solicitamos a gentileza de providenciar a emissão de um novo link de acesso." + _ASSINATURA),
        ("Pedido de acesso externo",
         "Solicitação de acesso externo – Processo {processo}",
         "Prezados,\n\nSolicitamos a liberação de acesso externo ao processo {processo}, em trâmite em {orgao}, "
         "para acompanhamento integral dos autos.\n\nSe possível, pedimos que o acesso tenha o maior prazo de "
         "validade disponível." + _ASSINATURA),
    ),
    "modelos_movimentacao": (
        ("Aviso ao cliente",
         "Movimentações do processo {processo}",
         "Prezados,\n\nInformamos as últimas movimentações do processo {processo} ({orgao}):\n\n{movimentacoes}\n\n"
         "Ficamos à disposição para esclarecer qualquer dúvida." + _ASSINATURA),
        ("Resumo para a equipe",
         "{processo}: {ultima}",
         "Processo: {processo}\nÓrgão: {orgao}\nInteressado: {interessado}\nResponsável: {responsavel}\n\n"
         "Últimas movimentações:\n{movimentacoes}"),
        ("Pedido de andamento ao órgão",
         "Pedido de informações – Processo {processo}",
         "Prezados,\n\nA última movimentação registrada no processo {processo} é:\n\n{ultima}\n\n"
         "Solicitamos informações sobre o andamento e a previsão da próxima etapa." + _ASSINATURA),
    ),
}


def iniciais(lista: str, antigo: Optional[Mapping[str, str]] = None) -> list[dict[str, str]]:
    """Os e-mails de uma conta nova. `antigo` é o texto único que o escritório já tinha editado."""
    modelos = [{"nome": nome, "assunto": assunto, "corpo": corpo} for nome, assunto, corpo in _PADRAO[lista]]
    if antigo:
        modelos[0].update(antigo)
    return modelos


def preencher(modelo: Mapping[str, str], valores: Mapping[str, Any]) -> tuple[str, str]:
    """Assunto e corpo prontos. Um campo desconhecido fica como está, para a pessoa notar."""
    def trocar(texto: str) -> str:
        return re.sub(r"\{(\w+)\}", lambda m: str(valores.get(m[1], m[0]) or ""), texto)

    return " ".join(trocar(modelo["assunto"]).split()), trocar(modelo["corpo"]).strip()


def lembrado(item: Mapping[str, Any], itens: Iterable[Mapping[str, Any]], nomes: list[str]) -> Optional[str]:
    """O último e-mail usado com este item ou, na falta dele, com outro item do mesmo órgão."""
    if len(nomes) == 1:
        return nomes[0]
    candidatos = [item, *(outro for outro in itens if outro.get("org") == item.get("org"))]
    return next((c["modelo_email"] for c in candidatos if c.get("modelo_email") in nomes), None)
