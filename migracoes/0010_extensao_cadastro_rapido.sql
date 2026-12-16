-- 0010 · Extensão do SEI: cadastro rápido de um processo que ainda não está no painel.
--
-- Antes, a extensão só avisava que o processo não estava cadastrado e mandava a pessoa para o app. Agora o
-- popup traz um formulário curto (órgão, tipo, forma de acesso, interessado e, opcionais, cliente, parte
-- contrária e responsável) e um botão "Cadastrar e enviar andamentos".
--
-- A extensão não grava na lista de processos (estado_app, chave sei_processes): uma sessão aberta do app
-- gravaria a lista dela por cima. O cadastro vai para a mesma caixa de entrada dos andamentos
-- (capturas_sei), com os dados na coluna nova "cadastro". O app, ao conferir a caixa, cria o processo e
-- importa os andamentos (capturas_sei.processo_da_captura); cada sessão aberta faz o mesmo, com o mesmo id,
-- e todas chegam à mesma lista.
--
-- verificar_processo passa a dizer também se já há um cadastro esperando ("pendente") e quais são os órgãos
-- do escritório ("orgaos"), para o campo Órgão do popup.

alter table public.capturas_sei
    add column cadastro jsonb check (cadastro is null or jsonb_typeof(cadastro) = 'object');


-- Os dados do formulário, só com as chaves conhecidas, cada uma texto curto. Erro se vier outra coisa.
create function extensao._cadastro_limpo(cadastro jsonb)
returns jsonb
language plpgsql
immutable
set search_path = ''
as $$
declare
    chaves constant text[] := array['orgao', 'tipo', 'forma_acesso', 'link', 'interessado', 'responsavel',
                                    'cliente', 'parte_contraria'];
    limpo jsonb := '{}'::jsonb;
    chave text;
    valor jsonb;
