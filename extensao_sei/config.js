/*
 * Para onde a extensão manda: o projeto do Supabase do gestorjus. Os dois valores são públicos (a chave
 * é a "publishable", a mesma que vai no navegador de quem usa o app); o que protege o envio é o token de
 * cada conexão, conferido pelas funções do esquema "extensao" (migrações 0007 e 0008).
 *
 * Devem ser os mesmos SUPABASE_URL e SUPABASE_PUBLISHABLE_KEY do .streamlit/secrets.toml do app que gera
 * os códigos: o código curto só existe no banco desse projeto. Para testar com outro projeto, troque aqui.
 */

const GESTORJUS = {
  url: "https://hpivjssyzykanpfmvvhc.supabase.co",
  chave: "sb_publishable_S0EWBof5gX5GuAaNs3FIHw_TNh2KlZm",
};
