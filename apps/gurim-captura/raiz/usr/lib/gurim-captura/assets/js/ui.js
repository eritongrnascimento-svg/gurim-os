// Base do front-end (sem framework): API, criação de elementos, formatação, modal, avisos, tabela e formulário.
// Use como módulo:  import { api, h, modal, ... } from '/assets/js/ui.js';

// ── API: JSON, cookie de sessão e o cabeçalho X-Painel (proteção CSRF do servidor) ──
export async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'X-Painel': '1' } };
  if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  const r = await fetch(path, init);
  let d = null;
  try { d = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) {
    const e = new Error((d && (d.erro || d.detail)) || `Erro ${r.status}`);   // o servidor manda {"erro": "mensagem pronta"}
    e.status = r.status;
    if (r.status === 401 && !opts.semRedirecionar) window.dispatchEvent(new CustomEvent('sessao-expirada'));
    throw e;
  }
  return d;
}
export const get = (p, o) => api(p, o);
export const post = (p, body = {}) => api(p, { method: 'POST', body });
export const put = (p, body = {}) => api(p, { method: 'PUT', body });
export const del = p => api(p, { method: 'DELETE' });

// ── Elementos: h('div', { class, onclick, style: {...} }, filhos...) — texto entra sempre como texto (sem XSS) ──
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, v);
  }
  for (const k of kids.flat(Infinity)) if (k != null && k !== false) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return el;
}
export const limpar = (el, ...kids) => { el.replaceChildren(); kids.flat().forEach(k => k && el.append(k)); return el; };
export const icone = nome => h('span', { class: `site-icon icon-${nome}`, 'aria-hidden': 'true' });

