import io
import re
from datetime import date, datetime

from PyPDF2 import PdfReader

from gestorjus.regras import extrato_pdf

FONTES = {
    "SEI": [
        {"Data": date(2026, 12, 2), "Unidade": "GAB", "Descrição": "Processo recebido na unidade"},
        {"Data": date(2026, 12, 1), "Unidade": "PROT", "Descrição": "Ofício de notificação (Ação nº 12)"},
    ],
}


def _extrato(fontes=FONTES) -> bytes:
    return extrato_pdf.gerar(
        titulo="Processo 00400-1/2026", escritorio="Souza Advocacia", emitido_por="Ana Souza",
        emitido_em=datetime(2026, 12, 8, 14, 30),
        campos=[("Órgão", "Secretaria de Justiça"), ("Interessado", "Federação X")],
        resumo=[("Movimentações registradas", "2")], fontes=fontes,
    )


def _texto(pdf: bytes) -> tuple[int, str]:
    leitor = PdfReader(io.BytesIO(pdf))
    return len(leitor.pages), "\n".join(pagina.extract_text() for pagina in leitor.pages)


def test_extrato_traz_dados_acentos_e_movimentacoes():
    paginas, texto = _texto(_extrato())
    assert paginas == 1
    for trecho in ("Extrato de movimentações", "Processo 00400-1/2026", "Secretaria de Justiça",
                   "Emitido em 08/12/2026 às 14:30 por Ana Souza", "Ofício de notificação (Ação nº 12)",
                   "02/12/2026", "Código de conferência", "Página 1 de 1"):
        assert trecho in texto, trecho


def test_muitas_movimentacoes_viram_varias_paginas():
    longa = "Despacho com um texto bem comprido " * 6
    fontes = {"Diário (DJEN)": [{"Data": date(2026, 1, 1 + i % 28), "Unidade/Órgão": "1ª Vara Cível",
                                 "Descrição": longa, "Processo": "0000001-00.2026.8.07.0001"} for i in range(80)]}
    paginas, texto = _texto(_extrato(fontes))
    assert paginas > 2
    assert f"Página {paginas} de {paginas}" in texto
    assert texto.count("Órgão") >= paginas - 1  # o cabeçalho da tabela se repete em cada página


def test_codigo_de_conferencia_muda_com_as_movimentacoes():
    codigo = extrato_pdf.codigo_conferencia("Processo 1", FONTES)
    assert codigo == extrato_pdf.codigo_conferencia("Processo 1", {"SEI": list(reversed(FONTES["SEI"]))})
    outra = {"SEI": FONTES["SEI"] + [{"Data": date(2026, 12, 3), "Unidade": "GAB", "Descrição": "Arquivado"}]}
    assert codigo != extrato_pdf.codigo_conferencia("Processo 1", outra)
    assert len(codigo) == 19 and codigo.count("-") == 3


def test_quebra_de_linha_respeita_a_largura():
    linhas = extrato_pdf.quebrar("palavra " * 40 + "x" * 300, 200, 9)
    assert all(extrato_pdf.largura(linha, 9) <= 200 for linha in linhas)
    assert extrato_pdf.quebrar("", 200, 9) == [""]



def test_rotulo_longo_nao_encosta_no_valor():
    rotulo = "Intervalo médio entre movimentações"
    doc = extrato_pdf._Documento()
    doc.campos([(rotulo, "12 dia(s)"), ("Órgão", "TCU")])
    xs = {float(m.group(2)): float(m.group(1)) for m in
          (re.search(r"rg ([\d.]+) ([\d.]+) Td .*Tj", op) for op in doc.paginas[-1] if "/F1" in op) if m}
    assert xs, "os valores não foram escritos"
    inicio_dos_valores = min(xs.values())
    assert inicio_dos_valores >= extrato_pdf.MARGEM + extrato_pdf.largura(rotulo, 9, True) + 10
