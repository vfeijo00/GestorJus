"""Tutoriais animados da aba Ajuda.

Cada tarefa é uma cena: uma miniatura do app, em traço fino, onde um cursor faz a tarefa passo a
passo enquanto o texto do passo fica em destaque. Aqui ficam as cenas; quem toca a animação é
assets/tutorial.js, e o visual (o mesmo traço dos cartões do site) está em assets/tutorial.css.

Cada passo tem dois momentos: antes e depois do clique do cursor. Um desenho entra num momento
(`por`) e pode sair em outro (`tirar`). O palco mede 640 x 384.
"""

from __future__ import annotations

import functools
import html
import re
from pathlib import Path
from typing import Callable, Optional

import streamlit as st

_ASSETS = Path(__file__).parent / "assets"
_MENU = ("Home", "Painel Geral", "Processos e CNPJ", "Links e E-mails", "Ajuda", "Configurações")
PROCESSOS = "Processos e CNPJ"
_PC_SECOES = ("Itens monitorados", "Cadastro")
_LE_SECOES = ("Links de acesso", "E-mails padrão")
_X = 176  # onde começa o conteúdo, à direita do menu
_FIM = 99

PROCESSO = "00400-1/2026"


# --------------------------------------------------------------------------- traços

def _caixa(x: float, y: float, w: float, h: float, classe: str = "papel") -> str:
    """Retângulo com fundo e contorno que se desenha."""
    return (f'<rect class="f {classe}" x="{x}" y="{y}" width="{w}" height="{h}"/>'
            f'<path class="t" pathLength="1" d="M{x} {y}h{w}v{h}h{-w}z"/>')


def _traco(d: str, classe: str = "", transform: str = "") -> str:
    extra = f' transform="{transform}"' if transform else ""
    return f'<path class="t {classe}" pathLength="1" d="{d}"{extra}/>'


def _texto(x: float, y: float, texto: str, classe: str = "") -> str:
    return f'<text class="{classe}" x="{x}" y="{y}">{html.escape(texto)}</text>'


def _botao(x: float, y: float, w: float, rotulo: str, principal: bool = False) -> str:
    return (_caixa(x, y, w, 24, "oliva" if principal else "papel")
            + _texto(x + w / 2, y + 15.5, rotulo, "bt claro" if principal else "bt"))


def _visto(x: float, y: float) -> str:
    return _traco(f"M{x} {y}l4 4 8-9", "o")


# --------------------------------------------------------------------------- cena

