// Gurim NotePad: abas, menus, salvar e abrir. A edição avançada fica em edicao.js e o código em codigo.js.
import { confirmar, dataHora, del, get, h, limpar, modal, post, put, toast } from '/assets/js/ui.js';
import { acoes, atalhoEdicao, estadoEdicao, iniciarEdicao, posicao, restaurarEdicao, textoParaBaixar } from '/assets/js/edicao.js';
import {
  aoMudarNome, carregar, definirDoCodigo, definirLeitura, detetar, emCodigo, estadoCodigo, focarCodigo,
  iniciarCodigo, limparCodigo, linguagemAtual, proximaNoCodigo, restaurarCodigo, selecaoCodigo, selecionarCodigo,
  sincronizarQuebra, substituirSelecao, textoDoCodigo, textoSelecionado,
} from '/assets/js/codigo.js';

const $ = (id) => document.getElementById(id);
const nome = $('nome');
const texto = $('texto');
const APP = 'Gurim NotePad';
// Só aparece em arquivo com formatação salvo fora da pasta de notas: é o que diz que dá para reabrir formatado.
const MARCA_RICO = '<!-- gurim-notepad: texto formatado -->';

let notas = [];
let pastaNotas = '';
let quadro = 0;
let faixa = null;
let temNotes = false;
let zoom = 1;
let ocupado = false;
const esperas = new Map();   // pedidos à janela que aguardam resposta
let abas = [];
let atual = null;

const ponte = window.webkit?.messageHandlers?.gurimDisco || null;
const enviar = (dados) => ponte?.postMessage(JSON.stringify(dados));
function perguntar(dados) {
  return new Promise((resolve) => {
    const pedido = crypto.randomUUID ? crypto.randomUUID() : String(Math.random());
    esperas.set(pedido, resolve);
    enviar({ ...dados, pedido });
  });
}

