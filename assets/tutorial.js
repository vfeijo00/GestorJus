// Player dos tutoriais animados da aba Ajuda. As cenas vêm prontas de tutoriais.py.
// Cada passo tem dois momentos: 2k (o cursor vai até o alvo) e 2k+1 (depois do clique).

const CURSOR = '<g class="cursor"><circle class="onda" r="14"/><path d="M0 0l0 17 4.5-4 3 7 3-1.3-3-6.8 6-.4z"/></g>';

export default function (componente) {
  const { data, parentElement, setTriggerValue } = componente;
  const raiz = parentElement.querySelector('.tut');
  const reduzido = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // O Streamlit chama esta função de novo a cada execução: o player continua de onde estava.
  const est = raiz._est || (raiz._est = { tut: 0, tarefa: 0, passo: 0, tocando: !reduzido, fim: false, relogios: [] });
  const parar = () => { est.relogios.forEach(clearTimeout); est.relogios = []; };
  const depois = (seg, f) => est.relogios.push(setTimeout(f, seg * 1000));
  const q = (s) => raiz.querySelector(s);
  const todos = (s) => [...raiz.querySelectorAll(s)];
  const tarefas = () => data[est.tut].tarefas;
  const tarefa = () => tarefas()[est.tarefa];

  function momento(m) {
    todos('.palco .g').forEach((g) => g.classList.toggle('on', +g.dataset.de <= m && m <= +g.dataset.ate));
  }

  function controles() {
    const ultimo = est.passo === tarefa().passos.length - 1;
    q('.tocar').textContent = est.fim ? 'Repetir' : est.tocando ? 'Pausar' : 'Continuar';
    q('.voltar').disabled = est.passo === 0;
    q('.avancar').disabled = ultimo;
    const proxima = q('.proxima');
    if (proxima) proxima.classList.toggle('cheio', est.fim);
  }

  function mostrar(passo) {
    parar();
    est.passo = passo;
    est.fim = false;
    const p = tarefa().passos[passo];
    const duracao = p.espera + 2.4 + p.texto.length * 0.018;
    todos('.passos li').forEach((li, i) => {
      li.className = i < passo ? 'feito' : i === passo ? 'atual' : '';
      const botao = li.firstElementChild;
      if (i === passo) botao.setAttribute('aria-current', 'step'); else botao.removeAttribute('aria-current');
    });
    const barra = q('.passos li.atual .tempo');
    barra.style.animation = 'none';
    barra.getBoundingClientRect(); // recomeça a animação
    barra.style.animation = est.tocando ? `tempo ${duracao}s linear forwards` : 'none';

    const cursor = q('.cursor');
    cursor.classList.remove('clique');
    cursor.style.transitionDelay = Math.max(0, p.espera - 1.2) + 's';
    cursor.style.transform = `translate(${p.x}px, ${p.y}px)`;
    controles();

    if (reduzido) { momento(2 * passo + 1); return; }
    momento(2 * passo);
    depois(p.espera, () => { cursor.classList.add('clique'); momento(2 * passo + 1); });
    if (!est.tocando) return;
    depois(duracao, () => {
      if (passo < tarefa().passos.length - 1) { mostrar(passo + 1); return; }
      est.fim = true;
      est.tocando = false;
      controles();
    });
  }

  function abrirTarefa(i) {
    parar();
    est.tarefa = i;
    const t = tarefa();
    const proxima = tarefas()[i + 1];
    todos('.tarefas button').forEach((b, n) => b.setAttribute('aria-pressed', n === i));
    q('.palco').innerHTML = `<svg viewBox="0 0 640 384" aria-hidden="true">${t.svg}${CURSOR}</svg>`;
    q('.roteiro').innerHTML = `
      <p class="conta">Tarefa ${i + 1} de ${tarefas().length}</p>
      <h3>${t.titulo}</h3>
      <ol class="passos">${t.passos.map((p, n) => `<li><button data-passo="${n}"><i>${n + 1}</i>
        <span>${p.texto}</span><em class="tempo"></em></button></li>`).join('')}</ol>
      <div class="acoes">
        ${proxima ? `<button class="bt proxima">Próxima tarefa ›</button>` : ''}
        <button class="bt ir">Ir para ${t.destino}</button>
      </div>`;
    todos('[data-passo]').forEach((b) => { b.onclick = () => mostrar(+b.dataset.passo); });
    if (proxima) q('.proxima').onclick = () => escolher(() => abrirTarefa(i + 1));
    q('.ir').onclick = () => est.avisar('ir', t.destino);
    q('.palco svg').getBoundingClientRect(); // o estado inicial precisa valer antes da 1ª transição
    mostrar(0);
  }

  // Escolha da pessoa: toca desde o começo e traz a cena para a tela.
  function escolher(abrir) {
    est.tocando = !reduzido;
    abrir();
    q('.cena').scrollIntoView({ block: 'nearest', behavior: reduzido ? 'auto' : 'smooth' });
  }

  function abrirTutorial(i) {
    est.tut = i;
    todos('.cartoes button').forEach((b, n) => b.setAttribute('aria-pressed', n === i));
    q('.tarefas').innerHTML = tarefas().map((t, n) => `<button data-tarefa="${n}"><i>${n + 1}</i>${t.titulo}</button>`).join('');
    todos('[data-tarefa]').forEach((b) => { b.onclick = () => escolher(() => abrirTarefa(+b.dataset.tarefa)); });
    abrirTarefa(0);
  }

  est.avisar = setTriggerValue;
  if (!raiz.firstChild) {
    raiz.innerHTML = `
      <div class="cartoes">${data.map((t, i) => `<button data-tut="${i}" ${t.tarefas.length ? '' : 'disabled'}>
        <small>${t.grupo || '&nbsp;'}</small>
        <svg viewBox="0 0 120 76" aria-hidden="true">${t.icone}</svg>
        <strong>${t.nome}</strong><span>${t.tarefas.length ? t.texto : 'Em breve'}</span></button>`).join('')}</div>
      <div class="tarefas"></div>
      <div class="cena">
        <div><div class="palco"></div>
          <div class="controles"><button class="bt voltar" aria-label="Passo anterior">‹</button>
            <button class="bt tocar"></button><button class="bt avancar" aria-label="Próximo passo">›</button></div></div>
        <div class="roteiro"></div>
      </div>`;
    todos('[data-tut]').forEach((b) => { b.onclick = () => escolher(() => abrirTutorial(+b.dataset.tut)); });
    q('.voltar').onclick = () => mostrar(est.passo - 1);
    q('.avancar').onclick = () => mostrar(est.passo + 1);
    q('.tocar').onclick = () => {
      const recomecar = est.fim;
      est.tocando = !est.tocando;
      if (est.tocando) mostrar(recomecar ? 0 : est.passo);
      else { parar(); q('.passos li.atual .tempo').style.animation = 'none'; momento(2 * est.passo + 1); controles(); }
    };
    est.tocando = false;
    abrirTutorial(0);
    if (!reduzido) {  // começa sozinho quando metade da cena aparece
      new IntersectionObserver((vistos, vigia) => {
        if (!vistos.some((v) => v.isIntersecting)) return;
        vigia.disconnect();
        if (!est.tocando && est.passo === 0) { est.tocando = true; mostrar(0); }
      }, { threshold: 0.5 }).observe(q('.palco'));
    }
  } else if (!est.relogios.length && est.tocando) {
    mostrar(est.passo);
  }
  return parar;
}
