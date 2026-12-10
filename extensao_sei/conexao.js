/*
 * A ligação da extensão com o escritório no gestorjus.
 *
 * O código de conexão é gerado no app (Configurações › Extensão do SEI) e traz o endereço do Supabase,
 * a chave pública e um token: "gj1." + base64url de {"u": url, "k": chave, "t": token}. É o mesmo
 * formato de gestorjus/regras/capturas_sei.py (montar_codigo / ler_codigo).
 *
 * A extensão chama só duas funções do banco, no esquema "extensao" da Data API do Supabase
 * (migracoes/0007_captura_do_sei.sql): verificar_conexao, ao conectar, e receber_andamentos, ao enviar.
 * Elas conferem o token antes de tudo e só guardam a captura na caixa de entrada do escritório; o app
 * importa de lá. A conexão fica em chrome.storage.local, só neste navegador.
 */

const PREFIXO_CODIGO = "gj1.";

// Mensagens fixas que as funções do banco levantam, e o que dizer à pessoa.
const ERROS = {
  conexao_invalida:
    "Esta conexão não vale mais (foi desfeita no gestorjus ou o código está errado). Gere um código novo em Configurações › Extensão do SEI.",
  captura_invalida: "Esta página tem andamentos demais para enviar de uma vez. Use Copiar e cole no gestorjus.",
  muitos_envios: "Muitos envios seguidos. Espere um minuto e tente de novo.",
  caixa_cheia:
    "Há muitos andamentos esperando no gestorjus. Abra o app para importá-los (ou descarte os de processos não cadastrados) e tente de novo.",
  sem_rede: "Sem conexão com o gestorjus. Confira a internet e tente de novo.",
  indisponivel: "O gestorjus não está aceitando envios agora. Use Copiar e cole no app, e avise o administrador.",
};

class ErroGestorjus extends Error {
  constructor(codigo) {
    super(ERROS[codigo] || ERROS.indisponivel);
    this.codigo = codigo;
  }
}

function lerCodigo(codigo) {
  const limpo = (codigo || "").replace(/\s+/g, "");
  if (!limpo.startsWith(PREFIXO_CODIGO)) return null;
  try {
    const corpo = limpo.slice(PREFIXO_CODIGO.length).replace(/-/g, "+").replace(/_/g, "/");
    const bytes = Uint8Array.from(atob(corpo + "=".repeat((4 - (corpo.length % 4)) % 4)), (c) => c.charCodeAt(0));
    const dados = JSON.parse(new TextDecoder().decode(bytes));
    if (!dados || ![dados.u, dados.k, dados.t].every((v) => typeof v === "string" && v)) return null;
    if (!/^https:\/\//.test(dados.u) && !/^http:\/\/(localhost|127\.0\.0\.1)[:/]/.test(dados.u)) return null;
    return { url: dados.u.replace(/\/+$/, ""), chave: dados.k, token: dados.t };
  } catch {
    return null;
  }
}

async function chamarGestorjus(conexao, funcao, corpo = {}) {
  let resposta;
  try {
    resposta = await fetch(`${conexao.url}/rest/v1/rpc/${funcao}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Content-Profile": "extensao", // o esquema das funções na Data API
        apikey: conexao.chave,
      },
      body: JSON.stringify({ token: conexao.token, ...corpo }),
    });
  } catch {
    throw new ErroGestorjus("sem_rede");
  }
  const dados = await resposta.json().catch(() => null);
  if (!resposta.ok) {
    const mensagem = (dados && dados.message) || "";
    throw new ErroGestorjus(Object.keys(ERROS).find((codigo) => mensagem === codigo) || "indisponivel");
  }
  return dados || {};
}

async function conexaoSalva() {
  const { conexao } = await chrome.storage.local.get("conexao");
  return conexao || null;
}

async function conectar(codigo) {
  const conexao = lerCodigo(codigo);
  if (!conexao) throw new ErroGestorjus("conexao_invalida");
  const { escritorio } = await chamarGestorjus(conexao, "verificar_conexao");
  const salva = { ...conexao, escritorio: escritorio || "" };
  await chrome.storage.local.set({ conexao: salva });
  return salva;
}

async function desconectar() {
  await chrome.storage.local.remove("conexao");
}

function enviarAndamentos(conexao, dados) {
  return chamarGestorjus(conexao, "receber_andamentos", {
    processo: dados.processo || "",
    orgao: dados.orgao || "",
    texto: formatarParaColar(dados),
    total: dados.andamentos.length,
  });
}

if (typeof module !== "undefined") module.exports = { lerCodigo };
