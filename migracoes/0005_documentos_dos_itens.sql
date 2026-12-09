-- 0005 · Documentos dos itens monitorados (peças, decisões, contratos e outros arquivos).
--
-- Cada arquivo fica ligado a um processo ou CNPJ pelo item_ref ("SEI:ab12cd34ef56", o mesmo id que o
-- item guarda em estado_app). O conteúdo vai criptografado com a mesma chave do estado do app, que
-- fica fora do banco. texto_cifrado fica vazio por enquanto: é o lugar do texto extraído do arquivo.
-- Mesmo padrão das outras tabelas: RLS ligado, sem políticas, só o servidor do app lê e grava.

create table public.documentos_item (
    id uuid primary key default gen_random_uuid(),
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    item_ref text not null check (length(item_ref) > 0),
    nome text not null check (length(trim(nome)) > 0),
    tipo_mime text not null default '',
    tamanho integer not null check (tamanho >= 0),
    sha256 text not null,
    categoria text not null default 'Outro',
    observacao text not null default '',
    conteudo_cifrado bytea not null,
    texto_cifrado text,
    enviado_por uuid references public.perfis (id) on delete set null,
    enviado_em timestamptz not null default now(),
    unique (escritorio_id, item_ref, sha256)
);
create index documentos_item_ref_idx on public.documentos_item (escritorio_id, item_ref, enviado_em desc);

alter table public.documentos_item enable row level security;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.documentos_item from anon, authenticated;
    end if;
end
$$;
