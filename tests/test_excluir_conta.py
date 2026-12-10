from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from gestorjus.dados import db


def _banco(monkeypatch, papel):
    comandos = []

    def executar(sql, valores):
        comandos.append(" ".join(str(sql).split()))
        perfil = {"escritorio_id": "e", "papel": papel}
        return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: perfil))

    monkeypatch.setattr(db, "engine", lambda: SimpleNamespace(begin=lambda: nullcontext(SimpleNamespace(execute=executar))))
    return comandos


def test_membro_nao_exclui_o_escritorio(monkeypatch):
    comandos = _banco(monkeypatch, "membro")
    with pytest.raises(db.SoAdministrador):
        db.excluir_conta("u", excluir_escritorio=True)
    assert not any(c.startswith("delete") for c in comandos)


def test_membro_exclui_so_a_propria_conta(monkeypatch):
    comandos = _banco(monkeypatch, "membro")
    db.excluir_conta("u")
    assert not any("escritorios" in c for c in comandos)
    assert "delete from auth.users" in comandos[-1]


def test_quem_administra_exclui_o_escritorio(monkeypatch):
    comandos = _banco(monkeypatch, "admin")
    db.excluir_conta("u", excluir_escritorio=True)
    assert any(c.startswith("delete from public.escritorios") for c in comandos)