begin
    if _cadastro_limpo.cadastro is null or jsonb_typeof(_cadastro_limpo.cadastro) <> 'object'
       or length(_cadastro_limpo.cadastro::text) > 6000 then
        raise exception 'cadastro_invalido';
    end if;
    for chave, valor in select * from jsonb_each(_cadastro_limpo.cadastro) loop
        if not chave = any(chaves) or jsonb_typeof(valor) <> 'string'
           or length(valor #>> '{}') > (case when chave = 'link' then 2000 else 300 end) then
            raise exception 'cadastro_invalido';
        end if;
        if trim(valor #>> '{}') <> '' then
            limpo := limpo || jsonb_build_object(chave, trim(valor #>> '{}'));
        end if;
    end loop;
    if coalesce(limpo ->> 'orgao', '') = '' then
        raise exception 'cadastro_invalido';  -- o órgão é o único campo obrigatório
    end if;
    return limpo;
end
$$;


-- Há um cadastro deste número esperando o app?
create function extensao._cadastro_pendente(escritorio_id uuid, numero text)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select exists (
        select 1 from public.capturas_sei c
         where c.escritorio_id = _cadastro_pendente.escritorio_id
           and c.cadastro is not null and c.importada_em is null
           and regexp_replace(c.processo, '\D', '', 'g') = regexp_replace(coalesce(_cadastro_pendente.numero, ''), '\D', '', 'g')
           and regexp_replace(coalesce(_cadastro_pendente.numero, ''), '\D', '', 'g') <> '')
$$;


-- Os órgãos do SEI cadastrados pelo escritório (estado_app, chave sei_orgaos), em ordem alfabética.
create function extensao._orgaos(escritorio_id uuid)
returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
    select coalesce(jsonb_agg(o order by lower(o #>> '{}')), '[]'::jsonb)
      from public.estado_app e
     cross join lateral jsonb_array_elements(
               case when jsonb_typeof(e.dados) = 'array' then e.dados else '[]'::jsonb end) o
     where e.escritorio_id = _orgaos.escritorio_id
       and e.dono = 'escritorio'
       and e.chave = 'sei_orgaos'
       and jsonb_typeof(o) = 'string'
$$;


-- Igual à 0008, mais "pendente" e "orgaos" na resposta.
create or replace function extensao.verificar_processo(token text, processo text)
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
        'cadastrado', extensao._processo_cadastrado(conexao.escritorio_id, verificar_processo.processo),
        'pendente', extensao._cadastro_pendente(conexao.escritorio_id, verificar_processo.processo),
        'orgaos', extensao._orgaos(conexao.escritorio_id)
    );
end
$$;


-- Guarda uma captura (com ou sem cadastro) na caixa de entrada, com as conferências de sempre.
create function extensao._guardar_captura(conexao public.conexoes_extensao, processo text, orgao text, texto text,
                                          total integer, cadastro jsonb)
returns void
language plpgsql
volatile
security definer
set search_path = ''
as $$
begin
    if _guardar_captura.texto is null or length(_guardar_captura.texto) = 0
       or length(_guardar_captura.texto) > 1000000
       or length(coalesce(_guardar_captura.processo, '')) > 120
       or length(coalesce(_guardar_captura.orgao, '')) > 300 then
        raise exception 'captura_invalida';
    end if;
    -- Um clique por vez: mais de 20 envios por minuto do mesmo código é engano ou abuso.
    if (select count(*) from public.capturas_sei c
         where c.conexao_id = (_guardar_captura.conexao).id and c.recebida_em > now() - interval '1 minute') >= 20 then
        raise exception 'muitos_envios';
    end if;
    if (select count(*) from public.capturas_sei c
         where c.escritorio_id = (_guardar_captura.conexao).escritorio_id and c.importada_em is null) >= 500 then
        raise exception 'caixa_cheia';
    end if;

    insert into public.capturas_sei (escritorio_id, conexao_id, processo, orgao, texto, total, cadastro)
    values ((_guardar_captura.conexao).escritorio_id, (_guardar_captura.conexao).id,
            coalesce(trim(_guardar_captura.processo), ''), coalesce(trim(_guardar_captura.orgao), ''),
            _guardar_captura.texto, greatest(coalesce(_guardar_captura.total, 0), 0), _guardar_captura.cadastro);
    update public.conexoes_extensao c set usado_em = now() where c.id = (_guardar_captura.conexao).id;
end
$$;


-- Igual à 0008, pela função comum.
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
    perform extensao._guardar_captura(conexao, receber_andamentos.processo, receber_andamentos.orgao,
                                      receber_andamentos.texto, receber_andamentos.total, null);
    return jsonb_build_object(
        'escritorio', (select e.nome from public.escritorios e where e.id = conexao.escritorio_id),
        'cadastrado', extensao._processo_cadastrado(conexao.escritorio_id, receber_andamentos.processo)
    );
end
$$;


-- O cadastro rápido: os andamentos e os dados do processo, de uma vez. Se o processo já estiver no painel,
-- o app só importa os andamentos (os dados do formulário ficam de fora).
create function extensao.cadastrar_processo(token text, processo text, orgao text, texto text, total integer,
                                            cadastro jsonb)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
    conexao public.conexoes_extensao := extensao._conexao(token);
begin
    if regexp_replace(coalesce(cadastrar_processo.processo, ''), '\D', '', 'g') = '' then
        raise exception 'captura_invalida';
    end if;
    perform extensao._guardar_captura(conexao, cadastrar_processo.processo, cadastrar_processo.orgao,
                                      cadastrar_processo.texto, cadastrar_processo.total,
                                      extensao._cadastro_limpo(cadastrar_processo.cadastro));
    return jsonb_build_object(
        'escritorio', (select e.nome from public.escritorios e where e.id = conexao.escritorio_id),
        'cadastrado', extensao._processo_cadastrado(conexao.escritorio_id, cadastrar_processo.processo)
    );
end
$$;


revoke all on function extensao._cadastro_limpo(jsonb) from public;
revoke all on function extensao._cadastro_pendente(uuid, text) from public;
revoke all on function extensao._orgaos(uuid) from public;
revoke all on function extensao._guardar_captura(public.conexoes_extensao, text, text, text, integer, jsonb) from public;
revoke all on function extensao.cadastrar_processo(text, text, text, text, integer, jsonb) from public;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        grant execute on function extensao.cadastrar_processo(text, text, text, text, integer, jsonb) to anon;
    end if;
end
$$;

notify pgrst, 'reload schema';
