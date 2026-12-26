// Edição e busca no estilo do manual do Notepad++ (npp-user-manual.org), feitas neste editor.
import { confirmar, h, modal, post, toast } from '/assets/js/ui.js';

let ctx = null;
let leitura = false;
let sobrescrever = false;
let eol = 'lf';
let marcas = new Set();
let canto = null;
let colunaFixa = null;
let historico = [];
let ultima = {
  busca: '', troca: '', modo: 'normal', caixa: false, palavra: false, volta: true, tras: false, na_selecao: false,
};

const EOL = { lf: 'Unix (LF)', crlf: 'Windows (CR LF)', cr: 'Macintosh (CR)' };
const NAO_MUDA = new Set(['localizar', 'contar', 'marcar', 'ir', 'chave', 'selecionar-chave', 'eol-windows', 'eol-unix', 'eol-mac']);

function plano() {
  return ctx.plano();
}

function offsets() {
  if (typeof ctx.selecao === 'function') {
    const fora = ctx.selecao();
    if (fora && Number.isInteger(fora.inicio) && Number.isInteger(fora.fim)) return fora;
  }
  const texto = plano();
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount) return { inicio: texto.length, fim: texto.length };
  const range = sel.getRangeAt(0);
  if (!ctx.el.contains(range.commonAncestorContainer)) return { inicio: texto.length, fim: texto.length };
  const pre = range.cloneRange();
  pre.selectNodeContents(ctx.el);
  pre.setEnd(range.startContainer, range.startOffset);
  const inicio = Math.min(pre.toString().length, texto.length);
  const fim = Math.min(inicio + range.toString().length, texto.length);
  return { inicio, fim };
}

function selecionar(inicio, fim = inicio) {
  if (typeof ctx.selecionarFora === 'function' && ctx.selecionarFora(inicio, fim)) return;
  ctx.focar();
  if (ctx.temFormato()) {
    const a = pontoNoTexto(inicio);
    const b = pontoNoTexto(fim);
    if (!a || !b) return;
    const range = document.createRange();
    range.setStart(a.node, a.off);
    range.setEnd(b.node, b.off);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    return;
  }
  if (!ctx.el.firstChild) ctx.el.appendChild(document.createTextNode(plano()));
  const no = ctx.el.firstChild;
  if (!no || no.nodeType !== 3) return;
  const a = Math.max(0, Math.min(inicio, no.length));
  const b = Math.max(a, Math.min(fim, no.length));
  const range = document.createRange();
  range.setStart(no, a);
  range.setEnd(no, b);
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
}

function pontoNoTexto(offset) {
  const walker = document.createTreeWalker(ctx.el, NodeFilter.SHOW_TEXT);
  let visto = 0;
  let ultimo = null;
  let node = walker.nextNode();
  while (node) {
    const tam = node.nodeValue.length;
    if (visto + tam >= offset) return { node, off: offset - visto };
    visto += tam;
    ultimo = node;
    node = walker.nextNode();
  }
  if (ultimo) return { node: ultimo, off: ultimo.nodeValue.length };
  return null;
}

function linhaColuna(pos = offsets().inicio) {
  const texto = plano();
  const corte = texto.lastIndexOf('\n', pos - 1);
  return { linha: texto.slice(0, pos).split('\n').length - 1, coluna: pos - corte - 1 };
}

function selecionarLinha(numero) {
  const linhas = plano().split('\n');
  const i = Math.max(0, Math.min(numero - 1, linhas.length - 1));
  const ini = linhas.slice(0, i).reduce((soma, linha) => soma + linha.length + 1, 0);
  selecionar(ini, ini + linhas[i].length);
}

function selecionarFaixaDeLinhas(a, b) {
  const linhas = plano().split('\n');
  const ini = linhas.slice(0, a).reduce((soma, linha) => soma + linha.length + 1, 0);
  const fim = linhas.slice(0, b).reduce((soma, linha) => soma + linha.length + 1, 0) - 1;
  selecionar(ini, Math.max(ini, fim));
}

export function posicao() {
  const o = offsets();
  const pos = linhaColuna(o.inicio);
  return { linha: pos.linha + 1, coluna: pos.coluna + 1, selecao: o.fim - o.inicio, sobrescrever, leitura, marcas: marcas.size, eol, eolNome: EOL[eol] };
}

// Abas do NotePad: marcadores, fim de linha e "só leitura" são de cada aba.
export function estadoEdicao() {
  return { marcas: new Set(marcas), eol, leitura };
}

export function restaurarEdicao(e = {}) {
  marcas = new Set(e.marcas || []);
  canto = null;
  colunaFixa = null;
  eol = e.eol || 'lf';
  leitura = Boolean(e.leitura);
  ctx.el.contentEditable = leitura ? 'false' : 'true';
  if (typeof ctx.aoLeitura === 'function') ctx.aoLeitura(leitura);
}

