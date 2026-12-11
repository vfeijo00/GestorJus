/*
 * Ao abrir o popup: injeta ler_sei.js na aba ativa (permissão activeTab, só depois do clique) e lê o
 * processo. Se a extensão está conectada, pergunta ao gestorjus se o processo está cadastrado no painel e,
 * se não estiver, avisa e não oferece o envio: primeiro cadastrar no app, depois enviar. O caminho principal é Enviar ao gestorjus (conexao.js), que manda os andamentos direto para
 * o app; Copiar continua como alternativa, para colar no campo "Importar" do processo.
 */

const conteudo = document.getElementById("conteudo");
const rodape = document.getElementById("rodape");

let conexao = null; // a conexão salva neste navegador, ou null
let dados = null; // o que foi lido da aba, ou null
let avisoDaAba = ""; // por que não há dados
let cadastrado = null; // o processo da aba está no painel do escritório? true, false ou null (não se sabe)
let avisoConexao = ""; // por que a conexão salva caiu, ao abrir
let falhaConexao = ""; // por que não deu para falar com o gestorjus ao abrir ("" quando deu)

function elemento(tag, classe, texto) {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (texto !== undefined) el.textContent = texto; // nunca innerHTML: o texto vem da página do SEI
  return el;
}

function botao(texto, aoClicar, classe) {
  const el = elemento("button", classe, texto);
  el.type = "button";
  el.addEventListener("click", aoClicar);
  return el;
}

async function lerAba(tabId) {
  // O SEI interno abre o processo dentro de iframes; o acesso externo, na própria página.
  const executar = async (allFrames) => {
    await chrome.scripting.executeScript({ target: { tabId, allFrames }, files: ["ler_sei.js"] });
    return chrome.scripting.executeScript({ target: { tabId, allFrames }, func: () => lerSei(document) });
  };
  let resultados;
  try {
    resultados = await executar(true);
  } catch {
    resultados = await executar(false);
  }
  return resultados
    .map((r) => r.result)
    .filter((lido) => lido && lido.andamentos.length)
    .sort((a, b) => b.andamentos.length - a.andamentos.length)[0];
}

// Pergunta ao gestorjus se o processo da aba está cadastrado no painel. Se a conversa falhar (sem rede,
// gestorjus fora do ar, mais de 8 s sem resposta), o popup diz que a conexão falhou e não oferece o envio,
// que falharia do mesmo jeito: oferece tentar de novo.
const MOTIVOS_FALHA = {
  sem_rede: "Confira a internet e tente de novo.",
  demora: "O gestorjus demorou para responder. Tente de novo em instantes.",
};

async function conferirCadastro() {
  cadastrado = null;
  falhaConexao = "";
  if (!conexao || !dados || !dados.processo) return;
  let relogio;
  const limite = new Promise((_, recusar) => {
    relogio = setTimeout(() => recusar(new ErroGestorjus("demora")), 8000);
  });
  try {
    const resposta = await Promise.race([verificarProcesso(conexao, dados.processo), limite]);
    if (typeof resposta.cadastrado === "boolean") cadastrado = resposta.cadastrado;
  } catch (e) {
    if (e.codigo === "conexao_invalida") {
      await desconectar();
      conexao = null;
      avisoConexao = e.message;
    } else {
      falhaConexao = MOTIVOS_FALHA[e.codigo] || "O gestorjus não respondeu. Tente de novo em instantes; se continuar, avise o administrador.";
    }
  } finally {
    clearTimeout(relogio);
  }
}

function avisoFalhaConexao() {
  const caixa = elemento("div", "alerta");
  caixa.append(elemento("strong", null, "A conexão com o gestorjus falhou"), elemento("span", null, falhaConexao));
  return caixa;
}

function avisoNaoCadastrado() {
  const caixa = elemento("div", "alerta");
  caixa.append(
    elemento("strong", null, "Processo não cadastrado no seu painel"),
    elemento(
      "span",
      null,
      "Cadastre-o no gestorjus, na página do SEI (botão +), e depois envie os andamentos por aqui.",
    ),
  );
  return caixa;
}

// --------------------------------------------------------------------------- rodapé

function mostrarRodape() {
  if (!conexao) {
    rodape.replaceChildren();
    return;
  }
  const sair = botao("Desconectar", async () => {
    sair.disabled = true;
    sair.textContent = "Desconectando…";
    const avisado = await desconectar(conexao);
    conexao = null;
    avisoConexao = avisado
      ? ""
      : "Desconectada neste navegador, mas a conexão com o gestorjus falhou: desconecte também no app, em Configurações › Extensão do SEI.";
    mostrar();
  }, "link");
  rodape.replaceChildren(elemento("span", null, `Conectado a ${conexao.escritorio || "seu escritório"}`), sair);
}

// --------------------------------------------------------------------------- telas

function mostrarConectar(erro = "") {
  const campo = elemento("input", "codigo");
  campo.type = "text";
  campo.placeholder = "K7MQ-3XPD";
  campo.maxLength = 12;
  campo.autocomplete = "off";
  campo.spellcheck = false;
  campo.setAttribute("aria-label", "Código de conexão");
  campo.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !confirmar.disabled) confirmar.click();
  });
  const mensagem = elemento("p", "aviso erro", erro);
  const confirmar = botao("Conectar", async () => {
    confirmar.disabled = true;
    confirmar.textContent = "Conferindo…";
    try {
      conexao = await conectar(campo.value);
      avisoConexao = "";
      await conferirCadastro();
      mostrar();
    } catch (e) {
      mensagem.textContent = e.message;
      confirmar.disabled = false;
      confirmar.textContent = "Conectar";
    }
  });
  conteudo.replaceChildren(
    elemento("p", "processo", "Conectar ao gestorjus"),
    elemento("p", "orgao", "No gestorjus, vá em Configurações › Extensão do SEI, clique em Gerar código de conexão e digite aqui o código. É só uma vez."),
    campo,
    mensagem,
    confirmar,
    botao("Voltar", mostrar, "secundario"),
  );
  rodape.replaceChildren();
  campo.focus();
}

