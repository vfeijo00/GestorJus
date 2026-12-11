-- 0009 · Extensão do SEI: desconectar na extensão desfaz a conexão no servidor.
--
-- Antes, o botão Desconectar da extensão só apagava a conexão guardada no navegador; no banco ela
-- continuava ativa e aparecia em Configurações › Extensão do SEI como se ainda estivesse em uso.
-- extensao.desconectar(token) marca a conexão do token como revogada, como o botão Desconectar do app.
-- Não diz se o token existia (responde igual de todo jeito) e pode ser chamada de novo sem efeito.

create function extensao.desconectar(token text)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
begin
    if desconectar.token is not null and length(desconectar.token) between 20 and 200 then
        update public.conexoes_extensao c set revogado_em = now()
         where c.token_sha256 = encode(pg_catalog.sha256(convert_to(desconectar.token, 'UTF8')), 'hex')
           and c.revogado_em is null;
    end if;
    return '{}'::jsonb;
end
$$;

revoke all on function extensao.desconectar(text) from public;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        grant execute on function extensao.desconectar(text) to anon;
    end if;
end
$$;

notify pgrst, 'reload schema';
