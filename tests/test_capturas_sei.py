import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gestorjus.regras import capturas_sei

# O texto que a extensão envia é o mesmo que ela copia para colar.
ENVIADO_PELA_EXTENSAO = (Path(__file__).parent / "fixtures" / "sei" / "unb_acesso_externo.txt").read_text(encoding="utf-8")


def test_codigo_de_conexao_vai_e_volta():
    codigo = capturas_sei.montar_codigo("https://abc.supabase.co/", "sb_publishable_x", "tok-123")
    assert codigo.startswith("gj1.") and "=" not in codigo
    # colado com quebra de linha ou espaços no meio, ainda vale
    meio = len(codigo) // 2
    assert capturas_sei.ler_codigo(f"  {codigo[:meio]}\n{codigo[meio:]} ") == {
        "url": "https://abc.supabase.co", "chave": "sb_publishable_x", "token": "tok-123"}


def test_codigo_de_conexao_invalido():
    assert capturas_sei.ler_codigo("") is None
    assert capturas_sei.ler_codigo("gj1.@@@") is None
    assert capturas_sei.ler_codigo("abc." + base64.urlsafe_b64encode(b'{"u":"a","k":"b","t":"c"}').decode()) is None
    sem_token = base64.urlsafe_b64encode(json.dumps({"u": "a", "k": "b"}).encode()).decode()
    assert capturas_sei.ler_codigo("gj1." + sem_token) is None


def test_token_e_hash():
    token = capturas_sei.gerar_token()
    assert len(token) >= 40 and token != capturas_sei.gerar_token()
    assert len(capturas_sei.hash_token(token)) == 64


def test_acha_o_processo_pelos_digitos():
    processos = [{"number": "23106.000000/2023-00", "org": "UnB"}, {"number": "58000.012345/2026-11", "org": "MJ"}]
    assert capturas_sei.processos_do_numero(processos, "23106000000202300") == [processos[0]]
    assert capturas_sei.processos_do_numero(processos, " 58000.012345/2026-11 ") == [processos[1]]
    assert capturas_sei.processos_do_numero(processos, "") == []
    assert capturas_sei.processos_do_numero(processos, "99999.999999/2026-99") == []


def test_aplicar_importa_sem_repetir_e_usa_a_hora_da_captura():
    processo = {"number": "23106.000000/2023-00", "org": "UnB", "movements": [], "last_query": None}
    chegou = datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)
    assert capturas_sei.aplicar(processo, ENVIADO_PELA_EXTENSAO, chegou) == 5
    assert processo["last_query"] == chegou.astimezone().replace(tzinfo=None)
    assert processo["last_query"].tzinfo is None  # o app guarda horários sem fuso

    # Reaplicar (outra sessão do escritório, ou uma captura mais antiga) não repete nem volta a hora.
    assert capturas_sei.aplicar(processo, ENVIADO_PELA_EXTENSAO, chegou - timedelta(days=1)) == 0
    assert len(processo["movements"]) == 5
    assert processo["last_query"] == chegou.astimezone().replace(tzinfo=None)
