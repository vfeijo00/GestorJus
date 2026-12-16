/*
 * O cadastro rápido: o que o popup sugere para um processo que ainda não está no painel do escritório.
 *
 * Tudo sai da página lida por lerSei (órgão, tipo, interessados e o endereço) e da lista de órgãos que o
 * escritório já cadastrou no gestorjus (verificar_processo). A pessoa confere e muda o que quiser antes de
 * enviar. Roda no popup e também no Node, nos testes (tests/test_extensao_cadastro.py).
 */

// O link do processo no SEI interno. O endereço da página leva um infra_hash, que só vale naquela sessão;
// com a ação e o número interno do processo (id_procedimento), o link serve depois, para quem tem login.
function linkInterno(endereco) {
  try {
    const url = new URL(endereco);
    const id = url.searchParams.get("id_procedimento");
    if (!/^\d+$/.test(id || "")) return endereco;
    return `${url.origin}${url.pathname}?acao=procedimento_trabalhar&id_procedimento=${id}`;
  } catch {
    return "";
  }
}

// Pesquisa pública e acesso externo têm endereço próprio no SEI; o resto é o SEI interno (com login).
// O interno vem primeiro: o endereço dele pode ter "pesquisa" no meio (acao_origem=protocolo_pesquisa_rapida).
function formaDeAcesso(endereco) {
  const url = (endereco || "").toLowerCase();
  if (!/^https?:\/\//.test(url)) return { forma_acesso: "Restrito", link: "" };
  if (/\/controlador\.php/.test(url)) return { forma_acesso: "Restrito", link: linkInterno(endereco) };
  if (/md_pesq_|pesquisa/.test(url)) return { forma_acesso: "Consulta pública", link: endereco };
  return { forma_acesso: "Restrito", link: endereco }; // acesso externo, ou um endereço que não conhecemos
}

// Para comparar nomes: sem acento, sem pontuação, em minúsculas.
function simplificar(texto) {
  return (texto || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, " ").trim().toLowerCase();
}

const PARTES_GENERICAS = new Set(["sei", "sip", "www", "gov", "br", "jus", "leg", "mp", "def", "app", "sistemas"]);

// O órgão, de preferência como o escritório já cadastrou: o da página, se estiver na lista; senão o órgão da
// lista que aparece no endereço (sei.unb.br → UnB, mesmo que a página diga "Universidade de Brasília");
// senão o da página como está; senão a sigla do endereço (sei.cade.gov.br → CADE).
function orgaoSugerido(orgaoDaPagina, endereco, orgaos) {
  const lista = (orgaos || []).filter((o) => typeof o === "string" && o.trim());
  const daPagina = simplificar(orgaoDaPagina);
  const igual = daPagina && lista.find((o) => simplificar(o) === daPagina);
  if (igual) return igual;
  let partes = [];
  try {
    partes = new URL(endereco).hostname.toLowerCase().split(".");
  } catch {
    partes = [];
  }
  const noEndereco = lista.find((o) => partes.includes(simplificar(o).replace(/ /g, "")));
  if (noEndereco) return noEndereco;
  if (daPagina) return orgaoDaPagina.trim();
  const sigla = partes.find((p) => p && !PARTES_GENERICAS.has(p) && !/^\d+$/.test(p));
  return sigla ? sigla.toUpperCase() : "";
}

// O formulário preenchido com o que dá para saber da página.
function sugestaoDeCadastro(dados, orgaos) {
  return {
    orgao: orgaoSugerido(dados.orgao, dados.endereco, orgaos),
    tipo: dados.tipo || "",
    interessado: dados.interessados || "",
    ...formaDeAcesso(dados.endereco),
  };
}

if (typeof module !== "undefined") module.exports = { formaDeAcesso, orgaoSugerido, sugestaoDeCadastro };
