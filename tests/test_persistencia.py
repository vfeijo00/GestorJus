from datetime import date, datetime

import pytest
from cryptography.fernet import Fernet

import persistencia


def test_ida_e_volta_preserva_tipos_do_estado():
    estado = {
        "credenciais": [{"nome": "Link GDF", "validade": date(2026, 12, 1), "emails": ["a@b.com"]}],
        "query_timestamps": {"0001234-56.2025.8.07.0001": datetime(2026, 11, 26, 9, 30, 15)},
        "tcu_push_processed_ids": {"msg-2", "msg-1"},
        "alerta_vencimento_dias": 10,
        "notifications_enabled": True,
        "firm_profile": {"logo": None, "nome": "Escritório"},
        "chaves_nao_texto": {1: "um", 2: "dois"},
        "tupla": (1, "dois"),
    }
    volta = persistencia.desserializar(persistencia.serializar(estado))
    esperado = dict(estado, tupla=[1, "dois"])  # JSON não tem tupla: volta como lista
    assert volta == esperado
    assert isinstance(volta["credenciais"][0]["validade"], date)
    assert isinstance(volta["query_timestamps"]["0001234-56.2025.8.07.0001"], datetime)
    assert isinstance(volta["tcu_push_processed_ids"], set)


def test_serializacao_e_deterministica_para_comparar_mudancas():
    a = {"b": 1, "a": {"y": 2, "x": 3}, "s": {"z", "w"}}
    b = {"a": {"x": 3, "y": 2}, "s": {"w", "z"}, "b": 1}
    assert persistencia.serializar(a) == persistencia.serializar(b)


def test_tipo_desconhecido_e_recusado():
    with pytest.raises(TypeError):
        persistencia.serializar({"x": object()})


def test_cifrar_e_decifrar(monkeypatch):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    cifrado = persistencia._cifrar('{"valor":"senha-secreta"}')
    assert "senha-secreta" not in cifrado
    assert persistencia._decifrar(cifrado) == '{"valor":"senha-secreta"}'


def test_chaves_sensiveis_sao_do_conjunto_cifrado():
    assert {"auth_credenciais", "email_sender_config"} <= persistencia.CHAVES_CIFRADAS
    assert "email_sender_config" in persistencia.CHAVES_USUARIO  # token do Gmail é pessoal
