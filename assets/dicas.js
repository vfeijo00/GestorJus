// Dicas (help=) que ficavam presas na tela.
//
// O Streamlit fecha a dica só quando o mouse sai do elemento dela (pointerleave). Se o clique abre uma
// janela por cima, troca de página ou o elemento é redesenhado, essa saída nunca acontece e a dica fica
// órfã, às vezes junto com a dica certa. Aqui cada dica é ligada ao seu elemento (que, com a dica
// aberta, aponta para ela em aria-describedby) e fica escondida quando ele não está sob o mouse, nem
// com o foco do teclado, nem existe mais. A conferência roda uma vez por página, para o app todo.

export default function () {
  if (window.__gestorjusDicas) return;
  window.__gestorjusDicas = true;

  const DICAS = '[data-testid="stTooltipContent"], [data-testid="stTooltipErrorContent"]';
  const TOLERANCIA = 150; // ms para o mouse ir do elemento até a dica sem ela sumir no caminho

  const alvoDa = (dica) => {
    for (let el = dica; el && el !== document.body; el = el.parentElement) {
      if (el.id) return document.querySelector(`[aria-describedby="${CSS.escape(el.id)}"]`);
    }
    return null;
  };
  const ativo = (alvo) => !!alvo && alvo.isConnected &&
    (alvo.matches(':hover') || alvo.matches(':focus-visible') || !!alvo.querySelector(':focus-visible'));

  function conferir() {
    const agora = performance.now();
    for (const dica of document.querySelectorAll(DICAS)) {
      if (dica.matches(':hover') || ativo(alvoDa(dica))) {
        dica._gjDesde = null;
        dica.style.removeProperty('visibility');
        continue;
      }
      if (dica._gjDesde == null) dica._gjDesde = agora;
      if (agora - dica._gjDesde >= TOLERANCIA) dica.style.setProperty('visibility', 'hidden', 'important');
    }
  }

  let pedido = 0;
  const logo = () => { if (!pedido) pedido = requestAnimationFrame(() => { pedido = 0; conferir(); }); };
  for (const evento of ['pointermove', 'pointerdown', 'scroll', 'keydown', 'wheel']) {
    document.addEventListener(evento, logo, { capture: true, passive: true });
  }
  // Também sem o mouse se mexer: a página que troca, a janela que abre por cima.
  setInterval(conferir, 100);
}
