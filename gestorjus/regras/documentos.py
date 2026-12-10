"""As fontes de cada item monitorado (processo ou CNPJ): peças, decisões e contratos, sempre em PDF.

Cada fonte fica na tabela public.documentos_item (migrações 0005 e 0006), ligada ao item pelo mesmo
ref das telas ("SEI:ab12cd34ef56"). O PDF original e o texto lido dele vão criptografados com a chave
do estado do app. A lista traz só os dados de cada fonte; o PDF é lido e decifrado só quando alguém
abre ou baixa a fonte.
"""

from __future__ import annotations

import hashlib
import io
import re
from pathlib import PurePath
from typing import Any, Optional

from sqlalchemy import bindparam, text

from gestorjus.dados import db
from gestorjus.dados import persistencia

CATEGORIAS = ("Peça", "Decisão", "Documento", "Contrato", "Comprovante", "Outro")
EXTENSOES = ("pdf",)
TAMANHO_MAXIMO = 20 * 1024 * 1024  # por arquivo, já com folga para PDFs de peças digitalizadas
_TEXTO_GUARDADO = 2_000_000  # letras do texto lido de um PDF (um PDF enorme não estoura a linha)


# --------------------------------------------------------------------------- regras

def tamanho_legivel(tamanho: int) -> str:
    if tamanho < 1024:
        return f"{tamanho} B"
    if tamanho < 1024 * 1024:
        return f"{tamanho / 1024:.0f} KB"
    return f"{tamanho / (1024 * 1024):.1f} MB".replace(".", ",")


def extensao(nome: str) -> str:
    return PurePath(nome).suffix.lower().lstrip(".")


def parece_pdf(conteudo: bytes) -> bool:
    """Se o arquivo é mesmo um PDF: a assinatura %PDF- vem no começo (alguns geradores põem lixo antes)."""
    return b"%PDF-" in conteudo[:1024]


def validar(nome: str, tamanho: int, conteudo: Optional[bytes] = None) -> Optional[str]:
    """O motivo de recusar o arquivo, ou None se ele pode ser guardado."""
    if extensao(nome) not in EXTENSOES:
        return f"{nome}: só são aceitos arquivos PDF."
    if tamanho == 0:
        return f"{nome}: o arquivo está vazio."
    if tamanho > TAMANHO_MAXIMO:
        return f"{nome}: passa de {tamanho_legivel(TAMANHO_MAXIMO)}, o limite por arquivo."
    if conteudo is not None and not parece_pdf(conteudo):
        return f"{nome}: o arquivo não é um PDF válido."
    return None


def e_pdf(fonte: dict) -> bool:
    """Se a fonte guardada é um PDF (as fontes antigas de outros formatos ainda podem ser baixadas)."""
    return fonte.get("origem") != "texto" and extensao(fonte.get("nome") or "") == "pdf"


def icone(fonte: dict) -> str:
    """O ícone (Material) de uma fonte da lista."""
    return ":material/picture_as_pdf:" if e_pdf(fonte) else ":material/description:"


def contar_palavras(texto: str) -> int:
    return len(re.findall(r"\w+", texto or ""))


# --------------------------------------------------------------------------- texto das fontes

