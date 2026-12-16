from datetime import date
from pathlib import Path

from gestorjus.regras import andamentos_sei
from gestorjus.dados import persistencia

# O que a extensão extensao_sei/ copia da página de acesso externo de tests/fixtures/sei/unb_acesso_externo.html.
COPIADO_PELA_EXTENSAO = (Path(__file__).parent / "fixtures" / "sei" / "unb_acesso_externo.txt").read_text(encoding="utf-8")

COLADO = (
    "Lista de Andamentos (3 registros):\r\n"
    "Data/Hora\tUnidade\tDescrição\r\n"
    "02/12/2026 15:21\tSEJUS/GAB\tProcesso recebido na unidade\r\n"
    "02/12/2026 09:05\tSEJUS/GAB\tProcesso remetido pela unidade\nSEJUS/PROTOCOLO\r\n"
    "01/12/2026 10:30\tSEJUS/PROTOCOLO\tProcesso público gerado\r\n"
    "\r\nRodapé do portal"
)


def test_le_a_tabela_copiada_do_sei():
    andamentos = andamentos_sei.ler_andamentos(COLADO)
    assert [(a["data"], a["hora"], a["unidade"], a["descricao"]) for a in andamentos] == [
        (date(2026, 12, 2), "15:21", "SEJUS/GAB", "Processo recebido na unidade"),
        (date(2026, 12, 2), "09:05", "SEJUS/GAB", "Processo remetido pela unidade SEJUS/PROTOCOLO"),
        (date(2026, 12, 1), "10:30", "SEJUS/PROTOCOLO", "Processo público gerado"),
    ]


def test_le_linha_digitada_e_ignora_o_que_nao_e_andamento():
    assert andamentos_sei.ler_andamentos("01/12/2026 10:30 - Juntada de petição")[0]["descricao"] == "Juntada de petição"
    assert andamentos_sei.ler_andamentos("12345\tDespacho\t01/12/2026\nqualquer texto") == []
    assert andamentos_sei.ler_andamentos("99/99/2026 10:30\tX\tY") == []


def test_importar_nao_repete_e_sobrevive_ao_banco():
    processo = {"number": "1", "org": "SEJUS", "movements": [], "last_query": None}
    assert andamentos_sei.importar(processo, COLADO) == (3, 3)
    processo = persistencia.desserializar(persistencia.serializar(processo))
    assert andamentos_sei.importar(processo, COLADO + "\n\n03/12/2026 08:00\tGAB\tDespacho") == (4, 1)
    assert processo["movements"][0]["descricao"] == "Despacho"  # mais recente primeiro
    assert andamentos_sei.importar({"movements": []}, "nada") == (0, 0)


def test_campos_do_aviso_trazem_as_ultimas_movimentacoes():
    processo = {"number": "00400-1/2026", "org": "SEJUS", "movements": []}
    andamentos_sei.importar(processo, COLADO)
    campos = andamentos_sei.campos_aviso(processo)
    assert campos["processo"] == "00400-1/2026"
    assert campos["movimentacoes"].startswith("- 02/12/2026 – SEJUS/GAB: Processo recebido na unidade")
    assert campos["ultima"] == "02/12/2026 – SEJUS/GAB: Processo recebido na unidade"


def test_le_o_texto_copiado_pela_extensao():
    andamentos = andamentos_sei.ler_andamentos(COPIADO_PELA_EXTENSAO)
    assert len(andamentos) == 5  # o título e o cabeçalho ficam de fora
    assert (andamentos[0]["data"], andamentos[0]["hora"], andamentos[0]["unidade"], andamentos[0]["descricao"]) == (
        date(2023, 7, 10), "11:32", "FT / ENC", "Processo recebido na unidade",
    )
    assert andamentos[1]["descricao"] == "Processo remetido pela unidade FT / ENC"
    assert andamentos[3]["descricao"].endswith("em razão de Peticionamento Eletrônico realizado.")
    assert all(a["unidade"] == "FT / ENC" for a in andamentos)


def test_inserir_um_andamento_a_mao():
    processo = {"number": "1", "movements": [{"data": date(2026, 12, 1), "hora": "10:00", "unidade": "", "descricao": "A"}],
                "last_query": None}
    assert andamentos_sei.inserir(processo, date(2026, 12, 2), "  Despacho  assinado ", unidade=" GAB ")
    assert processo["movements"][0] == {"data": date(2026, 12, 2), "hora": "", "unidade": "GAB", "descricao": "Despacho assinado"}
    assert not andamentos_sei.inserir(processo, date(2026, 12, 2), "Despacho assinado", unidade="GAB")
    assert processo["last_query"] is None  # não é uma consulta
