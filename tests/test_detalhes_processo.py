from datetime import date
from decimal import Decimal

from gestorjus.regras import detalhes_processo as dp

DATAJUD = {
    "orgaoJulgador": {"nome": "3ª Vara Cível de Brasília"},
    "assuntos": [{"nome": "Responsabilidade Civil"}, {"nome": "Dano Moral"}],
    "classe": {"nome": "Procedimento Comum Cível"},
    "dataAjuizamento": "2024-03-05T10:00:00.000Z",
}


def test_automaticos_do_datajud_e_da_ultima_movimentacao():
    auto = dp.automaticos({"tipo": "Licitação"}, numero="0001", datajud=DATAJUD,
                          ultima_data=date(2026, 12, 7), ultima_descricao="Juntada", total=3)
    assert auto["processo"] == "0001"
    assert auto["vara"] == "3ª Vara Cível de Brasília"
    assert auto["materia"] == "Responsabilidade Civil, Dano Moral"
    assert auto["classe"] == "Procedimento Comum Cível"  # o DataJud vence o tipo cadastrado
    assert auto["distribuicao"] == date(2024, 3, 5)
    assert auto["andamentos"] == "3 movimentações registradas; última em 07/12/2026: Juntada"


def test_sem_datajud_a_classe_e_o_tipo_cadastrado_e_o_resto_fica_em_branco():
    auto = dp.automaticos({"tipo": "Recurso administrativo"}, numero="SEI 1")
    assert auto == {"processo": "SEI 1", "classe": "Recurso administrativo"}


def test_o_escrito_vence_o_automatico_e_o_resumo_e_a_descricao():
    item = {"descricao": "Processo do cliente X", "detalhes": {"classe": "Ação de cobrança", "cliente": "X"}}
    auto = dp.automaticos(item, numero="1", datajud=DATAJUD)
    linhas = dict(dp.linhas(item, auto))
    assert linhas["Classe processual"] == "Ação de cobrança"
    assert linhas["Cliente"] == "X"
    assert linhas["Vara/Turma"] == "3ª Vara Cível de Brasília"
    assert linhas["Resumo"] == "Processo do cliente X"
    assert linhas["Distribuição"] == "05/03/2024"
    assert linhas["Parte contrária"] == dp.NAO_INFORMADO
    assert [rotulo for rotulo, _ in dp.linhas(item, auto)] == [rotulo for _, rotulo in dp.CAMPOS]


def test_limpar_guarda_so_o_preenchido_e_formata_o_valor():
    detalhes = dp.limpar({"cliente": "  Fulano ", "parte_contraria": "", "valor_causa": "1234,5",
                          "distribuicao": date(2025, 1, 2), "resumo": "vai para a descrição", "vara": None})
    assert detalhes == {"cliente": "Fulano", "valor_causa": "R$ 1.234,50", "distribuicao": date(2025, 1, 2)}


def test_valores_em_reais():
    assert dp.ler_reais("R$ 1.234.567,89") == Decimal("1234567.89")
    assert dp.ler_reais("1234.56") == Decimal("1234.56")
    assert dp.ler_reais("1.234") == Decimal("1234")
    assert dp.ler_reais("a combinar") is None
    assert dp.formatar_reais("250000") == "R$ 250.000,00"
    assert dp.formatar_reais("a combinar") == "a combinar"
