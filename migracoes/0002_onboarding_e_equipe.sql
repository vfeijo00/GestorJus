-- 0002 · Dados do onboarding (1º acesso) e equipe do escritório.
--
-- Onboarding: porte, atuação e sistemas do escritório; cargo e OAB de quem cadastrou. Tudo
-- opcional: quem pula fica com esses campos vazios e pode preencher depois em "Editar perfil
-- do escritório". As faixas (advogados, funcionários, clientes) guardam um código estável,
-- como '2-5'; os textos mostrados ficam no app (onboarding.py).
--
-- Equipe: convites por e-mail. Quem entra no GestorJus com um e-mail convidado (e-mail já
-- confirmado pelo Supabase Auth) pode entrar no escritório que o convidou.

alter table public.escritorios
    add column cnpj text check (cnpj ~ '^[0-9]{14}$'),
    add column uf text check (uf ~ '^[A-Z]{2}$'),
    add column faixa_advogados text,
    add column faixa_funcionarios text,
    add column faixa_clientes text,
    add column areas_atuacao text[] not null default '{}',
    add column sistemas text[] not null default '{}',
    add column onboarding_concluido_em timestamptz,
    add column onboarding_pulado boolean not null default false;

alter table public.perfis
    add column cargo text,
    add column oab_numero text check (oab_numero ~ '^[0-9]{1,7}$'),
    add column oab_uf text check (oab_uf ~ '^[A-Z]{2}$'),
    add column prioridade_inicial text;

create table public.convites (
    id uuid primary key default gen_random_uuid(),
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    email text not null check (email = lower(email) and email like '%_@_%'),
    papel text not null default 'membro' check (papel in ('admin', 'membro')),
    convidado_por uuid references public.perfis (id) on delete set null,
    criado_em timestamptz not null default now(),
    aceito_em timestamptz,
    aceito_por uuid references public.perfis (id) on delete set null
);
-- Um convite pendente por e-mail em cada escritório.
create unique index convites_pendente_unico on public.convites (escritorio_id, email) where aceito_em is null;
create index convites_email_pendente_idx on public.convites (email) where aceito_em is null;

alter table public.convites enable row level security;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.convites from anon, authenticated;
    end if;
end
$$;
