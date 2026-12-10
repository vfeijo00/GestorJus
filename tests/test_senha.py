import pytest

from gestorjus.dados import autenticacao


@pytest.mark.parametrize("senha", ["Senha@123", "Gestor#2026", "aB3$efgh", "Ação!Jurídica9"])
def test_senhas_que_cumprem_a_politica(senha):
    assert autenticacao.problemas_senha(senha) == []


@pytest.mark.parametrize(
    "senha, falta",
    [
        ("Ab1!", "pelo menos 8 caracteres"),
        ("senha@123", "uma letra maiúscula"),
        ("SENHA@123", "uma letra minúscula"),
        ("Senha@abc", "um número"),
        ("Senha1234", "um caractere especial (ex.: ! @ # $ % &)"),
    ],
)
def test_cada_regra_e_cobrada(senha, falta):
    assert autenticacao.problemas_senha(senha) == [falta]


def test_mensagem_lista_tudo_o_que_falta():
    mensagem = autenticacao.mensagem_senha_fraca("abc")
    assert mensagem.startswith("A senha precisa ter ")
    for item in ("pelo menos 8 caracteres", "uma letra maiúscula", "um número", "um caractere especial"):
        assert item in mensagem


def test_simbolo_fora_do_conjunto_do_supabase_nao_conta():
    # "€" não está na lista de símbolos do Supabase: aceitar aqui faria o servidor recusar depois.
    assert autenticacao.problemas_senha("Senha123€") == ["um caractere especial (ex.: ! @ # $ % &)"]


def test_cadastro_recusa_senha_fraca_sem_chamar_o_servidor(monkeypatch):
    monkeypatch.setattr(autenticacao, "_cliente", lambda: pytest.fail("não deveria chamar o Supabase"))
    with pytest.raises(autenticacao.ErroAutenticacao) as erro:
        autenticacao.cadastrar("ana@exemplo.com", "senha123", "Ana")
    assert erro.value.codigo == "weak_password"
    assert "uma letra maiúscula" in str(erro.value)


def test_trocar_senha_confere_a_atual(monkeypatch):
    from types import SimpleNamespace

    chamadas = []

    def recusar(_dados):
        raise autenticacao.ErroAutenticacao("E-mail ou senha inválidos.", "invalid_credentials")

    cliente = SimpleNamespace(sign_in_with_password=recusar, update_user=chamadas.append)
    monkeypatch.setattr(autenticacao, "_cliente", lambda: cliente)
    with pytest.raises(autenticacao.ErroAutenticacao, match="senha atual"):
        autenticacao.trocar_senha("ana@exemplo.com", "errada", "Nova@1234")
    assert chamadas == []

    cliente.sign_in_with_password = lambda dados: None
    autenticacao.trocar_senha("ana@exemplo.com", "certa", "Nova@1234")
    assert chamadas == [{"password": "Nova@1234"}]
