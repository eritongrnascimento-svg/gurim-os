import { confirmar, dataHora, del, get, h, limpar, modal, post, put, toast } from '/assets/js/ui.js';
import { atalhoEdicao, complementoStatus, iniciarEdicao, limparMarcas, textoParaBaixar } from '/assets/js/edicao.js';
import {
  aoMudarNome, carregar, definirDoCodigo, definirLeitura, detetar, emCodigo, focarCodigo,
  iniciarCodigo, linguagemAtual, limparCodigo, proximaNoCodigo, rotuloLinguagem,
  selecaoCodigo, selecionarCodigo, sincronizarQuebra, substituirSelecao, textoDoCodigo, textoSelecionado,
} from '/assets/js/codigo.js';

const $ = (id) => document.getElementById(id);
const nome = $('nome');
const texto = $('texto');
const status = $('status');
const lista = $('lista');
const busca = $('busca');
const buscaTexto = $('buscaTexto');
const pasta = $('pasta');
const arquivoLocal = $('arquivoLocal');
const btnQuebra = $('btnQuebra');

let notas = [];
let origem = null;
let textoDisco = '';
let quadro = 0;
let faixa = null;
let disco = null;        // arquivo do disco aberto na janela do app: { id, nome }
let esperaDisco = null;  // quem espera a resposta da gravação

// A janela do app lê e grava o arquivo; sem ela (navegador), tudo segue pela pasta de notas.
const ponte = window.webkit?.messageHandlers?.gurimDisco || null;
const noDisco = () => disco !== null && nomeAtual() === disco.nome;
function largarDisco() {
  disco = null;
}

