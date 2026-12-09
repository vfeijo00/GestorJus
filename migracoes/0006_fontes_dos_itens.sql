-- 0006 · Os documentos dos itens viram fontes: além de arquivos, texto colado, e o texto de cada
-- fonte fica guardado (cifrado, em texto_cifrado) para ser lido na própria página do item.

alter table public.documentos_item
    add column if not exists origem text not null default 'arquivo' check (origem in ('arquivo', 'texto')),
    add column if not exists palavras integer not null default 0 check (palavras >= 0);
