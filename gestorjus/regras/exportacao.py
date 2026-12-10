"""Exportação dos dados do escritório para uma planilha (.xlsx)."""

from __future__ import annotations

import io
from typing import Any, Mapping, Sequence

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter


def planilha(abas: Mapping[str, tuple[Sequence[str], Sequence[Sequence[Any]]]]) -> bytes:
    """`abas` é {nome da aba: (colunas, linhas)}."""
    arquivo = Workbook()
    arquivo.remove(arquivo.active)
    for nome, (colunas, linhas) in abas.items():
        aba = arquivo.create_sheet(nome)
        aba.append(list(colunas))
        for linha in linhas:
            aba.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in linha])
        for celula in aba[1]:
            celula.font = Font(bold=True)
        for coluna, celulas in enumerate(aba.iter_cols(), start=1):
            for celula in celulas:
                if celula.data_type == "f":  # texto vindo de fora que começa com "=" não pode virar fórmula
                    celula.data_type = "s"
            maior = max(len(str(c.value)) for c in celulas if c.value is not None)
            aba.column_dimensions[get_column_letter(coluna)].width = min(max(maior + 2, 12), 60)
        aba.freeze_panes = "A2"
    saida = io.BytesIO()
    arquivo.save(saida)
    return saida.getvalue()