const normalizar = (t) => (t || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
const nomeAtual = () => nome.value.trim();
const EXTENSAO = /\.(txt|md|log|csv|text|html|py|js|mjs|jsx|ts|tsx|css|xml|svg|json|sh|bash|sql|c|h|cpp|hpp|cc|java|go|rs|php|rb|lua|yml|yaml|toml|ini)$/i;
const FORMATO = /<(b|strong|i|em|u|span|h2|ul|ol|li|p|font|mark)\b/i;

function textoPlano() {
  if (emCodigo()) return textoDoCodigo();
  return normalizar(texto.innerText || '');
}

function temFormato() {
  if (emCodigo()) return false;
  return FORMATO.test(texto.innerHTML);
}

function salvarComoHtml() {
  const titulo = nomeAtual();
  if (/\.html$/i.test(titulo)) return !emCodigo();
  if (EXTENSAO.test(titulo)) return false;
  if (emCodigo()) return false;
  return temFormato();
}

function conteudoParaDisco() {
  const alvo = nomeArquivo(nomeAtual());
  if (alvo.toLowerCase().endsWith('.html') && !emCodigo()) return texto.innerHTML;
  return textoPlano();
}

function definirConteudo(valor, html) {
  if (html) {
    limparCodigo();
    texto.innerHTML = valor || '';
    return;
  }
  if (emCodigo()) {
    definirDoCodigo(valor || '');
    return;
  }
  texto.textContent = valor || '';
}

function nomeArquivo(titulo) {
  const n = (titulo || '').trim() || 'Sem título';
  if (EXTENSAO.test(n)) return n;
  if (emCodigo() && linguagemAtual() === 'html') return `${n}.html`;
  return salvarComoHtml() ? `${n}.html` : `${n}.txt`;
}

function tituloDe(arquivo, manterHtml = false) {
  const bruto = String(arquivo || '');
  if (/\.txt$/i.test(bruto)) return bruto.replace(/\.txt$/i, '');
  if (!manterHtml && /\.html$/i.test(bruto)) return bruto.replace(/\.html$/i, '');
  return bruto;
}

function alterado() {
  if (disco) return textoPlano() !== textoDisco || !noDisco();
  if (origem == null) return textoPlano().trim().length > 0 || nomeAtual() !== '' || temFormato();
  return conteudoParaDisco() !== textoDisco || nomeArquivo(nomeAtual()) !== origem;
}

function atualizarStatus() {
  const t = textoPlano();
  const linhas = t.trim() === '' ? 0 : t.split('\n').length;
  const estado = alterado() ? 'Alterações sem salvar' : (origem || disco ? 'Salvo' : 'Novo');
  const tipo = emCodigo() ? (rotuloLinguagem() || 'código') : (salvarComoHtml() ? 'com formato' : 'texto');
  status.textContent = `${estado} · ${tipo} · ${linhas} ${linhas === 1 ? 'linha' : 'linhas'} · ${t.length} caracteres${complementoStatus()}`;
  document.title = alterado() ? '• Gurim Bloco de Notas' : 'Gurim Bloco de Notas';
}

function agendarStatus() {
  cancelAnimationFrame(quadro);
  quadro = requestAnimationFrame(atualizarStatus);
}

function desenhar() {
  const q = busca.value.trim().toLocaleLowerCase('pt-BR');
  const visiveis = notas.filter((n) => n.nome.toLocaleLowerCase('pt-BR').includes(q));
  if (!visiveis.length) {
    limpar(lista, h('p', { class: 'vazio' }, q
      ? 'Nenhuma nota com esse nome.'
      : 'Nenhuma nota ainda. Escreva e clique em Salvar.'));
    return;
  }
  limpar(lista, visiveis.map((n) => h('button', {
    type: 'button',
    class: `notas-item${n.nome === origem ? ' on' : ''}`,
    role: 'option',
    'aria-current': n.nome === origem ? 'true' : null,
    onclick: () => abrirNota(n.nome),
  }, h('b', null, tituloDe(n.nome)), h('small', null, `${tamanho(n.bytes)} · ${dataHora(n.atualizado_em)}`))));
}

function tamanho(n) {
  if (n < 1024) return `${n} B`;
  return `${(n / 1024).toFixed(n < 10240 ? 1 : 0).replace('.', ',')} KB`;
}

const ESTADO_ADESIVA = { normal: 'Sem prazo', folga: 'No prazo', hoje: 'Vence hoje', perto: 'Vence em breve', vencida: 'Vencida' };
let adesivasVistas = '';

// Notas adesivas: ficam aqui mesmo depois de fechadas na área de trabalho. Daqui voltam para a mesa ou são apagadas.
async function recarregarAdesivas() {
  const dados = await get('/api/adesivas');
  const assinatura = JSON.stringify(dados.adesivas.map((a) => [a.id, a.texto, a.vence_em, a.urgencia, a.aberta]));
  if (assinatura === adesivasVistas) return;
  adesivasVistas = assinatura;
  const caixa = $('adesivas');
  if (!dados.adesivas.length) {
    limpar(caixa, h('p', { class: 'vazio' }, 'Nenhuma nota adesiva. Use Funções › Nota adesiva.'));
    return;
  }
  limpar(caixa, dados.adesivas.map((a) => {
    const primeira = (a.texto || '').split('\n')[0].slice(0, 80);
    return h('div', { class: `adesiva-item urg-${a.urgencia}`, role: 'listitem' },
      h('b', { title: a.texto }, primeira || 'Nota'),
      h('small', null, [ESTADO_ADESIVA[a.urgencia] || '', a.prazo_texto].filter(Boolean).join(' · ')),
      h('span', { class: 'adesiva-acoes' },
        a.aberta
          ? h('span', { class: 'adesiva-na-mesa', title: 'A nota está aberta na área de trabalho' }, 'Na tela')
          : h('button', { type: 'button', class: 'btn btn-sm', title: 'Pôr a nota de volta na área de trabalho', onclick: () => comErro(async () => {
            await post(`/api/adesivas/${a.id}/mesa`);
            toast('A nota voltou para a área de trabalho.', 'ok');
            setTimeout(() => comErro(recarregarAdesivas), 700);
          }) }, 'Mostrar'),
        h('button', { type: 'button', class: 'btn btn-sm adesiva-apagar', 'aria-label': 'Apagar a nota adesiva', onclick: () => comErro(async () => {
          if (!(await confirmar('Apagar nota adesiva', 'A nota sai da área de trabalho e da lista.', 'Apagar', 'btn-primary'))) return;
          await del(`/api/adesivas/${a.id}`);
          await recarregarAdesivas();
        }) }, 'Apagar')));
  }));
}

async function recarregarLista() {
  const dados = await get('/api/notas');
  notas = dados.notas;
  pasta.textContent = dados.pasta;
  desenhar();
}

async function descartarSePrecisa() {
  if (!alterado()) return true;
  return confirmar('Alterações sem salvar', 'Descartar o que ainda não foi salvo?', 'Descartar');
}

function limparEditor() {
  largarDisco();
  origem = null;
  textoDisco = '';
  nome.value = '';
  limparMarcas();
  limparCodigo();
  definirConteudo('', false);
  atualizarStatus();
  desenhar();
}

async function novo() {
  if (!(await descartarSePrecisa())) return;
  limparEditor();
  focarEditor();
}

async function abrirNota(nomeArq) {
  if (nomeArq === origem && !alterado()) return;
  if (!(await descartarSePrecisa())) return;
  const dados = await get(`/api/notas/arquivo?nome=${encodeURIComponent(nomeArq)}`);
  largarDisco();
  origem = dados.nome;
  limparMarcas();
  const fonte = typeof dados.fonte === 'string' ? dados.fonte : dados.texto;
  const codigo = Boolean(dados.codigo) || Boolean(detetar(dados.nome, fonte));
  nome.value = tituloDe(dados.nome, codigo);
  if (!carregar(dados.nome, fonte, Boolean(dados.codigo))) {
    definirConteudo(dados.texto, dados.nome.toLowerCase().endsWith('.html'));
  }
  textoDisco = conteudoParaDisco();
  atualizarStatus();
  desenhar();
  focarEditor();
}

function gravarNoDisco(forcar) {
  return new Promise((resolve) => {
    esperaDisco = resolve;
    ponte.postMessage(JSON.stringify({ acao: 'salvar', id: disco.id, texto: textoPlano(), forcar }));
  });
}

async function salvarNoDisco() {
  const enviado = textoPlano();
  let r = await gravarNoDisco(false);
  if (r.mudou) {
    const seguir = await confirmar('Arquivo alterado', `${r.erro} Gravar por cima?`, 'Gravar por cima');
    if (!seguir) return;
    r = await gravarNoDisco(true);
  }
  if (!r.ok) throw new Error(r.erro || 'Não consegui gravar.');
  textoDisco = enviado;
  toast('Arquivo salvo.', 'ok');
  atualizarStatus();
}

async function abrirDisco(dados) {
  if (!(await descartarSePrecisa())) return;
  limparEditor();
  disco = { id: dados.id, nome: dados.nome };
  nome.value = dados.nome;
  carregar(dados.nome, dados.texto, true, true);
  textoDisco = textoPlano();
  atualizarStatus();
  desenhar();
  focarEditor();
  toast(`Aberto de ${dados.pasta}`, 'ok');
}

async function salvar() {
  if (noDisco()) {
    await salvarNoDisco();
    return;
  }
  const alvo = nomeArquivo(nomeAtual());
  const html = alvo.toLowerCase().endsWith('.html');
  const codigo = html && emCodigo();
  const corpo = codigo ? textoPlano() : (html ? texto.innerHTML : textoPlano());
  if (origem && alvo !== origem) {
    const seguir = await confirmar('Salvar como', `Criar “${tituloDe(alvo)}” e manter “${tituloDe(origem)}” como está?`, 'Criar');
    if (!seguir) return;
  } else if (alvo !== origem && notas.some((n) => n.nome === alvo)) {
    const seguir = await confirmar('Substituir', `“${tituloDe(alvo)}” já existe. Substituir o conteúdo?`, 'Substituir');
    if (!seguir) return;
  }
  const salvo = await put('/api/notas/arquivo', { nome: alvo, texto: corpo, codigo });
  largarDisco();
  origem = salvo.nome;
  nome.value = tituloDe(salvo.nome, codigo || !html);
  if (html && !codigo) {
    const deNovo = await get(`/api/notas/arquivo?nome=${encodeURIComponent(salvo.nome)}`);
    definirConteudo(deNovo.texto, true);
  }
  textoDisco = conteudoParaDisco();
  toast('Arquivo salvo.', 'ok');
  await recarregarLista();
  atualizarStatus();
}

async function apagar() {
  if (!origem) {
    toast('Este texto ainda não está salvo na pasta.', 'erro');
    return;
  }
  const seguir = await confirmar('Apagar', `Apagar “${tituloDe(origem)}” deste computador?`, 'Apagar');
  if (!seguir) return;
  await del(`/api/notas/arquivo?nome=${encodeURIComponent(origem)}`);
  limparEditor();
  toast('Arquivo apagado.', 'ok');
  await recarregarLista();
}

function baixar() {
  const alvo = nomeArquivo(nomeAtual());
  const html = alvo.toLowerCase().endsWith('.html') && !emCodigo();
  const corpo = html ? texto.innerHTML : textoParaBaixar(textoPlano());
  const tipo = html ? 'text/html;charset=utf-8' : 'text/plain;charset=utf-8';
  const url = URL.createObjectURL(new Blob([corpo], { type: tipo }));
  const link = h('a', { href: url, download: alvo });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function htmlLocalSeguro(bruto) {
  const doc = new DOMParser().parseFromString(bruto, 'text/html');
  doc.querySelectorAll('script,style,iframe,object,embed,link,meta').forEach((n) => n.remove());
  for (const el of doc.body.querySelectorAll('*')) {
    for (const attr of [...el.attributes]) {
      const chave = attr.name.toLowerCase();
      if (chave.startsWith('on') || chave === 'src' || chave === 'href') el.removeAttribute(attr.name);
    }
  }
  return doc.body.innerHTML;
}

function focarEditor() {
  if (emCodigo()) focarCodigo();
  else texto.focus();
}

function proxima() {
  const q = buscaTexto.value;
  if (!q) {
    buscaTexto.focus();
    return;
  }
  if (emCodigo()) {
    if (!proximaNoCodigo(q)) toast('Não encontrei esse trecho.', 'erro');
    return;
  }
  texto.focus();
  const sel = window.getSelection();
  const dentro = sel && sel.rangeCount && texto.contains(sel.anchorNode);
  if (!dentro) {
    const inicio = document.createRange();
    inicio.selectNodeContents(texto);
    inicio.collapse(true);
    sel.removeAllRanges();
    sel.addRange(inicio);
  }
  const achouAqui = () => {
    const atual = window.getSelection();
    return atual && atual.rangeCount && texto.contains(atual.anchorNode) && !atual.isCollapsed;
  };
  if (window.find(q, false, false, false) && achouAqui()) return;
  const volta = document.createRange();
  volta.selectNodeContents(texto);
  volta.collapse(true);
  window.getSelection().removeAllRanges();
  window.getSelection().addRange(volta);
  if (!(window.find(q, false, false, false) && achouAqui())) toast('Não encontrei esse trecho.', 'erro');
}

async function abrirLocal(arquivo) {
  if (!arquivo) return;
  if (arquivo.size > 2 * 1024 * 1024) {
    toast('O arquivo passa de 2 MB.', 'erro');
    return;
  }
  if (!(await descartarSePrecisa())) return;
  let lido;
  try {
    lido = new TextDecoder('utf-8', { fatal: true }).decode(await arquivo.arrayBuffer());
  } catch {
    toast('Este arquivo não é texto em UTF-8.', 'erro');
    return;
  }
  lido = normalizar(lido);
  if (lido.includes('\u0000')) {
    toast('Este arquivo não é texto puro.', 'erro');
    return;
  }
  largarDisco();
  origem = null;
  textoDisco = '';
  limparMarcas();
  const comoCodigo = carregar(arquivo.name, lido, false);
  nome.value = tituloDe(arquivo.name, comoCodigo);
  if (!comoCodigo) {
    const html = arquivo.name.toLowerCase().endsWith('.html');
    definirConteudo(html ? htmlLocalSeguro(lido) : lido, html);
  }
  atualizarStatus();
  desenhar();
  focarEditor();
  toast('Arquivo aberto na tela. Salvar grava uma cópia na pasta de notas.', 'ok');
}

function aplicarQuebra(quebra) {
  texto.classList.toggle('sem-quebra', !quebra);
  sincronizarQuebra(quebra);
  btnQuebra.setAttribute('aria-pressed', quebra ? 'true' : 'false');
  try { localStorage.setItem('gurim-notas-quebra', quebra ? '1' : '0'); } catch { /* vale só nesta página */ }
}

function guardarFaixa() {
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount) return;
  const range = sel.getRangeAt(0);
  if (texto.contains(range.commonAncestorContainer)) faixa = range.cloneRange();
}

function restaurarFaixa() {
  texto.focus();
  if (!faixa) return;
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(faixa);
}

function comando(nomeCmd, valor = null) {
  if (emCodigo()) return;
  restaurarFaixa();
  document.execCommand('styleWithCSS', false, true);
  document.execCommand(nomeCmd, false, valor);
  guardarFaixa();
  agendarStatus();
}

function marcar() {
  if (emCodigo()) return;
  restaurarFaixa();
  document.execCommand('styleWithCSS', false, true);
  if (!document.execCommand('hiliteColor', false, '#F6B800')) document.execCommand('backColor', false, '#F6B800');
  document.execCommand('foreColor', false, '#0a1430');
  guardarFaixa();
  agendarStatus();
}

function trechoSelecionado() {
  if (emCodigo()) return textoSelecionado();
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount || sel.isCollapsed) return '';
  const range = sel.getRangeAt(0);
  if (!texto.contains(range.commonAncestorContainer)) return '';
  return sel.toString();
}

