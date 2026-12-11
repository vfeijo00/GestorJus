// O código curto de conexão da extensão do SEI (Configurações › Extensão do SEI), com o tempo que falta
// ao lado. O Python manda quantos segundos restam (pelo relógio do servidor, então a hora errada no
// computador não atrapalha) e a contagem segue aqui. Ao zerar, o código fica apagado e o aviso pede outro.

export default function (componente) {
  const { data, parentElement } = componente;
  const raiz = parentElement.querySelector('.codigo-extensao');
  const el = {
    codigo: raiz.querySelector('.codigo'),
    tempo: raiz.querySelector('.tempo'),
    barra: raiz.querySelector('.barra > span'),
    copiar: raiz.querySelector('.copiar'),
    aviso: raiz.querySelector('.aviso'),
  };

  // O Streamlit chama esta função de novo a cada execução da página: só recomeça a contagem se o código mudou.
  const est = raiz._est || (raiz._est = { codigo: null, fim: 0, relogio: null });
  if (est.codigo !== data.codigo) {
    est.codigo = data.codigo;
    est.fim = performance.now() + Math.max(0, data.restante) * 1000;
    el.codigo.textContent = data.codigo;
    el.copiar.textContent = 'Copiar';
  }

  el.copiar.onclick = async () => {
    try {
      await navigator.clipboard.writeText(est.codigo);
      el.copiar.textContent = 'Copiado';
    } catch {
      el.copiar.textContent = 'Selecione e copie';
    }
  };

  const tique = () => {
    const resta = Math.max(0, (est.fim - performance.now()) / 1000);
    const segundos = Math.ceil(resta);
    el.tempo.textContent = `0:${String(segundos).padStart(2, '0')}`;
    el.tempo.setAttribute('aria-label', `${segundos} segundos para usar o código`);
    el.barra.style.width = `${(resta / data.total) * 100}%`;
    raiz.classList.toggle('acabando', resta > 0 && resta <= 10);
    const vencido = resta <= 0;
    raiz.classList.toggle('vencido', vencido);
    el.copiar.disabled = vencido;
    el.aviso.textContent = vencido ? 'Este código venceu. Clique em Gerar outro código.' : '';
    if (vencido) {
      clearInterval(est.relogio);
      est.relogio = null;
    }
  };
  clearInterval(est.relogio);
  est.relogio = setInterval(tique, 250);
  tique();
}
