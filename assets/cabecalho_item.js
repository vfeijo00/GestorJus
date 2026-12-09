// Título e descrição da página de um item monitorado. Quando o item abre, os dois aparecem como se
// estivessem sendo escritos na hora. Um clique em qualquer um deixa editar ali mesmo; clicar fora (ou
// Enter, no título) salva, e Esc desfaz. O Python recebe o texto pelo gatilho "salvo".

export default function (componente) {
  const { data, parentElement, setTriggerValue } = componente;
  const raiz = parentElement.querySelector('.cabeca');
  const campos = { titulo: raiz.querySelector('.titulo'), descricao: raiz.querySelector('.descricao') };
  const dica = raiz.querySelector('.dica');
  const reduzido = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // O Streamlit chama esta função de novo a cada execução da página; o estado fica guardado na raiz.
  const est = raiz._est || (raiz._est = { ref: null, editando: null, relogios: [] });
  est.data = data;
  est.avisar = setTriggerValue;
  campos.titulo.dataset.vazio = data.vazio_titulo;
  campos.descricao.dataset.vazio = data.vazio_descricao;

  const parar = () => {
    est.relogios.forEach(clearTimeout);
    est.relogios = [];
    Object.values(campos).forEach((el) => el.classList.remove('escrevendo'));
  };
  const preencher = () => {
    for (const [campo, el] of Object.entries(campos)) {
      if (est.editando !== campo) el.textContent = est.data[campo] || '';
    }
  };

  // Escreve o texto aos poucos. Textos longos andam mais de uma letra por vez: tudo cabe em ~1,2 s.
  function escrever(el, texto, intervalo, depois) {
    el.textContent = '';
    el.classList.add('escrevendo');
    const porVez = Math.max(1, Math.ceil(texto.length / (1200 / intervalo)));
    let i = 0;
    const tique = () => {
      i = Math.min(texto.length, i + porVez);
      el.textContent = texto.slice(0, i);
      if (i < texto.length) { est.relogios.push(setTimeout(tique, intervalo)); return; }
      el.classList.remove('escrevendo');
      if (depois) est.relogios.push(setTimeout(depois, 180));
    };
    est.relogios.push(setTimeout(tique, intervalo));
  }

  if (est.ref !== data.ref) {
    // Item aberto agora: anima. Nas execuções seguintes, só atualiza o texto (sem animar de novo).
    est.ref = data.ref;
    est.editando = null;
    parar();
    if (reduzido) {
      preencher();
    } else {
      escrever(campos.titulo, data.titulo || '', 28, () => escrever(campos.descricao, data.descricao || '', 14));
    }
  } else if (!est.relogios.length) {
    preencher();
  }
  dica.textContent = data.dica || '';

  function editar(campo) {
    const el = campos[campo];
    if (est.editando === campo) return;
    parar();
    preencher();
    est.editando = campo;
    el.classList.add('editando');
    try { el.contentEditable = 'plaintext-only'; } catch (erro) { el.contentEditable = 'true'; }
    if (el.contentEditable !== 'plaintext-only') el.contentEditable = 'true';
    el.focus();
    const intervalo = document.createRange();
    intervalo.selectNodeContents(el);
    intervalo.collapse(false);
    const selecao = getSelection();
    selecao.removeAllRanges();
    selecao.addRange(intervalo);
  }

  function concluir(campo, salvar) {
    const el = campos[campo];
    if (est.editando !== campo) return;
    est.editando = null;
    el.contentEditable = 'false';
    el.classList.remove('editando');
    const texto = el.innerText.replace(/ /g, ' ').trim();
    const antes = est.data[campo] || '';
    if (!salvar || texto === antes) { el.textContent = antes; return; }
    el.textContent = texto;
    est.avisar('salvo', { campo, texto });
  }

  for (const [campo, el] of Object.entries(campos)) {
    el.onclick = () => editar(campo);
    el.onblur = () => concluir(campo, true);
    el.onkeydown = (evento) => {
      if (evento.key === 'Escape') { evento.preventDefault(); concluir(campo, false); el.blur(); }
      if (campo === 'titulo' && evento.key === 'Enter') { evento.preventDefault(); el.blur(); }
    };
    el.onpaste = (evento) => {
      // Cola só o texto, sem formatação, também onde não há "plaintext-only".
      evento.preventDefault();
      document.execCommand('insertText', false, evento.clipboardData.getData('text/plain'));
    };
  }

  return () => parar();
}
