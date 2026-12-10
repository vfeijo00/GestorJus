import io
from datetime import date

from openpyxl import load_workbook

from gestorjus.regras import exportacao


def test_planilha_abre_e_texto_de_fora_nao_vira_formula():
    dados = exportacao.planilha({
        "Movimentações": (("Data", "Descrição"), [(date(2026, 12, 2), '=HYPERLINK("http://x")'), (None, "a\x0bb")]),
        "Links": (("Link",), []),
    })
    arquivo = load_workbook(io.BytesIO(dados))
    aba = arquivo["Movimentações"]
    assert arquivo.sheetnames == ["Movimentações", "Links"]
    assert aba["A2"].value.date() == date(2026, 12, 2)
    assert (aba["B2"].data_type, aba["B3"].value) == ("s", "ab")
