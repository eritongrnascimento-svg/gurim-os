/* Motor gráfico "vidro fino" — comportamento
   - a cor de destaque é tirada da foto de fundo aplicada à página (--foto-pagina no <body>);
   - barra do topo escurece ao rolar;
   - brilho do card segue o ponteiro (--mx / --my);
   - cards entram um depois do outro ao aparecer na tela.
   Carregado com defer no <head> de todas as páginas, depois do motor.css. */
(function () {
  var raiz = document.documentElement;
  raiz.classList.add('motor-novo');

  // mesmos seletores do bloco "cards" do motor.css (mantenha as duas listas iguais)
  var CARDS = '.card, .section .head, .hero-texto, .kpi, .bloco, [data-card]';
  var REVELAR = '.section .head, .grid > .card, .grid > [data-card], .kpis > .kpi';

  // ── Cor da foto de fundo ─────────────────────────────────────────────────
  function hsl2rgb(h, s, l) {
    var a = s * Math.min(l, 1 - l);
    var f = function (n) { var k = (n + h / 30) % 12; return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
    return [f(0), f(8), f(4)];
  }
  function rgb2hsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    var max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, h = 0, s = 0, d = max - min;
    if (d) {
      s = d / (1 - Math.abs(2 * l - 1));
      h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h = (h * 60 + 360) % 360;
    }
    return [h, s, l];
  }
  function aplicarCores(img) {
    try {
      var c = document.createElement('canvas'), w = 64, h = 36;
      c.width = w; c.height = h;
      var ctx = c.getContext('2d', { willReadFrequently: true });
      ctx.drawImage(img, 0, 0, w, h);
      var px = ctx.getImageData(0, 0, w, h).data;
      var soma = [0, 0, 0], n = 0, hx = 0, hy = 0, peso = 0, sat = 0;
      for (var i = 0; i < px.length; i += 4) {
        var r = px[i], g = px[i + 1], b = px[i + 2];
        soma[0] += r; soma[1] += g; soma[2] += b; n++;
        var t = rgb2hsl(r, g, b), max = Math.max(r, g, b) / 255;
        var p = t[1] * max * (max > .22 ? 1 : 0) * (t[2] < .92 ? 1 : 0);   // cores vivas pesam mais que sombras e brancos
        p *= p;
        hx += Math.cos(t[0] * Math.PI / 180) * p; hy += Math.sin(t[0] * Math.PI / 180) * p;   // média circular do matiz
        peso += p; sat += t[1] * p;
      }
      if (!n || peso < 1) return;                      // foto sem cor definida: mantém a cor da marca
      var hue = (Math.atan2(hy, hx) * 180 / Math.PI + 360) % 360;
      var s = Math.min(.85, Math.max(.45, sat / peso));
      var amareloVerde = hue > 40 && hue < 170;         // tons claros por natureza: o sólido precisa ser mais escuro
      var destaque = hsl2rgb(hue, s, .72);
      var solido = hsl2rgb(hue, Math.min(s, .72), amareloVerde ? .32 : .44);   // texto branco por cima continua legível
      var tinta = hsl2rgb(hue, Math.min(s, .75), amareloVerde ? .25 : .34);    // texto de destaque no tema claro
      var media = rgb2hsl(soma[0] / n, soma[1] / n, soma[2] / n);
      var tom = hsl2rgb(media[1] > .08 ? media[0] : hue, Math.min(.5, Math.max(.2, media[1])), .34);
      raiz.style.setProperty('--m-accent-rgb', destaque.join(' '));
      raiz.style.setProperty('--m-solid-rgb', solido.join(' '));
      raiz.style.setProperty('--m-ink-rgb', tinta.join(' '));
      raiz.style.setProperty('--m-tint-rgb', tom.join(' '));
    } catch (e) { /* imagem de outro domínio ou sem canvas: mantém as cores da marca */ }
  }
  var ultimaFoto = '';
  function lerFoto() {
    var v = getComputedStyle(document.body).getPropertyValue('--foto-pagina') || '';
    var m = v.match(/url\(\s*(['"]?)(.*?)\1\s*\)/);
    if (!m || !m[2] || m[2] === ultimaFoto) return;
    ultimaFoto = m[2];
    var img = new Image();
    img.decoding = 'async';
    img.onload = function () { aplicarCores(img); };
    img.src = m[2];
  }
  // páginas que trocam a foto sem recarregar chamam motorCores.recalcular()
  window.motorCores = { recalcular: function () { ultimaFoto = ''; lerFoto(); } };

  document.addEventListener('DOMContentLoaded', function () {
    lerFoto();
    new MutationObserver(lerFoto).observe(document.body, { attributes: true, attributeFilter: ['style', 'class'] });

    // ── Barra do topo ──────────────────────────────────────────────────────
    var topo = document.querySelector('.topbar');
    if (topo) {
      var aoRolar = function () { topo.classList.toggle('m-rolou', window.scrollY > 40); };
      window.addEventListener('scroll', aoRolar, { passive: true });
      aoRolar();
    }

    // ── Brilho que segue o ponteiro (um quadro por vez) ────────────────────
    var alvo = null, quadro = 0, ex = 0, ey = 0;
    document.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch') return;
      alvo = e.target.closest ? e.target.closest(CARDS) : null;
      ex = e.clientX; ey = e.clientY;
      if (!alvo || quadro) return;
      quadro = requestAnimationFrame(function () {
        quadro = 0;
        if (!alvo) return;
        var r = alvo.getBoundingClientRect();
        alvo.style.setProperty('--mx', (ex - r.left) + 'px');
        alvo.style.setProperty('--my', (ey - r.top) + 'px');
      });
    }, { passive: true });

    // ── Revelação ao rolar: irmãos entram um depois do outro ───────────────
    if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    var obs = new IntersectionObserver(function (vistos) {
      vistos.forEach(function (v) {
        if (!v.isIntersecting) return;
        var irmaos = Array.prototype.filter.call(v.target.parentElement.children, function (x) { return x.classList.contains('m-reveal'); });
        setTimeout(function () { v.target.classList.add('in'); }, Math.max(irmaos.indexOf(v.target), 0) * 90);
        obs.unobserve(v.target);
      });
    }, { threshold: 0.1, rootMargin: '0px 0px -40px 0px' });
    function preparar(el) {
      if (el.classList.contains('m-reveal')) return;
      el.classList.add('m-reveal');
      obs.observe(el);
    }
    document.querySelectorAll(REVELAR).forEach(preparar);
    // conteúdo desenhado depois (fetch) também entra com a animação
    window.motorRevelar = function (raizEl) { (raizEl || document).querySelectorAll(REVELAR).forEach(preparar); };
  });
})();