export function textoParaBaixar(texto) {
  if (eol === 'crlf') return texto.replace(/\n/g, '\r\n');
  if (eol === 'cr') return texto.replace(/\n/g, '\r');
  return texto;
}

export function limparMarcas() {
  marcas = new Set();
  canto = null;
  colunaFixa = null;
}

async function copiarTexto(valor) {
  const escrito = String(valor ?? '');
  let copiou = false;
  try {
    await navigator.clipboard.writeText(escrito);
    copiou = true;
  } catch { /* a área de transferência da janela pode recusar */ }
  if (!copiou) {
    const ta = h('textarea');
    ta.value = escrito;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.append(ta);
    ta.focus();
    ta.select();
    copiou = document.execCommand('copy');
    ta.remove();
  }
  if (escrito) historico = [escrito, ...historico.filter((item) => item !== escrito)].slice(0, 10);
  if (!copiou) throw new Error('Não consegui copiar.');
  toast('Copiado.', 'ok');
}

async function puro() {
  if (!ctx.temFormato()) return true;
  const ok = await confirmar('Texto puro', 'Esta ação trabalha no texto puro e tira a formatação da nota.', 'Continuar');
  if (!ok) return false;
  ctx.definir(plano(), false);
  return true;
}

async function pedir(acao, opcoes = {}) {
  const muda = !NAO_MUDA.has(acao);
  if (leitura && muda) throw new Error('A nota está só para leitura.');
  if (muda && !(await puro())) return null;
  const o = offsets();
  const antes = plano();
  const r = await post('/api/edicao', {
    acao,
    texto: antes,
    inicio: o.inicio,
    fim: o.fim,
    opcoes: { nome: ctx.nomeArquivo(), ...opcoes },
  });
  if (r.texto !== antes) ctx.definir(r.texto, false);
  if (Array.isArray(r.marcas)) marcas = new Set(r.marcas);
  else if (r.texto !== antes) marcas = new Set();
  if (r.eol) eol = r.eol;
  selecionar(r.inicio || 0, r.fim || 0);
  ctx.atualizar();
  if (r.aviso) toast(r.aviso, String(r.aviso).startsWith('Não encontrei') ? 'erro' : 'ok');
  return r;
}

function inserir(valor) {
  if (leitura) throw new Error('A nota está só para leitura.');
  ctx.focar();
  if (ctx.temFormato()) {
    document.execCommand('insertText', false, valor);
    ctx.atualizar();
    return;
  }
  const texto = plano();
  const o = offsets();
  let fim = o.fim;
  if (sobrescrever && o.inicio === o.fim) {
    let i = o.inicio;
    let falta = valor.length;
    while (falta > 0 && i < texto.length && texto[i] !== '\n') {
      i += 1;
      falta -= 1;
    }
    fim = i;
  }
  ctx.definir(texto.slice(0, o.inicio) + valor + texto.slice(fim), false);
  selecionar(o.inicio + valor.length);
  ctx.atualizar();
}

function grade(titulo, itens) {
  return h('section', { class: 'edicao-grupo' },
    h('h4', null, titulo),
    h('div', { class: 'edicao-botoes' }, itens.filter(Boolean).map(([rotulo, acao]) => h('button', {
      type: 'button', class: 'btn btn-sm',
      onclick: async (ev) => {
        const botao = ev.currentTarget;
        botao.disabled = true;
        try { await acao(); } catch (e) { toast(e.message || 'Não foi possível concluir.', 'erro'); } finally { botao.disabled = false; }
      },
    }, rotulo))));
}

function caixa(titulo, grupos, largo = false) {
  modal({ titulo, largo, corpo: h('div', { class: 'edicao-grupos' }, grupos) });
}

function opcao(rotulo, valor, tipo, marcado) {
  const inp = h('input', { type: tipo });
  if (tipo === 'checkbox') inp.checked = !!valor;
  else inp.value = valor ?? '';
  if (marcado) inp.checked = true;
  return { inp, el: h('label', { class: `campo ${tipo === 'checkbox' ? 'check' : 'larg'}` }, tipo === 'checkbox' ? [inp, h('span', null, rotulo)] : [h('span', null, rotulo), inp]) };
}

function escolha(rotulo, pares, atual) {
  const sel = h('select', null, pares.map(([valor, nome]) => h('option', { value: valor, selected: valor === atual }, nome)));
  return { sel, el: h('label', { class: 'campo larg' }, h('span', null, rotulo), sel) };
}

