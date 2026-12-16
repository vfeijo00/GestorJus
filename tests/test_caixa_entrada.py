from datetime import date, datetime

from gestorjus.dados import mesclagem, persistencia
from gestorjus.regras import caixa_entrada, conectores


def _aviso(ref, novos=0, lote=None, automatica=False, sistema="SEI"):
    return {"sistema": sistema, "lote": lote, "automatica": automatica, "ref": ref, "novos": novos, "texto": f"aviso {ref}"}


def test_movimentos_da_api_no_formato_do_app():
    lidos = caixa_entrada.ler_movimentos([
        {"data": "2026-12-05T10:00:00", "hora": "10:00:00", "unidade": " 1ª  Vara ", "descricao": "Conclusos"},
        {"data": "2026-12-05", "descricao": "Sem hora"},
        {"data": "ontem", "descricao": "Data inválida"}, {"data": "2026-12-05"}, "lixo",
    ])
    assert lidos == [
        {"data": date(2026, 12, 5), "hora": "10:00", "unidade": "1ª Vara", "descricao": "Conclusos"},
        {"data": date(2026, 12, 5), "hora": "", "unidade": "", "descricao": "Sem hora"},
    ]
    processo = {}
    assert caixa_entrada.aplicar(processo, lidos, datetime(2026, 12, 6)) == 2
    assert caixa_entrada.aplicar(processo, lidos, datetime(2026, 12, 7)) == 0


def test_poucos_processos_um_aviso_para_cada():
    avisos = caixa_entrada.agrupar_avisos([_aviso("SEI:a", 2), _aviso("SEI:b")])
    assert [(a["ref"], a["refs"]) for a in avisos] == [("SEI:a", []), ("SEI:b", [])]


def test_lote_vira_um_aviso_so_com_os_que_mudaram():
    lote = [_aviso(f"X:{i}", novos=1 if i < 2 else 0, lote="l1", automatica=True, sistema="X") for i in range(50)]
    (aviso,) = caixa_entrada.agrupar_avisos(lote)
    assert aviso["texto"] == "X: 2 de 50 processos com movimentação nova."
    assert aviso["refs"] == ["X:0", "X:1"] and aviso["ref"] is None


def test_consulta_automatica_sem_novidade_nao_avisa_mas_a_manual_sim():
    assert caixa_entrada.agrupar_avisos([_aviso("X:1", lote="l", automatica=True)]) == []
    (aviso,) = caixa_entrada.agrupar_avisos([_aviso(f"SEI:{i}") for i in range(5)])
    assert aviso["texto"] == "SEI: 5 processos conferidos, nada novo." and len(aviso["refs"]) == 5


def test_varios_sem_cadastro_viram_um_aviso():
    (aviso,) = caixa_entrada.agrupar_avisos([_aviso(None) for _ in range(6)])
    assert "6 processos do SEI que não estão cadastrados" in aviso["texto"] and aviso["refs"] == []


def test_todo_conector_tem_a_lista_gravada_e_com_identidade():
    # Esquecer um destes passos ao incluir um sistema faria os processos dele não serem salvos ou juntados.
    for conector in conectores.CONECTORES.values():
        assert conector.lista in persistencia.CHAVES_ESCRITORIO
        assert conector.lista in mesclagem._IDENTIDADE


def test_conector_do_sei_le_o_texto_da_extensao_e_os_movimentos():
    sei = conectores.CONECTORES["SEI"]
    assert sei.ler({"texto": "01/12/2026 10:30\tPROT\tRecebido", "movimentos": None})[0]["unidade"] == "PROT"
    assert sei.ler({"texto": None, "movimentos": [{"data": "2026-12-01", "descricao": "X"}]})[0]["descricao"] == "X"
