import base64
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet

from gestorjus.integracoes import gmail_oauth
from gestorjus.dados import persistencia


@pytest.fixture(autouse=True)
def _cliente_google_de_teste(monkeypatch):
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "id-teste.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "segredo-teste")
    gmail_oauth._fluxos.clear()
    yield
    gmail_oauth._fluxos.clear()


def _query(url):
    return {chave: valores[0] for chave, valores in parse_qs(urlsplit(url).query).items()}


def _id_token(email):
    conteudo = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"cabecalho.{conteudo}.assinatura"


def test_iniciar_monta_url_web_com_pkce_e_so_o_escopo_de_envio():
    url, state = gmail_oauth.iniciar("http://localhost:8501/", "esc-1", "usr-1", email_sugerido="ana@gmail.com")
    query = _query(url)

    assert url.startswith("https://accounts.google.com/o/oauth2/auth?")
    assert query["redirect_uri"] == "http://localhost:8501"  # sem a barra final, como cadastrado
    assert query["state"] == state and gmail_oauth.e_retorno(state)
    assert query["code_challenge_method"] == "S256"
    assert query["access_type"] == "offline" and query["prompt"] == "consent"
    assert query["login_hint"] == "ana@gmail.com"
    escopos = query["scope"].split()
    assert gmail_oauth.ESCOPO_ENVIO in escopos
    assert gmail_oauth.ESCOPO_LEITURA not in escopos
    fluxo = gmail_oauth._fluxos[state]
    assert (fluxo.escritorio_id, fluxo.usuario_id) == ("esc-1", "usr-1")


def test_leitura_da_caixa_so_quando_pedida():
    url, _ = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1", ler_caixa=True)
    assert gmail_oauth.ESCOPO_LEITURA in _query(url)["scope"].split()


def test_retorno_do_login_do_supabase_nao_e_confundido():
    assert not gmail_oauth.e_retorno(None)
    assert not gmail_oauth.e_retorno("abc123")
    assert gmail_oauth.e_retorno("gmail-abc123")


def test_state_desconhecido_nem_chama_o_google(monkeypatch):
    monkeypatch.setattr(gmail_oauth, "_flow", lambda *a, **k: pytest.fail("não deveria chamar o Google"))
    with pytest.raises(gmail_oauth.ErroGmail, match="expirou"):
        gmail_oauth.concluir("gmail-inexistente", "codigo")


def _flow_falso(granted_scopes, refresh_token="refresh-1", email="ana@gmail.com"):
    recebido = {}

    class Creds:
        def __init__(self):
            self.granted_scopes = granted_scopes
            self.refresh_token = refresh_token
            self.id_token = _id_token(email)

        def to_json(self):
            return json.dumps({"token": "acesso", "refresh_token": refresh_token, "scopes": ["pedido"]})

    def criar(escopos, retorno, verificador=None):
        recebido.update(escopos=escopos, retorno=retorno, verificador=verificador)
        return SimpleNamespace(fetch_token=lambda code: recebido.update(code=code), credentials=Creds())

    return criar, recebido


def test_concluir_troca_o_codigo_e_entrega_o_resultado_uma_vez(monkeypatch):
    _, state = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1")
    verificador = gmail_oauth._fluxos[state].verificador
    concedidos = ["openid", gmail_oauth.ESCOPO_ENVIO]
    criar, recebido = _flow_falso(concedidos)
    monkeypatch.setattr(gmail_oauth, "_flow", criar)

    conexao = gmail_oauth.concluir(state, "codigo-do-google")

    assert recebido["code"] == "codigo-do-google"
    assert recebido["verificador"] == verificador
    assert recebido["retorno"] == "http://localhost:8501"
    assert (conexao.escritorio_id, conexao.usuario_id) == ("esc-1", "usr-1")
    assert conexao.config["conta"] == "ana@gmail.com"
    assert gmail_oauth.escopos_do_token(conexao.config["oauth_account"]) == set(concedidos)

    with pytest.raises(gmail_oauth.ErroGmail, match="já foi concluída"):
        gmail_oauth.concluir(state, "codigo-do-google")
    assert gmail_oauth.resultado(state) == conexao.config
    assert gmail_oauth.resultado(state) is None  # a aba original busca uma vez só


def test_sem_permissao_de_envio_a_conexao_e_recusada(monkeypatch):
    _, state = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1")
    criar, _ = _flow_falso(["openid"])
    monkeypatch.setattr(gmail_oauth, "_flow", criar)
    with pytest.raises(gmail_oauth.ErroGmail, match="enviar e-mails"):
        gmail_oauth.concluir(state, "codigo")
    assert gmail_oauth.resultado(state) is None


def test_fluxo_expirado_nao_vale(monkeypatch):
    _, state = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1")
    agora = gmail_oauth.time.time()
    monkeypatch.setattr(gmail_oauth.time, "time", lambda: agora + gmail_oauth.VALIDADE_FLUXO_SEGUNDOS + 1)
    with pytest.raises(gmail_oauth.ErroGmail, match="expirou"):
        gmail_oauth.concluir(state, "codigo")


def test_escopos_de_token_antigo_e_invalido():
    antigo = json.dumps({"scopes": [gmail_oauth.ESCOPO_ENVIO, gmail_oauth.ESCOPO_LEITURA]})
    assert gmail_oauth.ESCOPO_LEITURA in gmail_oauth.escopos_do_token(antigo)
    assert gmail_oauth.escopos_do_token(None) == set()
    assert gmail_oauth.escopos_do_token("não é json") == set()


def test_atualizar_chave_mescla_e_grava_cifrado(monkeypatch):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    salvo = {"dados_cifrados": persistencia._cifrar(persistencia.serializar({"oauth_account": None, "extra": 1}))}
    gravado = {}
    monkeypatch.setattr(persistencia.db, "carregar_estado", lambda esc, donos: [
        {"dono": "usr-1", "chave": "email_sender_config", "dados": None, "dados_cifrados": salvo["dados_cifrados"]},
    ])
    monkeypatch.setattr(persistencia.db, "salvar_estado", lambda esc, dono, chave, **kw: gravado.update(
        esc=esc, dono=dono, chave=chave, **kw))

    novo = persistencia.atualizar_chave("esc-1", "usr-1", "email_sender_config",
                                        lambda atual: {**atual, "oauth_account": "token"})

    assert novo == {"oauth_account": "token", "extra": 1}
    assert (gravado["esc"], gravado["dono"], gravado["usuario_id"]) == ("esc-1", "usr-1", "usr-1")
    assert gravado["dados_json"] is None
    assert persistencia.desserializar(persistencia._decifrar(gravado["dados_cifrados"])) == novo


def test_conectar_a_conta_pede_so_a_identidade():
    url, state = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1", envio=False)
    query = _query(url)
    assert set(query["scope"].split()) == set(gmail_oauth.ESCOPOS_IDENTIDADE)
    assert query["access_type"] == "online"
    assert not gmail_oauth._fluxos[state].envio


def test_conectar_a_conta_guarda_so_o_email(monkeypatch):
    _, state = gmail_oauth.iniciar("http://localhost:8501", "esc-1", "usr-1", envio=False)
    criar, _ = _flow_falso(list(gmail_oauth.ESCOPOS_IDENTIDADE), refresh_token=None, email="ana@escritorio.com.br")
    monkeypatch.setattr(gmail_oauth, "_flow", criar)

    conexao = gmail_oauth.concluir(state, "codigo")

    assert conexao.config == {"conta": "ana@escritorio.com.br"}
    assert gmail_oauth.resultado(state) == {"conta": "ana@escritorio.com.br"}