export function abrirBusca(substituir = false) {
  const o = offsets();
  const trecho = plano().slice(o.inicio, o.fim);
  if (trecho && trecho.length <= 200 && !trecho.includes('\n')) ultima.busca = trecho;
  const busca = opcao('Localizar', ultima.busca, 'text');
  const troca = opcao('Substituir por', ultima.troca, 'text');
  const caixaOp = opcao('Diferenciar maiúsculas', ultima.caixa, 'checkbox');
  const palavra = opcao('Palavra inteira', ultima.palavra, 'checkbox');
  const volta = opcao('Voltar ao início', ultima.volta, 'checkbox');
  const tras = opcao('Para trás', ultima.tras, 'checkbox');
  const naSelecao = opcao('Na seleção', ultima.na_selecao, 'checkbox');
  const modo = escolha('Modo', [['normal', 'Normal'], ['estendido', 'Estendido (\\n \\t \\x)'], ['regex', 'Expressão regular']], ultima.modo);
  const ler = () => {
    ultima = {
      busca: busca.inp.value,
      troca: troca.inp.value,
      caixa: caixaOp.inp.checked,
      palavra: palavra.inp.checked,
      volta: volta.inp.checked,
      tras: tras.inp.checked,
      na_selecao: naSelecao.inp.checked,
      modo: modo.sel.value,
    };
    return ultima;
  };
  modal({
    titulo: substituir ? 'Substituir' : 'Localizar',
    corpo: h('div', null, busca.el, substituir ? troca.el : null, modo.el, caixaOp.el, palavra.el, volta.el, tras.el, naSelecao.el,
      h('small', null, 'Normal é texto literal. Estendido entende \\n, \\r, \\t, \\x20, \\u263A, \\d032, \\o040 e \\b00100000. A expressão regular é a do Python, não a Boost do Notepad++.')),
    acoes: [
      { rotulo: 'Fechar' },
      { rotulo: 'Contar', acao: async () => { await pedir('contar', ler()); return false; } },
      { rotulo: 'Marcar linhas', acao: async () => { await pedir('marcar', ler()); return false; } },
      { rotulo: 'Nas notas', acao: async (fechar) => { fechar(); await buscarNotas(ler()); return false; } },
      substituir ? { rotulo: 'Substituir', acao: async () => { await pedir('substituir', ler()); return false; } } : null,
      substituir ? { rotulo: 'Substituir tudo', tipo: 'btn-primary', acao: async () => { await pedir('substituir-tudo', ler()); return false; } } : null,
      { rotulo: 'Próxima', tipo: 'btn-primary', acao: async () => { await pedir('localizar', ler()); return false; } },
    ].filter(Boolean),
  });
}

async function buscarNotas(opcoes) {
  const r = await post('/api/edicao/notas', { opcoes });
  if (r.aviso) toast(r.aviso, r.resultados.length ? 'ok' : 'erro');
  modal({
    titulo: 'Nas notas',
    largo: true,
    corpo: r.resultados.length
      ? h('div', { class: 'edicao-resultados' }, r.resultados.map((item) => h('button', {
        type: 'button', class: 'notas-item',
        onclick: async () => {
          await ctx.abrirNota(item.nome);
          selecionarLinha(item.linha);
        },
      }, h('b', null, `${item.nome}:${item.linha}`), h('small', null, item.trecho))))
      : h('p', null, 'Nenhuma ocorrência na pasta de notas.'),
  });
}

function caixaCaixa() {
  const itens = [
    ['MAIÚSCULAS', () => pedir('maiusculas')],
    ['minúsculas', () => pedir('minusculas')],
    ['Título', () => pedir('titulo')],
    ['Título mantendo o resto', () => pedir('titulo-mistura')],
    ['Frase', () => pedir('frase')],
    ['Frase mantendo o resto', () => pedir('frase-mistura')],
    ['iNVERTER', () => pedir('inverter')],
    ['Aleatório', () => pedir('aleatorio')],
  ];
  caixa('Converter caixa', [grade('No trecho selecionado', itens)]);
}

function caixaLinhas() {
  const coluna = opcao('Dividir na coluna', '80', 'text');
  caixa('Linhas', [
    grade('Ordem e cópia', [
      ['Duplicar linha', () => pedir('duplicar')],
      ['Subir', () => pedir('subir')],
      ['Descer', () => pedir('descer')],
      ['Inverter ordem', () => pedir('inverter-ordem')],
      ['Ordem aleatória', () => pedir('aleatorizar')],
      ['Ordenar…', abrirOrdem],
    ]),
    grade('Limpar', [
      ['Tirar duplicadas', () => pedir('remover-duplicadas')],
      ['Tirar duplicadas seguidas', () => pedir('remover-seguidas')],
      ['Tirar linhas vazias', () => pedir('remover-vazias')],
      ['Tirar linhas em branco', () => pedir('remover-em-branco')],
      ['Juntar linhas', () => pedir('juntar')],
      ['Recortar linha', recortarLinha],
      ['Apagar linha', apagarLinha],
    ]),
    h('div', { class: 'edicao-grupo' }, coluna.el, h('button', {
      type: 'button', class: 'btn btn-sm', onclick: () => pedir('dividir', { coluna: coluna.inp.value || '80' }),
    }, 'Dividir linhas')),
  ]);
}