class _Cena:
    def __init__(self, titulo: str, destino: str) -> None:
        self.titulo = titulo
        self.destino = destino  # tela que o botão "Ir para" abre
        self.passos: list[dict] = []
        self._partes: list[dict] = []
        self._momento = 0
        self._botao_janela = (0.0, 0.0)
        self._campos: list[float] = []
        self.por("fundo", '<rect class="f salvia" width="150" height="384"/>'
                 + _texto(16, 34, "gestorjus", "marca")
                 + "".join(_texto(20, self._y_menu(nome), nome, "mn") for nome in _MENU), antes=True)
        self._selecionar("Home", antes=True)
        self.por("tela", _texto(_X, 50, "Bem-vindo.", "h"), antes=True)

    @staticmethod
    def _y_menu(nome: str) -> int:
        return 74 + 28 * _MENU.index(nome)

    def _selecionar(self, nome: str, antes: bool = False) -> None:
        y = self._y_menu(nome)
        self.por("menu", f'<rect class="f chumbo" x="10" y="{y - 16}" width="130" height="25"/>'
                 + _texto(20, y, nome, "mn claro"), antes=antes)

    def por(self, grupo: str, *desenhos: str, antes: bool = False, atraso: float = 0, intervalo: float = .12) -> None:
        for i, svg in enumerate(desenhos):
            self._partes.append({"de": self._momento + (not antes), "ate": _FIM, "grupo": grupo,
                                 "atraso": round(atraso + i * intervalo, 2), "svg": svg})

    def tirar(self, grupo: str) -> None:
        """O que é do grupo some no clique do passo atual."""
        for parte in self._partes:
            if parte["grupo"] == grupo and parte["ate"] == _FIM:
                parte["ate"] = self._momento

    def passo(self, texto: str, x: float, y: float, *, espera: float = 1.3) -> None:
        """O cursor vai até (x, y) e clica depois de `espera` segundos."""
        self._momento = 2 * len(self.passos)
        marcado = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(texto))
        self.passos.append({"texto": marcado, "x": x, "y": y, "espera": espera})

    # ---- pedaços que se repetem

    def menu(self, nome: str, *tela: str, texto: Optional[str] = None) -> None:
        self.passo(texto or f"No menu, clique em **{nome}**.", 88, self._y_menu(nome) - 4)
        self.tirar("menu")
        self.tirar("tela")
        self._selecionar(nome)
        self.por("tela", _texto(_X, 50, nome, "h"), *tela, atraso=.1)

    def janela(self, titulo: str, campos: tuple[str, ...], botao: str) -> None:
        """Abre uma janela com campos vazios e um botão."""
        x, y, w = 214, 30, 376
        h = 52 + 41 * len(campos) + 42
        self.por("janela", '<rect class="f veu" width="640" height="384"/>' + _caixa(x, y, w, h, "folha")
                 + _texto(x + 18, y + 32, titulo, "h2"))
        self._campos = [y + 50 + 41 * i for i in range(len(campos))]
        for cy, rotulo in zip(self._campos, campos):
            self.por("janela", _texto(x + 18, cy + 8, rotulo, "rt") + _caixa(x + 18, cy + 13, w - 36, 21), atraso=.25)
        by = y + h - 37
        self.por("janela", _botao(x + 18, by, w - 36, botao, True), atraso=.4)
        self._botao_janela = (x + w / 2 + 70, by + 14)

    def preencher(self, texto: str, *valores: str) -> None:
        """Escreve nos campos da janela e clica no botão dela, que fecha."""
        self.passo(texto, *self._botao_janela, espera=1.5 + .75 * len(valores))
        for i, (cy, valor) in enumerate(zip(self._campos, valores)):
            self.por("janela", _texto(240, cy + 27.5, valor, "digita"), antes=True, atraso=.3 + .75 * i)
        self.tirar("janela")

    def enviado(self, texto: str) -> None:
        """O aviãozinho dos cartões do site."""
        self.por("enviado", _caixa(290, 118, 220, 136, "folha"),
                 _traco("M148 58c18-24 38-30 56-20", "o", "translate(190 120)"),
                 _traco("M206 44l62-16-26 56-11-23z", "o", "translate(190 120)"),
                 _traco("M231 61l37-33", "o", "translate(190 120)"),
                 _texto(400, 236, texto, "meio"), intervalo=.25)

    def pronta(self) -> dict:
        svg = "".join(
            f'<g class="g" data-de="{p["de"]}" data-ate="{p["ate"]}" style="--d:{p["atraso"]}s">{p["svg"]}</g>'
            for p in self._partes
        )
        return {"titulo": self.titulo, "destino": self.destino, "passos": self.passos, "svg": svg}


def _tabela(y: float, *colunas: str) -> str:
    return _caixa(_X, y, 440, 22, "creme") + "".join(
        _texto(_X + 12 + i * 440 / len(colunas), y + 14.5, coluna, "rt") for i, coluna in enumerate(colunas))


def _linha(y: float, *celulas: str, visto: bool = True) -> str:
    return _caixa(_X, y, 440, 24) + "".join(
        _texto(_X + 12 + i * 440 / len(celulas), y + 16, celula) for i, celula in enumerate(celulas)
    ) + (_visto(_X + 420, y + 13) if visto else "")


def _ferramentas(y: float) -> str:
    """Filtrar, adicionar, editar e excluir, como acima das tabelas do app."""
    return (_traco(f"M{_X + 4} {y - 5}h12l-4.5 5v6l-3-2v-4z") + _traco(f"M{_X + 36} {y - 6}v12M{_X + 30} {y}h12", "o")
            + _traco(f"M{_X + 57} {y + 5}l1-4 8-8 3 3-8 8z") + _traco(f"M{_X + 84} {y - 4}h12M{_X + 86} {y - 4}l1 10h6l1-10"))


# --------------------------------------------------------------------------- tarefas

def _menu_secoes(nomes: tuple[str, ...], aberta: str) -> str:
    """O menu do topo das páginas com partes: os nomes lado a lado, o da parte aberta preenchido."""
    partes = []
    for i, nome in enumerate(nomes):
        x = _X + 220 * i
        if nome == aberta:
            partes.append(f'<rect class="f oliva" x="{x}" y="64" width="216" height="30"/>'
                          + _texto(x + 108, 85, nome, "h2 meio claro"))
        else:
            partes.append(_texto(x + 108, 85, nome, "h2 meio"))
    return "".join(partes)


def _cadastro(cena: _Cena, sistema: str, *depois: str) -> None:
    cena.menu(PROCESSOS, _menu_secoes(_PC_SECOES, "Cadastro"),
              _texto(_X, 116, "Selecionar sistema", "rt") + _caixa(_X, 123, 440, 24) + _traco("M598 133l5 5 5-5"),
              texto=f"No menu, clique em **{PROCESSOS}** e, no topo, em **Cadastro**.")
    cena.passo(f"Em **Selecionar sistema**, escolha **{sistema}**.", 600, 137)
    cena.por("tela", _texto(_X + 10, 139, sistema, "digita"), *depois)


