-- 0004 · Remove as senhas e chaves salvas na antiga tabela de credenciais (tela Autenticações).
--
-- A tabela saiu do app: ninguém mais vê nem edita esses dados, então não faz sentido guardá-los.
-- Ficavam cifrados em estado_app, na chave "auth_credenciais", uma linha por escritório.

delete from public.estado_app
 where chave = 'auth_credenciais';
