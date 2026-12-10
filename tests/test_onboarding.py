import pytest

from gestorjus.regras import onboarding
from gestorjus.regras.onboarding import DadosOnboarding


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-81", "11222333000181", "04.252.011/0001-10"])
def test_cnpj_valido(cnpj):
    assert onboarding.cnpj_valido(cnpj)


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-82", "1122233300018", "00000000000000", "abc", ""])
def test_cnpj_invalido(cnpj):
    assert not onboarding.cnpj_valido(cnpj)


def test_formatar_cnpj():
    assert onboarding.formatar_cnpj("11222333000181") == "11.222.333/0001-81"
    assert onboarding.formatar_cnpj("") == ""


def test_nome_padrao_quando_pula_sem_nome():
    assert onboarding.nome_padrao_escritorio("Ana Souza") == "Escritório de Ana"
    assert onboarding.nome_padrao_escritorio("") == "Meu escritório"


def test_progresso_conta_so_os_campos_principais():
    assert DadosOnboarding().progresso() == 0
    dados = DadosOnboarding(nome_escritorio="Silva Advogados", nome_usuario="Ana", areas_atuacao=["Cível"])
    assert dados.progresso() == pytest.approx(3 / 11)
    # CNPJ, OAB e convites são extras: não mudam a barra.
    dados.cnpj, dados.oab_numero, dados.oab_uf = "11222333000181", "12345", "DF"
    dados.convites = "maria@exemplo.com"
    assert dados.progresso() == pytest.approx(3 / 11)
    dados.sistemas = ["sei"]
    assert dados.progresso() == pytest.approx(4 / 11)


def test_campos_vazios_nunca_sao_problema():
    assert DadosOnboarding().problemas() == {}


def test_problemas_de_cnpj_e_oab():
    assert DadosOnboarding(cnpj="123").problemas() == {"cnpj": "CNPJ inválido. Confira os números ou deixe em branco."}
    assert "oab_uf" in DadosOnboarding(oab_numero="12345").problemas()
    assert "oab_numero" in DadosOnboarding(oab_numero="123456789", oab_uf="SP").problemas()
    assert DadosOnboarding(oab_numero="12.345", oab_uf="SP").problemas() == {}


def test_para_salvar_limpa_os_valores():
    dados = DadosOnboarding(
        nome_escritorio="  Silva Advogados ", nome_usuario=" Ana ", cargo="socio",
        faixa_advogados="2-5", faixa_funcionarios="6-20", faixa_clientes="101-500",
        areas_atuacao=["Tributário", "Cível", "Inventada"], uf="DF",
        cnpj="11.222.333/0001-81", oab_numero="12.345", oab_uf="DF", prioridade="monitoramento",
        sistemas=["sei", "pje", "inventado"], convites="Maria@Exemplo.com; joao@exemplo.com.br",
    )
    assert dados.para_salvar(pulado=False) == {
        "nome_escritorio": "Silva Advogados",
        "nome_usuario": "Ana",
        "cargo": "socio",
        "faixa_advogados": "2-5",
        "faixa_funcionarios": "6-20",
        "faixa_clientes": "101-500",
        "areas_atuacao": ["Cível", "Tributário"],  # ordem da lista e só áreas conhecidas
        "uf": "DF",
        "cnpj": "11222333000181",
        "oab_numero": "12345",
        "oab_uf": "DF",
        "sistemas": ["pje", "sei"],  # ordem da lista e só sistemas conhecidos
        "orgaos": [],
        "prioridade": "monitoramento",
        "convites": ["maria@exemplo.com", "joao@exemplo.com.br"],
        "pulado": False,
    }


def test_ler_emails_separa_validos_e_invalidos():
    validos, invalidos = onboarding.ler_emails("Ana@X.com, bia@y.com.br\n ana@x.com;nada <caio@z.org>")
    assert validos == ["ana@x.com", "bia@y.com.br", "caio@z.org"]
    assert invalidos == ["nada"]
    assert onboarding.ler_emails("") == ([], [])


def test_convites_invalidos_ou_demais_sao_problema():
    assert "convites" in DadosOnboarding(convites="ana@x.com, errado").problemas()
    muitos = ", ".join(f"p{i}@x.com" for i in range(onboarding.MAX_CONVITES + 1))
    assert "convites" in DadosOnboarding(convites=muitos).problemas()
    # Pulando com convite inválido: o escritório é criado, só sem convites.
    assert DadosOnboarding(convites="errado").para_salvar(pulado=True)["convites"] == []


def test_todo_sistema_tem_conector():
    assert set(onboarding.SISTEMAS) == set(onboarding.CONECTOR_DO_SISTEMA)


def test_pular_com_dados_invalidos_nao_trava():
    pacote = DadosOnboarding(nome_usuario="Ana", cnpj="123", oab_numero="999").para_salvar(pulado=True)
    assert pacote["nome_escritorio"] == "Escritório de Ana"
    assert pacote["cnpj"] is None
    assert pacote["oab_numero"] is None and pacote["oab_uf"] is None
    assert pacote["pulado"] is True


def test_toda_prioridade_leva_a_um_modulo_do_app():
    modulos = {"Painel Geral", "Monitoramento", "Cadastro", "Links e E-mails", "Autenticações", "Ajuda"}
    assert {modulo for _, modulo in onboarding.PRIORIDADES.values()} <= modulos


def test_orgaos_aceitam_texto_livre_sem_repetir():
    dados = DadosOnboarding(orgaos=["TJSP", "  tjsp ", "TCU", "", "Tribunal  de Contas do Município X"])
    assert dados.para_salvar(pulado=False)["orgaos"] == ["TJSP", "TCU", "Tribunal de Contas do Município X"]
    assert len(onboarding.limpar_orgaos([f"Órgão {i}" for i in range(onboarding.MAX_ORGAOS + 5)])) == onboarding.MAX_ORGAOS
    assert len(onboarding.limpar_orgaos(["x" * 500])[0]) == onboarding.MAX_TAMANHO_ORGAO


def test_lista_de_orgaos_sem_repetidos():
    assert len(onboarding.ORGAOS_SUGERIDOS) == len(set(onboarding.ORGAOS_SUGERIDOS))
    assert {"TJSP", "TJDFT", "TRF-6 (MG)", "TRT-24 (MS)", "TCU", "TCDF", "TCE-SP"} <= set(onboarding.ORGAOS_SUGERIDOS)
