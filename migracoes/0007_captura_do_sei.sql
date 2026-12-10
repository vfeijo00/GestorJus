-- 0007 · Captura do SEI: a extensão do Chrome manda os andamentos de um processo direto para o app.
--
-- A extensão não fala com o servidor do app (o Streamlit não recebe chamadas de fora). Ela grava numa
-- caixa de entrada, public.capturas_sei, por uma única porta: a função extensao.receber_andamentos,
-- chamada pela Data API do Supabase com a chave pública. O app lê a caixa de entrada a cada 30 s e
-- importa os andamentos no processo de mesmo número.
--
-- Quem manda é identificado por um código de conexão, gerado no app (Configurações › Extensão do SEI).
-- O banco guarda só o sha256 do código; desconectar no app revoga o código.
--
-- Na Data API do Supabase, exponha SÓ o esquema "extensao" (Project Settings › Data API ›
-- Exposed schemas). As tabelas continuam como as outras: RLS ligado, sem políticas, sem acesso do
-- anon; só as duas funções abaixo ficam abertas, e elas conferem o código antes de tudo.

create table public.conexoes_extensao (
    id uuid primary key default gen_random_uuid(),
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    token_sha256 text not null unique check (length(token_sha256) = 64),
    criado_por uuid references public.perfis (id) on delete set null,
    criado_em timestamptz not null default now(),
    usado_em timestamptz,
    revogado_em timestamptz
);
create index conexoes_extensao_escritorio_idx on public.conexoes_extensao (escritorio_id);

create table public.capturas_sei (
    id uuid primary key default gen_random_uuid(),
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    conexao_id uuid references public.conexoes_extensao (id) on delete set null,
    processo text not null default '',
    orgao text not null default '',
    texto text not null check (length(texto) between 1 and 1000000),
    total integer not null default 0 check (total >= 0),
    recebida_em timestamptz not null default now(),
    importada_em timestamptz
);
create index capturas_sei_escritorio_idx on public.capturas_sei (escritorio_id, recebida_em desc);

alter table public.conexoes_extensao enable row level security;
alter table public.capturas_sei enable row level security;

create schema if not exists extensao;
revoke all on schema extensao from public;


-- A conexão ativa do código, ou erro. Erros com mensagem fixa, que a extensão traduz para a pessoa.
create function extensao._conexao(token text)
returns public.conexoes_extensao
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
    conexao public.conexoes_extensao;
begin
    if token is null or length(token) not between 20 and 200 then
        raise exception 'conexao_invalida';
    end if;
    select * into conexao
      from public.conexoes_extensao c
     where c.token_sha256 = encode(pg_catalog.sha256(convert_to(token, 'UTF8')), 'hex')
       and c.revogado_em is null;
    if not found then
        raise exception 'conexao_invalida';
    end if;
    return conexao;
end
$$;


-- Para a extensão conferir o código colado e mostrar a que escritório ele leva.
create function extensao.verificar_conexao(token text)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
    conexao public.conexoes_extensao := extensao._conexao(token);
begin
    return jsonb_build_object(
        'escritorio', (select e.nome from public.escritorios e where e.id = conexao.escritorio_id)
    );
end
$$;


-- Guarda uma captura na caixa de entrada do escritório do código.
create function extensao.receber_andamentos(token text, processo text, orgao text, texto text, total integer)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
    conexao public.conexoes_extensao := extensao._conexao(token);
begin
    -- Os parâmetros vão qualificados (receber_andamentos.x): a tabela tem colunas com os mesmos nomes.
    if receber_andamentos.texto is null or length(receber_andamentos.texto) = 0
       or length(receber_andamentos.texto) > 1000000
       or length(coalesce(receber_andamentos.processo, '')) > 120
       or length(coalesce(receber_andamentos.orgao, '')) > 300 then
        raise exception 'captura_invalida';
    end if;
    -- Um clique por vez: mais de 20 envios por minuto do mesmo código é engano ou abuso.
    if (select count(*) from public.capturas_sei c
         where c.conexao_id = conexao.id and c.recebida_em > now() - interval '1 minute') >= 20 then
        raise exception 'muitos_envios';
    end if;
    if (select count(*) from public.capturas_sei c
         where c.escritorio_id = conexao.escritorio_id and c.importada_em is null) >= 500 then
        raise exception 'caixa_cheia';
    end if;

    insert into public.capturas_sei (escritorio_id, conexao_id, processo, orgao, texto, total)
    values (conexao.escritorio_id, conexao.id, coalesce(trim(receber_andamentos.processo), ''),
            coalesce(trim(receber_andamentos.orgao), ''), receber_andamentos.texto,
            greatest(coalesce(receber_andamentos.total, 0), 0));
    update public.conexoes_extensao c set usado_em = now() where c.id = conexao.id;

    return jsonb_build_object(
        'escritorio', (select e.nome from public.escritorios e where e.id = conexao.escritorio_id)
    );
end
$$;


revoke all on function extensao._conexao(text) from public;
revoke all on function extensao.verificar_conexao(text) from public;
revoke all on function extensao.receber_andamentos(text, text, text, text, integer) from public;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.conexoes_extensao, public.capturas_sei from anon, authenticated;
        grant usage on schema extensao to anon;
        grant execute on function extensao.verificar_conexao(text) to anon;
        grant execute on function extensao.receber_andamentos(text, text, text, text, integer) to anon;
    end if;
end
$$;
