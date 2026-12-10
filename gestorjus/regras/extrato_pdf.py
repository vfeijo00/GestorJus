"""O extrato de movimentações em PDF: o comprovante de que um processo ou CNPJ foi conferido.

Traz quem emitiu e quando, os dados do item, o resumo da checagem e todas as movimentações
registradas, fonte por fonte, com um código de conferência que muda se qualquer movimentação mudar.

O PDF é escrito aqui mesmo, sem biblioteca: só texto e linhas, nas fontes Helvetica que todo leitor
de PDF já tem. A quebra de linha usa a largura de cada letra nessas fontes (tabelas abaixo).
"""

from __future__ import annotations

import hashlib
import unicodedata
from datetime import date, datetime
from typing import Any, Iterable, Mapping, Optional, Sequence

LARGURA, ALTURA = 595.28, 841.89  # A4, em pontos
MARGEM = 48
_RODAPE = 30  # altura reservada ao rodapé
_CONTEUDO = LARGURA - 2 * MARGEM

TINTA = (23, 35, 43)
SUAVE = (111, 124, 128)
DESTAQUE = (94, 107, 67)  # destaque do DESIGN.md
DESTAQUE_CLARO = (236, 238, 223)
LINHA = (225, 230, 224)

# Largura de cada caractere de ' ' a '~', em milésimos do tamanho da fonte (métricas Adobe).
_HELVETICA = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
)
_HELVETICA_NEGRITO = (
    278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
    975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
    333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584,
)


def _largura_letra(letra: str, negrito: bool) -> int:
    tabela = _HELVETICA_NEGRITO if negrito else _HELVETICA
    base = unicodedata.normalize("NFD", letra)[0]  # "ç" mede como "c", "Á" como "A"
    posicao = ord(base) - 32
    return tabela[posicao] if 0 <= posicao < len(tabela) else 556


def largura(texto: str, tamanho: float, negrito: bool = False) -> float:
    return sum(_largura_letra(letra, negrito) for letra in texto) * tamanho / 1000


def quebrar(texto: str, largura_max: float, tamanho: float, negrito: bool = False) -> list[str]:
    """As linhas do texto que cabem na largura; uma palavra maior que a linha é partida."""
    linhas: list[str] = []
    for paragrafo in str(texto or "").splitlines() or [""]:
        atual = ""
        for palavra in paragrafo.split():
            tentativa = f"{atual} {palavra}" if atual else palavra
            if largura(tentativa, tamanho, negrito) <= largura_max:
                atual = tentativa
                continue
            if atual:
                linhas.append(atual)
            while largura(palavra, tamanho, negrito) > largura_max:
                corte = next((i for i in range(len(palavra) - 1, 0, -1)
                              if largura(palavra[:i], tamanho, negrito) <= largura_max), 1)
                linhas.append(palavra[:corte])
                palavra = palavra[corte:]
            atual = palavra
        linhas.append(atual)
    return linhas


def _cor(rgb: tuple[int, int, int]) -> str:
    return " ".join(f"{canal / 255:.3f}" for canal in rgb)


def _literal(texto: str) -> str:
    """O texto como string do PDF, em WinAnsi (o Latin-1 do Windows, que tem os acentos do português)."""
    bruto = texto.encode("cp1252", errors="replace").decode("latin-1")
    return "(" + bruto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