function mostrarProcesso() {
  const ultimo = dados.andamentos[0];
  const quadro = elemento("div", "ultimo");
  quadro.append(
    elemento("small", null, `Último de ${dados.andamentos.length} andamentos`),
    elemento("div", null, `${ultimo.data} ${ultimo.hora} · ${ultimo.unidade}`),
    elemento("div", null, ultimo.descricao),
  );
  const mensagem = elemento("p", "aviso");

  let principal;
  if (!conexao) {
    principal = botao("Conectar ao gestorjus", () => mostrarConectar(avisoConexao));
    mensagem.className = avisoConexao ? "aviso erro" : "aviso";
    mensagem.textContent = avisoConexao || "Conecte uma vez e, daqui em diante, um clique manda os andamentos para o app.";
  } else if (!dados.processo) {
    principal = botao("Enviar ao gestorjus", () => {});
    principal.disabled = true;
    mensagem.textContent = "Não achei o número do processo nesta página. Use Copiar e cole no processo, no gestorjus.";
  } else if (falhaConexao) {
    // Sem envio: se a conferência não passou, o envio também não passaria.
    principal = botao("Tentar de novo", async () => {
      principal.disabled = true;
      principal.textContent = "Conectando…";
      await conferirCadastro();
      mostrar();
    });
  } else if (cadastrado === false) {
    // Sem envio: os andamentos só entram depois que o processo estiver no painel.
    principal = botao("Já cadastrei · conferir de novo", async () => {
      principal.disabled = true;
      principal.textContent = "Conferindo…";
      await conferirCadastro();
      mostrar();
    });
  } else {
    const rotulo = "Enviar ao gestorjus";
    principal = botao(rotulo, async () => {
      principal.disabled = true;
      principal.textContent = "Enviando…";
      try {
        const resposta = await enviarAndamentos(conexao, dados);
        principal.textContent = "Enviado";
        if (resposta.cadastrado === false) {
          // O processo saiu do painel entre a conferência e o envio: o envio já foi, e fica esperando o cadastro.
          mensagem.className = "aviso";
          mensagem.textContent =
            "Enviado, mas os andamentos estão esperando: cadastre o processo no gestorjus e eles entram sozinhos (ou descarte em Configurações › Extensão do SEI).";
        } else {
          mensagem.className = "ok";
          mensagem.textContent = "Pronto. Os andamentos aparecem no gestorjus em até 30 segundos.";
        }
      } catch (e) {
        if (e.codigo === "conexao_invalida") {
          // Desconectada no app: a conexão salva não serve mais; pede um código novo.
          await desconectar();
          conexao = null;
          mostrarConectar(e.message);
          return;
        }
        mensagem.className = "aviso erro";
        mensagem.textContent = e.message;
        principal.textContent = rotulo;
        principal.disabled = false;
      }
    });
  }

  const copiar = botao("Copiar para colar", async () => {
    await navigator.clipboard.writeText(formatarParaColar(dados));
    copiar.textContent = "Copiado";
    mensagem.className = "ok";
    mensagem.textContent = "Agora cole no processo, no gestorjus, em Colar andamentos do SEI.";
  }, "secundario");

  // O aviso de não cadastrado fica no alto, antes do último andamento.
  const naoCadastrado = Boolean(conexao && dados.processo && !falhaConexao && cadastrado === false);
  const alerta = elemento("div");
  if (conexao && falhaConexao) alerta.append(avisoFalhaConexao());
  else if (naoCadastrado) alerta.append(avisoNaoCadastrado());

  conteudo.replaceChildren(
    elemento("p", "processo", dados.processo || "Processo do SEI"),
    elemento("p", "orgao", dados.orgao || ""),
    alerta,
    quadro,
    principal,
    ...(naoCadastrado ? [] : [copiar]), // copiar também não serve: não há onde colar
    mensagem,
  );
  mostrarRodape();
  principal.focus();
}

function mostrarSemProcesso() {
  const partes = [elemento("p", "aviso", avisoDaAba)];
  if (!conexao) {
    if (avisoConexao) partes.push(elemento("p", "aviso erro", avisoConexao));
    partes.push(
      elemento("p", "orgao", "Para mandar os andamentos direto para o app, conecte a extensão ao seu escritório."),
      botao("Conectar ao gestorjus", () => mostrarConectar()),
    );
  }
  conteudo.replaceChildren(...partes);
  mostrarRodape();
}

function mostrar() {
  if (dados) mostrarProcesso();
  else mostrarSemProcesso();
}

(async () => {
  conexao = await conexaoSalva();
  const [aba] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    dados = aba && (await lerAba(aba.id));
    if (!dados) {
      avisoDaAba =
        "Não achei a Lista de Andamentos aqui. Abra o processo no SEI (pelo link de acesso externo ou pelo histórico do processo) e clique de novo no ícone.";
    }
  } catch {
    avisoDaAba = "Não consigo ler esta aba. Abra o processo no SEI e clique de novo no ícone.";
  }
  if (dados && conexao && dados.processo) {
    conteudo.replaceChildren(elemento("p", "aviso", "Conferindo o processo no gestorjus…"));
    await conferirCadastro();
  }
  mostrar();
})();
