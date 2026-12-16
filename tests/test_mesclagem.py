"""Duas sessões (ou uma sessão e uma rotina automática) mexendo na mesma chave: ninguém apaga o que o outro fez."""

import copy
from datetime import date, datetime

from gestorjus.dados import mesclagem, persistencia

SEI = "sei_processes"


def _processo(id_, **campos):
    return {"id": id_, "org": "UnB", "number": f"{id_}/2026", "link": "", "movements": [], "last_query": None, **campos}


def _mov(dia, descricao="Recebido"):
    return {"data": date(2026, 12, dia), "hora": "10:00", "unidade": "PROT", "descricao": descricao}


def test_consulta_automatica_e_edicao_ao_mesmo_tempo():
    base = [_processo("a", movements=[_mov(1)]), _processo("b")]
    meu, deles = copy.deepcopy(base), copy.deepcopy(base)
    meu[0]["link"] = "https://sei"  # a pessoa edita a
    meu.append(_processo("c"))  # e cadastra c
    for processo in deles:  # a rotina atualiza a e b
        processo["movements"].insert(0, _mov(5))
        processo["last_query"] = datetime(2026, 12, 5, 3, 0)
    junto = mesclagem.mesclar(SEI, base, meu, deles)
    assert [p["id"] for p in junto] == ["a", "b", "c"]
    assert junto[0]["link"] == "https://sei"
    assert [m["data"].day for m in junto[0]["movements"]] == [5, 1]
    assert junto[1]["last_query"] == datetime(2026, 12, 5, 3, 0)


def test_excluido_por_um_nao_volta_pelo_outro():
    base = [_processo("a"), _processo("b")]
    deles = [_processo("a", movements=[_mov(5)]), _processo("b")]
    assert [p["id"] for p in mesclagem.mesclar(SEI, base, [_processo("b")], deles)] == ["b"]
    assert [p["id"] for p in mesclagem.mesclar(SEI, base, deles, [_processo("b")])] == ["b"]


def test_os_dois_importam_a_mesma_captura_sem_repetir():
    base = [_processo("a")]
    meu = [_processo("a", movements=[_mov(5), _mov(3)], last_query=datetime(2026, 12, 5))]
    assert mesclagem.mesclar(SEI, base, meu, copy.deepcopy(meu)) == meu
    deles = [_processo("a", movements=[_mov(7), _mov(5)], last_query=datetime(2026, 12, 7))]
    junto = mesclagem.mesclar(SEI, base, meu, deles)[0]
    assert [m["data"].day for m in junto["movements"]] == [7, 5, 3]
    assert junto["last_query"] == datetime(2026, 12, 7)


def test_orgaos_conjuntos_e_respostas_de_api():
    assert mesclagem.mesclar("sei_orgaos", ["UnB", "MJ"], ["UnB", "MJ", "CADE"], ["UnB", "TCU"]) == ["UnB", "CADE", "TCU"]
    assert mesclagem.mesclar("tcu_push_processed_ids", {"1"}, {"1", "2"}, {"1", "3"}) == {"1", "2", "3"}
    junto = mesclagem.mesclar("datajud_results", {"n": {"x": 1}}, {"n": {"x": 1}, "m": {"x": 2}}, {"n": {"y": 3}})
    assert junto == {"n": {"y": 3}, "m": {"x": 2}}  # a resposta é trocada inteira, não misturada


def test_id_e_o_mesmo_em_todas_as_sessoes():
    um, outro = ([{"org": "UnB", "number": "1"}, {"org": "UnB", "number": "1"}] for _ in range(2))
    mesclagem.garantir_ids(SEI, um)
    mesclagem.garantir_ids(SEI, outro)
    assert um == outro and um[0]["id"] != um[1]["id"]


def test_aplicar_mantem_os_objetos_de_uma_janela_aberta():
    processo = _processo("a")
    lista = [processo, _processo("b")]
    nova = [_processo("a", link="https://novo"), _processo("c")]
    assert mesclagem.aplicar(lista, nova) is lista
    assert lista[0] is processo and processo["link"] == "https://novo"
    assert [p["id"] for p in lista] == ["a", "c"]


class _Banco:
    """Guarda as linhas como o estado_app, sem Postgres."""

    def __init__(self):
        self.linhas, self.gravacoes = {}, 0

    def atualizar_estado(self, esc, dono, chave, transformar, *, usuario_id):
        novo = transformar(self.linhas.get((dono, chave)))
        if novo is not None:
            self.gravacoes += 1
            self.linhas[dono, chave] = {"dados": novo["dados_json"], "dados_cifrados": novo["dados_cifrados"]}

    def carregar_estado(self, esc, donos):
        return [{"dono": dono, "chave": chave, **linha} for (dono, chave), linha in self.linhas.items() if dono in donos]


def _sessao(usuario):
    estado = {}
    persistencia.carregar_sessao(estado, "e", usuario, {SEI: list})
    return estado


def test_duas_sessoes_e_uma_rotina_no_mesmo_escritorio(monkeypatch):
    banco = _Banco()
    monkeypatch.setattr(persistencia, "db", banco)
    ana = _sessao("ana")
    ana[SEI].append(_processo("a"))
    assert persistencia.salvar_se_mudou(ana, "e", "ana") == []
    bia = _sessao("bia")
    bia[SEI][0]["link"] = "https://bia"

    def rotina(lista):
        lista[0]["movements"].append(_mov(5))
        return lista

    persistencia.atualizar_chave("e", None, SEI, rotina)
    ana[SEI].append(_processo("c"))

    # Ana está com uma janela aberta: o dela vai para o banco, e o dos outros espera para entrar na sessão.
    persistencia.salvar_se_mudou(ana, "e", "ana", trazer=False)
    assert ana[SEI][0]["movements"] == []
    persistencia.salvar_se_mudou(bia, "e", "bia")
    assert [p["id"] for p in bia[SEI]] == ["a", "c"] and len(bia[SEI][0]["movements"]) == 1

    persistencia.salvar_se_mudou(ana, "e", "ana")
    assert ana[SEI] == bia[SEI] and ana[SEI][0]["link"] == "https://bia"

    antes = banco.gravacoes
    for estado, quem in ((ana, "ana"), (bia, "bia")):
        persistencia.salvar_se_mudou(estado, "e", quem)
    assert banco.gravacoes == antes  # nada mudou: ninguém fica regravando


def test_nao_apaga_o_que_nao_conseguiu_ler(monkeypatch):
    banco = _Banco()
    banco.linhas["escritorio", SEI] = {"dados": "{corrompido", "dados_cifrados": None}
    monkeypatch.setattr(persistencia, "db", banco)
    estado = {}
    assert persistencia.carregar_sessao(estado, "e", "ana", {SEI: list}) == [SEI]
    assert persistencia.salvar_se_mudou(estado, "e", "ana") == []  # nada mudou: nada a gravar
    estado[SEI].append(_processo("a"))
    assert persistencia.salvar_se_mudou(estado, "e", "ana") == [SEI]  # não grava por cima do que não leu
    assert banco.gravacoes == 0
