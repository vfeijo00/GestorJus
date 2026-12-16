-- 0011 · A caixa de entrada passa a servir a qualquer sistema, e não só ao SEI.
--
-- Hoje só a extensão do SEI grava em capturas_sei. Uma consulta automática (API) vai gravar na mesma caixa,
-- vários processos de uma vez, e o app importa tudo pelo mesmo caminho (gestorjus/regras/caixa_entrada.py).
-- O nome da tabela continua o mesmo: as funções da extensão (0007 a 0010) gravam nela, e os valores padrão
-- das colunas novas são os delas, então a extensão instalada continua funcionando sem mudar nada.
--
--   sistema      de onde é o processo: SEI, e os que vierem (gestorjus/regras/conectores.py)
--   origem       quem mandou: a extensão ou uma consulta automática ("api")
--   lote         o que foi atualizado na mesma rodada; o app dá um aviso só por lote
--   movimentos   as movimentações já separadas ([{data, hora, unidade, descricao}]), no lugar do texto

alter table public.capturas_sei
    add column sistema text not null default 'SEI' check (length(sistema) between 1 and 40),
    add column origem text not null default 'extensao' check (origem in ('extensao', 'api')),
    add column lote uuid,
    add column movimentos jsonb check (movimentos is null or jsonb_typeof(movimentos) = 'array'),
    alter column texto drop not null,
    add constraint capturas_sei_conteudo check (texto is not null or movimentos is not null);

comment on table public.capturas_sei is
    'Caixa de entrada das movimentações de todos os sistemas (o nome é de quando era só o SEI).';