async function traduzir() {
  if (emCodigo()) {
    const trecho = textoSelecionado() || textoPlano();
    if (!trecho.trim()) {
      toast('Escreva um texto para traduzir.', 'erro');
      return;
    }
    const resposta = await post('/api/traduzir', { texto: trecho });
    if (textoSelecionado()) substituirSelecao(resposta.texto);
    else definirConteudo(resposta.texto, false);
    toast(`Traduzido de ${resposta.de === 'pt' ? 'português' : 'inglês'} para ${resposta.para === 'pt' ? 'português' : 'inglês'}.`, 'ok');
    agendarStatus();
    return;
  }
  const sel = window.getSelection();
  const range = sel && sel.rangeCount && !sel.isCollapsed && texto.contains(sel.getRangeAt(0).commonAncestorContainer)
    ? sel.getRangeAt(0).cloneRange()
    : null;
  const trecho = range ? sel.toString() : textoPlano();
  if (!trecho.trim()) {
    toast('Escreva um texto para traduzir.', 'erro');
    return;
  }
  const resposta = await post('/api/traduzir', { texto: trecho });
  if (range) {
    range.deleteContents();
    range.insertNode(document.createTextNode(resposta.texto));
  } else {
    definirConteudo(resposta.texto, false);
  }
  toast(`Traduzido de ${resposta.de === 'pt' ? 'português' : 'inglês'} para ${resposta.para === 'pt' ? 'português' : 'inglês'}.`, 'ok');
  agendarStatus();
}