const guardado = (chave, padrao) => { try { return localStorage.getItem(chave) ?? padrao; } catch { return padrao; } };
const guardar = (chave, valor) => { try { localStorage.setItem(chave, valor); } catch { /* vale só agora */ } };
const normalizar = (t) => (t || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
const EXTENSAO = /\.(txt|md|log|csv|text|html|py|js|mjs|jsx|ts|tsx|css|xml|svg|json|sh|bash|sql|c|h|cpp|hpp|cc|java|go|rs|php|rb|lua|yml|yaml|toml|ini)$/i;
const FORMATO = /<(b|strong|i|em|u|span|h2|ul|ol|li|p|font|mark)\b/i;

async function comErro(fn) {
  try { return await fn(); } catch (e) { toast(e.message || 'Não foi possível concluir.', 'erro'); return undefined; }
}

// ── conteúdo do editor ──
// O WebKit soma uma quebra depois da última linha quando ela é um bloco (o que o Enter cria): tira essa.
function textoPlano() {
  if (emCodigo()) return textoDoCodigo();
  const t = normalizar(texto.innerText || '');
  return texto.lastChild?.nodeName === 'DIV' && t.endsWith('\n') ? t.slice(0, -1) : t;
}
const temFormato = () => !emCodigo() && FORMATO.test(texto.innerHTML);

function definirConteudo(valor, html) {
  if (html) { limparCodigo(); texto.innerHTML = valor || ''; return; }
  if (emCodigo()) { definirDoCodigo(valor || ''); return; }
  texto.textContent = valor || '';
}

function nomeArquivo() {
  const n = nome.value.trim() || 'Sem título';
  if (EXTENSAO.test(n)) return n;
  if (emCodigo() && linguagemAtual() === 'html') return `${n}.html`;
  return temFormato() ? `${n}.html` : `${n}.txt`;
}

function tituloDe(arquivo, manterHtml = false) {
  if (/\.txt$/i.test(arquivo)) return arquivo.replace(/\.txt$/i, '');
  if (!manterHtml && /\.html$/i.test(arquivo)) return arquivo.replace(/\.html$/i, '');
  return arquivo;
}

function conteudoParaDisco() {
  if (atual.disco) return atual.disco.rico && !emCodigo() ? texto.innerHTML : textoPlano();
  return nomeArquivo().toLowerCase().endsWith('.html') && !emCodigo() ? texto.innerHTML : textoPlano();
}

function alterado() {
  if (!atual) return false;
  if (atual.disco) return conteudoParaDisco() !== atual.salvo || estadoEdicao().eol !== atual.eolSalvo;
  if (!atual.origem) return textoPlano().trim().length > 0;
  return conteudoParaDisco() !== atual.salvo || nomeArquivo() !== atual.origem;
}

function htmlLocalSeguro(bruto) {
  const doc = new DOMParser().parseFromString(bruto, 'text/html');
  doc.querySelectorAll('script,style,iframe,object,embed,link,meta,form,input,button,img,svg,video,audio').forEach((n) => n.remove());
  for (const el of doc.body.querySelectorAll('*')) {
    for (const attr of [...el.attributes]) if (attr.name.toLowerCase() !== 'style' || /url\s*\(/i.test(attr.value)) el.removeAttribute(attr.name);
  }
  return doc.body.innerHTML;
}

// ── abas ──
let contador = 0;
const novaFicha = () => ({ id: (contador += 1), titulo: '', origem: null, salvo: '', disco: null, eolSalvo: 'lf', mudou: false, foto: null });
const rotuloAba = (a) => a.disco?.nome || a.titulo || 'Sem título';

function fotografar() {
  if (!atual) return;
  const codigo = estadoCodigo();
  atual.mudou = alterado();
  atual.foto = {
    codigo, html: emCodigo() ? '' : texto.innerHTML, valor: emCodigo() ? textoDoCodigo() : '',
    nome: nome.value, edicao: estadoEdicao(), rolagem: texto.scrollTop,
  };
}

function ativar(a) {
  if (a === atual) { focarEditor(); return; }
  fotografar();
  atual = a;
  faixa = null;
  const f = a.foto;
  nome.value = f?.nome || '';
  restaurarEdicao(f?.edicao || {});
  if (!restaurarCodigo(f?.codigo, f?.valor)) texto.innerHTML = f?.html || '';
  texto.scrollTop = f?.rolagem || 0;
  atualizar();
  desenharLista();
  focarEditor();
}

function criarAba() {
  // uma aba nova e vazia é reaproveitada, como no Bloco de Notas do Windows
  if (atual && !atual.disco && !atual.origem && !alterado()) {
    limparCodigo();
    texto.innerHTML = '';
    nome.value = '';
    restaurarEdicao({});
    return atual;
  }
  const a = novaFicha();
  abas.push(a);
  ativar(a);
  return a;
}

async function fecharAba(a) {
  ativar(a);
  if (alterado()) {
    const r = await tresOpcoes(`Salvar as alterações em “${rotuloAba(a)}”?`);
    if (r === 'voltar') return false;
    if (r === 'salvar' && !(await salvar())) return false;
  }
  const i = abas.indexOf(a);
  abas = abas.filter((x) => x !== a);
  if (a.disco) enviar({ acao: 'largar', id: a.disco.id });
  atual = null;
  if (!abas.length) abas.push(novaFicha());
  ativar(abas[Math.min(i, abas.length - 1)]);
  return true;
}

function tresOpcoes(pergunta) {
  return new Promise((resolve) => {
    let resposta = 'voltar';
    const por = (r) => (fechar) => { resposta = r; fechar(); };
    const { caixa } = modal({
      titulo: APP, corpo: h('p', null, pergunta),
      acoes: [{ rotulo: 'Cancelar', acao: por('voltar') }, { rotulo: 'Não salvar', acao: por('descartar') }, { rotulo: 'Salvar', tipo: 'btn-primary', acao: por('salvar') }],
    });
    const fundo = caixa.parentElement;
    new MutationObserver((_, obs) => { if (!fundo.isConnected) { obs.disconnect(); resolve(resposta); } }).observe(document.body, { childList: true });
  });
}

function desenharAbas() {
  limpar($('abas'), abas.map((a) => h('div', {
    class: `np-aba${a === atual ? ' on' : ''}${a.mudou ? ' mudou' : ''}`, role: 'tab', 'aria-selected': a === atual ? 'true' : 'false',
    title: a.disco ? `${a.disco.pasta}/${a.disco.nome}` : rotuloAba(a),
    onclick: () => ativar(a),
    onauxclick: (e) => { if (e.button === 1) comErro(() => fecharAba(a)); },
  }, h('b', null, rotuloAba(a)), h('button', {
    type: 'button', class: 'np-bt', 'aria-label': `Fechar ${rotuloAba(a)}`, title: 'Fechar (Ctrl+W)',
    onclick: (e) => { e.stopPropagation(); comErro(() => fecharAba(a)); },
  }, '×'))));
  $('abas').querySelector('.on')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

// ── barra de status e título ──
let assinaturaAbas = '';
let modoAtual = null;
const comLinguagem = () => emCodigo() && !['', 'texto'].includes(linguagemAtual());   // .txt do disco é texto puro, sem linguagem
function atualizar() {
  if (!atual) return;
  const t = textoPlano();
  atual.mudou = alterado();
  if (!atual.disco) atual.titulo = nome.value;
  const modo = `${emCodigo() ? 'em-codigo' : ''} ${comLinguagem() ? 'com-linguagem' : ''}`;
  if (modo !== modoAtual) {
    modoAtual = modo;
    document.body.classList.toggle('em-codigo', emCodigo());
    document.body.classList.toggle('com-linguagem', comLinguagem());
    aplicarVer();
  }
  const p = posicao();
  $('stEstado').textContent = [atual.mudou ? 'Alterações sem salvar' : (atual.origem || atual.disco ? 'Salvo' : 'Novo'),
    p.leitura ? 'só leitura' : '', p.marcas ? `${p.marcas} marcadas` : ''].filter(Boolean).join(' · ');
  $('stPos').textContent = `Ln ${p.linha}, Col ${p.coluna}`;
  $('stTotal').textContent = (p.selecao ? `${p.selecao} de ` : '') + `${t.length.toLocaleString('pt-BR')} caracteres${p.sobrescrever ? ' · OVR' : ''}`;
  $('stEol').textContent = p.eolNome;
  $('stCod').textContent = atual.disco?.codificacao || 'UTF-8';
  const nova = JSON.stringify(abas.map((a) => [a.id, rotuloAba(a), a.mudou, a === atual]));
  if (nova !== assinaturaAbas) { assinaturaAbas = nova; desenharAbas(); }
  // o ponto avisa a janela que há texto por salvar em alguma aba
  document.title = `${abas.some((a) => a.mudou) ? '• ' : ''}${rotuloAba(atual)} – ${APP}`;
}
function agendar() { cancelAnimationFrame(quadro); quadro = requestAnimationFrame(atualizar); }
function focarEditor() { if (emCodigo()) focarCodigo(); else texto.focus(); }

// ── notas salvas ──
const tamanho = (n) => (n < 1024 ? `${n} B` : `${(n / 1024).toFixed(n < 10240 ? 1 : 0).replace('.', ',')} KB`);
function desenharLista() {
  const q = $('busca').value.trim().toLocaleLowerCase('pt-BR');
  const visiveis = notas.filter((n) => n.nome.toLocaleLowerCase('pt-BR').includes(q));
  limpar($('lista'), visiveis.length ? visiveis.map((n) => h('button', {
    type: 'button', class: `notas-item${n.nome === atual?.origem ? ' on' : ''}`, role: 'option', onclick: () => comErro(() => abrirNota(n.nome)),
  }, h('b', null, tituloDe(n.nome)), h('small', null, `${tamanho(n.bytes)} · ${dataHora(n.atualizado_em)}${/\.html$/i.test(n.nome) ? ' · formatada' : ''}`)))
    : [h('p', { class: 'vazio' }, q ? 'Nenhuma nota com esse nome.' : 'Nenhuma nota salva ainda.')]);
}
async function recarregarLista() {
  const d = await get('/api/notas');
  notas = d.notas;
  pastaNotas = d.pasta;
  $('pasta').textContent = pastaNotas;
  desenharLista();
}

async function abrirNota(arquivo) {
  const aberta = abas.find((a) => a.origem === arquivo);
  if (aberta) { ativar(aberta); return; }
  const d = await get(`/api/notas/arquivo?nome=${encodeURIComponent(arquivo)}`);
  const a = criarAba();
  a.origem = d.nome;
  const fonte = typeof d.fonte === 'string' ? d.fonte : d.texto;
  nome.value = tituloDe(d.nome, Boolean(d.codigo) || Boolean(detetar(d.nome, fonte)));
  if (!carregar(d.nome, fonte, Boolean(d.codigo))) definirConteudo(d.texto, d.nome.toLowerCase().endsWith('.html'));
  a.salvo = conteudoParaDisco();
  atualizar();
  desenharLista();
  focarEditor();
}

// ── arquivos do computador (quem lê e grava é a janela; a página nunca vê caminho para gravar) ──
function abrirDisco(d) {
  const aberta = abas.find((a) => a.disco && a.disco.nome === d.nome && a.disco.pasta === d.pasta);
  if (aberta) { enviar({ acao: 'largar', id: d.id }); ativar(aberta); return; }
  const a = criarAba();
  const rico = d.texto.startsWith(MARCA_RICO);
  a.disco = { id: d.id, nome: d.nome, pasta: d.pasta, codificacao: d.codificacao, rico };
  a.eolSalvo = d.eol || 'lf';
  nome.value = d.nome;
  restaurarEdicao({ eol: a.eolSalvo });
  if (rico) definirConteudo(htmlLocalSeguro(d.texto.slice(MARCA_RICO.length)), true);
  else carregar(d.nome, d.texto, true, true);
  a.salvo = conteudoParaDisco();
  atualizar();
  desenharLista();
  focarEditor();
}

async function salvarNoDisco(forcar = false) {
  const a = atual;
  const corpo = conteudoParaDisco();
  const eol = estadoEdicao().eol;
  const pedido = (f) => perguntar({ acao: 'salvar', id: a.disco.id, texto: a.disco.rico ? `${MARCA_RICO}\n${corpo.trim()}\n` : corpo, eol: eol === a.eolSalvo && !f ? '' : eol, forcar: f });
  let r = await pedido(forcar);
  if (r.mudou) {
    if (!(await confirmar('Arquivo alterado', `${r.erro} Gravar por cima?`, 'Gravar por cima'))) return false;
    r = await pedido(true);
  }
  if (!r.ok) throw new Error(r.erro || 'Não consegui gravar.');
  a.salvo = corpo;
  a.eolSalvo = eol;
  a.disco.codificacao = r.codificacao || a.disco.codificacao;
  return true;
}

async function salvarNaPasta(alvo) {
  const a = atual;
  const html = alvo.toLowerCase().endsWith('.html');
  const codigo = html && emCodigo();
  const salvo = await put('/api/notas/arquivo', { nome: alvo, texto: html && !codigo ? texto.innerHTML : textoPlano(), codigo });
  if (a.disco) enviar({ acao: 'largar', id: a.disco.id });
  a.disco = null;
  a.origem = salvo.nome;
  nome.value = tituloDe(salvo.nome, codigo || !html);
  if (html && !codigo) definirConteudo((await get(`/api/notas/arquivo?nome=${encodeURIComponent(salvo.nome)}`)).texto, true);
  a.salvo = conteudoParaDisco();
  await recarregarLista();
  return true;
}

async function salvar() {
  if (ocupado) return false;
  ocupado = true;
  try {
    if (atual.disco) return await salvarNoDisco();
    if (!atual.origem) return await escolherDestino();
    const alvo = nomeArquivo();
    if (alvo !== atual.origem) {   // ganhou formatação: vira .html e o .txt continua como está
      const existe = notas.some((n) => n.nome === alvo);
      if (!(await confirmar('Salvar com formatação', `O texto agora tem formatação. ${existe ? 'Substituir' : 'Criar'} “${alvo}” e manter “${atual.origem}” como está?`, existe ? 'Substituir' : 'Criar'))) return false;
    }
    return await salvarNaPasta(alvo);
  } finally {
    ocupado = false;
    atualizar();
  }
}

function sugestaoDeNome() {
  if (atual.origem || atual.disco) return atual.disco?.nome || atual.origem;
  if (nome.value.trim()) return nomeArquivo();
  const primeira = textoPlano().trim().split('\n')[0].replace(/[\\/:*?"<>|\u0000-\u001f]/g, ' ').replace(/\s+/g, ' ').replace(/^[.\s]+/, '').trim().slice(0, 40).trim();
  return `${primeira || 'Sem título'}${temFormato() ? '.html' : '.txt'}`;
}

async function escolherDestino() {
  const a = atual;
  const rico = temFormato();
  let d;
  if (ponte) d = await perguntar({ acao: 'destino', sugestao: sugestaoDeNome(), pasta: a.disco?.pasta || '' });
  else d = await destinoNaPagina(sugestaoDeNome());
  if (d.cancelou) return false;
  if (d.erro) throw new Error(d.erro);
  const perde = rico && !/\.html$/i.test(d.nome);
  if (perde && !(await confirmar('Só texto', `“${d.nome}” guarda só texto: negrito, cores e listas se perdem. Para manter, salve como .html.`, 'Salvar só o texto'))) return false;
  if (perde) definirConteudo(textoPlano(), false);
  if (d.nota) { nome.value = d.nome; return salvarNaPasta(d.nome); }
  if (a.disco) enviar({ acao: 'largar', id: a.disco.id });
  a.origem = null;
  a.disco = { id: d.id, nome: d.nome, pasta: d.pasta, codificacao: 'UTF-8', rico: rico && !perde };
  nome.value = d.nome;
  aoMudarNome(a.disco.rico ? '' : d.nome);
  const ok = await salvarNoDisco(true);
  desenharLista();
  return ok;
}

function destinoNaPagina(sugestao) {   // sem a janela do app (teste): só a pasta de notas
  return new Promise((resolve) => {
    const campo = h('input', { type: 'text', maxlength: '120' });
    campo.value = sugestao;
    modal({ titulo: 'Salvar como', corpo: h('label', { class: 'campo' }, h('span', null, 'Nome'), campo),
      acoes: [{ rotulo: 'Cancelar', acao: (f) => { f(); resolve({ cancelou: true }); } },
        { rotulo: 'Salvar', tipo: 'btn-primary', acao: (f) => { f(); resolve({ nota: true, nome: campo.value.trim() }); } }] });
  });
}

async function salvarComo() {
  if (ocupado) return;
  ocupado = true;
  try { await escolherDestino(); } finally { ocupado = false; atualizar(); }
}

async function salvarTudo() {
  const volta = atual;
  for (const a of [...abas]) { if (a === atual ? alterado() : a.mudou) { ativar(a); if (!(await salvar())) return; } }
  ativar(volta);
}

async function apagarNota() {
  const alvo = atual.origem;
  if (!alvo || !(await confirmar('Apagar', `Apagar “${tituloDe(alvo)}” deste computador? Não dá para desfazer.`, 'Apagar'))) return;
  await del(`/api/notas/arquivo?nome=${encodeURIComponent(alvo)}`);
  atual.origem = null;
  limparCodigo();
  texto.innerHTML = '';
  nome.value = '';
  await fecharAba(atual);
  await recarregarLista();
  toast('Nota apagada.', 'ok');
}

function exportar() {
  const alvo = atual.disco?.nome || nomeArquivo();
  const html = temFormato();
  const url = URL.createObjectURL(new Blob([html ? texto.innerHTML : textoParaBaixar(textoPlano())], { type: `text/${html ? 'html' : 'plain'};charset=utf-8` }));
  const link = h('a', { href: url, download: html && !/\.html$/i.test(alvo) ? `${alvo}.html` : alvo });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function abrir() {
  if (ponte) enviar({ acao: 'escolher' });
  else $('arquivoLocal').click();
}

// ── localizar ──
function mostrarBusca() {
  guardarFaixa();
  const trecho = trechoSelecionado();
  if (trecho && trecho.length < 200 && !trecho.includes('\n')) $('buscaTexto').value = trecho;
  $('achar').hidden = false;
  $('buscaTexto').focus();
  $('buscaTexto').select();
}
function esconderBusca() { $('achar').hidden = true; focarEditor(); }
async function achar(tras) {
  const q = $('buscaTexto').value;
  if (!q) { mostrarBusca(); return; }
  // O WebKit pode buscar no campo da própria barra. Use o editor como escopo.
  if (!emCodigo() && faixa && texto.contains(faixa.commonAncestorContainer)) {
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(faixa);
  }
  await acoes.buscaRapida(q, tras);
  if (!emCodigo()) {
    guardarFaixa();
    const sel = window.getSelection();
    if (sel.rangeCount && !sel.isCollapsed) {
      const r = sel.getRangeAt(0).getBoundingClientRect();
      const limite = texto.getBoundingClientRect();
      if (r.top < limite.top || r.bottom > limite.bottom) {
        texto.scrollTop += r.top - limite.top - limite.height / 2;
      }
    }
  }
  agendar();
}

// ── formatação ──
function guardarFaixa() {
  const sel = window.getSelection();
  if (sel?.rangeCount && texto.contains(sel.getRangeAt(0).commonAncestorContainer)) faixa = sel.getRangeAt(0).cloneRange();
}
function comando(cmd, valor = null) {
  if (emCodigo() || posicao().leitura) return;
  texto.focus();
  if (faixa) { const s = window.getSelection(); s.removeAllRanges(); s.addRange(faixa); }
  document.execCommand('styleWithCSS', false, true);
  document.execCommand(cmd, false, valor);
  guardarFaixa();
  agendar();
}
function trechoSelecionado() {
  if (emCodigo()) return textoSelecionado();
  const sel = window.getSelection();
  return sel?.rangeCount && !sel.isCollapsed && texto.contains(sel.getRangeAt(0).commonAncestorContainer) ? sel.toString() : '';
}

async function traduzir() {
  const trecho = trechoSelecionado();
  const tudo = trecho || textoPlano();
  if (!tudo.trim()) throw new Error('Escreva um texto para traduzir.');
  if (posicao().leitura) throw new Error('A nota está só para leitura.');
  const sel = window.getSelection();
  const range = trecho && !emCodigo() ? sel.getRangeAt(0).cloneRange() : null;
  if (!trecho && temFormato() && !(await confirmar('Traduzir tudo', 'Traduzir o texto inteiro tira a formatação.', 'Traduzir'))) return;
  const de = atual;
  toast('Traduzindo…');
  const r = await post('/api/traduzir', { texto: tudo });
  if (de !== atual) throw new Error('Você trocou de aba durante a tradução. Volte e tente de novo.');
  if (emCodigo() && trecho) substituirSelecao(r.texto);
  else if (range) { range.deleteContents(); range.insertNode(document.createTextNode(r.texto)); } else definirConteudo(r.texto, false);
  const lingua = { pt: 'português', en: 'inglês' };
  toast(`Traduzido de ${lingua[r.de]} para ${lingua[r.para]}.`, 'ok');
  agendar();
}

async function paraNotes() {
  const t = (trechoSelecionado() || textoPlano()).trim();
  if (!t) throw new Error('Escreva ou selecione o texto da nota.');
  if (t.length > 4000) throw new Error('A nota adesiva vai até 4 mil caracteres. Selecione um trecho.');
  const r = await perguntar({ acao: 'notes', texto: t });
  if (r.erro) throw new Error(r.erro);
  toast('A nota foi para a área de trabalho.', 'ok');
}

// ── exibir ──
function definirZoom(z) {
  zoom = Math.min(3, Math.max(0.5, Math.round(z * 10) / 10));
  document.documentElement.style.setProperty('--np-zoom', zoom);
  $('stZoom').textContent = `${Math.round(zoom * 100)}%`;
  guardar('np-zoom', zoom);
}
const ver = { quebra: guardado('np-quebra', '1') === '1', notas: guardado('np-notas', '0') === '1', funcoes: guardado('np-funcoes', '1') === '1', status: guardado('np-status', '1') === '1' };
function aplicarVer() {
  texto.classList.toggle('sem-quebra', !ver.quebra);
  sincronizarQuebra(ver.quebra);
  $('notasPainel').hidden = !ver.notas;
  const funcoes = ver.funcoes && comLinguagem();   // em texto comum não há funções para listar
  $('funcoesCaixa').hidden = !funcoes;
  $('btnFuncoes').setAttribute('aria-pressed', String(ver.funcoes));
  $('lateral').hidden = !(ver.notas || funcoes);
  $('barraStatus').hidden = !ver.status;
}
function alternar(chave) { ver[chave] = !ver[chave]; guardar(`np-${chave}`, ver[chave] ? '1' : '0'); aplicarVer(); if (chave === 'notas' && ver.notas) comErro(recarregarLista); }

// ── menus ──
// Pela janela, colar e desfazer funcionam como no teclado; na página pura, o navegador pode recusar.
const editar = (cmd) => () => { focarEditor(); if (ponte) enviar({ acao: 'editar', comando: cmd }); else document.execCommand(cmd); };
const MENUS = {
  Arquivo: () => [
    ['Nova aba', 'Ctrl+N', novaAba], ['Abrir…', 'Ctrl+O', abrir], ['Notas salvas', 'Ctrl+Shift+N', () => alternar('notas'), { marcado: ver.notas }], null,
    ['Salvar', 'Ctrl+S', salvar], ['Salvar como…', 'Ctrl+Shift+S', salvarComo], ['Salvar tudo', '', salvarTudo], ['Exportar cópia…', '', exportar], null,
    ['Imprimir…', 'Ctrl+P', () => window.print()], null,
    ['Apagar nota salva…', '', apagarNota, { fora: !atual.origem }], ['Fechar aba', 'Ctrl+W', () => fecharAba(atual)],
  ],
  Editar: () => [
    ['Desfazer', 'Ctrl+Z', editar('Undo')], ['Refazer', 'Ctrl+Shift+Z', editar('Redo')], null,
    ['Recortar', 'Ctrl+X', editar('Cut')], ['Copiar', 'Ctrl+C', editar('Copy')], ['Colar', 'Ctrl+V', editar('Paste')], ['Selecionar tudo', 'Ctrl+A', editar('SelectAll')], null,
    ['Localizar', 'Ctrl+F', mostrarBusca], ['Substituir…', 'Ctrl+H', acoes.substituir], ['Ir para…', 'Ctrl+G', acoes.ir], null,
    ['Hora e data', 'F5', acoes.agora], ['Data em outro formato…', '', acoes.data], ['Traduzir (português ↔ inglês)', '', traduzir],
    ['Enviar para o Gurim Notes', '', paraNotes, { fora: !temNotes }],
  ],
  Ferramentas: () => [
    ['Maiúsculas e minúsculas…', '', acoes.caixa], ['Linhas: ordenar, juntar, limpar…', '', acoes.linhas], ['Espaços e tabulações…', '', acoes.espacos],
    ['Editor de coluna…', '', acoes.coluna], ['Marcadores…', '', acoes.marcadores], null,
    ['Comentar linha', '', acoes.comentar], ['Descomentar linha', '', acoes.descomentar], ['Completar palavra…', '', acoes.completar], null,
    ['Caracteres especiais…', '', acoes.caracteres], ['Histórico do que foi copiado…', '', acoes.historico], ['Copiar caminho do arquivo', '', acoes.copiarCaminho], null,
    ['Todas as ferramentas…', '', acoes.todas],
  ],
  Linguagem: () => [...$('linguagem').options].map((o) => [o.textContent, '', () => trocarLinguagem(o.value), { marcado: o.selected }]),
  Exibir: () => [
    ['Aumentar zoom', 'Ctrl++', () => definirZoom(zoom + 0.1)], ['Diminuir zoom', 'Ctrl+-', () => definirZoom(zoom - 0.1)], ['Zoom de 100%', 'Ctrl+0', () => definirZoom(1)], null,
    ['Quebra de linha', '', () => alternar('quebra'), { marcado: ver.quebra }], ['Só leitura', '', acoes.leitura, { marcado: posicao().leitura }], null,
    ['Painel de notas salvas', '', () => alternar('notas'), { marcado: ver.notas }], ['Painel de funções do código', '', () => alternar('funcoes'), { marcado: ver.funcoes }],
    ['Barra de status', '', () => alternar('status'), { marcado: ver.status }],
  ],
};
function trocarLinguagem(id) {
  $('linguagem').value = id;
  $('linguagem').dispatchEvent(new Event('change', { bubbles: true }));
  focarEditor();
}
let menuAberto = null;
function fecharMenu() {
  menuAberto?.el.remove();
  menuAberto?.botao.setAttribute('aria-expanded', 'false');
  menuAberto = null;
}
function abrirMenu(rotulo, botao, itens, acima = false) {
  fecharMenu();
  const el = h('div', { class: `np-menu${itens.length > 16 ? ' duas' : ''}`, role: 'menu', 'aria-label': rotulo }, itens.map((i) => (i ? h('button', {
    type: 'button', role: i[3] && 'marcado' in i[3] ? 'menuitemcheckbox' : 'menuitem', disabled: Boolean(i[3]?.fora),
    'aria-checked': i[3] && 'marcado' in i[3] ? String(i[3].marcado) : null, onclick: () => { fecharMenu(); comErro(i[2]); },
  }, h('span', null, i[3]?.marcado ? '✓' : ''), h('span', null, i[0]), i[1] ? h('kbd', null, i[1]) : null) : h('hr'))));
  el.addEventListener('mousedown', (e) => e.preventDefault());   // a seleção do texto continua valendo
  document.body.append(el);
  const r = botao.getBoundingClientRect();
  el.style.left = `${Math.max(4, Math.min(r.left, innerWidth - el.offsetWidth - 6))}px`;
  if (acima) el.style.bottom = `${innerHeight - r.top + 4}px`;
  else el.style.top = `${r.bottom + 4}px`;
  botao.setAttribute('aria-expanded', 'true');
  menuAberto = { el, botao, rotulo };
}
for (const [rotulo, itens] of Object.entries(MENUS)) {
  const b = h('button', { type: 'button', role: 'menuitem', 'aria-haspopup': 'true', 'aria-expanded': 'false',
    onmousedown: (e) => { e.preventDefault(); guardarFaixa(); },
    onclick: () => { if (menuAberto?.botao === b) fecharMenu(); else abrirMenu(rotulo, b, itens()); },
    onmouseenter: () => { if (menuAberto && menuAberto.botao !== b && b.parentElement.contains(menuAberto.botao)) abrirMenu(rotulo, b, itens()); },
  }, rotulo);
  $('menus').append(b);
}
document.addEventListener('mousedown', (e) => { if (menuAberto && !menuAberto.el.contains(e.target) && !menuAberto.botao.contains(e.target)) fecharMenu(); });
window.addEventListener('blur', fecharMenu);

function novaAba() { criarAba(); atualizar(); desenharLista(); focarEditor(); }

// ── ligações ──
$('btnNovaAba').addEventListener('click', novaAba);
$('btnComentar').addEventListener('click', () => comErro(acoes.comentar));
$('btnCompletar').addEventListener('click', () => comErro(acoes.completar));
$('btnSubstituir').addEventListener('click', () => comErro(acoes.substituir));
$('btnIr').addEventListener('click', () => comErro(acoes.ir));
$('btnFuncoes').addEventListener('click', () => alternar('funcoes'));
document.querySelector('.np-codigo').addEventListener('mousedown', (e) => e.preventDefault());
$('btnNegrito').addEventListener('click', () => comando('bold'));
$('btnItalico').addEventListener('click', () => comando('italic'));
$('btnTopico').addEventListener('click', () => comando('formatBlock', 'h2'));
$('btnParagrafo').addEventListener('click', () => comando('formatBlock', 'p'));
$('btnLista').addEventListener('click', () => comando('insertUnorderedList'));
$('btnMarca').addEventListener('click', () => { comando('hiliteColor', '#F6B800'); comando('foreColor', '#0a1430'); });
$('corTexto').addEventListener('input', (e) => comando('foreColor', e.target.value));
$('fonte').addEventListener('change', (e) => comando('fontName', e.target.value));
$('tamanhoFonte').addEventListener('change', (e) => comando('fontSize', e.target.value));
document.querySelector('.np-formato').addEventListener('mousedown', (e) => { guardarFaixa(); if (e.target.closest('button')) e.preventDefault(); });
$('busca').addEventListener('input', desenharLista);
$('achar').addEventListener('submit', (e) => { e.preventDefault(); comErro(() => achar(false)); });
$('acharAntes').addEventListener('click', () => comErro(() => achar(true)));
$('acharMais').addEventListener('click', () => { $('achar').hidden = true; acoes.busca(); });
$('acharFechar').addEventListener('click', esconderBusca);
$('stZoom').addEventListener('click', () => definirZoom(1));
$('stEol').addEventListener('click', () => abrirMenu('Fim de linha', $('stEol'), [
  ['Unix e Linux (LF)', '', () => acoes.eol('unix'), { marcado: posicao().eol === 'lf' }],
  ['Windows (CR LF)', '', () => acoes.eol('windows'), { marcado: posicao().eol === 'crlf' }],
  ['Macintosh antigo (CR)', '', () => acoes.eol('mac'), { marcado: posicao().eol === 'cr' }]], true));
for (const ev of ['input', 'keyup', 'mouseup']) texto.addEventListener(ev, () => { guardarFaixa(); agendar(); });
texto.addEventListener('keydown', (e) => {
  if (e.key !== 'Tab' || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  document.execCommand('insertText', false, '    ');
});
// Colar só o texto: o que vem de sites traz estilos e imagens que a nota não guarda.
texto.addEventListener('paste', (e) => {
  const puro = e.clipboardData?.getData('text/plain');
  if (!puro) return;
  e.preventDefault();
  document.execCommand('insertText', false, normalizar(puro));
});
$('arquivoLocal').addEventListener('change', () => comErro(async () => {   // sem a janela do app (teste)
  const f = $('arquivoLocal').files[0];
  if (!f) return;
  const t = normalizar(new TextDecoder('utf-8', { fatal: true }).decode(await f.arrayBuffer()));
  criarAba();
  nome.value = f.name;
  carregar(f.name, t, true, true);
  atualizar();
}));

const ATALHOS = {
  n: novaAba, t: novaAba, o: abrir, s: salvar, w: () => fecharAba(atual), f: mostrarBusca, p: () => window.print(),
  '+': () => definirZoom(zoom + 0.1), '=': () => definirZoom(zoom + 0.1), '-': () => definirZoom(zoom - 0.1), 0: () => definirZoom(1),
};
document.addEventListener('keydown', (e) => {
  const tecla = e.key.toLowerCase();
  const ctrl = (e.ctrlKey || e.metaKey) && !e.altKey;
  if (tecla === 'escape' && menuAberto) { fecharMenu(); return; }
  if (document.querySelector('.modal-fundo')) return;
  if (tecla === 'escape' && !$('achar').hidden) { esconderBusca(); return; }
  let acao = null;
  if (ctrl && e.shiftKey && tecla === 's') acao = salvarComo;
  else if (ctrl && e.shiftKey && tecla === 'n') acao = () => alternar('notas');
  else if (ctrl && tecla === 'tab') acao = () => ativar(abas[(abas.indexOf(atual) + (e.shiftKey ? abas.length - 1 : 1)) % abas.length]);
  else if (ctrl && (!e.shiftKey || tecla === '+') && ATALHOS[tecla]) acao = ATALHOS[tecla];
  else if (tecla === 'f3' && !ctrl && $('buscaTexto').value) acao = () => achar(e.shiftKey);
  else if (tecla === 'f5' && !ctrl) acao = acoes.agora;
  if (acao) { e.preventDefault(); e.stopPropagation(); comErro(acao); return; }
  if (atalhoEdicao(e)) e.stopPropagation();
}, true);

iniciarCodigo({ texto, atualizar: agendar, post, criar: h });
iniciarEdicao({
  el: texto, plano: textoPlano, definir: definirConteudo, temFormato,
  nomeArquivo: () => atual?.disco?.nome || nomeArquivo(), pasta: () => atual?.disco?.pasta || pastaNotas,
  atualizar, focar: focarEditor, abrirNota, lista: () => notas, selecao: selecaoCodigo, selecionarFora: selecionarCodigo, aoLeitura: definirLeitura,
});
document.execCommand('styleWithCSS', false, true);
definirZoom(Number(guardado('np-zoom', 1)) || 1);
aplicarVer();
abas.push(novaFicha());
ativar(abas[0]);
comErro(recarregarLista);

window.gurimAbrirDisco = (d) => comErro(async () => abrirDisco(d));
window.gurimResposta = (r) => { const f = esperas.get(r.pedido); esperas.delete(r.pedido); f?.(r); };
window.gurimAviso = (recado) => toast(recado, 'erro');
window.gurimAmbiente = (d) => { temNotes = Boolean(d.notes); };
enviar({ acao: 'pronta' });