def _texto_do_pdf(conteudo: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:  # instalações antigas
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return ""
    leitor = PdfReader(io.BytesIO(conteudo))
    return "\n\n".join((pagina.extract_text() or "").strip() for pagina in leitor.pages)


def extrair_texto(conteudo: bytes) -> str:
    """O texto que dá para ler do PDF, já limpo. Vazio para PDFs só com imagem (digitalizados sem OCR)."""
    try:
        texto = _texto_do_pdf(conteudo)
    except Exception:  # PDF corrompido ou protegido: a fonte fica guardada, só sem texto
        texto = ""
    texto = re.sub(r"[ \t\u00a0]+", " ", texto.replace("\r\n", "\n").replace("\r", "\n"))
    texto = "\n".join(linha.strip() for linha in texto.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", texto).strip()[:_TEXTO_GUARDADO]


# --------------------------------------------------------------------------- criptografia

def _fernet():
    fernet = persistencia._fernet()
    if fernet is None:
        raise RuntimeError("ENCRYPTION_KEY não configurada; a fonte não foi guardada.")
    return fernet


def cifrar(conteudo: bytes) -> bytes:
    return _fernet().encrypt(conteudo)


def decifrar(cifrado: bytes) -> bytes:
    return _fernet().decrypt(bytes(cifrado))


# --------------------------------------------------------------------------- banco

def listar(escritorio_id: str, item_ref: str) -> list[dict[str, Any]]:
    """As fontes do item, as mais novas primeiro, sem o arquivo nem o texto."""
    with db.engine().connect() as conn:
        linhas = conn.execute(
            text(
                """
                select d.id::text as id, d.nome, d.tipo_mime, d.tamanho, d.categoria, d.observacao, d.origem,
                       d.palavras, d.enviado_em, coalesce(nullif(p.nome, ''), p.email) as enviado_por_nome
                  from public.documentos_item d
                  left join public.perfis p on p.id = d.enviado_por
                 where d.escritorio_id = cast(:escritorio_id as uuid) and d.item_ref = :item_ref
                 order by d.enviado_em desc
                """
            ),
            {"escritorio_id": escritorio_id, "item_ref": item_ref},
        ).mappings().all()
    return [dict(linha) for linha in linhas]


def _inserir(escritorio_id: str, item_ref: str, *, nome: str, tipo_mime: str, conteudo: bytes, texto_lido: str,
             categoria: str, observacao: str, origem: str, usuario_id: Optional[str]) -> Optional[str]:
    with db.engine().begin() as conn:
        return conn.execute(
            text(
                """
                insert into public.documentos_item
                       (escritorio_id, item_ref, nome, tipo_mime, tamanho, sha256, categoria, observacao,
                        conteudo_cifrado, texto_cifrado, origem, palavras, enviado_por)
                values (cast(:escritorio_id as uuid), :item_ref, :nome, :tipo_mime, :tamanho, :sha256, :categoria,
                        :observacao, :conteudo, :texto, :origem, :palavras, cast(:usuario_id as uuid))
                on conflict (escritorio_id, item_ref, sha256) do nothing
                returning id::text
                """
            ),
            {
                "escritorio_id": escritorio_id, "item_ref": item_ref, "nome": nome, "tipo_mime": tipo_mime or "",
                "tamanho": len(conteudo), "sha256": hashlib.sha256(conteudo).hexdigest(),
                "categoria": categoria if categoria in CATEGORIAS else "Outro", "observacao": observacao or "",
                "conteudo": cifrar(conteudo),
                "texto": cifrar(texto_lido.encode("utf-8")).decode("ascii") if texto_lido else None,
                "origem": origem, "palavras": contar_palavras(texto_lido), "usuario_id": usuario_id,
            },
        ).scalar()


def guardar(escritorio_id: str, item_ref: str, *, nome: str, tipo_mime: str, conteudo: bytes, categoria: str,
            observacao: str, usuario_id: Optional[str]) -> Optional[str]:
    """Guarda o PDF como fonte do item, com o texto lido dele, e devolve o id. None se o mesmo arquivo
    já estava no item."""
    if erro := validar(nome, len(conteudo), conteudo):
        raise ValueError(erro)
    nome = PurePath(nome.replace("\\", "/")).name.strip()
    return _inserir(escritorio_id, item_ref, nome=nome, tipo_mime="application/pdf", conteudo=conteudo,
                    texto_lido=extrair_texto(conteudo), categoria=categoria, observacao=observacao,
                    origem="arquivo", usuario_id=usuario_id)


def conteudo(escritorio_id: str, documento_id: str) -> bytes:
    """O arquivo original, decifrado."""
    with db.engine().connect() as conn:
        cifrado = conn.execute(
            text("select conteudo_cifrado from public.documentos_item "
                 "where escritorio_id = cast(:escritorio_id as uuid) and id = cast(:id as uuid)"),
            {"escritorio_id": escritorio_id, "id": documento_id},
        ).scalar()
    if cifrado is None:
        raise LookupError("Fonte não encontrada.")
    return decifrar(cifrado)


def texto_da_fonte(escritorio_id: str, documento_id: str) -> str:
    """O texto lido da fonte, decifrado. Vazio se não deu para ler texto do arquivo."""
    with db.engine().connect() as conn:
        cifrado = conn.execute(
            text("select texto_cifrado from public.documentos_item "
                 "where escritorio_id = cast(:escritorio_id as uuid) and id = cast(:id as uuid)"),
            {"escritorio_id": escritorio_id, "id": documento_id},
        ).scalar()
    return decifrar(cifrado.encode("ascii")).decode("utf-8") if cifrado else ""


def excluir(escritorio_id: str, documento_id: str) -> None:
    with db.engine().begin() as conn:
        conn.execute(
            text("delete from public.documentos_item where escritorio_id = cast(:escritorio_id as uuid) "
                 "and id = cast(:id as uuid)"),
            {"escritorio_id": escritorio_id, "id": documento_id},
        )


def excluir_varios(escritorio_id: str, documento_ids: list[str]) -> int:
    """Apaga as fontes escolhidas de uma vez. Devolve quantas saíram."""
    if not documento_ids:
        return 0
    with db.engine().begin() as conn:
        return conn.execute(
            text("delete from public.documentos_item where escritorio_id = cast(:escritorio_id as uuid) "
                 "and id::text in :ids").bindparams(bindparam("ids", expanding=True)),
            {"escritorio_id": escritorio_id, "ids": list(documento_ids)},
        ).rowcount


def excluir_do_item(escritorio_id: str, item_ref: str) -> int:
    """Apaga todas as fontes de um item (quando o item sai do cadastro). Devolve quantas eram."""
    with db.engine().begin() as conn:
        return conn.execute(
            text("delete from public.documentos_item where escritorio_id = cast(:escritorio_id as uuid) "
                 "and item_ref = :item_ref"),
            {"escritorio_id": escritorio_id, "item_ref": item_ref},
        ).rowcount
