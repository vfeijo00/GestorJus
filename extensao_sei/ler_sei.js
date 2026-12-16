/*
 * Lê um processo aberto no SEI: o cabeçalho (órgão, número, tipo) e a Lista de Andamentos.
 *
 * Roda dentro da página do SEI (o popup injeta este arquivo com chrome.scripting) e também no Node,
 * nos testes de formatarParaColar. Não guarda nem envia nada: só devolve o que está na tela.
 *
 * Estrutura confirmada em 07/12/2026:
 *   Acesso externo (SEI da UnB, processo_acesso_externo_consulta.php):
 *     table#tblSeiCabecalhoProcesso[summary="Autuação do Processo"]  linhas "Rótulo:" | valor, com "Órgão:"
 *   Pesquisa pública (SEI 5.0.6 do CADE, md_pesq_processo_exibir.php):
 *     table#tblCabecalho[summary="Cabeçalho de Processo"]            linha de título "Autuação", sem "Órgão:"
 *   Nos dois: table#tblHistorico[summary="Histórico de Andamentos"]  Data/Hora | Unidade | Descrição,
 *     a lista inteira numa página só (176 andamentos no processo do CADE).
 */

function lerSei(doc) {
  const limpar = (texto) => (texto || "").replace(/\s+/g, " ").trim();
  const tabelas = [...doc.querySelectorAll("table")];
  const porTitulo = (padrao) =>
    tabelas.find((t) => padrao.test(`${t.getAttribute("summary") || ""} ${t.caption ? t.caption.textContent : ""}`));

  const historico = doc.getElementById("tblHistorico") || porTitulo(/andamentos/i);
  if (!historico) return null;

  // Cada coluna é achada pelo título, para não depender da posição: uma versão com uma coluna a mais
  // (o SEI interno pode mostrar "Usuário") não troca a descrição por outra coisa. Sem título, vale a ordem padrão.
  const linhaTitulos = [...historico.rows].find((linha) => linha.cells.length && linha.cells[0].tagName === "TH");
  const titulos = linhaTitulos ? [...linhaTitulos.cells].map((c) => limpar(c.textContent).toLowerCase()) : [];
  const coluna = (padrao, padrao_posicao) => {
    const posicao = titulos.findIndex((titulo) => padrao.test(titulo));
    return posicao >= 0 ? posicao : padrao_posicao;
  };
  const [cData, cUnidade, cDescricao] = [coluna(/^data/, 0), coluna(/^unidade/, 1), coluna(/^descri/, 2)];

  const andamentos = [];
  for (const linha of historico.rows) {
    const celulas = linha.cells;
    if (celulas.length <= Math.max(cData, cUnidade, cDescricao) || celulas[0].tagName === "TH") continue;
    const quando = limpar(celulas[cData].textContent).match(/^(\d{2}\/\d{2}\/\d{4}) (\d{2}:\d{2})/);
    if (!quando) continue;
    const sigla = celulas[cUnidade].querySelector("a[title]");
    andamentos.push({
      data: quando[1],
      hora: quando[2],
      unidade: limpar(celulas[cUnidade].textContent),
      unidadeNome: sigla ? limpar(sigla.getAttribute("title")) : "",
      descricao: limpar(celulas[cDescricao].textContent),
    });
  }

  const cabecalho = {};
  let interessados = "";
  const autuacao =
    doc.getElementById("tblSeiCabecalhoProcesso") || doc.getElementById("tblCabecalho") || porTitulo(/autua|cabe[çc]alho/i);
  if (autuacao) {
    for (const linha of autuacao.rows) {
      if (linha.cells.length < 2) continue;
      const rotulo = limpar(linha.cells[0].textContent).replace(/:$/, "");
      cabecalho[rotulo] = limpar(linha.cells[1].textContent);
      if (/^interessad/i.test(rotulo)) {
        // Um por linha (separados por <br>): vira "Fulana; Beltrano".
        interessados = [...linha.cells[1].childNodes].map((n) => limpar(n.textContent)).filter(Boolean).join("; ");
      }
    }
  }

  return {
    orgao: cabecalho["Órgão"] || "",
    processo: cabecalho["Processo"] || "",
    tipo: cabecalho["Tipo"] || "",
    interessados,
    endereco: doc.location ? doc.location.href : "", // a página do processo (no SEI interno, a do iframe)
    andamentos,
  };
}

/*
 * O texto que vai para a área de transferência. É o mesmo formato da tabela copiada à mão
 * (colunas separadas por tabulação), que andamentos_sei.ler_andamentos já lê: as linhas que não
 * começam com data e hora, como as duas do cabeçalho, ficam de fora da importação.
 */
function formatarParaColar(dados) {
  const titulo = [`Lista de Andamentos (${dados.andamentos.length} registros)`];
  if (dados.processo) titulo.push(`Processo ${dados.processo}`);
  if (dados.orgao) titulo.push(dados.orgao);
  const linhas = dados.andamentos.map((a) => `${a.data} ${a.hora}\t${a.unidade}\t${a.descricao}`);
  return [titulo.join(" – "), "Data/Hora\tUnidade\tDescrição", ...linhas].join("\n") + "\n";
}

if (typeof module !== "undefined") module.exports = { lerSei, formatarParaColar };
