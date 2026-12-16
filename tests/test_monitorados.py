from datetime import date, datetime

from gestorjus.regras import monitorados

HOJE = date(2026, 12, 8)

PUSH = [
    {"Data": date(2026, 12, 7), "Descrição": "Juntada de documento", "Relator": "Min. A"},
    {"Data": date(2026, 11, 2), "Descrição": "Autuação", "Relator": "Min. A"},
]
CONECTA = [
    {"Data": date(2026, 12, 7), "Descrição": "Juntada  de documento"},  # a mesma do Push
    {"Data": date(2026, 10, 3), "Descrição": "Processo aberto"},
]


def test_periodos_da_ultima_atualizacao():
    assert monitorados.no_periodo(datetime(2026, 12, 8, 9, 0), "Hoje", HOJE)
    assert not monitorados.no_periodo(date(2026, 12, 8), "Ontem", HOJE)
    assert monitorados.no_periodo(date(2026, 12, 7), "Ontem", HOJE)
    assert monitorados.no_periodo(date(2026, 12, 1), "1 semana", HOJE)
    assert not monitorados.no_periodo(date(2026, 11, 30), "1 semana", HOJE)
    assert monitorados.no_periodo(date(2026, 1, 1), "1 ano", HOJE)
    assert not monitorados.no_periodo(None, "1 ano", HOJE)


def test_filtrar_com_varias_opcoes_e_periodo():
    itens = [
        {"org": "TCU", "resp": "Ana", "consulta": datetime(2026, 12, 8, 10)},
        {"org": "SEI", "resp": "Bia", "consulta": datetime(2026, 11, 1)},
        {"org": "STJ", "resp": "Ana", "consulta": None},
    ]
    valores = {"orgaos": lambda i: i["org"], "responsaveis": lambda i: i["resp"], "ultima": lambda i: i["consulta"]}
    assert monitorados.filtrar(itens, {"orgaos": ["TCU", "SEI"]}, valores, HOJE) == itens[:2]
    assert monitorados.filtrar(itens, {"responsaveis": ["Ana"], "ultima": "Hoje"}, valores, HOJE) == itens[:1]
    assert monitorados.filtrar(itens, {"orgaos": [], "outro": ["x"]}, valores, HOJE) == itens  # vazio não filtra
    assert monitorados.descrever_filtros({"orgaos": ["TCU", "SEI"], "ultima": "Hoje"},
                                         {"orgaos": "Órgão", "ultima": "Última atualização"}) == (
        "Órgão: TCU, SEI · Última atualização: Hoje")


def test_metricas_nao_contam_duas_vezes_a_mesma_movimentacao():
    m = monitorados.metricas({"Push": PUSH, "Conecta TCU": CONECTA}, HOJE)
    assert m["total"] == 3
    assert m["ultimos_30"] == 1
    assert (m["ultima_data"], m["ultima_descricao"]) == (date(2026, 12, 7), "Juntada de documento")
    assert m["dias_sem_movimentacao"] == 1
    assert m["media_dias_entre"] == 32  # 65 dias entre a primeira e a última, em 2 intervalos
    vazio = monitorados.metricas({"SEI": []}, HOJE)
    assert vazio["total"] == 0 and vazio["ultima_data"] is None and vazio["media_dias_entre"] is None


def test_campos_do_aviso_por_email():
    linhas = monitorados.unicas({"Push": PUSH})
    campos = monitorados.campos_aviso({"processo": "TC 001", "orgao": "TCU"}, linhas, maximo=1)
    assert campos["processo"] == "TC 001"
    assert campos["movimentacoes"] == "- 07/12/2026 – Min. A: Juntada de documento"
    assert campos["ultima"] == "07/12/2026 – Min. A: Juntada de documento"
    sem_unidade = monitorados.campos_aviso({}, [{"Data": None, "Descrição": "X", "Unidade": "não informado"}])
    assert sem_unidade["ultima"] == "sem data – X"


def test_resumo_do_dia():
    assert monitorados.resumo_do_dia(5, 3, 0, 4, date(2026, 12, 16)) == (
        "Quarta-feira, 16 de dezembro.", "5 movimentações novas em 3 processos. 4 itens pedem atenção.")
    assert monitorados.resumo_do_dia(1, 0, 1, 1, HOJE)[1] == "1 movimentação nova em 1 CNPJ. 1 item pede atenção."
    assert monitorados.resumo_do_dia(3, 1, 2, 3, HOJE)[1].startswith("3 movimentações novas em 1 processo e 2 CNPJs.")
    assert monitorados.resumo_do_dia(0, 0, 0, 2, HOJE)[1] == "Nenhuma movimentação nova. 2 itens pedem atenção."
    assert monitorados.resumo_do_dia(0, 0, 0, 0, HOJE)[1].startswith("Tudo em dia.")