function abrirOrdem() {
  const modo = escolha('Ordem', [
    ['lex-asc', 'Lexicográfica A–Z'],
    ['lex-desc', 'Lexicográfica Z–A'],
    ['lex-ci-asc', 'Ignorando caixa A–Z'],
    ['lex-ci-desc', 'Ignorando caixa Z–A'],
    ['local-asc', 'Local, números como inteiros'],
    ['local-desc', 'Local, decrescente'],
    ['int-asc', 'Como inteiros, crescente'],
    ['int-desc', 'Como inteiros, decrescente'],
    ['dec-virgula-asc', 'Decimal com vírgula, crescente'],
    ['dec-ponto-asc', 'Decimal com ponto, crescente'],
    ['dec-virgula-desc', 'Decimal com vírgula, decrescente'],
    ['dec-ponto-desc', 'Decimal com ponto, decrescente'],
    ['tamanho-asc', 'Pelo tamanho, curto primeiro'],
    ['tamanho-desc', 'Pelo tamanho, longo primeiro'],
  ], 'lex-asc');
  modal({
    titulo: 'Ordenar linhas',
    corpo: h('div', null, modo.el, h('small', null, 'Sem seleção, ordena a nota inteira. Com seleção, só as linhas tocadas. A ordem inteira segue o exemplo do manual: 100 com um espaço vem antes de 10 com dois, e 1000 sem espaço fica por último.')),
    acoes: [{ rotulo: 'Voltar' }, { rotulo: 'Ordenar', tipo: 'btn-primary', acao: () => pedir('ordenar', { modo: modo.sel.value }) }],
  });
}

function caixaEspacos() {
  caixa('Espaços e tabulações', [grade('A tabulação vale 4 colunas', [
    ['Aumentar recuo', () => pedir('aumentar')],
    ['Diminuir recuo', () => pedir('diminuir')],
    ['Aparar no fim', () => pedir('aparar-fim')],
    ['Aparar no início', () => pedir('aparar-inicio')],
    ['Aparar nos dois lados', () => pedir('aparar-ambos')],
    ['Fim de linha vira espaço', () => pedir('fim-para-espaco')],
    ['Aparar e fim de linha vira espaço', () => pedir('aparar-e-espaco')],
    ['Tabulação vira espaço', () => pedir('tab-para-espaco')],
    ['Espaço vira tabulação', () => pedir('espaco-para-tab')],
    ['Espaço do início vira tabulação', () => pedir('espaco-para-tab-inicio')],
  ])]);
}

function caixaColuna() {
  const peca = opcao('Texto em cada linha', '', 'text');
  const inicial = opcao('Número inicial', '1', 'text');
  const passo = opcao('Somar', '1', 'text');
  const repetir = opcao('Repetir cada número', '1', 'text');
  const formato = escolha('Formato', [['dec', 'Decimal'], ['hex', 'Hexadecimal'], ['oct', 'Octal'], ['bin', 'Binário']], 'dec');
  const leading = escolha('Preencher', [['nada', 'Nada'], ['zeros', 'Zeros'], ['espacos', 'Espaços']], 'nada');
  const maiusculo = opcao('Hexadecimal em maiúsculas', true, 'checkbox');
  modal({
    titulo: 'Editor de coluna',
    corpo: h('div', null,
      h('p', null, 'O texto ou o número entra na coluna do cursor, em cada linha da seleção. Sem seleção, entra na linha do cursor. Se a linha for curta, entram espaços até a coluna.'),
      peca.el, inicial.el, passo.el, repetir.el, formato.el, leading.el, maiusculo.el),
    acoes: [
      { rotulo: 'Voltar' },
      { rotulo: 'Inserir texto', acao: () => pedir('coluna-texto', { peca: peca.inp.value, coluna: colunaFixa ?? '' }) },
      { rotulo: 'Inserir números', tipo: 'btn-primary', acao: () => pedir('coluna-numeros', {
        inicial: inicial.inp.value, passo: passo.inp.value, repetir: repetir.inp.value,
        formato: formato.sel.value, leading: leading.sel.value, maiusculo: maiusculo.inp.checked, coluna: colunaFixa ?? '',
      }) },
    ],
  });
}

function dataCurta(d = new Date()) {
  return d.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
}

function dataLonga(d = new Date()) {
  return d.toLocaleString('pt-BR', { dateStyle: 'full', timeStyle: 'short' });
}

function dataPersonalizada(modelo, d = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  const mapa = {
    yyyy: String(d.getFullYear()), yy: String(d.getFullYear()).slice(-2),
    MM: p(d.getMonth() + 1), dd: p(d.getDate()), HH: p(d.getHours()), mm: p(d.getMinutes()), ss: p(d.getSeconds()),
  };
  return String(modelo || '').replace(/yyyy|yy|MM|dd|HH|mm|ss/g, (token) => mapa[token]);
}

