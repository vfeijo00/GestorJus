from datetime import datetime, timedelta, timezone
from pathlib import Path

from gestorjus.regras import capturas_sei

# O texto que a extensão envia é o mesmo que ela copia para colar.
ENVIADO_PELA_EXTENSAO = (Path(__file__).parent / "fixtures" / "sei" / "unb_acesso_externo.txt").read_text(encoding="utf-8")


def test_codigo_curto():
    codigo = capturas_sei.gerar_codigo()
    assert len(codigo) == 9 and codigo[4] == "-"
    assert set(codigo.replace("-", "")) <= set(capturas_sei.ALFABETO_CODIGO)
    assert not set("01ILOU") & set(capturas_sei.ALFABETO_CODIGO)
    assert len({capturas_sei.gerar_codigo() for _ in range(50)}) == 50


def test_codigo_digitado_de_qualquer_jeito_vale_o_mesmo():
    # o banco compara o sha256 do código normalizado (extensao.parear faz a mesma limpeza)
    assert capturas_sei.normalizar_codigo(" k7mq 3xpd ") == "K7MQ3XPD"
    assert capturas_sei.normalizar_codigo("K7MQ-3XPD") == "K7MQ3XPD"
    assert capturas_sei.normalizar_codigo("") == ""
    assert len(capturas_sei.hash_token("K7MQ3XPD")) == 64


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
