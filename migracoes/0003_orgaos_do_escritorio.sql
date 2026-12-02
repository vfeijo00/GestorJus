-- 0003 · Tribunais e órgãos onde o escritório tem processos (onboarding, etapa Rotina).
--
-- Texto livre: a lista do app (onboarding.ORGAOS_SUGERIDOS) só ajuda a buscar, e quem não acha
-- o seu escreve o nome. Opcional, como o resto do onboarding.

alter table public.escritorios
    add column orgaos text[] not null default '{}';