function caixaData() {
  const modelo = opcao('Formato', 'dd-MM-yyyy HH:mm', 'text');
  modal({
    titulo: 'Inserir data e hora',
    corpo: h('div', null, modelo.el, h('small', null, 'Os símbolos são yyyy, yy, MM, dd, HH, mm e ss. A data curta e a longa usam o formato brasileiro.')),
    acoes: [
      { rotulo: 'Voltar' },
      { rotulo: 'Personalizada', acao: () => inserir(dataPersonalizada(modelo.inp.value)) },
      { rotulo: 'Longa', acao: () => inserir(dataLonga()) },
      { rotulo: 'Curta', tipo: 'btn-primary', acao: () => inserir(dataCurta()) },
    ],
  });
}

const ENTIDADE = { 34: 'quot', 38: 'amp', 60: 'lt', 62: 'gt', 160: 'nbsp', 169: 'copy', 174: 'reg', 227: 'atilde', 231: 'ccedil', 233: 'eacute', 245: 'otilde' };
const CONTROLE = ['NUL', 'SOH', 'STX', 'ETX', 'EOT', 'ENQ', 'ACK', 'BEL', 'BS', 'TAB', 'LF', 'VT', 'FF', 'CR', 'SO', 'SI', 'DLE', 'DC1', 'DC2', 'DC3', 'DC4', 'NAK', 'SYN', 'ETB', 'CAN', 'EM', 'SUB', 'ESC', 'FS', 'GS', 'RS', 'US'];

function painelCaracteres() {
  const linhas = [];
  for (let valor = 0; valor < 256; valor += 1) {
    const ch = valor < 32 || valor === 127 ? CONTROLE[valor] || 'DEL' : String.fromCharCode(valor);
    linhas.push(h('tr', null,
      h('td', null, String(valor)),
      h('td', null, valor.toString(16).toUpperCase().padStart(2, '0')),
      h('td', null, ch),
      h('td', null, ENTIDADE[valor] ? `&${ENTIDADE[valor]};` : ''),
      h('td', null, `&#${valor};`),
      h('td', null, `&#x${valor.toString(16)};`),
      h('td', null, h('button', {
        type: 'button', class: 'btn btn-sm',
        onclick: () => {
          if (valor === 0) throw new Error('O caractere nulo não entra numa nota.');
          inserir(String.fromCharCode(valor));
        },
      }, 'Inserir'))));
  }
  modal({
    titulo: 'Painel de caracteres',
    largo: true,
    corpo: h('div', { class: 'tabela-rolagem' }, h('table', { class: 'tabela' },
      h('thead', null, h('tr', null, ['Valor', 'Hex', 'Caractere', 'HTML', 'Decimal', 'Hexadecimal', ''].map((t) => h('th', null, t)))),
      h('tbody', null, linhas))),
  });
}

function caixaMarcadores() {
  caixa('Marcadores', [grade('Linhas marcadas', [
    ['Marcar ou desmarcar', alternarMarca],
    ['Próximo', () => irMarca(1)],
    ['Anterior', () => irMarca(-1)],
    ['Limpar', () => { marcas.clear(); ctx.atualizar(); toast('Marcadores limpos.', 'ok'); }],
    ['Inverter', inverterMarcas],
    ['Copiar linhas', async () => {
      if (!marcas.size) throw new Error('Não há marcador.');
      await copiarTexto(linhasDasMarcas().join('\n'));
    }],
    ['Recortar linhas', recortarMarcas],
    ['Colar por cima', colarNasMarcas],
    ['Apagar marcadas', () => filtrarMarcas(true)],
    ['Apagar as outras', () => filtrarMarcas(false)],
  ])]);
}

function alternarMarca() {
  const i = linhaColuna().linha;
  if (marcas.has(i)) marcas.delete(i);
  else marcas.add(i);
  ctx.atualizar();
  toast(marcas.has(i) ? 'Linha marcada.' : 'Marca retirada.', 'ok');
}

function irMarca(passo) {
  const lista = [...marcas].sort((a, b) => a - b);
  if (!lista.length) throw new Error('Não há marcador.');
  const atual = linhaColuna().linha;
  const alvo = passo > 0
    ? lista.find((n) => n > atual) ?? lista[0]
    : [...lista].reverse().find((n) => n < atual) ?? lista[lista.length - 1];
  selecionarLinha(alvo + 1);
  ctx.atualizar();
}

function linhasDasMarcas() {
  const linhas = plano().split('\n');
  return [...marcas].sort((a, b) => a - b).filter((i) => i >= 0 && i < linhas.length).map((i) => linhas[i]);
}

async function recortarMarcas() {
  if (!(await puro())) return;
  const texto = linhasDasMarcas().join('\n');
  if (!texto) throw new Error('Não há marcador.');
  await copiarTexto(texto);
  filtrarMarcas(true, true);
}

async function colarNasMarcas() {
  if (!(await puro())) return;
  if (!marcas.size) throw new Error('Não há marcador.');
  let valor = historico[0] || '';
  try { valor = await navigator.clipboard.readText(); } catch { /* fica o histórico */ }
  const uma = valor.replace(/\r?\n/g, ' ').replace(/ $/g, '');
  const linhas = plano().split('\n');
  marcas.forEach((i) => { if (linhas[i] != null) linhas[i] = uma; });
  ctx.definir(linhas.join('\n'), false);
  ctx.atualizar();
}