function notaAdesiva() {
  const campo = h('textarea', { rows: '5', maxlength: '4000' });
  campo.value = (trechoSelecionado() || textoPlano()).trim().slice(0, 4000);
  const prazo = h('input', { type: 'datetime-local' });
  modal({
    titulo: 'Nota adesiva',
    corpo: h('div', null,
      h('label', { class: 'campo larg' }, h('span', null, 'Texto'), campo),
      h('label', { class: 'campo larg' }, h('span', null, 'Prazo'), prazo,
        h('small', null, 'Sem prazo, a nota fica azul. Com prazo, a cor muda e o sistema avisa quando ela estiver vencendo.'))),
    acoes: [
      { rotulo: 'Voltar' },
      {
        rotulo: 'Colocar na área de trabalho',
        tipo: 'btn-primary',
        acao: async () => {
          const escrito = campo.value.trim();
          if (!escrito) throw new Error('Escreva a nota.');
          await post('/api/adesivas', {
            texto: escrito,
            vence_em: prazo.value || '',
            tema: document.documentElement.dataset.tema || 'gurim',
          });
          toast('A nota foi para a área de trabalho.', 'ok');
          setTimeout(() => comErro(recarregarAdesivas), 700);
        },
      },
    ],
  });
}

async function comErro(fn) {
  try {
    await fn();
  } catch (e) {
    toast(e.message || 'Não foi possível concluir.', 'erro');
  }
}