// ── Formatação (dinheiro sempre em centavos) ──
export const brl = c => ((c || 0) / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
export const centavosDe = v => { const s = String(v ?? '').replace(/[^\d,.-]/g, ''); if (!s) return null;
  const n = Number(s.includes(',') ? s.replace(/\./g, '').replace(',', '.') : s); return Number.isFinite(n) ? Math.round(n * 100) : null; };
export const reais = c => c == null ? '' : (c / 100).toFixed(2).replace('.', ',');
export const data = s => s ? new Date(s.length === 10 ? s + 'T12:00:00' : s).toLocaleDateString('pt-BR') : '—';
export const dataHora = s => s ? new Date(s).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—';

// ── Avisos rápidos ──
export function toast(msg, tipo = '') {
  let box = document.querySelector('.toasts');
  if (!box) { box = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(box); }
  const t = h('div', { class: `toast ${tipo}` }, msg);
  box.append(t);
  setTimeout(() => t.classList.add('sai'), 3600);
  setTimeout(() => t.remove(), 4000);
}

// ── Modal: acoes = [{ rotulo, tipo: 'btn-primary', acao: async fechar => (false mantém aberto) }] ──
export function modal({ titulo, corpo, acoes = [], largo = false }) {
  const anterior = document.activeElement;
  const fundo = h('div', { class: 'modal-fundo' });
  const fechar = () => { fundo.remove(); document.removeEventListener('keydown', esc); anterior?.focus?.({ preventScroll: true }); };
  const esc = e => { if (e.key === 'Escape') fechar(); };
  document.addEventListener('keydown', esc);
  const botoes = acoes.map(a => h('button', { class: `btn ${a.tipo || 'btn-ghost'}`, type: 'button', onclick: async ev => {
    if (!a.acao) return fechar();
    const b = ev.currentTarget; b.disabled = true;
    try { const r = await a.acao(fechar); if (r !== false) fechar(); } catch (e) { toast(e.message, 'erro'); } finally { b.disabled = false; }
  } }, a.rotulo));
  const caixa = h('div', { class: `modal ${largo ? 'largo' : ''}`, role: 'dialog', 'aria-modal': 'true', 'aria-label': titulo },
    h('div', { class: 'modal-topo' }, h('h3', null, titulo), h('button', { class: 'x', type: 'button', 'aria-label': 'Fechar', onclick: fechar }, '×')),
    h('div', { class: 'modal-corpo' }, corpo), botoes.length ? h('div', { class: 'modal-acoes' }, botoes) : null);
  fundo.addEventListener('mousedown', e => { if (e.target === fundo) fechar(); });
  fundo.append(caixa); document.body.append(fundo);
  setTimeout(() => (caixa.querySelector('input,select,textarea') || caixa.querySelector('.x'))?.focus(), 30);
  return { fechar, caixa };
}
export function confirmar(titulo, msg, rotulo = 'Confirmar', tipo = 'btn-primary') {
  return new Promise(res => modal({ titulo, corpo: h('p', null, msg), acoes: [{ rotulo: 'Voltar', acao: f => { f(); res(false); } },
    { rotulo, tipo, acao: f => { f(); res(true); } }] }));
}

// ── Tabela: cols = [{ t: 'Título', f: linha => conteúdo, num?: true }] ──
export function tabela(cols, linhas, { vazio = 'Nada por aqui ainda.', aoClicar } = {}) {
  if (!linhas.length) return h('div', { class: 'vazio' }, vazio);
  return h('div', { class: 'tabela-rolagem' }, h('table', { class: 'tabela' },
    h('thead', null, h('tr', null, cols.map(c => h('th', { class: c.num ? 'num' : '' }, c.t)))),
    h('tbody', null, linhas.map(l => h('tr', { class: aoClicar ? 'clicavel' : '', onclick: aoClicar ? () => aoClicar(l) : null },
      cols.map(c => h('td', { class: c.num ? 'num' : '', 'data-t': c.t }, c.f(l))))))));
}

// ── Formulário: campos = [{ k, r (rótulo), t: text|number|money|select|check|textarea|email|password|date, opts, ajuda, req, larg, ph }] ──
export function formulario(campos, valores = {}) {
  const els = {};
  const el = h('div', { class: 'form-grade' }, campos.map(c => {
    const v = valores[c.k];
    let inp;
    if (c.t === 'select') inp = h('select', { name: c.k }, c.opts.map(([val, rot]) => h('option', { value: val, selected: String(v ?? '') === String(val) }, rot)));
    else if (c.t === 'textarea') { inp = h('textarea', { name: c.k, rows: c.linhas || 3, placeholder: c.ph || '' }); inp.value = v ?? ''; }
    else if (c.t === 'check') inp = h('input', { type: 'checkbox', name: c.k, checked: !!v });
    else {
      const tipo = { money: 'text', number: 'number' }[c.t] || c.t || 'text';
      inp = h('input', { type: tipo, name: c.k, placeholder: c.ph || '', inputmode: c.t === 'money' ? 'decimal' : null, autocomplete: c.ac || 'off' });
      inp.value = c.t === 'money' ? reais(v) : (v ?? '');
    }
    els[c.k] = inp;
    if (c.t === 'check') return h('label', { class: `campo check ${c.larg ? 'larg' : ''}` }, inp, h('span', null, c.r), c.ajuda ? h('small', null, c.ajuda) : null);
    return h('label', { class: `campo ${c.larg ? 'larg' : ''}` }, h('span', null, c.r, c.req ? ' *' : ''), inp, c.ajuda ? h('small', null, c.ajuda) : null);
  }));
  const ler = () => {
    const out = {};
    for (const c of campos) {
      const i = els[c.k];
      if (c.t === 'check') out[c.k] = i.checked;
      else if (c.t === 'money') out[c.k] = centavosDe(i.value);
      else if (c.t === 'number') out[c.k] = i.value === '' ? null : Number(i.value);
      else out[c.k] = i.value.trim();
      if (c.req && (out[c.k] === '' || out[c.k] == null)) { i.focus(); throw new Error(`Preencha: ${c.r}`); }
    }
    return out;
  };
  return { el, ler, els };
}

export const selo = (texto, tipo = '') => h('span', { class: `selo ${tipo}` }, texto);
