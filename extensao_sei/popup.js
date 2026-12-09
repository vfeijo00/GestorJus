/*
 * Ao abrir o popup: injeta ler_sei.js na aba ativa (permissão activeTab, só depois do clique),
 * lê o processo e oferece copiar os andamentos no formato que o campo "Importar" do gestorjus aceita.
 */

const conteudo = document.getElementById("conteudo");

function elemento(tag, classe, texto) {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (texto !== undefined) el.textContent = texto;  // nunca innerHTML: o texto vem da página do SEI
  return el;
}

function aviso(texto, erro = false) {
  conteudo.replaceChildren(elemento("p", erro ? "aviso erro" : "aviso", texto));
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
    .filter((dados) => dados && dados.andamentos.length)
    .sort((a, b) => b.andamentos.length - a.andamentos.length)[0];
}

function mostrar(dados) {
  const ultimo = dados.andamentos[0];
  const quadro = elemento("div", "ultimo");
  quadro.append(
    elemento("small", null, `Último de ${dados.andamentos.length} andamentos`),
    elemento("div", null, `${ultimo.data} ${ultimo.hora} · ${ultimo.unidade}`),
    elemento("div", null, ultimo.descricao),
  );
  const botao = elemento("button", null, "Copiar andamentos");
  botao.addEventListener("click", async () => {
    await navigator.clipboard.writeText(formatarParaColar(dados));
    botao.textContent = "Copiado";
    if (!conteudo.querySelector(".ok")) {
      conteudo.append(elemento("p", "ok", "No gestorjus, abra o processo, vá em Atualizar movimentações, cole e clique em Importar."));
    }
  });
  conteudo.replaceChildren(
    elemento("p", "processo", dados.processo || "Processo do SEI"),
    elemento("p", "orgao", dados.orgao || ""),
    quadro,
    botao,
  );
  botao.focus();
}

(async () => {
  const [aba] = await chrome.tabs.query({ active: true, currentWindow: true });
  let dados;
  try {
    dados = aba && (await lerAba(aba.id));
  } catch {
    aviso("Não consigo ler esta aba. Abra o processo no SEI e clique de novo no ícone.", true);
    return;
  }
  if (!dados) {
    aviso("Não achei a Lista de Andamentos aqui. Abra o processo no SEI (pelo link de acesso externo ou pelo histórico do processo) e tente de novo.");
    return;
  }
  mostrar(dados);
})();
