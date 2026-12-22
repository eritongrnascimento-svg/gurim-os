// Tema claro/escuro: carregado de forma síncrona no <head> (antes do CSS pintar) para não piscar.
// Escuro é o padrão; a escolha fica no navegador. Cria o botão redondo no canto inferior esquerdo.
(() => {
  const root = document.documentElement;
  // Na janela do Gurim (app-gurim), o tema e a cor de destaque vêm do sistema, como nos outros apps
  // do Gurim (gurim_janela_web.py): sem o botão redondo, que só vale no navegador.
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(' ');
  window.gurimAparencia = (d) => {
    if (!d) return;
    root.classList.add('app-gurim');
    root.dataset.tema = d.escuro ? 'escuro' : 'claro';
    if (d.destaque) {
      root.style.setProperty('--gw-destaque', d.destaque);
      root.style.setProperty('--gw-destaque-rgb', rgb(d.destaque));
      root.style.setProperty('--gw-sobre-destaque', d.sobreDestaque || '#0c1a42');
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = d.escuro ? '#0a1430' : '#f3f4f8';
  };
  if (window.__gurimAparencia) {
    window.gurimAparencia(window.__gurimAparencia);
    return;
  }
  const chave = 'gurim-captura-tema';
  let tema;
  try { tema = localStorage.getItem(chave); } catch { /* sem armazenamento: vale só nesta página */ }
  root.dataset.tema = tema === 'claro' ? 'claro' : 'escuro';
  const corNavegador = () => {
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = root.dataset.tema === 'escuro' ? '#0f0f11' : '#f3f3f4';
  };
  corNavegador();

  document.addEventListener('DOMContentLoaded', () => {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.className = 'tema-alternar';
    const atualizar = () => {
      const escuro = root.dataset.tema === 'escuro';
      const icone = document.createElement('span');
      icone.className = escuro ? 'site-icon icon-sun' : 'site-icon icon-moon';
      icone.setAttribute('aria-hidden', 'true');
      botao.replaceChildren(icone);
      botao.setAttribute('aria-label', escuro ? 'Ativar tema claro' : 'Ativar tema escuro');
      botao.title = botao.getAttribute('aria-label');
    };
    botao.addEventListener('click', () => {
      root.dataset.tema = root.dataset.tema === 'escuro' ? 'claro' : 'escuro';
      corNavegador();
      try { localStorage.setItem(chave, root.dataset.tema); } catch { /* mantém só nesta página */ }
      atualizar();
    });
    atualizar();
    document.body.append(botao);
  });
})();