$('btnNovo').addEventListener('click', () => comErro(novo));
function escolherArquivo() {
  if (ponte) ponte.postMessage(JSON.stringify({ acao: 'escolher' }));
  else arquivoLocal.click();
}
$('btnAbrir').addEventListener('click', escolherArquivo);
$('btnSalvar').addEventListener('click', () => comErro(salvar));
$('btnSalvarComo').addEventListener('click', () => { nome.focus(); nome.select(); toast('Mude o nome e clique em Salvar.'); });
$('btnBaixar').addEventListener('click', baixar);
$('btnImprimir').addEventListener('click', () => window.print());
$('btnApagar').addEventListener('click', () => comErro(apagar));
$('btnAchar').addEventListener('click', proxima);
$('btnAdesiva').addEventListener('click', notaAdesiva);
$('btnNegrito').addEventListener('click', () => comando('bold'));
$('btnItalico').addEventListener('click', () => comando('italic'));
$('btnTopico').addEventListener('click', () => comando('formatBlock', 'h2'));
$('btnParagrafo').addEventListener('click', () => comando('formatBlock', 'p'));
$('btnLista').addEventListener('click', () => comando('insertUnorderedList'));
$('btnMarca').addEventListener('click', marcar);
$('btnTraduzir').addEventListener('click', () => comErro(traduzir));
$('corTexto').addEventListener('input', (e) => comando('foreColor', e.target.value));
$('fonte').addEventListener('change', (e) => comando('fontName', e.target.value));
$('tamanhoFonte').addEventListener('change', (e) => comando('fontSize', e.target.value));
document.querySelector('.notas-formato').addEventListener('mousedown', (e) => {
  guardarFaixa();
  if (e.target.closest('button')) e.preventDefault();
});
btnQuebra.addEventListener('click', () => aplicarQuebra(btnQuebra.getAttribute('aria-pressed') !== 'true'));
busca.addEventListener('input', desenhar);
texto.addEventListener('input', agendarStatus);
texto.addEventListener('keyup', guardarFaixa);
texto.addEventListener('mouseup', guardarFaixa);
nome.addEventListener('input', () => { aoMudarNome(nome.value); agendarStatus(); });
buscaTexto.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); proxima(); } });
arquivoLocal.addEventListener('change', () => {
  const arquivo = arquivoLocal.files && arquivoLocal.files[0];
  arquivoLocal.value = '';
  comErro(() => abrirLocal(arquivo));
});
texto.addEventListener('keydown', (e) => {
  if (e.key !== 'Tab' || e.ctrlKey || e.altKey || e.metaKey) return;
  e.preventDefault();
  document.execCommand('insertText', false, '    ');
  agendarStatus();
});
document.addEventListener('keydown', (e) => {
  if (atalhoEdicao(e)) return;
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
  const tecla = e.key.toLowerCase();
  if (tecla === 's' && e.shiftKey) {
    e.preventDefault();
    nome.focus();
    nome.select();
  } else if (tecla === 's') {
    e.preventDefault();
    comErro(salvar);
  } else if (tecla === 'n') {
    e.preventDefault();
    comErro(novo);
  } else if (tecla === 'o') {
    e.preventDefault();
    escolherArquivo();
  }
});
window.addEventListener('beforeunload', (e) => {
  if (!alterado()) return;
  e.preventDefault();
  e.returnValue = '';
});