function filtrarMarcas(apagarMarcadas, jaPuro = false) {
  const seguir = () => {
    const linhas = plano().split('\n');
    const novas = linhas.filter((_, i) => apagarMarcadas ? !marcas.has(i) : marcas.has(i));
    ctx.definir((novas.length ? novas : ['']).join('\n'), false);
    marcas = new Set(apagarMarcadas ? [] : novas.map((_, i) => i));
    ctx.atualizar();
  };
  if (jaPuro) seguir();
  else puro().then((ok) => { if (ok) seguir(); });
}

function inverterMarcas() {
  const total = plano().split('\n').length;
  const novas = new Set();
  for (let i = 0; i < total; i += 1) if (!marcas.has(i)) novas.add(i);
  marcas = novas;
  ctx.atualizar();
  toast(`${marcas.size} ${marcas.size === 1 ? 'linha marcada' : 'linhas marcadas'}.`, 'ok');
}

async function recortarLinha() {
  if (!(await puro())) return;
  const linhas = plano().split('\n');
  const i = Math.min(linhaColuna().linha, linhas.length - 1);
  await copiarTexto(linhas[i]);
  linhas.splice(i, 1);
  ctx.definir((linhas.length ? linhas : ['']).join('\n'), false);
  selecionarLinha(Math.min(i, linhas.length - 1) + 1);
  marcas = new Set();
  ctx.atualizar();
}

async function apagarLinha() {
  if (!(await puro())) return;
  const linhas = plano().split('\n');
  const i = Math.min(linhaColuna().linha, linhas.length - 1);
  linhas.splice(i, 1);
  ctx.definir((linhas.length ? linhas : ['']).join('\n'), false);
  selecionarLinha(Math.min(i, Math.max(linhas.length - 1, 0)) + 1);
  marcas = new Set();
  ctx.atualizar();
}

function redigir(ch) {
  const o = offsets();
  if (o.inicio === o.fim) throw new Error('Selecione o trecho a redigir.');
  const texto = plano();
  const miolo = texto.slice(o.inicio, o.fim).replace(/[^\n]/g, ch);
  ctx.definir(texto.slice(0, o.inicio) + miolo + texto.slice(o.fim), false);
  selecionar(o.inicio, o.inicio + miolo.length);
  ctx.atualizar();
}

function inicioFim(coluna) {
  const pos = linhaColuna();
  if (!canto || canto.modo !== coluna) {
    canto = { linha: pos.linha, coluna: pos.coluna, modo: coluna };
    toast(coluna ? 'Canto da coluna marcado. Vá ao outro canto e use o comando de novo.' : 'Início da seleção marcado. Vá ao fim e use o comando de novo.', 'ok');
    return;
  }
  const topo = canto.linha < pos.linha || (canto.linha === pos.linha && canto.coluna <= pos.coluna) ? canto : pos;
  const base = topo === canto ? pos : canto;
  const esquerda = Math.min(canto.coluna, pos.coluna);
  canto = null;
  const linhas = plano().split('\n');
  const ate = (i) => linhas.slice(0, i).reduce((s, l) => s + l.length + 1, 0);
  if (coluna) {
    colunaFixa = esquerda;
    const a = Math.min(topo.linha, base.linha);
    const b = Math.max(topo.linha, base.linha);
    selecionarFaixaDeLinhas(a, b + 1);
    toast(`Coluna ${esquerda + 1} nas linhas ${a + 1}–${b + 1}. O editor de coluna usa essa coluna.`, 'ok');
    return;
  }
  const inicio = ate(topo.linha) + Math.min(topo.coluna, linhas[topo.linha]?.length || 0);
  const fim = ate(base.linha) + Math.min(base.coluna, linhas[base.linha]?.length || 0);
  selecionar(inicio, Math.max(inicio, fim));
}

function completarPalavra() {
  const texto = plano();
  const o = offsets();
  const antes = texto.slice(0, o.inicio);
  const achou = antes.match(/[\p{L}\p{N}_]+$/u);
  if (!achou) throw new Error('Não há uma palavra para completar.');
  const prefixo = achou[0];
  const palavras = [...new Set(texto.match(/[\p{L}\p{N}_]{2,}/gu) || [])]
    .filter((p) => p.startsWith(prefixo) && p !== prefixo)
    .sort((a, b) => a.localeCompare(b, 'pt-BR'))
    .slice(0, 40);
  if (!palavras.length) throw new Error('Nenhuma palavra do texto completa esse começo.');
  modal({
    titulo: 'Completar palavra',
    corpo: h('div', { class: 'edicao-botoes' }, palavras.map((p) => h('button', {
      type: 'button', class: 'btn btn-sm',
      onclick: () => {
        const atual = plano();
        const agora = offsets();
        const pedaco = atual.slice(0, agora.inicio).match(/[\p{L}\p{N}_]+$/u);
        if (!pedaco) return;
        const ini = agora.inicio - pedaco[0].length;
        ctx.definir(atual.slice(0, ini) + p + atual.slice(agora.fim), false);
        selecionar(ini + p.length);
        ctx.atualizar();
      },
    }, p))),
  });
}

