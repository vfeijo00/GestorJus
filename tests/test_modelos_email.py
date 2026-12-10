import re

from gestorjus.regras import modelos_email


def test_emails_prontos_so_usam_campos_que_o_app_preenche():
    for lista, campos in modelos_email.CAMPOS.items():
        for modelo in modelos_email.iniciais(lista):
            assert set(re.findall(r"\{(\w+)\}", modelo["assunto"] + modelo["corpo"])) <= set(campos), modelo["nome"]


def test_texto_que_o_escritorio_ja_tinha_editado_continua_na_lista():
    antigo = {"assunto": "Meu assunto", "corpo": "Meu texto"}
    assert modelos_email.iniciais("modelos_link", antigo)[0] == {"nome": "Renovação de link", **antigo}


def test_preencher():
    modelo = {"assunto": "Processo\n{processo}", "corpo": "{usuario}: {movimentacoes} {outro}\n{escritorio}"}
    valores = {"processo": "1", "usuario": "Ana", "movimentacoes": "cita {processo}", "escritorio": None}
    # O que entra num campo não é preenchido de novo, e um campo que não existe fica à vista.
    assert modelos_email.preencher(modelo, valores) == ("Processo 1", "Ana: cita {processo} {outro}")


def test_lembra_o_email_do_item_e_depois_o_do_orgao():
    usado = {"org": "SEJUS", "modelo_email": "B"}
    novo = {"org": "SEJUS"}
    itens = [usado, novo, {"org": "SES"}]
    assert modelos_email.lembrado(novo, itens, ["A", "B"]) == "B"
    assert modelos_email.lembrado({"org": "SEJUS", "modelo_email": "A"}, itens, ["A", "B"]) == "A"
    assert modelos_email.lembrado({"org": "SES"}, itens, ["A", "B"]) is None  # a pessoa precisa escolher
    assert modelos_email.lembrado(novo, itens, ["A", "C"]) is None  # o e-mail lembrado foi excluído
