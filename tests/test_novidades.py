from datetime import date, datetime

from gestorjus.regras import novidades
from gestorjus.dados import persistencia

ANTES = [
    {"Data": date(2026, 12, 1), "Unidade": "PROT", "Descrição": "Processo público gerado"},
]
DEPOIS = [
    {"Data": date(2026, 12, 2), "Unidade": "GAB", "Descrição": "Processo recebido na unidade"},
    {"Data": date(2026, 12, 1), "Unidade": "PROT", "Descrição": "Processo público gerado"},
]


def test_sem_foto_de_antes_nada_e_marcado():
    assert novidades.marcar({}, "SEI", DEPOIS) is None
    assert novidades.resumo({}, "SEI", 0) is None
    assert novidades.marcar(None, None, DEPOIS) is None


def test_marca_so_o_que_a_ultima_consulta_trouxe():
    item: dict = {}
    novidades.registrar_consulta(item, "SEI", ANTES, datetime(2026, 12, 7, 17, 20))
    assert novidades.marcar(item, "SEI", DEPOIS) == [True, False]
    assert novidades.resumo(item, "SEI", 1) == "A última consulta foi em 07/12/2026 às 17:20. 1 movimentação nova."
    assert novidades.marcar(item, "Push", DEPOIS) is None  # cada fonte tem a sua foto


def test_consulta_sem_novidade_e_primeira_consulta():
    item: dict = {}
    novidades.registrar_consulta(item, "SEI", DEPOIS, datetime(2026, 12, 7, 9, 0))
    assert novidades.marcar(item, "SEI", DEPOIS) == [False, False]
    assert novidades.resumo(item, "SEI", 0) == "A última consulta foi em 07/12/2026 às 09:00. Nenhuma movimentação nova."
    primeira: dict = {}
    novidades.registrar_consulta(primeira, "DJEN", [])
    assert novidades.marcar(primeira, "DJEN", DEPOIS) == [True, True]


def test_link_diferente_nao_vira_novidade_e_foto_vai_para_o_banco():
    item: dict = {}
    novidades.registrar_consulta(item, "Diário (DJEN)", [{"Data": date(2026, 12, 1), "Origem": "https://a"}])
    item = persistencia.desserializar(persistencia.serializar(item))
    assert novidades.marcar(item, "Diário (DJEN)", [{"Data": date(2026, 12, 1), "Origem": "https://b"}]) == [False]


def test_continua_nova_ate_alguem_abrir_a_tabela():
    item: dict = {}
    mais = [{"Data": date(2026, 12, 3), "Unidade": "GAB", "Descrição": "Despacho"}, *DEPOIS]
    novidades.registrar_consulta(item, "SEI", ANTES, datetime(2026, 12, 7))
    novidades.registrar_consulta(item, "SEI", DEPOIS, datetime(2026, 12, 8))  # ninguém abriu entre uma e outra
    assert novidades.marcar(item, "SEI", mais) == [True, True, False]
    assert novidades.por_ver(item, "SEI", mais) == 2
    assert novidades.resumo(item, "SEI", 2).endswith("2 movimentações novas desde a última vez que a tabela foi aberta.")

    novidades.marcar_vista(item, "SEI")
    assert novidades.por_ver(item, "SEI", mais) == 0
    assert novidades.marcar(item, "SEI", mais) == [True, True, False]  # o que a consulta trouxe

    assert novidades.resumo(item, "SEI", 2, vistas=True) == (
        "A última consulta foi em 08/12/2026 às 00:00. Todas as movimentações já foram vistas.")

    novidades.registrar_consulta(item, "SEI", mais, datetime(2026, 12, 9))
    assert novidades.marcar(item, "SEI", mais) == [False, False, False]


def test_consulta_antiga_nao_muda_a_foto():
    item: dict = {}
    novidades.registrar_consulta(item, "SEI", ANTES, datetime(2026, 12, 8))
    novidades.registrar_consulta(item, "SEI", DEPOIS, datetime(2026, 12, 7))
    assert novidades.por_ver(item, "SEI", DEPOIS) == 1
