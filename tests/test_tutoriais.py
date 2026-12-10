from xml.etree import ElementTree

from gestorjus.paginas import ajuda
from gestorjus.paginas import tutoriais

DESTINOS = {*tutoriais._MENU}


def test_cenas_sao_validas():
    for tutorial in tutoriais.montar(frozenset({"SEI", "DJE", "TCU"})):
        for tarefa in tutorial["tarefas"]:
            grupos = ElementTree.fromstring(f"<svg>{tarefa['svg']}</svg>").findall("g")
            ultimo_momento = 2 * len(tarefa["passos"]) - 1
            assert tarefa["passos"] and tarefa["destino"].split(" › ")[0] in DESTINOS  # "Página › parte"
            assert all(int(g.get("data-de")) <= ultimo_momento for g in grupos), tarefa["titulo"]


def test_tutoriais_seguem_os_conectores():
    tarefas = {t["chave"]: len(t["tarefas"]) for t in tutoriais.montar(frozenset())}
    assert tarefas["basico"] and not tarefas["assistido"]
    assert tarefas["api"] == tarefas["push"] == 0  # em breve


def test_documentacao_abre_telas_que_existem():
    assert {f.abrir for f in ajuda.FERRAMENTAS} <= DESTINOS | {"perfil", "equipe"}