class _Documento:
    def __init__(self) -> None:
        self.paginas: list[list[str]] = []
        self.y = 0.0
        self.nova_pagina()

    def nova_pagina(self) -> None:
        self.paginas.append([])
        self.y = ALTURA - MARGEM

    def caber(self, altura: float) -> bool:
        """Passa para a próxima página se a altura não cabe nesta. Diz se passou."""
        if self.y - altura < MARGEM + _RODAPE:
            self.nova_pagina()
            return True
        return False

    def texto(self, x: float, y: float, texto: str, tamanho: float, negrito: bool = False, cor=TINTA) -> None:
        self.paginas[-1].append(
            f"BT /{'F2' if negrito else 'F1'} {tamanho:g} Tf {_cor(cor)} rg {x:.2f} {y:.2f} Td {_literal(texto)} Tj ET")

    def traco(self, x1: float, y1: float, x2: float, y2: float, cor=LINHA, espessura: float = .6) -> None:
        self.paginas[-1].append(f"{_cor(cor)} RG {espessura:g} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def faixa(self, x: float, y: float, w: float, h: float, cor) -> None:
        self.paginas[-1].append(f"{_cor(cor)} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def paragrafo(self, texto: str, tamanho: float = 9.5, negrito: bool = False, cor=TINTA,
                  x: float = MARGEM, largura_max: float = _CONTEUDO, entrelinha: float = 1.4) -> None:
        for linha in quebrar(texto, largura_max, tamanho, negrito):
            self.caber(tamanho * entrelinha)
            self.y -= tamanho * entrelinha
            self.texto(x, self.y, linha, tamanho, negrito, cor)

    def secao(self, titulo: str) -> None:
        self.caber(46)
        self.y -= 26
        self.texto(MARGEM, self.y, titulo, 11.5, True, DESTAQUE)
        self.y -= 7
        self.traco(MARGEM, self.y, LARGURA - MARGEM, self.y, DESTAQUE, .8)

    def campos(self, pares: Iterable[tuple[str, str]]) -> None:
        """Rótulo à esquerda, valor à direita. A coluna dos rótulos cresce com o maior deles (até um limite;
        passando dele, o rótulo quebra em mais de uma linha), para nenhum encostar no valor."""
        pares = list(pares)
        folga, entrelinha = 14, 9.5 * 1.45
        maior = max((largura(rotulo, 9, True) for rotulo, _ in pares), default=0)
        rotulo_w = min(230, max(150, maior + folga))
        for rotulo, valor in pares:
            rotulos = quebrar(rotulo, rotulo_w - folga, 9, True)
            linhas = quebrar(str(valor or "—"), _CONTEUDO - rotulo_w, 9.5)
            altas = max(len(rotulos), len(linhas))
            self.caber(entrelinha * altas + 4)
            self.y -= entrelinha
            for i, linha in enumerate(rotulos):
                self.texto(MARGEM, self.y - i * entrelinha, linha, 9, True, SUAVE)
            for i, linha in enumerate(linhas):
                self.texto(MARGEM + rotulo_w, self.y - i * entrelinha, linha, 9.5)
            self.y -= entrelinha * (altas - 1) + 4

    def tabela(self, titulos: Sequence[str], larguras: Sequence[float], linhas: list[Sequence[str]]) -> None:
        tamanho, entrelinha, folga = 8.5, 8.5 * 1.35, 5

        def cabecalho() -> None:
            self.y -= 18
            self.faixa(MARGEM, self.y - 5, _CONTEUDO, 18, DESTAQUE_CLARO)
            x = MARGEM + 6
            for titulo, w in zip(titulos, larguras):
                self.texto(x, self.y, titulo, 8.5, True)
                x += w

        self.caber(40)
        cabecalho()
        self.y -= 5
        for celulas in linhas:
            quebradas = [quebrar(celula, w - 12, tamanho) for celula, w in zip(celulas, larguras)]
            altura = max(len(q) for q in quebradas) * entrelinha + 2 * folga
            if self.caber(altura):
                cabecalho()
                self.y -= 5
            topo = self.y - folga
            x = MARGEM + 6
            for linhas_da_celula, w in zip(quebradas, larguras):
                for i, linha in enumerate(linhas_da_celula):
                    self.texto(x, topo - (i + 1) * entrelinha + 2, linha, tamanho)
                x += w
            self.y -= altura
            self.traco(MARGEM, self.y, LARGURA - MARGEM, self.y)

    def em_bytes(self, rodape: str, titulo: str, criado: datetime) -> bytes:
        total = len(self.paginas)
        for numero, pagina in enumerate(self.paginas, start=1):
            y = MARGEM - 14
            pagina.append(f"{_cor(LINHA)} RG .6 w {MARGEM:.2f} {y + 12:.2f} m {LARGURA - MARGEM:.2f} {y + 12:.2f} l S")
            pagina.append(f"BT /F1 7.5 Tf {_cor(SUAVE)} rg {MARGEM:.2f} {y:.2f} Td {_literal(rodape)} Tj ET")
            contagem = f"Página {numero} de {total}"
            x = LARGURA - MARGEM - largura(contagem, 7.5)
            pagina.append(f"BT /F1 7.5 Tf {_cor(SUAVE)} rg {x:.2f} {y:.2f} Td {_literal(contagem)} Tj ET")
        return _montar(self.paginas, titulo, criado)


def _texto_do_pdf(texto: str) -> str:
    """Texto dos metadados (título do arquivo), em UTF-16 para qualquer acento."""
    return "<FEFF" + texto.encode("utf-16-be").hex().upper() + ">"


def _montar(paginas: list[list[str]], titulo: str, criado: datetime) -> bytes:
    objetos: list[bytes] = []

    def objeto(corpo: bytes) -> int:
        objetos.append(corpo)
        return len(objetos)

    objeto(b"")  # 1: catálogo, preenchido no fim
    objeto(b"")  # 2: árvore de páginas, idem
    fonte = objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    negrito = objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    info = objeto(f"<< /Title {_texto_do_pdf(titulo)} /Producer (gestorjus) "
                  f"/CreationDate (D:{criado:%Y%m%d%H%M%S}) >>".encode("latin-1"))
    folhas = []
    for operacoes in paginas:
        fluxo = "\n".join(operacoes).encode("latin-1")
        conteudo = objeto(b"<< /Length %d >>\nstream\n" % len(fluxo) + fluxo + b"\nendstream")
        folhas.append(objeto(
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {LARGURA} {ALTURA}] "
             f"/Resources << /Font << /F1 {fonte} 0 R /F2 {negrito} 0 R >> >> /Contents {conteudo} 0 R >>").encode()))
    objetos[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos[1] = (f"<< /Type /Pages /Kids [{' '.join(f'{f} 0 R' for f in folhas)}] /Count {len(folhas)} >>").encode()

    saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posicoes = []
    for numero, corpo in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n" % numero + corpo + b"\nendobj\n"
    inicio_xref = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    saida += b"".join(b"%010d 00000 n \n" % posicao for posicao in posicoes)
    saida += (b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(objetos) + 1, info, inicio_xref))
    return bytes(saida)


