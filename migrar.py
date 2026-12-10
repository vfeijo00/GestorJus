"""Aplica no banco as migrações de `migracoes/` que ainda não foram aplicadas.

Uso (na raiz do projeto, com DATABASE_URL no ambiente ou em .streamlit/secrets.toml):

    python migrar.py            # aplica as pendentes
    python migrar.py --status   # só lista o que está aplicado e o que está pendente

Cada arquivo roda numa transação; se falhar, nada dele fica aplicado.
"""

from __future__ import annotations

import sys
from pathlib import Path

from gestorjus.dados import db

PASTA = Path(__file__).resolve().parent / "migracoes"

_CRIAR_CONTROLE = """
create table if not exists public.schema_migrations (
    versao text primary key,
    aplicada_em timestamptz not null default now()
);
alter table public.schema_migrations enable row level security;
"""


def main(argv: list[str]) -> int:
    so_status = "--status" in argv
    conexao = db.engine().raw_connection()
    try:
        cursor = conexao.cursor()
        cursor.execute(_CRIAR_CONTROLE)
        conexao.commit()
        cursor.execute("select versao from public.schema_migrations")
        aplicadas = {linha[0] for linha in cursor.fetchall()}

        pendentes = [arq for arq in sorted(PASTA.glob("*.sql")) if arq.stem not in aplicadas]
        for versao in sorted(aplicadas):
            print(f"  aplicada  {versao}")
        for arq in pendentes:
            print(f"  pendente  {arq.stem}")
        if so_status or not pendentes:
            if not pendentes:
                print("Banco em dia.")
            return 0

        for arq in pendentes:
            try:
                cursor.execute(arq.read_text(encoding="utf-8"))
                cursor.execute("insert into public.schema_migrations (versao) values (%s)", (arq.stem,))
                conexao.commit()
            except Exception as exc:
                conexao.rollback()
                print(f"ERRO em {arq.name}: {exc}")
                return 1
            print(f"Aplicada {arq.name}")
        return 0
    finally:
        conexao.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
