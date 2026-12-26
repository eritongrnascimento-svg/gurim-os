// Tema do bloco. Na janela do Gurim (app-gurim), o tema e a cor de destaque vêm do sistema, como nos
// outros apps do Gurim: claro/escuro do sistema e a cor escolhida em "Aparência da janela".
// No navegador (sem a janela), vale o tema guardado: gurim (padrão), claro ou vidro.
(() => {
  const root = document.documentElement;
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(' ');
  window.gurimAparencia = (d) => {
    if (!d) return;
    root.classList.add('app-gurim');
    root.dataset.tema = d.tema === 'claro' ? 'claro' : 'gurim';
    if (d.destaque) {
      root.style.setProperty('--gw-destaque', d.destaque);
      root.style.setProperty('--gw-destaque-rgb', rgb(d.destaque));
      root.style.setProperty('--gw-sobre-destaque', d.sobreDestaque || '#0c1a42');
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = root.dataset.tema === 'gurim' ? '#0a1430' : '#f3f4f8';
  };
  if (window.__gurimAparencia) {
    window.gurimAparencia(window.__gurimAparencia);
    return;
  }
  const chave = 'gurim-notas-tema';
  let guardado = 'gurim';
  try { guardado = localStorage.getItem(chave) || 'gurim'; } catch { /* sem armazenamento */ }
  if (guardado === 'escuro') guardado = 'gurim';
  const tema = ['gurim', 'claro', 'vidro'].includes(guardado) ? guardado : 'gurim';
  root.dataset.tema = tema;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = tema === 'gurim' ? '#0a1430' : '#ffffff';
})();