def _abas(*nomes: str, y: float = 136) -> str:
    x, partes = _X, []
    for i, nome in enumerate(nomes):
        largura = 6.1 * len(nome) + 4
        partes.append(_texto(x, y, nome) + (_traco(f"M{x} {y + 7}h{largura}", "o") if not i else ""))
        x += largura + 18
    return "".join(partes) + _traco(f"M{_X} {y + 7}h440", "leve")


def _perfil() -> _Cena:
    c = _Cena("Completar o perfil do escritório", "Home")
    c.por("tela", _caixa(436, 268, 180, 92, "folha") + _caixa(448, 280, 30, 30, "oliva")
          + _texto(488, 292, "Ana Souza") + _texto(488, 306, "Seu escritório", "rt"), _botao(448, 324, 156, "Editar perfil"),
          antes=True, atraso=.2)
    c.passo("Na **Home**, no canto da tela, clique em **Editar perfil do escritório**.", 560, 338)
    c.janela("Perfil do escritório", ("Nome do Escritório", "Estado principal", "Áreas de atuação"), "Salvar")
    c.preencher("Preencha os dados do escritório e clique em **Salvar**.", "Souza Advocacia", "DF", "Administrativo")
    c.por("tela", _visto(590, 284))
    return c


def _orgao() -> _Cena:
    c = _Cena("Adicionar o órgão", f"{PROCESSOS} › Cadastro")
    _cadastro(c, "SEI", _abas("Todos os processos", "+", y=172))
    c.passo("Abra a aba **+**.", 313, 169)
    c.por("tela", _traco("M308 179h10", "o"), _botao(_X, 196, 130, "Adicionar órgão"))
    c.passo("Clique em **Adicionar órgão**.", 270, 210)
    c.janela("Adicionar órgão", ("Nome do órgão",), "Adicionar órgão")
    c.preencher("Escreva o nome do órgão onde o processo tramita e confirme.", "Secretaria de Justiça")
    c.por("tela", _caixa(_X, 242, 200, 26, "folha") + _texto(_X + 12, 259, "Secretaria de Justiça") + _visto(350, 256))
    return c


def _processo() -> _Cena:
    c = _Cena("Informar o processo", f"{PROCESSOS} › Cadastro")
    _cadastro(c, "SEI", _abas("Todos os processos", "+", y=172), _ferramentas(198),
              _tabela(214, "Número", "Interessado", "Órgão"))
    c.passo("Clique no **+** acima da tabela.", _X + 37, 199)
    c.janela("Cadastrar processo", ("Órgão", "Número do processo", "Interessado", "Responsável"), "Cadastrar processo")
    c.preencher("Informe os dados do processo que já existe no SEI e clique em **Cadastrar processo**.",
                "Secretaria de Justiça", PROCESSO, "Federação X", "Ana Souza")
    c.por("tela", _linha(236, PROCESSO, "Federação X", "Sec. de Justiça"))
    return c


def _cnpj() -> _Cena:
    c = _Cena("Monitorar um CNPJ", f"{PROCESSOS} › Cadastro")
    _cadastro(c, "DJe", _abas("CNPJ", "Processos", y=172), _ferramentas(198), _tabela(214, "CNPJ", "Razão Social"))
    c.passo("Na aba **CNPJ**, clique no **+**.", _X + 37, 199)
    c.janela("Cadastrar CNPJ", ("CNPJ", "Razão Social"), "Adicionar CNPJ")
    c.preencher("Informe o CNPJ e a razão social e confirme.", "00.000.000/0001-00", "Federação X")
    c.por("tela", _linha(236, "00.000.000/0001-00", "Federação X"))
    return c


def _envio() -> _Cena:
    c = _Cena("Ativar o envio de e-mails", "Links e E-mails")
    _tela_emails(c)
    c.passo("Em **Conta para envio automático**, clique em **Conectar conta Google** e entre na sua conta.", _X + 85, 244)
    c.por("tela", _texto(_X + 182, 248, "Conectada") + _visto(_X + 244, 244),
          _caixa(_X, 272, 14, 14) + _texto(_X + 24, 283, "Enviar e-mails automáticos"))
    c.passo("Marque **Enviar e-mails automáticos**.", _X + 8, 281)
    c.por("tela", _traco(f"M{_X + 3} 279l3 4 6-8", "o"))
    c.janela("Envio automático de e-mails", (), "Autorizar no Google")
    c.preencher("Clique em **Autorizar no Google**. Pronto: os e-mails saem direto pelo app.")
    c.enviado("Envio ativado")
    return c