async function abrirPelaSelecao() {
  const o = offsets();
  const nome = plano().slice(o.inicio, o.fim).trim();
  if (!nome || nome.includes('/') || nome.includes('\\')) throw new Error('Selecione o nome de uma nota desta pasta.');
  const lista = ctx.lista();
  const achou = lista.find((n) => n.nome === nome || n.nome.replace(/\.(txt|html)$/i, '') === nome);
  if (!achou) throw new Error('Não há uma nota salva com esse nome.');
  await ctx.abrirNota(achou.nome);
}

function historicoCaixa() {
  if (!historico.length) throw new Error('Ainda não copiei nada nesta sessão.');
  modal({
    titulo: 'Histórico da área de transferência',
    corpo: h('div', { class: 'edicao-resultados' }, historico.map((item) => h('button', {
      type: 'button', class: 'notas-item', onclick: () => inserir(item),
    }, h('small', null, item.slice(0, 180))))),
  });
}

function alternarLeitura() {
  leitura = !leitura;
  ctx.el.contentEditable = leitura ? 'false' : 'true';
  if (typeof ctx.aoLeitura === 'function') ctx.aoLeitura(leitura);
  ctx.atualizar();
  toast(leitura ? 'Nota só para leitura.' : 'Dá para editar de novo.', 'ok');
}

function caminhoNota() {
  const pasta = (ctx.pasta() || '').trim();
  const nome = ctx.nomeArquivo();
  if (!pasta) throw new Error('A pasta das notas ainda não apareceu.');
  return { pasta, nome, caminho: `${pasta.replace(/\/$/, '')}/${nome}` };
}

export function abrirEdicao() {
  caixa('Edição', [
    grade('Comandos gerais', [
      ['Desfazer', () => document.execCommand('undo')],
      ['Refazer', () => document.execCommand('redo')],
      ['Recortar', () => document.execCommand('cut')],
      ['Copiar', () => document.execCommand('copy')],
      ['Colar', () => document.execCommand('paste')],
      ['Apagar seleção', () => document.execCommand('delete')],
      ['Selecionar tudo', () => document.execCommand('selectAll')],
      [leitura ? 'Liberar edição' : 'Só leitura', alternarLeitura],
    ]),
    grade('Seleção, data e arquivo', [
      ['Início/fim da seleção', () => inicioFim(false)],
      ['Início/fim da coluna', () => inicioFim(true)],
      ['Inserir data…', caixaData],
      ['Copiar nome', () => copiarTexto(caminhoNota().nome)],
      ['Copiar caminho', () => copiarTexto(caminhoNota().caminho)],
      ['Copiar pasta', () => copiarTexto(caminhoNota().pasta)],
      ['Abrir nota da seleção', abrirPelaSelecao],
    ]),
    grade('Texto', [
      ['Caixa…', caixaCaixa],
      ['Linhas…', caixaLinhas],
      ['Espaços…', caixaEspacos],
      ['Comentar linha', () => pedir('comentar')],
      ['Descomentar linha', () => pedir('descomentar')],
      ['Comentar bloco', () => pedir('comentar-bloco')],
      ['Descomentar bloco', () => pedir('descomentar-bloco')],
      ['Fim Windows (CR LF)', () => pedir('eol-windows')],
      ['Fim Unix (LF)', () => pedir('eol-unix')],
      ['Fim Macintosh (CR)', () => pedir('eol-mac')],
      ['Editor de coluna…', caixaColuna],
      ['Painel de caracteres', painelCaracteres],
      ['Completar palavra', completarPalavra],
      ['Redigir com bloco', async () => { if (await puro()) redigir('█'); }],
      ['Redigir com bola', async () => { if (await puro()) redigir('●'); }],
      ['Histórico da área de transferência', historicoCaixa],
      [sobrescrever ? 'Voltar a inserir' : 'Sobrescrever (Insert)', () => { sobrescrever = !sobrescrever; ctx.atualizar(); }],
    ]),
    grade('Busca', [
      ['Localizar…', () => abrirBusca(false)],
      ['Substituir…', () => abrirBusca(true)],
      ['Próxima (F3)', () => repetir(false)],
      ['Anterior (Shift+F3)', () => repetir(true)],
      ['Ir para…', caixaIr],
      ['Chave correspondente', () => pedir('chave')],
      ['Selecionar entre () [] {}', () => pedir('selecionar-chave')],
      ['Marcadores…', caixaMarcadores],
    ]),
  ], true);
}

