"""Os sistemas que mandam movimentações pela caixa de entrada (caixa_entrada.py).

Um conector diz o que é próprio de cada sistema: em que lista ficam os processos e como ler o que chegou. O
resto (importar sem repetir, marcar o que é novo, avisar, gravar) é igual para todos e não muda.

Para incluir um sistema que guarda as movimentações no próprio processo, como o SEI:

1. Acrescente aqui um Conector. Se quem busca usa caixa_entrada.depositar, `ler` já é o padrão.
2. Em dados/persistencia.py, inclua a lista em CHAVES_ESCRITORIO; em dados/mesclagem.py, diga em _IDENTIDADE o
   que identifica um processo dela.
3. Em streamlit_app.py, dê um valor inicial à lista em _padroes_estado e inclua o sistema em LISTA_DO_ITEM,
   _grupos_monitorados e descrever_item, e nas telas de Cadastro e do Painel Geral.
4. Ligue o sistema em GESTORJUS_CONECTORES.

Quem busca (uma rotina agendada) roda fora do app: consulta a API e chama caixa_entrada.depositar.
DJe e TCU ainda não passam por aqui: guardam as respostas de outro jeito e são consultados pela tela.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from gestorjus.regras import andamentos_sei, caixa_entrada, capturas_sei

Captura = dict[str, Any]


def _ler_padrao(captura: Captura) -> list[dict[str, Any]]:
    return caixa_entrada.ler_movimentos(captura.get("movimentos"))


@dataclass(frozen=True)
class Conector:
    sistema: str  # o nome em GESTORJUS_CONECTORES e na coluna "sistema" da caixa de entrada
    lista: str  # a chave do estado com os processos (st.session_state)
    fonte: str  # o nome da fonte na tabela de movimentações
    ler: Callable[[Captura], list[dict[str, Any]]] = _ler_padrao
    lista_orgaos: Optional[str] = None  # onde entra o órgão de um processo cadastrado pela captura
    cadastrar: Optional[Callable[[Captura], Optional[dict[str, Any]]]] = None  # o processo que a captura cria
    completar: Optional[Callable[[dict[str, Any], Captura], bool]] = None  # o link que faltava no processo


def _ler_sei(captura: Captura) -> list[dict[str, Any]]:
    return andamentos_sei.ler_andamentos(captura["texto"]) if captura.get("texto") else _ler_padrao(captura)


CONECTORES = {conector.sistema: conector for conector in (
    Conector("SEI", lista="sei_processes", fonte="SEI", ler=_ler_sei, lista_orgaos="sei_orgaos",
             cadastrar=capturas_sei.processo_da_captura, completar=capturas_sei.completar_link),
)}