def _equipe() -> _Cena:
    c = _Cena("Convidar um colega", "Home")
    c.por("tela", _caixa(436, 290, 180, 34, "folha") + _texto(526, 311, "Equipe do escritório", "bt"),
          antes=True, atraso=.2)
    c.passo("Na **Home**, no canto da tela, clique em **Equipe do escritório**.", 590, 309)
    c.janela("Equipe do escritório", ("E-mails",), "Convidar")
    c.preencher("Escreva o e-mail da pessoa e clique em **Convidar**.", "maria@escritorio.com.br")
    c.por("tela", _caixa(_X, 90, 300, 30, "folha") + _texto(_X + 14, 109, "maria@escritorio.com.br") + _visto(448, 106))
    c.passo("Avise a pessoa: ela entra no gestorjus com esse mesmo e-mail.", 400, 110)
    return c


def _tela_links(cena: _Cena, com_link: bool = True) -> None:
    cena.menu("Links e E-mails", _menu_secoes(_LE_SECOES, "Links de acesso"),
              _texto(_X, 126, "Links cadastrados", "rt"),
              _texto(_X + 290, 104, "Peça a renovação dos que vencem.", "rt"),
              _botao(_X + 290, 110, 150, "Solicitar novos links"),
              _ferramentas(146), _tabela(160, "Órgão", "Processo", "Validade"),
              *([_linha(182, "Sec. de Justiça", PROCESSO, "vence em 5 dias", visto=False)] if com_link else []))


def _tela_emails(cena: _Cena) -> None:
    cena.menu("Links e E-mails", _menu_secoes(_LE_SECOES, "Links de acesso"))
    cena.passo("No topo, clique em **E-mails padrão**.", _X + 330, 80)
    cena.tirar("tela")
    cena.por("tela", _texto(_X, 50, "Links e E-mails", "h"), _menu_secoes(_LE_SECOES, "E-mails padrão"),
             _texto(_X, 116, "E-mails padrão", "rt"), _ferramentas(134), _tabela(148, "Nome", "Assunto"),
             _linha(170, "Renovação de link", "Solicitação de renovação...", visto=False),
             _texto(_X, 222, "Conta para envio automático", "rt"), _botao(_X, 232, 170, "Conectar conta Google"),
             atraso=.1)


def _link() -> _Cena:
    c = _Cena("Guardar o link de acesso", "Links e E-mails")
    _tela_links(c, com_link=False)
    c.passo("Clique no **+** acima da tabela.", _X + 37, 147)
    c.janela("Cadastrar link de acesso", ("Órgão", "Processo vinculado", "Link de acesso", "Prazo de validade",
                                          "E-mail do órgão"), "Cadastrar link")
    c.preencher("Cole o link que o órgão enviou, com o prazo e o e-mail do órgão, e confirme.",
                "Secretaria de Justiça", PROCESSO, "https://sei.orgao.gov.br/...", "30/06/2027", "protocolo@orgao.gov.br")
    c.por("tela", _linha(182, "Sec. de Justiça", PROCESSO, "30/06/2027"))
    return c


_ANDAMENTOS = (("02/12  15:21", "GAB", "Processo recebido"), ("01/12  10:30", "PROT", "Documento juntado"),
               ("30/11  09:12", "PROT", "Processo gerado"))


DESCRICAO = ("Pedido de credenciamento da federação.", "Aguarda o parecer do gabinete.")
_FONTES_X = 452  # a caixa de fontes, à direita do título
_ICONES_Y = 102  # as ações do item, acima da caixa de fontes
_ANEXAR_Y = 125  # o clipe, no alto da caixa
_ICONE_X = {"editar": 547, "extrato": 566, "email": 585, "dados": 604, "anexar": 604}


def _icones_do_item() -> str:
    """Os ícones das ações (editar, extrato, e-mail e dados) acima da caixa de fontes, e o clipe dentro dela."""
    x, y, ya = _ICONE_X, _ICONES_Y, _ANEXAR_Y
    return (_traco(f"M{x['editar'] - 6} {y + 10}l1-4 8-8 3 3-8 8z")
            + _traco(f"M{x['extrato']} {y - 1}v9M{x['extrato'] - 4} {y + 4}l4 4 4-4M{x['extrato'] - 6} {y + 11}h12")
            + _traco(f"M{x['email'] - 7} {y}h14v10h-14zM{x['email'] - 7} {y}l7 6 7-6")
            + _traco(f"M{x['dados'] - 5} {y + 10}v-4M{x['dados']} {y + 10}v-9M{x['dados'] + 5} {y + 10}v-6")
            + _traco(f"M{x['anexar'] + 3} {ya + 1}v8a3 3 0 0 1-6 0v-9a2 2 0 0 1 4 0v8"))