function caixaIr() {
  const numero = opcao('Número', String(linhaColuna().linha + 1), 'text');
  const destino = escolha('Destino', [['linha', 'Linha (a primeira é 1)'], ['deslocamento', 'Deslocamento (o primeiro é 0)']], 'linha');
  modal({
    titulo: 'Ir para',
    corpo: h('div', null, destino.el, numero.el, h('small', null, 'O deslocamento conta caracteres, não bytes.')),
    acoes: [{ rotulo: 'Voltar' }, { rotulo: 'Ir', tipo: 'btn-primary', acao: () => pedir('ir', { destino: destino.sel.value, numero: numero.inp.value }) }],
  });
}

async function repetir(tras) {
  if (!ultima.busca) {
    abrirBusca(false);
    return;
  }
  await pedir('localizar', { ...ultima, tras });
}

function palavraNoCursor() {
  const texto = plano();
  const o = offsets();
  if (o.inicio !== o.fim) return texto.slice(o.inicio, o.fim);
  const antes = texto.slice(0, o.inicio);
  const depois = texto.slice(o.inicio);
  const esq = (antes.match(/[\p{L}\p{N}_]+$/u) || [''])[0];
  const dir = (depois.match(/^[\p{L}\p{N}_]+/u) || [''])[0];
  return esq + dir;
}

export function atalhoEdicao(e) {
  if (!ctx) return false;
  const tecla = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && !e.altKey && tecla === 'f' && !e.shiftKey) {
    e.preventDefault();
    abrirBusca(false);
    return true;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && tecla === 'h') {
    e.preventDefault();
    abrirBusca(true);
    return true;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && tecla === 'g') {
    e.preventDefault();
    caixaIr();
    return true;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key === 'F3') {
    e.preventDefault();
    const termo = palavraNoCursor();
    if (!termo) return true;
    ultima = { ...ultima, busca: termo, tras: e.shiftKey };
    pedir('localizar', ultima).catch((err) => toast(err.message, 'erro'));
    return true;
  }
  return false;
}

export function iniciarEdicao(contexto) {
  ctx = contexto;
  document.getElementById('btnEdicao')?.addEventListener('click', abrirEdicao);
  ctx.el.addEventListener('beforeinput', (e) => {
    if (leitura) {
      e.preventDefault();
      return;
    }
    if (!sobrescrever || e.inputType !== 'insertText' || !e.data) return;
    const o = offsets();
    if (o.inicio !== o.fim) return;
    const texto = plano();
    if (o.inicio >= texto.length || texto[o.inicio] === '\n') return;
    e.preventDefault();
    inserir(e.data);
  });
  ctx.el.addEventListener('keydown', (e) => {
    if (e.key === 'Insert' && !e.ctrlKey && !e.altKey && !e.metaKey) {
      e.preventDefault();
      sobrescrever = !sobrescrever;
      ctx.atualizar();
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'F3' || e.ctrlKey || e.metaKey || e.altKey) return;
    const alvo = e.target;
    if (alvo && (alvo.tagName === 'INPUT' || alvo.tagName === 'TEXTAREA') && alvo.id !== 'buscaTexto' && alvo.id !== 'codigo') return;
    e.preventDefault();
    repetir(e.shiftKey).catch((err) => toast(err.message, 'erro'));
  });
  document.addEventListener('copy', () => {
    const area = document.getElementById('codigo');
    if (area && document.activeElement === area && area.selectionStart !== area.selectionEnd) {
      const valor = area.value.slice(area.selectionStart, area.selectionEnd);
      if (valor) historico = [valor, ...historico.filter((item) => item !== valor)].slice(0, 10);
      return;
    }
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !ctx.el.contains(sel.anchorNode)) return;
    const valor = sel.toString();
    if (valor) historico = [valor, ...historico.filter((item) => item !== valor)].slice(0, 10);
  });
  ctx.el.addEventListener('keyup', () => ctx.atualizar());
  ctx.el.addEventListener('mouseup', () => ctx.atualizar());
}

export const acoes = {
  substituir: () => abrirBusca(true),
  busca: () => abrirBusca(false),
  ir: caixaIr,
  data: caixaData,
  agora: () => inserir(dataCurta()),
  caixa: caixaCaixa,
  linhas: caixaLinhas,
  espacos: caixaEspacos,
  coluna: caixaColuna,
  caracteres: painelCaracteres,
  marcadores: caixaMarcadores,
  completar: completarPalavra,
  historico: historicoCaixa,
  comentar: () => pedir('comentar'),
  descomentar: () => pedir('descomentar'),
  leitura: alternarLeitura,
  eol: (qual) => pedir(`eol-${qual}`),
  copiarNome: () => copiarTexto(caminhoNota().nome),
  copiarCaminho: () => copiarTexto(caminhoNota().caminho),
  buscaRapida: (termo, tras) => { ultima = { ...ultima, busca: termo, tras, modo: 'normal', na_selecao: false }; return pedir('localizar', ultima); },
  todas: abrirEdicao,
};