const NOMES_TEMA = { gurim: 'Gurim', claro: 'Claro', vidro: 'Vidro' };
const ORDEM_TEMA = ['gurim', 'claro', 'vidro'];

function aplicarTema(tema) {
  if (window.__gurimAparencia) return; // na janela do Gurim, o tema é o do sistema
  const valido = ORDEM_TEMA.includes(tema) ? tema : 'gurim';
  document.documentElement.dataset.tema = valido;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = valido === 'gurim' ? '#0a1430' : '#ffffff';
  const botao = $('tema');
  if (botao) botao.textContent = NOMES_TEMA[valido];
  try { localStorage.setItem('gurim-notas-tema', valido); } catch { /* vale só nesta página */ }
}

async function carregarTema() {
  if (window.__gurimAparencia) return;
  const dados = await get('/api/aparencia');
  aplicarTema(dados.tema);
}

async function salvarTema() {
  const atual = document.documentElement.dataset.tema || 'gurim';
  const proximo = ORDEM_TEMA[(ORDEM_TEMA.indexOf(atual) + 1) % ORDEM_TEMA.length];
  aplicarTema(proximo);
  await put('/api/aparencia', { tema: proximo });
}

iniciarCodigo({
  texto,
  atualizar: agendarStatus,
  post,
  criar: h,
});
iniciarEdicao({
  el: texto,
  plano: textoPlano,
  definir: definirConteudo,
  temFormato,
  nomeArquivo: () => nomeArquivo(nomeAtual()),
  pasta: () => pasta.textContent,
  atualizar: atualizarStatus,
  focar: focarEditor,
  abrirNota,
  lista: () => notas,
  selecao: selecaoCodigo,
  selecionarFora: selecionarCodigo,
  aoLeitura: definirLeitura,
});
document.execCommand('styleWithCSS', false, true);
aplicarQuebra(localStorage.getItem('gurim-notas-quebra') !== '0');
aplicarTema(document.documentElement.dataset.tema || 'gurim');
$('tema').addEventListener('click', () => comErro(salvarTema));
atualizarStatus();
comErro(recarregarLista);
comErro(recarregarAdesivas);
// Fechar uma nota na área de trabalho muda o estado dela: a lista acompanha.
setInterval(() => { if (!document.hidden) recarregarAdesivas().catch(() => {}); }, 3000);
comErro(carregarTema);
focarEditor();
window.gurimAbrirDisco = (dados) => comErro(() => abrirDisco(dados));
window.gurimDiscoSalvo = (r) => { const f = esperaDisco; esperaDisco = null; if (f) f(r); };
window.gurimAviso = (recado) => toast(recado, 'erro');
if (ponte) ponte.postMessage(JSON.stringify({ acao: 'pronta' }));
