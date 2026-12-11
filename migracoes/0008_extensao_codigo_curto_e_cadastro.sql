-- 0008 · Extensão do SEI: código de conexão curto e aviso de processo não cadastrado.
--
-- 1. Código curto. Antes, o app mostrava um código longo (gj1.…) com o endereço do Supabase, a chave
--    pública e o token. Agora a extensão já traz o endereço e a chave (extensao_sei/config.js), e o app
--    mostra só um código de 8 letras e números (ex.: K7MQ-3XPD), que vale por 60 segundos e uma vez.
--    A extensão gera o token no navegador e chama extensao.parear(codigo, token): o banco confere o
--    código, cria a conexão com o sha256 do token e marca o código como usado.
--
-- 2. Processo cadastrado? extensao.verificar_processo diz à extensão, ao abrir, se o processo da página
--    está cadastrado no painel do escritório; receber_andamentos passa a dizer o mesmo depois do envio.
--    Compara só os dígitos do número, como capturas_sei.processos_do_numero no app.

create table public.codigos_extensao (
    id uuid primary key default gen_random_uuid(),
    escritorio_id uuid not null references public.escritorios (id) on delete cascade,
    codigo_sha256 text not null check (length(codigo_sha256) = 64),
    criado_por uuid references public.perfis (id) on delete set null,
    criado_em timestamptz not null default now(),
    expira_em timestamptz not null,
    usado_em timestamptz
);
create index codigos_extensao_hash_idx on public.codigos_extensao (codigo_sha256);
create index codigos_extensao_escritorio_idx on public.codigos_extensao (escritorio_id);

alter table public.codigos_extensao enable row level security;


-- Troca um código curto válido por uma conexão com o token que a extensão gerou.
create function extensao.parear(codigo text, token text)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
    normalizado text := upper(regexp_replace(coalesce(parear.codigo, ''), '[^A-Za-z0-9]', '', 'g'));
    pedido public.codigos_extensao;
begin
    if parear.token is null or length(parear.token) not between 20 and 200 then
        raise exception 'conexao_invalida';
    end if;
    if length(normalizado) <> 8 then
        raise exception 'codigo_invalido';
    end if;

    -- usado_em is null de novo fora da subconsulta: dois pedidos ao mesmo tempo com o mesmo código, só
    -- um leva (o segundo espera o primeiro e, ao reconferir a linha, já a vê usada).
    update public.codigos_extensao c set usado_em = now()
     where c.id = (
        select c2.id from public.codigos_extensao c2
         where c2.codigo_sha256 = encode(pg_catalog.sha256(convert_to(normalizado, 'UTF8')), 'hex')
           and c2.usado_em is null and c2.expira_em > now()
         order by c2.criado_em desc
         limit 1)
       and c.usado_em is null
    returning * into pedido;
    if not found then
        raise exception 'codigo_invalido';
    end if;

    insert into public.conexoes_extensao (escritorio_id, token_sha256, criado_por)
    values (pedido.escritorio_id, encode(pg_catalog.sha256(convert_to(parear.token, 'UTF8')), 'hex'),
            pedido.criado_por);

    return jsonb_build_object(
        'escritorio', (select e.nome from public.escritorios e where e.id = pedido.escritorio_id)
    );
end
$$;


-- O processo está na lista de processos do SEI do escritório (estado_app, chave sei_processes)?
-- null quando o número não tem dígitos.
create function extensao._processo_cadastrado(escritorio_id uuid, numero text)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select case
        when regexp_replace(coalesce(_processo_cadastrado.numero, ''), '\D', '', 'g') = '' then null
        else exists (
            select 1
              from public.estado_app e
             cross join lateral jsonb_array_elements(
                       case when jsonb_typeof(e.dados) = 'array' then e.dados else '[]'::jsonb end) p
             where e.escritorio_id = _processo_cadastrado.escritorio_id
               and e.dono = 'escritorio'
               and e.chave = 'sei_processes'
               and jsonb_typeof(p) = 'object'
               and regexp_replace(coalesce(p ->> 'number', ''), '\D', '', 'g')
                   = regexp_replace(_processo_cadastrado.numero, '\D', '', 'g'))
    end
$$;


-- Para a extensão avisar, ao abrir, que o processo da página não está cadastrado.
create function extensao.verificar_processo(token text, processo text)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
    conexao public.conexoes_extensao := extensao._conexao(token);
begin
    if length(coalesce(verificar_processo.processo, '')) > 120 then
        raise exception 'captura_invalida';
    end if;
    return jsonb_build_object(
        'cadastrado', extensao._processo_cadastrado(conexao.escritorio_id, verificar_processo.processo)
    );
end
$$;


-- Igual à 0007, mais "cadastrado" na resposta.
create or replace function extensao.receber_andamentos(token text, processo text, orgao text, texto text, total integer)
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
        'escritorio', (select e.nome from public.escritorios e where e.id = conexao.escritorio_id),
        'cadastrado', extensao._processo_cadastrado(conexao.escritorio_id, receber_andamentos.processo)
    );
end
$$;


revoke all on function extensao.parear(text, text) from public;
revoke all on function extensao._processo_cadastrado(uuid, text) from public;
revoke all on function extensao.verificar_processo(text, text) from public;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on public.codigos_extensao from anon, authenticated;
        grant execute on function extensao.parear(text, text) to anon;
        grant execute on function extensao.verificar_processo(text, text) to anon;
    end if;
end
$$;

-- A Data API (PostgREST) só enxerga funções novas depois de recarregar o esquema.
notify pgrst, 'reload schema';