def _fonte(y: float, nome: str, meta: str) -> str:
    return (_traco(f"M{_FONTES_X + 10} {y}h144", "leve") + _texto(_FONTES_X + 12, y + 16, nome)
            + _texto(_FONTES_X + 12, y + 29, meta, "rt"))


def _pagina_do_processo(descricao: bool = True, fontes: tuple[tuple[str, str], ...] = (
        ("peticao_inicial.pdf", "Peça · 1,2 MB"),)) -> tuple[str, ...]:
    """A página do processo: título, descrição e movimentações à esquerda; a caixa de fontes à direita."""
    texto = ((_texto(_X, 164, DESCRICAO[0], "digita") + _texto(_X, 178, DESCRICAO[1], "digita")) if descricao
             else _texto(_X, 164, "Clique para descrever este processo…", "rt"))
    caixa = (_caixa(_FONTES_X, 116, 164, 150, "folha") + _texto(_FONTES_X + 12, 137, "Fontes", "h2")
             + _icones_do_item() + "".join(_fonte(149 + 36 * i, nome, meta) for i, (nome, meta) in enumerate(fontes)))
    return (_texto(_X, 50, PROCESSOS, "h"), _menu_secoes(_PC_SECOES, "Itens monitorados"),
            _texto(_X, 118, "SEI · Sec. de Justiça", "rt") + _texto(_X, 142, f"Processo {PROCESSO}", "h2"), texto,
            caixa,
            _texto(_X, 220, "Movimentações", "h2") + _botao(_X + 112, 205, 92, "Abrir tabela")
            + _texto(_X, 240, "3 registradas · última em 02/12: Processo recebido", "rt"))


def _tela_processo(cena: _Cena, descricao: bool = True) -> None:
    """Itens monitorados e, depois do clique no card, a página do processo."""
    cena.menu(PROCESSOS, _menu_secoes(_PC_SECOES, "Itens monitorados"),
              _caixa(_X, 110, 440, 58, "folha") + _texto(_X + 12, 127, "SEI · Sec. de Justiça", "rt")
              + _texto(_X + 12, 148, PROCESSO, "h2") + _texto(_X + 12, 161, "Responsável: Ana", "rt")
              + _traco(f"M{_X + 224} 118v42", "leve") + _texto(_X + 236, 127, "Última movimentação", "rt")
              + _texto(_X + 236, 146, "02/12 · Processo recebido") + _traco(f"M{_X + 424} 134l5 5-5 5"),
              texto=f"No menu, clique em **{PROCESSOS}** e, no topo, em **Itens monitorados**.")
    cena.passo("Clique no card do processo para abrir a página dele.", _X + 150, 140)
    cena.tirar("tela")
    cena.por("tela", *_pagina_do_processo(descricao), atraso=.1)


def _janela_processo(cena: _Cena, titulo: str) -> None:
    """A janela que um botão do processo abre (o Streamlit abre uma por vez, no meio da tela)."""
    cena.por("janela", '<rect class="f veu" width="640" height="384"/>' + _caixa(214, 30, 376, 300, "folha")
             + _texto(232, 62, titulo, "h2") + _texto(552, 60, "?", "h2 meio") + _texto(572, 60, "×", "h2 meio"))


