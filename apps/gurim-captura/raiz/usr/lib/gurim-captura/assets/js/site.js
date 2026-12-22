// Página inicial: lista os itens publicados (exemplo de página pública que lê a API).
import { get, h, limpar, brl } from '/assets/js/ui.js';

const lista = document.getElementById('listaItens');

async function carregar() {
  try {
    const { itens } = await get('/api/publico/itens', { semRedirecionar: true });
    if (!itens.length) return limpar(lista, h('div', { class: 'vazio' }, 'Nenhum item publicado ainda. Cadastre o primeiro no painel.'));
    limpar(lista, ...itens.map((i, n) => h('article', { class: `card ${n === 1 ? 'destaque' : ''}` },
      h('h3', null, i.titulo), i.descricao ? h('p', null, i.descricao) : null,
      i.preco_centavos ? h('div', { class: 'preco' }, brl(i.preco_centavos)) : null)));
    window.motorRevelar?.(lista);          // cards desenhados depois do carregamento também entram com animação
  } catch {
    limpar(lista, h('div', { class: 'alerta' }, 'Não foi possível carregar a lista agora. Tente de novo em instantes.'));
  }
}
carregar();
