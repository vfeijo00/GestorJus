from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from gestorjus.dados import autenticacao


@pytest.fixture(autouse=True)
def _supabase_de_teste(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_teste")
    autenticacao._verificadores.clear()
    yield
    autenticacao._verificadores.clear()


def _fluxo_e_query(url_google: str):
    query = parse_qs(urlsplit(url_google).query)
    retorno = query["redirect_to"][0]
    fluxo = parse_qs(urlsplit(retorno).query)[autenticacao.PARAMETRO_RETORNO_GOOGLE][0]
    return fluxo, query, retorno


def test_iniciar_login_monta_url_pkce_e_guarda_o_segredo():
    url = autenticacao.iniciar_login_google("http://localhost:8501/")
    fluxo, query, retorno = _fluxo_e_query(url)

    assert url.startswith("https://exemplo.supabase.co/auth/v1/authorize?")
    assert query["provider"] == ["google"]
    assert query["code_challenge_method"] == ["s256"]
    assert query["prompt"] == ["select_account"]
    assert retorno == f"http://localhost:8501/?google={fluxo}"
    assert fluxo in autenticacao._verificadores


def test_cada_login_tem_seu_proprio_fluxo():
    fluxo_a, *_ = _fluxo_e_query(autenticacao.iniciar_login_google("http://localhost:8501"))
    fluxo_b, *_ = _fluxo_e_query(autenticacao.iniciar_login_google("http://localhost:8501"))
    assert fluxo_a != fluxo_b


def test_segredo_so_pode_ser_usado_uma_vez():
    autenticacao._guardar_verificador("abc", "segredo")
    assert autenticacao._retirar_verificador("abc") == "segredo"
    assert autenticacao._retirar_verificador("abc") is None


def test_segredo_expirado_nao_vale(monkeypatch):
    autenticacao._guardar_verificador("abc", "segredo")
    agora = autenticacao.time.time()
    monkeypatch.setattr(autenticacao.time, "time", lambda: agora + autenticacao.VALIDADE_LOGIN_GOOGLE_SEGUNDOS + 1)
    assert autenticacao._retirar_verificador("abc") is None


def test_fluxo_desconhecido_nem_chama_o_supabase(monkeypatch):
    monkeypatch.setattr(autenticacao, "_cliente", lambda **_: pytest.fail("não deveria chamar o Supabase"))
    with pytest.raises(autenticacao.ErroAutenticacao, match="expirou"):
        autenticacao.entrar_com_google("inexistente", "codigo")


def test_entrar_com_google_troca_o_codigo_com_o_segredo_guardado(monkeypatch):
    autenticacao._guardar_verificador("abc", "segredo")
    recebido = {}

    def trocar(parametros):
        recebido.update(parametros)
        user = SimpleNamespace(id="u-1", email="ana@gmail.com", user_metadata={"full_name": "Ana Souza"})
        return SimpleNamespace(user=user)

    monkeypatch.setattr(autenticacao, "_cliente", lambda **_: SimpleNamespace(exchange_code_for_session=trocar))
    usuario = autenticacao.entrar_com_google("abc", "codigo-do-google")

    assert recebido == {"auth_code": "codigo-do-google", "code_verifier": "segredo"}
    assert usuario == autenticacao.UsuarioAutenticado(id="u-1", email="ana@gmail.com", nome="Ana Souza")


@pytest.mark.parametrize(
    "metadados, nome",
    [
        ({"nome": "Ana", "full_name": "Ana Souza"}, "Ana"),  # nome do cadastro por e-mail vence
        ({"full_name": "Ana Souza", "name": "Ana S."}, "Ana Souza"),
        ({"name": "Ana S."}, "Ana S."),
        ({}, ""),
    ],
)
def test_nome_do_usuario(metadados, nome):
    user = SimpleNamespace(id="u-1", email="ana@gmail.com", user_metadata=metadados)
    assert autenticacao._usuario(user).nome == nome