def _atualizar() -> _Cena:
    c = _Cena("Atualizar as movimentações", f"{PROCESSOS} › Itens monitorados")
    _tela_processo(c)
    c.passo("Ao lado de **Movimentações**, clique em **Abrir tabela**. Na janela ficam as recentes e a consulta "
            "para atualizar.", _X + 158, 217)
    _janela_processo(c, "Atualizar movimentações")
    c.por("janela", _botao(232, 72, 340, "Consultar no SEI", True), _caixa(232, 106, 340, 64),
          _botao(232, 178, 90, "Importar", True), atraso=.2)
    c.passo("Na janela, clique em **Consultar no SEI**. O SEI abre em outra aba.", 402, 84)
    c.por("sei", '<rect class="f veu" width="640" height="384"/>' + _caixa(60, 44, 520, 250, "folha")
          + _caixa(60, 44, 520, 24, "creme") + _texto(74, 60, "sei.orgao.gov.br", "rt"),
          _texto(82, 100, "Lista de Andamentos", "h2"))
    for i, colunas in enumerate(_ANDAMENTOS):
        y = 118 + 32 * i
        c.por("sei", _caixa(82, y, 476, 28) + "".join(
            _texto(x, y + 18, t) for x, t in zip((96, 210, 300), colunas)), atraso=.4 + .15 * i)
    c.passo("No SEI, selecione as linhas da **Lista de Andamentos** e copie (Ctrl + C).", 540, 206, espera=1.5)
    c.por("sei", '<rect class="f marca-texto" x="82" y="118" width="476" height="92"/>',
          _caixa(270, 232, 100, 28, "oliva") + _texto(320, 250, "Ctrl + C", "bt claro"))
    c.passo("De volta ao gestorjus, cole na janela, em **Colar andamentos do SEI** (Ctrl + V).", 402, 138)
    c.tirar("sei")
    for i, colunas in enumerate(_ANDAMENTOS):
        c.por("janela", _texto(244, 123 + 13 * i, "   ".join(colunas), "digita"), atraso=.3 + .3 * i)
    c.passo("Clique em **Importar**. O histórico fica organizado no gestorjus.", 277, 190)
    for i, (data, unidade, descricao) in enumerate(_ANDAMENTOS):
        c.por("janela", _caixa(232, 212 + 26 * i, 340, 24) + "".join(
            _texto(x, 228 + 26 * i, t) for x, t in zip((244, 318, 372), (data, unidade, descricao))),
            atraso=.2 + .2 * i)
    return c


def _informar() -> _Cena:
    c = _Cena("Informar as movimentações por e-mail", f"{PROCESSOS} › Itens monitorados")
    _tela_processo(c)
    c.passo("Acima da caixa de Fontes, clique no envelope (**Informar por e-mail**) e escolha um e-mail da lista. As "
            "últimas movimentações já vêm no texto.", _ICONE_X["email"], _ICONES_Y + 5)
    _janela_processo(c, "Informar por e-mail")
    c.por("janela", _texto(232, 82, "E-mail padrão", "rt") + _caixa(232, 88, 160, 21)
          + _texto(240, 102, "Aviso ao cliente", "digita") + _texto(404, 82, "Para", "rt") + _caixa(404, 88, 168, 21),
          _caixa(232, 120, 340, 100), atraso=.2)
    c.por("janela", *(_texto(244, 138 + 16 * i, t, "digita") for i, t in enumerate((
        "Prezados,", "Informamos as últimas movimentações do processo:", "02/12 – Processo recebido",
        "01/12 – Documento juntado"))), atraso=.5, intervalo=.3)
    c.por("janela", _botao(232, 232, 120, "Enviar e-mail", True), atraso=.6)
    c.passo("Escreva para quem vai o aviso, confira a mensagem e clique em **Enviar e-mail**.", 292, 244, espera=2.4)
    c.por("janela", _texto(410, 102, "cliente@exemplo.com.br", "digita"), antes=True, atraso=.3)
    c.enviado("E-mail enviado")
    return c


def _descricao_e_extrato() -> _Cena:
    c = _Cena("Descrever o processo e baixar o extrato", f"{PROCESSOS} › Itens monitorados")
    _tela_processo(c, descricao=False)
    c.passo("Clique no texto abaixo do título e escreva ali mesmo. Clique fora para salvar.", _X + 90, 160, espera=2.4)
    c.tirar("tela")
    pagina = list(_pagina_do_processo())
    pagina[3] += _traco(f"M{_X} 184h260", "o")
    c.por("tela", *pagina, atraso=.1)
    c.passo("Acima da caixa de Fontes, clique no ícone de download (**Baixar extrato**): sai o comprovante da checagem, "
            "em PDF, com a data e todas as movimentações.", _ICONE_X["extrato"], _ICONES_Y + 5)
    c.enviado("Extrato baixado")
    return c


