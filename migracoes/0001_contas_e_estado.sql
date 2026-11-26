-- 0001 · Contas (escritórios e perfis) e estado salvo do app.
--
-- Acesso ao banco só pelo servidor do app (DATABASE_URL). RLS ligado em todas as tabelas e
-- nenhuma política criada de propósito: a API pública do Supabase (papéis anon/authenticated)
-- não lê nem grava nada.

create table public.escritorios (
    id uuid primary key default gen_random_uuid(),
    nome text not null check (length(trim(nome)) > 0),
    criado_em timestamptz not null default now()
);

-- Um perfil por conta do Supabase Auth. escritorio_id fica vazio até o onboarding.
create table public.perfis (
    id uuid primary key references auth.users (id) on delete cascade,
    email text not null,
    nome text not null default '',
    escritorio_id uuid references public.escritorios (id) on delete set null,
    papel text not null default 'membro' check (papel in ('admin', 'membro')),
    criado_em timestamptz not null default now()
);
create index perfis_escritorio_idx on public.perfis (escritorio_id);

-- Estado do app: uma linha por chave de dados. dono = 'escritorio' para o que é compartilhado
-- pelo escritório, ou o id do perfil para o que é só do usuário. Dados sensíveis vão
-- criptografados em dados_cifrados (a chave de criptografia fica fora do banco).
create table public.estado_app (
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    dono text not null,
    chave text not null,
    dados jsonb,
    dados_cifrados text,
    atualizado_em timestamptz not null default now(),
    atualizado_por uuid references public.perfis (id) on delete set null,
    primary key (escritorio_id, dono, chave),
    check ((dados is null) <> (dados_cifrados is null))
);

alter table public.escritorios enable row level security;
alter table public.perfis enable row level security;
alter table public.estado_app enable row level security;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.escritorios, public.perfis, public.estado_app from anon, authenticated;
    end if;
end
$$;