# --------------------------------------------------------------------------- o extrato

def _dia(valor: Any) -> Optional[date]:
    return valor.date() if isinstance(valor, datetime) else valor if isinstance(valor, date) else None


def _celulas(linha: Mapping[str, Any]) -> tuple[str, str, str]:
    quando = _dia(linha.get("Data"))
    onde = next((str(linha[c]) for c in ("Unidade", "Unidade/Órgão", "Relator")
                 if linha.get(c) and str(linha[c]).lower() not in ("não informado", "não informada")), "")
    descricao = str(linha.get("Descrição") or "")
    if linha.get("Processo"):
        descricao = f"Processo {linha['Processo']} · {descricao}"
    return (f"{quando:%d/%m/%Y}" if quando else "sem data"), onde, descricao


def _ordenadas(linhas: list[dict]) -> list[dict]:
    return sorted(linhas, key=lambda linha: _dia(linha.get("Data")) or date.min, reverse=True)


def _titulo_da_coluna(linhas: list[dict]) -> str:
    if any(linha.get("Relator") for linha in linhas):
        return "Relator"
    return "Órgão" if any("Unidade/Órgão" in linha for linha in linhas) else "Unidade"


def codigo_conferencia(titulo: str, fontes: Mapping[str, list[dict]]) -> str:
    """16 letras e números que mudam se qualquer movimentação mudar: dois extratos com o mesmo código
    trazem as mesmas movimentações."""
    resumo = hashlib.sha256(titulo.encode("utf-8"))
    for fonte, linhas in sorted(fontes.items()):
        for linha in _ordenadas(linhas):
            resumo.update(("|".join((fonte, *_celulas(linha))) + "\n").encode("utf-8"))
    digitos = resumo.hexdigest()[:16].upper()
    return "-".join(digitos[i:i + 4] for i in range(0, 16, 4))


def gerar(*, titulo: str, escritorio: str, emitido_por: str, emitido_em: datetime,
          campos: Iterable[tuple[str, str]], resumo: Iterable[tuple[str, str]],
          fontes: Mapping[str, list[dict]]) -> bytes:
    """O extrato de um item. `titulo` é "Processo 0000..." ou "CNPJ 00.000...", `campos` são os dados do
    item, `resumo` os números da checagem e `fontes` as movimentações de cada fonte."""
    doc = _Documento()
    doc.y -= 4
    doc.texto(MARGEM, doc.y, "GESTORJUS", 8.5, True, DESTAQUE)
    doc.y -= 26
    doc.texto(MARGEM, doc.y, "Extrato de movimentações", 21, True)
    doc.paragrafo(titulo, 13, cor=TINTA, entrelinha=1.6)
    emissao = f"Emitido em {emitido_em:%d/%m/%Y} às {emitido_em:%H:%M}" + (f" por {emitido_por}" if emitido_por else "")
    doc.paragrafo(" · ".join(filter(None, (escritorio, emissao))), 9, cor=SUAVE, entrelinha=1.7)

    doc.secao("Dados do item")
    doc.campos(campos)
    doc.secao("Resumo da checagem")
    doc.campos([*resumo, ("Código de conferência", codigo_conferencia(titulo, fontes))])

    for fonte, linhas in fontes.items():
        doc.secao(f"Movimentações · {fonte} ({len(linhas)})")
        if not linhas:
            doc.paragrafo("Nenhuma movimentação registrada nesta fonte.", 9, cor=SUAVE, entrelinha=1.8)
            continue
        larguras = (70, 140, _CONTEUDO - 210)
        doc.tabela(("Data", _titulo_da_coluna(linhas), "Descrição"), larguras,
                   [_celulas(linha) for linha in _ordenadas(linhas)])

    doc.y -= 10
    doc.paragrafo("Este extrato reúne as movimentações registradas no gestorjus até a emissão, conforme as fontes "
                  "consultadas. Não substitui a consulta aos autos no sistema de origem. O código de conferência "
                  "muda se qualquer movimentação mudar: dois extratos com o mesmo código trazem as mesmas "
                  "movimentações.", 8, cor=SUAVE)
    return doc.em_bytes(f"gestorjus · Extrato de movimentações · {titulo}", f"Extrato de movimentações · {titulo}",
                        emitido_em)
