// Painel administrativo: primeiro acesso, login, casca com barra lateral e páginas (hash na URL: #itens, #conta).
import { api, get, post, put, del, h, limpar, toast, modal, confirmar, formulario, tabela, brl, dataHora, selo, icone } from '/assets/js/ui.js';

const raiz = document.getElementById('raiz');
window.addEventListener('sessao-expirada', () => location.reload());

// ── telas de acesso ───────────────────────────────────────────────────────
function telaAuth(titulo, texto, f, rotulo, enviar) {
  const botao = h('button', { class: 'btn btn-primary btn-block', type: 'submit' }, rotulo);
  const form = h('form', { class: 'auth-caixa', onsubmit: async e => {
    e.preventDefault(); botao.disabled = true;
    try { await enviar(f.ler()); location.reload(); } catch (erro) { toast(erro.message, 'erro'); } finally { botao.disabled = false; }
  } }, h('span', { class: 'eyebrow' }, 'Gurim Bloco de Notas'), h('h1', null, titulo), texto ? h('p', { class: 'muted' }, texto) : null, f.el, botao);
  f.el.style.gridTemplateColumns = 'minmax(0, 1fr)';
  limpar(raiz, h('div', { class: 'auth-tela' }, form));
  f.el.querySelector('input')?.focus();
}
function telaLogin() {
  const f = formulario([{ k: 'email', r: 'E-mail', t: 'email', req: true, ac: 'username' }, { k: 'senha', r: 'Senha', t: 'password', req: true, ac: 'current-password' }]);
  telaAuth('Entrar', '', f, 'Entrar', d => post('/api/auth/login', d));
}
function telaPrimeiroAcesso(precisaCodigo) {
  const campos = [{ k: 'nome', r: 'Seu nome', req: true }, { k: 'email', r: 'E-mail', t: 'email', req: true, ac: 'username' },
    { k: 'senha', r: 'Senha (8+ caracteres, letras e números)', t: 'password', req: true, ac: 'new-password' }];
  if (precisaCodigo) campos.push({ k: 'codigo', r: 'Código de primeiro acesso', req: true, ajuda: 'Aparece no log do servidor.' });
  telaAuth('Primeiro acesso', 'Crie o login do administrador. Isso acontece uma única vez.', formulario(campos), 'Criar e entrar',
    d => post('/api/publico/primeiro-acesso', d));
}

// ── casca ──────────────────────────────────────────────────────────────────
const PAGINAS = {
  itens: { titulo: 'Itens', icone: 'store', abrir: paginaItens },
  conta: { titulo: 'Minha conta', icone: 'user-round', abrir: paginaConta },
};
let eu = null;

function casca() {
  const menu = h('nav', { class: 'lateral-menu', 'aria-label': 'Painel' });
  const conteudo = h('main', { class: 'conteudo', id: 'conteudo' });
  limpar(raiz, h('div', { class: 'painel-casca' },
    h('aside', { class: 'lateral' },
      h('a', { class: 'brand', href: '/' }, h('span', { class: 'brand-marca', 'aria-hidden': 'true' }, 'G'),
        h('span', null, h('b', null, 'Gurim Bloco de Notas'), h('small', null, 'Painel'))),
      menu,
      h('div', { class: 'lateral-pe' }, h('b', null, eu.nome), h('div', { class: 'small' }, eu.email),
        h('button', { class: 'btn btn-sm', type: 'button', style: { marginTop: '8px' }, onclick: sair }, 'Sair'))),
    conteudo));
  const ir = () => {
    const chave = PAGINAS[location.hash.slice(1)] ? location.hash.slice(1) : 'itens';
    limpar(menu, Object.entries(PAGINAS).map(([k, p]) => h('a', { href: `#${k}`, 'aria-current': k === chave ? 'page' : null }, icone(p.icone), p.titulo)));
    document.title = `${PAGINAS[chave].titulo} — Painel`;
    PAGINAS[chave].abrir(conteudo);
  };
  window.addEventListener('hashchange', ir);
  ir();
}
async function sair() {
  try { await api('/api/auth/logout', { method: 'POST', semRedirecionar: true }); } catch { /* já saiu */ }
  location.reload();
}
const cabecalho = (titulo, ...acoes) => h('div', { class: 'cab' }, h('h1', null, titulo), h('div', { class: 'hero-cta', style: { margin: 0 } }, acoes));

// ── páginas ────────────────────────────────────────────────────────────────
async function paginaItens(el) {
  const ls = await get('/api/admin/itens');
  limpar(el, cabecalho('Itens', h('button', { class: 'btn btn-primary', type: 'button', onclick: () => editarItem(null, el) }, 'Novo item')),
    tabela([
      { t: 'Título', f: i => i.titulo },
      { t: 'Preço', f: i => brl(i.preco_centavos), num: true },
      { t: 'Situação', f: i => i.publicado ? selo('Publicado', 'ok') : selo('Oculto', 'aviso') },
      { t: 'Atualizado', f: i => dataHora(i.atualizado_em) },
    ], ls, { vazio: 'Nenhum item ainda. Clique em "Novo item".', aoClicar: i => editarItem(i, el) }));
}
function editarItem(item, el) {
  const f = formulario([
    { k: 'titulo', r: 'Título', req: true, larg: true }, { k: 'preco_centavos', r: 'Preço (R$)', t: 'money' },
    { k: 'ordem', r: 'Ordem', t: 'number' }, { k: 'descricao', r: 'Descrição', t: 'textarea', larg: true },
    { k: 'publicado', r: 'Publicado no site', t: 'check', larg: true },
  ], item || { publicado: true, ordem: 0 });
  const acoes = [{ rotulo: 'Cancelar' }];
  if (item) acoes.push({ rotulo: 'Apagar', acao: async () => {
    if (!await confirmar('Apagar item', `Apagar "${item.titulo}"? Não dá para desfazer.`, 'Apagar')) return false;
    await del(`/api/admin/itens/${item.id}`); toast('Item apagado.', 'ok'); paginaItens(el);
  } });
  acoes.push({ rotulo: 'Salvar', tipo: 'btn-primary', acao: async () => {
    const d = f.ler();
    if (item) await put(`/api/admin/itens/${item.id}`, d); else await post('/api/admin/itens', d);
    toast('Item salvo.', 'ok'); paginaItens(el);
  } });
  modal({ titulo: item ? 'Editar item' : 'Novo item', corpo: f.el, acoes });
}
function paginaConta(el) {
  limpar(el, cabecalho('Minha conta'), h('div', { class: 'bloco', style: { padding: '18px 20px' } },
    h('p', null, h('b', null, eu.nome)), h('p', { class: 'muted' }, eu.email), h('p', { class: 'muted small' }, `Perfil: ${eu.tipo}`)));
}

// ── início ─────────────────────────────────────────────────────────────────
(async () => {
  try { eu = await api('/api/auth/eu', { semRedirecionar: true }); } catch { eu = null; }
  if (eu) return casca();
  const pa = await get('/api/publico/primeiro-acesso');
  if (pa.precisa_criar) telaPrimeiroAcesso(pa.precisa_codigo); else telaLogin();
})();
