"""O que o popup da extensão sugere no cadastro rápido (extensao_sei/cadastro.js), rodando no Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CADASTRO_JS = Path(__file__).resolve().parent.parent / "extensao_sei" / "cadastro.js"
NODE = shutil.which("node")


def _rodar(expressao: str):
    script = f"const c = require({json.dumps(str(CADASTRO_JS))}); console.log(JSON.stringify({expressao}));"
    saida = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(saida.stdout)


pytestmark = pytest.mark.skipif(NODE is None, reason="sem Node para rodar o JavaScript da extensão")

CADE = "https://sei.cade.gov.br/sei/modulos/pesquisa/md_pesq_processo_exibir.php?IaybydyJ=abc"
UNB = "https://sei.unb.br/sei/processo_acesso_externo_consulta.php?id_acesso_externo=1&infra_hash=x"


def test_forma_de_acesso_pelo_endereco():
    assert _rodar(f"c.formaDeAcesso({json.dumps(CADE)})") == {"forma_acesso": "Consulta pública", "link": CADE}
    assert _rodar(f"c.formaDeAcesso({json.dumps(UNB)})") == {"forma_acesso": "Restrito", "link": UNB}
    # SEI interno: link sem o infra_hash da sessão, mesmo quando a pessoa chegou pela pesquisa rápida.
    interno = ("https://sei.orgao.gov.br/sei/controlador.php?acao=procedimento_consultar_historico"
               "&acao_origem=protocolo_pesquisa_rapida&id_procedimento=123&infra_sistema=1&infra_hash=abc")
    assert _rodar(f"c.formaDeAcesso({json.dumps(interno)})") == {
        "forma_acesso": "Restrito",
        "link": "https://sei.orgao.gov.br/sei/controlador.php?acao=procedimento_trabalhar&id_procedimento=123"}
    assert _rodar('c.formaDeAcesso("")') == {"forma_acesso": "Restrito", "link": ""}


def test_orgao_sugerido():
    # O da página, escrito como o escritório já cadastrou.
    assert _rodar(f'c.orgaoSugerido("UNB", {json.dumps(UNB)}, ["UnB", "CADE"])') == "UnB"
    assert _rodar(f'c.orgaoSugerido("Fundação X", {json.dumps(UNB)}, [])') == "Fundação X"
    # A página diz o nome por extenso, e o escritório já tem a sigla, que está no endereço: vale a sigla.
    assert _rodar(f'c.orgaoSugerido("Universidade de Brasília", {json.dumps(UNB)}, ["UnB"])') == "UnB"
    # Sem órgão na página (pesquisa pública do CADE): o do escritório que aparece no endereço, ou a sigla.
    assert _rodar(f'c.orgaoSugerido("", {json.dumps(CADE)}, ["Anatel", "Cade"])') == "Cade"
    assert _rodar(f'c.orgaoSugerido("", {json.dumps(CADE)}, [])') == "CADE"
    assert _rodar('c.orgaoSugerido("", "nada", [])') == ""


def test_sugestao_completa():
    dados = {"orgao": "", "tipo": "Ato de Concentração", "interessados": "Empresa A; Empresa B", "endereco": CADE}
    assert _rodar(f"c.sugestaoDeCadastro({json.dumps(dados)}, [])") == {
        "orgao": "CADE", "tipo": "Ato de Concentração", "interessado": "Empresa A; Empresa B",
        "forma_acesso": "Consulta pública", "link": CADE,
    }
