/*
 * Ao abrir o popup: injeta ler_sei.js na aba ativa (permissão activeTab, só depois do clique) e lê o
 * processo. O caminho principal é Enviar ao gestorjus (conexao.js), que manda os andamentos direto para
 * o app; Copiar continua como alternativa, para colar no campo "Importar" do processo.
 */

const conteudo = document.getElementById("conteudo");
const rodape = document.getElementById("rodape");

let conexao = null; // a conexão salva neste navegador, ou null
let dados = null; // o que foi lido da aba, ou null
let avisoDaAba = ""; // por que não há dados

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

// --------------------------------------------------------------------------- rodapé

function mostrarRodape() {
  if (!conexao) {
    rodape.replaceChildren();
    return;
  }
  const sair = botao("Desconectar", async () => {
    await desconectar();
    conexao = null;
    mostrar();
  }, "link");
  rodape.replaceChildren(elemento("span", null, `Conectado a ${conexao.escritorio || "seu escritório"}`), sair);
}

// --------------------------------------------------------------------------- telas

function mostrarConectar(erro = "") {
  const campo = elemento("textarea");
  campo.rows = 3;
  campo.placeholder = "gj1.…";
  campo.setAttribute("aria-label", "Código de conexão");
  const mensagem = elemento("p", "aviso erro", erro);
  const confirmar = botao("Conectar", async () => {
    confirmar.disabled = true;
    confirmar.textContent = "Conferindo…";
    try {
      conexao = await conectar(campo.value);
      mostrar();
    } catch (e) {
      mensagem.textContent = e.message;
      confirmar.disabled = false;
      confirmar.textContent = "Conectar";
    }
  });
  conteudo.replaceChildren(
    elemento("p", "processo", "Conectar ao gestorjus"),
    elemento("p", "orgao", "No gestorjus, vá em Configurações › Extensão do SEI, gere um código e cole aqui. É só uma vez."),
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
    principal = botao("Conectar ao gestorjus", () => mostrarConectar());
    mensagem.textContent = "Conecte uma vez e, daqui em diante, um clique manda os andamentos para o app.";
  } else if (!dados.processo) {
    principal = botao("Enviar ao gestorjus", () => {});
    principal.disabled = true;
    mensagem.textContent = "Não achei o número do processo nesta página. Use Copiar e cole no processo, no gestorjus.";
  } else {
    principal = botao("Enviar ao gestorjus", async () => {
      principal.disabled = true;
      principal.textContent = "Enviando…";
      try {
        await enviarAndamentos(conexao, dados);
        principal.textContent = "Enviado";
        mensagem.className = "ok";
        mensagem.textContent = "Pronto. Os andamentos aparecem no gestorjus em até 30 segundos.";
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
        principal.textContent = "Enviar ao gestorjus";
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

  conteudo.replaceChildren(
    elemento("p", "processo", dados.processo || "Processo do SEI"),
    elemento("p", "orgao", dados.orgao || ""),
    quadro,
    principal,
    copiar,
    mensagem,
  );
  mostrarRodape();
  principal.focus();
}

function mostrarSemProcesso() {
  const partes = [elemento("p", "aviso", avisoDaAba)];
  if (!conexao) {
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
  mostrar();
})();