def _fontes() -> _Cena:
    c = _Cena("Adicionar fontes ao processo", f"{PROCESSOS} › Itens monitorados")
    _tela_processo(c)
    c.passo("Na caixa de **Fontes**, clique no clipe.", _ICONE_X["anexar"], _ANEXAR_Y + 5)
    _janela_processo(c, "Adicionar fonte")
    c.por("janela", _caixa(232, 76, 340, 96, "creme") + _texto(402, 128, "Arraste os PDFs ou clique para escolher", "meio"),
          _texto(232, 192, "Tipo", "rt") + _caixa(232, 198, 110, 21) + _texto(354, 192, "Observação (opcional)", "rt")
          + _caixa(354, 198, 218, 21),
          _botao(232, 234, 340, "Adicionar", True), atraso=.2)
    c.passo("Escolha os PDFs (peças, decisões, contratos) e o tipo. Só PDF é aceito.", 402, 128, espera=2)
    c.por("janela", _texto(402, 162, "decisao_liminar.pdf", "digita meio"), _texto(240, 213, "Decisão", "digita"),
          atraso=.3)
    c.passo("Clique em **Adicionar**. A fonte fica guardada com o processo, para toda a equipe.", 402, 246)
    c.tirar("janela")
    c.tirar("tela")
    c.por("tela", *_pagina_do_processo(fontes=(("decisao_liminar.pdf", "Decisão · 640 KB · 2.130 palavras"),
                                               ("peticao_inicial.pdf", "Peça · 1,2 MB"))))
    c.passo("Clique no nome da fonte para ler o texto dela, baixar ou excluir.", _FONTES_X + 60, 148)
    _janela_processo(c, "decisao_liminar.pdf")
    c.por("janela", _texto(232, 82, "Decisão · 640 KB · 2.130 palavras", "rt"), _caixa(232, 94, 340, 150, "creme"),
          atraso=.2)
    c.por("janela", *(_texto(246, 116 + 16 * i, t) for i, t in enumerate((
        "DECISÃO", "Trata-se de pedido de tutela de urgência…", "Defiro o pedido liminar para suspender",
        "os efeitos do ato até o julgamento final."))), atraso=.4, intervalo=.25)
    c.por("janela", _botao(232, 256, 166, "Baixar") + _botao(406, 256, 166, "Excluir"), atraso=.6)
    return c


def _pedir_link() -> _Cena:
    c = _Cena("Pedir um novo link ao órgão", "Links e E-mails")
    _tela_links(c)
    c.passo("No canto, clique em **Solicitar novos links**.", _X + 365, 122)
    c.janela("Solicitar novo link de acesso", (f"Sec. de Justiça · Processo {PROCESSO}",), "Confirmar e enviar")
    c.preencher("Para cada link vencendo, escolha um e-mail da lista, confira e envie. O pedido vai para o "
                "e-mail do órgão.", "Renovação de link")
    c.enviado("Pedido enviado")
    return c


def _modelo() -> _Cena:
    c = _Cena("Criar um e-mail padrão", "Links e E-mails")
    _tela_emails(c)
    c.passo("Clique no **+** acima da lista.", _X + 37, 135)
    c.janela("E-mail padrão", ("Nome na lista", "Assunto", "Mensagem"), "Salvar")
    c.preencher("Dê um nome, escreva a mensagem e salve. Faça um para cada cliente ou órgão.",
                "Pedido à Sec. de Justiça", "Novo link – Processo {processo}", "Prezados, solicitamos...")
    c.por("tela", _linha(194, "Pedido à Sec. de Justiça", "Novo link – Processo..."))
    return c


def _trocar_link() -> _Cena:
    c = _Cena("Trocar o link quando o órgão responder", "Links e E-mails")
    _tela_links(c)
    c.passo("Clique na linha do link que venceu.", 330, 194)
    c.por("tela", '<rect class="f marca-texto" x="176" y="182" width="440" height="24"/>')
    c.passo("Clique no **lápis**.", _X + 64, 148)
    c.janela("Editar link de acesso", ("Link de acesso", "Prazo de validade"), "Salvar alterações")
    c.preencher("Cole o novo link, atualize o prazo e salve.", "https://sei.orgao.gov.br/novo", "30/12/2027")
    c.por("tela", _linha(182, "Sec. de Justiça", PROCESSO, "30/12/2027"))
    return c


def _alerta() -> _Cena:
    c = _Cena("Escolher quando ser avisado", "Configurações")
    c.menu("Configurações", _abas("Conta", "Escritório", "Alertas", "Aparência"))
    c.passo("Abra a aba **Alertas**.", 345, 133)
    c.por("tela", _traco("M311.5 143h46.7", "o"), _texto(_X, 172, "Avisar quantos dias antes de um link vencer?", "rt")
          + _caixa(_X, 180, 240, 24))
    c.passo("Escolha com quantos dias de antecedência quer ser avisado.", 380, 194)
    c.por("tela", _texto(_X + 10, 196, "15", "digita"))
    c.por("tela", _caixa(570, 18, 46, 26, "folha") + _traco("M580 34v-4c0-9 12-9 12 0v4l2 3h-16zM584 39c1 2 3 2 4 0", "o")
          + _texto(600, 35, "1"),
          _caixa(426, 43, 190, 48, "folha") + _texto(440, 63, "Links a vencer", "rt")
          + _texto(440, 79, f"{PROCESSO} (em 15 dias)"), atraso=.6, intervalo=.5)
    c.passo("O **sino** no alto da tela mostra quantos links estão vencidos ou perto de vencer.", 600, 34)
    return c


