/*
 * Ao abrir o popup: injeta ler_sei.js na aba ativa (permissão activeTab, só depois do clique) e lê o
 * processo. Se a extensão está conectada, pergunta ao gestorjus se o processo está cadastrado no painel e,
 * se não estiver, mostra o cadastro rápido: um formulário curto, já preenchido com o que a página diz
 * (cadastro.js), e o botão Cadastrar e enviar andamentos. O caminho principal é Enviar ao gestorjus (conexao.js), que manda os andamentos direto para
 * o app; Copiar continua como alternativa, para colar no campo "Importar" do processo.
 */

const conteudo = document.getElementById("conteudo");
const rodape = document.getElementById("rodape");

let conexao = null; // a conexão salva neste navegador, ou null
let dados = null; // o que foi lido da aba, ou null
let avisoDaAba = ""; // por que não há dados
let cadastrado = null; // o processo da aba está no painel do escritório? true, false ou null (não se sabe)
let pendente = false; // já há um cadastro rápido deste processo esperando o app
let orgaos = []; // os órgãos do SEI que o escritório cadastrou, para o campo Órgão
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
    pendente = resposta.pendente === true;
    if (Array.isArray(resposta.orgaos)) orgaos = resposta.orgaos.filter((o) => typeof o === "string");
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

function avisoPendente() {
  const caixa = elemento("div", "ok");
  caixa.append(
    elemento("strong", null, "Cadastro já enviado"),
    elemento("span", null, "O processo entra no painel assim que alguém estiver com o gestorjus aberto, em até 30 segundos."),
  );
  return caixa;
}

// --------------------------------------------------------------------------- cadastro rápido

function campo(rotulo, valor, opcoes = {}) {
  const caixa = elemento("label", "campo");
  const entrada = elemento(opcoes.select ? "select" : "input");
  if (opcoes.select) {
    for (const opcao of opcoes.select) entrada.append(elemento("option", null, opcao));
  } else {
    entrada.type = "text";
    entrada.maxLength = 300;
    entrada.autocomplete = "off";
    if (opcoes.lista) entrada.setAttribute("list", opcoes.lista);
    if (opcoes.dica) entrada.placeholder = opcoes.dica;
  }
  entrada.value = valor || "";
  caixa.append(elemento("span", null, rotulo), entrada);
  return { caixa, entrada };
}

// O formulário do processo que não está no painel. Devolve os elementos e uma função que lê o que a pessoa
// deixou em cada campo.
function formularioCadastro() {
  const sugestao = sugestaoDeCadastro(dados, orgaos);
  const listaOrgaos = elemento("datalist");
  listaOrgaos.id = "orgaos-do-escritorio";
  for (const orgao of orgaos) {
    const opcao = elemento("option");
    opcao.value = orgao;
    listaOrgaos.append(opcao);
  }
  const orgao = campo("Órgão", sugestao.orgao, { lista: listaOrgaos.id, dica: "Ex.: CADE" });
  const tipo = campo("Tipo de processo", sugestao.tipo, { dica: "Opcional" });
  const interessado = campo("Interessado", sugestao.interessado, { dica: "Opcional" });
  const forma = campo("Forma de acesso", sugestao.forma_acesso, { select: ["Consulta pública", "Restrito"] });
  const nota = elemento("p", "nota");
  const atualizarNota = () => {
    nota.textContent = sugestao.link
      ? "O endereço desta página fica guardado como link de acesso."
      : forma.entrada.value === "Restrito"
        ? "Sem link de acesso: cadastre o link depois, no gestorjus, em Links e E-mails."
        : "";
  };
  forma.entrada.addEventListener("change", atualizarNota);
  atualizarNota();

  const cliente = campo("Cliente", "", { dica: "Opcional" });
  const parte = campo("Parte contrária", "", { dica: "Opcional" });
  const responsavel = campo("Responsável", "", { dica: "Opcional" });
  const mais = elemento("details", "mais");
  mais.append(elemento("summary", null, "Cliente, parte contrária e responsável"), cliente.caixa, parte.caixa, responsavel.caixa);

  const titulo = elemento("div", "novo");
  titulo.append(
    elemento("strong", null, "Processo novo no seu painel"),
    elemento("span", null, "Confira os dados e cadastre daqui mesmo: os andamentos vão junto."),
  );
  const elementos = [titulo, listaOrgaos, orgao.caixa, tipo.caixa, interessado.caixa, forma.caixa, nota, mais];
  const ler = () => ({
    orgao: orgao.entrada.value.trim(),
    tipo: tipo.entrada.value.trim(),
    interessado: interessado.entrada.value.trim(),
    forma_acesso: forma.entrada.value,
    link: sugestao.link || "",
    cliente: cliente.entrada.value.trim(),
    parte_contraria: parte.entrada.value.trim(),
    responsavel: responsavel.entrada.value.trim(),
  });
  const travar = () => {
    for (const el of [orgao, tipo, interessado, forma, cliente, parte, responsavel]) el.entrada.disabled = true;
  };
  return { elementos, ler, travar, foco: orgao.entrada };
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
  let formulario = null; // o cadastro rápido, quando o processo não está no painel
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
  } else if (cadastrado === false && pendente) {
    principal = botao("Conferir de novo", async () => {
      principal.disabled = true;
      principal.textContent = "Conferindo…";
      await conferirCadastro();
      mostrar();
    });
  } else if (cadastrado === false) {
    formulario = formularioCadastro();
    const rotulo = "Cadastrar e enviar andamentos";
    principal = botao(rotulo, async () => {
      const cadastro = formulario.ler();
      if (!cadastro.orgao) {
        mensagem.className = "aviso erro";
        mensagem.textContent = "Informe o órgão.";
        formulario.foco.focus();
        return;
      }
      principal.disabled = true;
      principal.textContent = "Cadastrando…";
      try {
        const resposta = await cadastrarProcesso(conexao, dados, cadastro);
        formulario.travar();
        principal.textContent = "Cadastrado";
        mensagem.className = "ok";
        mensagem.textContent =
          resposta.cadastrado === true
            ? "O processo já estava no painel: os andamentos entram nele em até 30 segundos."
            : `Pronto. O processo entra no painel em até 30 segundos, com os ${dados.andamentos.length} andamentos. Se ninguém estiver com o gestorjus aberto, entra quando alguém abrir.`;
      } catch (e) {
        if (e.codigo === "conexao_invalida") {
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

  // Os avisos ficam no alto, antes do último andamento; o cadastro rápido, logo depois dele.
  const naoCadastrado = Boolean(conexao && dados.processo && !falhaConexao && cadastrado === false);
  const alerta = elemento("div");
  if (conexao && falhaConexao) alerta.append(avisoFalhaConexao());
  else if (naoCadastrado && pendente) alerta.append(avisoPendente());

  conteudo.replaceChildren(
    elemento("p", "processo", dados.processo || "Processo do SEI"),
    elemento("p", "orgao", dados.orgao || ""),
    alerta,
    quadro,
    ...(formulario ? formulario.elementos : []),
    principal,
    ...(naoCadastrado ? [] : [copiar]), // copiar também não serve: não há onde colar
    mensagem,
  );
  mostrarRodape();
  (formulario && !formulario.foco.value ? formulario.foco : principal).focus();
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
