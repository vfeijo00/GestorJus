/*
 * A ligação da extensão com o escritório no gestorjus.
 *
 * Para conectar, a pessoa digita o código curto que o app mostra (Configurações › Extensão do SEI), como
 * K7MQ-3XPD. A extensão gera aqui um token aleatório e chama extensao.parear(codigo, token): o banco confere
 * o código (vale 60 segundos, uma vez) e cria a conexão guardando só o sha256 do token. O endereço do
 * Supabase e a chave pública vêm de config.js.
 *
 * Depois, a extensão chama verificar_processo, ao abrir (para saber se o processo está cadastrado no
 * painel), receber_andamentos, ao enviar, cadastrar_processo, no cadastro rápido (migração 0010), e desconectar, quando a pessoa desconecta por aqui. Todas no esquema "extensao" da Data API do Supabase
 * (migrações 0007 e 0008); conferem o token antes de tudo. A conexão fica em chrome.storage.local, só
 * neste navegador.
 */

// Mensagens fixas que as funções do banco levantam, e o que dizer à pessoa.
const ERROS = {
  codigo_invalido:
    "Código errado ou vencido. Ele vale por 60 segundos e uma vez só: gere outro no gestorjus, em Configurações › Extensão do SEI.",
  conexao_invalida:
    "Esta conexão não vale mais (foi desfeita no gestorjus). Gere um código novo em Configurações › Extensão do SEI.",
  cadastro_invalido: "Confira os dados do cadastro: o órgão é obrigatório e cada campo tem até 300 letras.",
  captura_invalida: "Esta página tem andamentos demais para enviar de uma vez. Use Copiar e cole no gestorjus.",
  muitos_envios: "Muitos envios seguidos. Espere um minuto e tente de novo.",
  caixa_cheia:
    "Há muitos andamentos esperando no gestorjus. Abra o app para importá-los (ou descarte os de processos não cadastrados) e tente de novo.",
  sem_rede: "A conexão com o gestorjus falhou. Confira a internet e tente de novo.",
  demora: "A conexão com o gestorjus falhou: ele demorou para responder. Tente de novo em instantes.",
  indisponivel: "A conexão com o gestorjus falhou: ele não está respondendo agora. Tente de novo em instantes; se continuar, use Copiar e avise o administrador.",
};

const TAMANHO_CODIGO = 8;

class ErroGestorjus extends Error {
  constructor(codigo) {
    super(ERROS[codigo] || ERROS.indisponivel);
    this.codigo = codigo;
  }
}

// Como o banco compara (extensao.parear e capturas_sei.normalizar_codigo): só letras e números, em maiúsculas.
function normalizarCodigo(codigo) {
  return (codigo || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
}

function gerarToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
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
  const limpo = normalizarCodigo(codigo);
  if (limpo.length !== TAMANHO_CODIGO) throw new ErroGestorjus("codigo_invalido");
  const conexao = { url: GESTORJUS.url.replace(/\/+$/, ""), chave: GESTORJUS.chave, token: gerarToken() };
  const { escritorio } = await chamarGestorjus(conexao, "parear", { codigo: limpo });
  const salva = { ...conexao, escritorio: escritorio || "" };
  await chrome.storage.local.set({ conexao: salva });
  return salva;
}

// Apaga a conexão deste navegador. Com `revogar` (a conexão salva), desfaz também no gestorjus
// (extensao.desconectar, migração 0009), para ela sair da lista em Configurações › Extensão do SEI.
// Devolve false se não deu para avisar o gestorjus: aí a conexão continua lá até alguém desconectar no app.
async function desconectar(revogar = null) {
  let avisado = true;
  if (revogar) {
    let relogio;
    const limite = new Promise((_, recusar) => {
      relogio = setTimeout(() => recusar(new ErroGestorjus("demora")), 6000);
    });
    try {
      await Promise.race([chamarGestorjus(revogar, "desconectar"), limite]);
    } catch {
      avisado = false;
    } finally {
      clearTimeout(relogio);
    }
  }
  await chrome.storage.local.remove("conexao");
  return avisado;
}

// { cadastrado: true | false | null }: null quando o número não tem dígitos.
function verificarProcesso(conexao, processo) {
  return chamarGestorjus(conexao, "verificar_processo", { processo: processo || "" });
}

// O processo já está no painel. Com o link da página, vai por cadastrar_processo, que é a função que aceita o
// link: o app importa os andamentos e só guarda o link se o processo ainda não tiver um.
function enviarAndamentos(conexao, dados, sugestao) {
  const { orgao, forma_acesso, link } = sugestao || {};
  if (orgao && orgao.length <= 300 && link && link.length <= 2000) {
    return cadastrarProcesso(conexao, dados, { orgao, forma_acesso, link });
  }
  return chamarGestorjus(conexao, "receber_andamentos", {
    processo: dados.processo || "",
    orgao: dados.orgao || "",
    texto: formatarParaColar(dados),
    total: dados.andamentos.length,
  });
}

// O cadastro rápido (migração 0010): os andamentos e os dados do processo, de uma vez. O app cria o processo
// ao conferir a caixa de entrada; se ele já estiver no painel, só importa os andamentos.
function cadastrarProcesso(conexao, dados, cadastro) {
  return chamarGestorjus(conexao, "cadastrar_processo", {
    processo: dados.processo || "",
    orgao: cadastro.orgao || dados.orgao || "",
    texto: formatarParaColar(dados),
    total: dados.andamentos.length,
    cadastro,
  });
}

if (typeof module !== "undefined") module.exports = { normalizarCodigo, gerarToken };