def _painel() -> _Cena:
    c = _Cena("Conferir tudo no Painel Geral", "Painel Geral")
    c.menu("Painel Geral", _tabela(84, "Processo", "Órgão", "Última consulta"),
           _linha(106, PROCESSO, "Sec. de Justiça", "hoje", visto=False),
           _linha(130, "00410-7/2026", "Sec. de Saúde", "há 12 dias", visto=False),
           _linha(154, "00055-3/2025", "Sec. de Obras", "há 20 dias", visto=False))
    c.passo("Veja há quanto tempo cada processo não é consultado e clique em um deles.", 400, 168)
    c.por("tela", '<rect class="f marca-texto" x="176" y="154" width="440" height="24"/>',
          _botao(_X, 196, 180, "Atualizar movimentações", True))
    c.passo("Clique em **Atualizar movimentações** para abrir o histórico.", _X + 90, 208)
    for i, (data, unidade, descricao) in enumerate(_ANDAMENTOS):
        c.por("tela", _linha(236 + 26 * i, data, unidade, descricao, visto=False), atraso=.2 * i)
    return c


# --------------------------------------------------------------------------- tutoriais

# Os desenhos dos cartões, no mesmo traço dos cartões do site (viewBox 120 x 76).
_ICONES = {
    "basico": _traco("M34 10h52v58H34z") + _traco("M43 24l3 3 6-7", "o") + _traco("M58 24h20") + _traco("M43 40l3 3 6-7", "o")
              + _traco("M58 40h20") + _traco("M43 56l3 3 6-7", "o") + _traco("M58 56h20"),
    "assistido": _traco("M10 14h50v42H10z") + _traco("M10 24h50") + _traco("M18 34h28") + _traco("M18 43h20")
                 + _traco("M66 36h14M75 31l5 5-5 5", "o") + _traco("M86 18h24v40H86z") + _traco("M92 14h12v8H92z", "o"),
    "api": _traco("M14 20c0-9 32-9 32 0v34c0 9-32 9-32 0zM14 20c0 9 32 9 32 0") + _traco("M14 37c0 9 32 9 32 0")
           + _traco("M54 37h20M69 32l5 5-5 5", "o") + _traco("M82 18h28v38H82z") + _traco("M89 29h14") + _traco("M89 38h14"),
    "push": _traco("M12 20h48v34H12z") + _traco("M12 20l24 18 24-18") + _traco("M66 37h14M75 32l5 5-5 5", "o")
            + _traco("M87 46c0-28 22-28 22 0l3 6H84zM94 56c1 5 7 5 8 0"),
}


@functools.lru_cache(maxsize=8)
def montar(conectores: frozenset[str]) -> list[dict]:
    """Os tutoriais disponíveis com estes conectores, prontos para o player."""
    sei, dje = "SEI" in conectores, "DJE" in conectores
    basico = [_perfil, *((_orgao, _processo) if sei else ()), *((_cnpj,) if dje else ()), _envio, _equipe]
    assistido = [_orgao, _processo, _link, _atualizar, _informar, _descricao_e_extrato, _fontes, _modelo, _pedir_link, _trocar_link,
                 _alerta, _painel]

    def tutorial(chave: str, grupo: str, nome: str, texto: str, cenas: list[Callable[[], _Cena]]) -> dict:
        return {"chave": chave, "grupo": grupo, "nome": nome, "texto": texto, "icone": _ICONES[chave],
                "tarefas": [cena().pronta() for cena in cenas]}

    return [
        tutorial("basico", "Comece por aqui", "Tutorial básico", "Deixe o escritório pronto para usar.", basico),
        tutorial("assistido", "Modelos de consulta", "Monitoramento assistido",
                 "Você copia do portal, o gestorjus organiza.", assistido if sei else []),
        tutorial("api", "", "API", "O gestorjus busca direto na base do órgão.", []),
        tutorial("push", "", "Push", "O órgão avisa por e-mail.", []),
    ]


@functools.lru_cache(maxsize=1)
def _componente():
    return st.components.v2.component(
        "gestorjus_tutorial", html='<div class="tut"></div>',
        css=(_ASSETS / "tutorial.css").read_text(encoding="utf-8"),
        js=(_ASSETS / "tutorial.js").read_text(encoding="utf-8"),
    )


def render(conectores: frozenset[str]) -> Optional[str]:
    """Mostra os tutoriais. Devolve a tela pedida no botão "Ir para", se a pessoa clicou nele."""
    return _componente()(data=montar(conectores), key="ajuda_tutoriais", on_ir_change=lambda: None).ir
