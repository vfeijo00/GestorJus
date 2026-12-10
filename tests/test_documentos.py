from contextlib import contextmanager

import pytest
from cryptography.fernet import Fernet

from gestorjus.regras import documentos


@pytest.fixture
def fernet(monkeypatch):
    chave = Fernet(Fernet.generate_key())
    monkeypatch.setattr(documentos.persistencia, "_fernet", lambda: chave)
    return chave


class _Resultado:
    def __init__(self, valor=None, linhas=(), rowcount=0):
        self.valor, self.linhas, self.rowcount = valor, list(linhas), rowcount

    def scalar(self):
        return self.valor

    def mappings(self):
        return self

    def all(self):
        return self.linhas


class _Banco:
    """Um banco de mentira: guarda as chamadas e responde com o que o teste mandar."""

    def __init__(self, resposta):
        self.resposta, self.chamadas = resposta, []

    def engine(self):
        return self

    @contextmanager
    def _conexao(self):
        yield self

    connect = begin = _conexao

    def execute(self, sql, parametros):
        self.chamadas.append((str(sql), parametros))
        return self.resposta


def test_validar():
    assert documentos.validar("peticao.pdf", 1000) is None
    assert documentos.validar("PETICAO.PDF", 1000, b"%PDF-1.7 ...") is None
    assert "só são aceitos arquivos PDF" in documentos.validar("script.exe", 1000)
    assert "só são aceitos arquivos PDF" in documentos.validar("contrato.docx", 1000)
    assert "vazio" in documentos.validar("a.pdf", 0)
    assert "limite" in documentos.validar("a.pdf", documentos.TAMANHO_MAXIMO + 1)
    assert "não é um PDF válido" in documentos.validar("falso.pdf", 4, b"<html>")


def test_tamanho_legivel():
    assert documentos.tamanho_legivel(512) == "512 B"
    assert documentos.tamanho_legivel(2048) == "2 KB"
    assert documentos.tamanho_legivel(int(1.5 * 1024 * 1024)) == "1,5 MB"


def test_guardar_cifra_o_conteudo(fernet, monkeypatch):
    banco = _Banco(_Resultado("doc-1"))
    monkeypatch.setattr(documentos, "db", banco)
    novo = documentos.guardar("esc", "SEI:abc", nome="C:/pasta/Petição inicial.pdf", tipo_mime="application/pdf",
                              conteudo=b"%PDF-1.4 conteudo", categoria="Peça", observacao="", usuario_id="u1")
    assert novo == "doc-1"
    _, parametros = banco.chamadas[0]
    assert parametros["nome"] == "Petição inicial.pdf"
    assert parametros["conteudo"] != b"%PDF-1.4 conteudo"
    assert fernet.decrypt(parametros["conteudo"]) == b"%PDF-1.4 conteudo"
    assert parametros["tamanho"] == len(b"%PDF-1.4 conteudo") and len(parametros["sha256"]) == 64
    assert parametros["categoria"] == "Peça"


def test_guardar_recusa_arquivo_invalido(fernet, monkeypatch):
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado()))
    with pytest.raises(ValueError):
        documentos.guardar("esc", "SEI:abc", nome="virus.exe", tipo_mime="", conteudo=b"x", categoria="Outro",
                           observacao="", usuario_id=None)


def test_categoria_desconhecida_vira_outro(fernet, monkeypatch):
    banco = _Banco(_Resultado(None))  # None: o mesmo arquivo já estava no item
    monkeypatch.setattr(documentos, "db", banco)
    assert documentos.guardar("esc", "TCU:1", nome="a.pdf", tipo_mime="", conteudo=b"%PDF-1.4", categoria="???",
                              observacao="", usuario_id=None) is None
    assert banco.chamadas[0][1]["categoria"] == "Outro"


def test_conteudo_decifra(fernet, monkeypatch):
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado(memoryview(fernet.encrypt(b"original")))))
    assert documentos.conteudo("esc", "doc-1") == b"original"
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado(None)))
    with pytest.raises(LookupError):
        documentos.conteudo("esc", "doc-1")


def test_sem_chave_nao_guarda(monkeypatch):
    monkeypatch.setattr(documentos.persistencia, "_fernet", lambda: None)
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado("x")))
    with pytest.raises(RuntimeError):
        documentos.guardar("esc", "SEI:abc", nome="a.pdf", tipo_mime="", conteudo=b"%PDF-1.4", categoria="Peça",
                           observacao="", usuario_id=None)


def _pdf_de_exemplo() -> bytes:
    from datetime import datetime

    from gestorjus.regras import extrato_pdf
    return extrato_pdf.gerar(titulo="Processo 1", escritorio="Escritório", emitido_por="Ana",
                             emitido_em=datetime(2026, 12, 9, 10), campos=[("Órgão", "Secretaria")], resumo=[],
                             fontes={})


def test_extrair_texto_do_pdf():
    assert "Secretaria" in documentos.extrair_texto(_pdf_de_exemplo())
    assert documentos.extrair_texto(b"%PDF-1.4 quebrado") == ""


def test_texto_lido_do_pdf_vai_cifrado(fernet, monkeypatch):
    banco = _Banco(_Resultado("doc-3"))
    monkeypatch.setattr(documentos, "db", banco)
    documentos.guardar("esc", "SEI:abc", nome="extrato.pdf", tipo_mime="", conteudo=_pdf_de_exemplo(),
                       categoria="Documento", observacao="", usuario_id=None)
    parametros = banco.chamadas[0][1]
    assert parametros["origem"] == "arquivo" and parametros["tipo_mime"] == "application/pdf"
    assert parametros["palavras"] > 0
    lido = fernet.decrypt(parametros["texto"].encode("ascii")).decode("utf-8")
    assert "Secretaria" in lido
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado(parametros["texto"])))
    assert documentos.texto_da_fonte("esc", "doc-3") == lido
    monkeypatch.setattr(documentos, "db", _Banco(_Resultado(None)))
    assert documentos.texto_da_fonte("esc", "doc-3") == ""


def test_icone_e_pdf():
    assert documentos.icone({"nome": "a.PDF"}) == ":material/picture_as_pdf:"
    assert documentos.e_pdf({"nome": "a.pdf", "origem": "arquivo"})
    assert not documentos.e_pdf({"nome": "Anotação", "origem": "texto"})
    assert documentos.icone({"nome": "contrato.docx"}) == ":material/description:"


def test_excluir_varios(monkeypatch):
    banco = _Banco(_Resultado(rowcount=2))
    monkeypatch.setattr(documentos, "db", banco)
    assert documentos.excluir_varios("esc", ["d1", "d2"]) == 2
    sql, parametros = banco.chamadas[0]
    assert "delete from public.documentos_item" in sql and parametros["ids"] == ["d1", "d2"]
    assert documentos.excluir_varios("esc", []) == 0 and len(banco.chamadas) == 1
