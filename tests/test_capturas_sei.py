from datetime import datetime, timedelta, timezone
from pathlib import Path

from gestorjus.regras import caixa_entrada, capturas_sei
from gestorjus.regras.andamentos_sei import ler_andamentos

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
    assert caixa_entrada.processos_do_numero(processos, "23106000000202300") == [processos[0]]
    assert caixa_entrada.processos_do_numero(processos, " 58000.012345/2026-11 ") == [processos[1]]
    assert caixa_entrada.processos_do_numero(processos, "") == []
    assert caixa_entrada.processos_do_numero(processos, "99999.999999/2026-99") == []


def test_aplicar_importa_sem_repetir_e_usa_a_hora_da_captura():
    processo = {"number": "23106.000000/2023-00", "org": "UnB", "movements": [], "last_query": None}
    chegou = datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)
    assert caixa_entrada.aplicar(processo, ler_andamentos(ENVIADO_PELA_EXTENSAO), chegou) == 5
    assert processo["last_query"] == chegou.astimezone().replace(tzinfo=None)
    assert processo["last_query"].tzinfo is None  # o app guarda horários sem fuso

    # Reaplicar (outra sessão do escritório, ou uma captura mais antiga) não repete nem volta a hora.
    assert caixa_entrada.aplicar(processo, ler_andamentos(ENVIADO_PELA_EXTENSAO), chegou - timedelta(days=1)) == 0
    assert len(processo["movements"]) == 5
    assert processo["last_query"] == chegou.astimezone().replace(tzinfo=None)


def _captura_com_cadastro(**cadastro):
    return {"id": "3f2a9c1e-77b0-4d2e-9a51-0c6d8e4f1a22", "processo": "23106.000000/2023-00", "orgao": "",
            "texto": ENVIADO_PELA_EXTENSAO, "total": 5, "enviada_por": "Vinícius",
            "recebida_em": datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc),
            "cadastro": {"orgao": "UnB", **cadastro}}


def test_cadastro_rapido_vira_processo_do_sei():
    captura = _captura_com_cadastro(tipo=" Ato de  concentração ", forma_acesso="Restrito",
                                    link="https://sei.unb.br/sei/processo_acesso_externo_consulta.php?id=1",
                                    interessado="Fulana de Tal", cliente="Cliente X", parte_contraria="")
    processo = capturas_sei.processo_da_captura(captura)
    assert processo["number"] == "23106.000000/2023-00" and processo["org"] == "UnB"
    assert processo["tipo"] == "Ato de concentração"
    # A extensão diz "Restrito", mas restrito é só o que tem link cadastrado em Links de acesso.
    assert processo["forma_acesso"] == "Consulta pública" and processo["link"].startswith("https://sei.unb.br/")
    assert processo["interessado"] == "Fulana de Tal" and processo["sistema_origem"] == "SEI"
    assert processo["detalhes"] == {"cliente": "Cliente X"}
    assert processo["cadastro_extensao"]["por"] == "Vinícius"
    # O mesmo id em todas as sessões que importarem a captura: todas gravam a mesma lista.
    assert processo["id"] == capturas_sei.processo_da_captura(captura)["id"] == "x3f2a9c1e77b"
    assert caixa_entrada.aplicar(processo, ler_andamentos(captura["texto"]), captura["recebida_em"]) == 5


def test_restrito_e_so_com_link_de_acesso_cadastrado():
    links = [{"processo": "1/2026", "link": "https://acesso/1"}, {"processo": None, "link": "https://acesso/geral"},
             {"processo": "4/2026", "link": ""}]
    forma = lambda **p: capturas_sei.forma_de_acesso(p, links)  # noqa: E731
    assert forma(number="1/2026", link="", forma_acesso="Consulta pública") == "Restrito"  # vinculado pelo número
    assert forma(number="2/2026", link="https://acesso/geral") == "Restrito"  # o link escolhido está cadastrado
    assert forma(number="3/2026", link="https://sei/x", forma_acesso="Restrito") == "Consulta pública"
    assert forma(number="4/2026", link="", forma_acesso="Restrito") == "Restrito"  # falta cadastrar o link
    assert forma(number="5/2026") == ""


def test_cadastro_rapido_desconfia_do_que_chega():
    processo = capturas_sei.processo_da_captura(_captura_com_cadastro(forma_acesso="Outra", link="javascript:alert(1)"))
    assert processo["forma_acesso"] == "Consulta pública" and processo["link"] == ""
    assert "detalhes" not in processo
    assert capturas_sei.processo_da_captura({**_captura_com_cadastro(), "cadastro": None}) is None
    assert capturas_sei.processo_da_captura({**_captura_com_cadastro(), "processo": "sem número"}) is None
    assert capturas_sei.processo_da_captura(_captura_com_cadastro(orgao="  ")) is None


def test_completar_link_so_preenche_o_que_falta():
    captura = {"cadastro": {"orgao": "UnB", "link": "https://sei.unb.br/x"}}
    sem_link = {"number": "1", "link": ""}
    assert capturas_sei.completar_link(sem_link, captura)
    assert sem_link["link"] == "https://sei.unb.br/x"
    com_link = {"number": "1", "link": "https://meu"}
    assert not capturas_sei.completar_link(com_link, captura)
    assert com_link["link"] == "https://meu"
    assert not capturas_sei.completar_link({"number": "1"}, {"cadastro": None})
    assert not capturas_sei.completar_link({"number": "1"}, {"cadastro": {"link": "javascript:alert(1)"}})
