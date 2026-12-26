// Reconhecimento de código no editor. O realce e o completar respondem na hora.
// A lista de funções vem de POST /api/codigo/funcoes, testada no Python.
const MAPA = {
  py: 'python', js: 'javascript', mjs: 'javascript', jsx: 'javascript', ts: 'javascript', tsx: 'javascript',
  css: 'css', html: 'html', xml: 'xml', svg: 'xml', json: 'json', sh: 'shell', bash: 'shell', sql: 'sql',
  c: 'c', h: 'c', cpp: 'cpp', hpp: 'cpp', cc: 'cpp', java: 'java', go: 'go', rs: 'rust', php: 'php',
  rb: 'ruby', lua: 'lua', yml: 'yaml', yaml: 'yaml', toml: 'toml', ini: 'ini', md: 'markdown',
};
const ROTULO = {
  texto: 'Texto', python: 'Python', javascript: 'JavaScript', css: 'CSS', html: 'HTML', xml: 'XML',
  json: 'JSON', shell: 'Shell', sql: 'SQL', c: 'C', cpp: 'C++', java: 'Java', go: 'Go', rust: 'Rust',
  php: 'PHP', ruby: 'Ruby', lua: 'Lua', yaml: 'YAML', toml: 'TOML', ini: 'INI', markdown: 'Markdown',
};
const FAMILIA = {
  python: 'hash', shell: 'hash', ruby: 'hash', yaml: 'hash', toml: 'hash', ini: 'ini',
  javascript: 'c', c: 'c', cpp: 'c', java: 'c', go: 'c', rust: 'c', php: 'php', css: 'css',
  sql: 'sql', lua: 'lua', html: 'html', xml: 'html', json: 'json', markdown: 'md',
};
const CHAVES = {
  python: 'False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield',
  javascript: 'async await break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null return static super switch this throw true try typeof undefined var void while with yield',
  java: 'abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for goto if implements import instanceof int interface long native new null package private protected public return short static strictfp super switch synchronized this throw throws transient true false try void volatile while',
  c: 'auto break case char const continue default do double else enum extern float for goto if inline int long register return short signed sizeof static struct switch typedef union unsigned void volatile while',
  cpp: 'auto bool break case catch char class const constexpr continue default delete do double else enum explicit export extern false float for friend goto if inline int long namespace new nullptr operator private protected public register return short signed sizeof static struct switch template this throw true try typedef typeid typename union unsigned using virtual void volatile while',
  go: 'break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var',
  rust: 'as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while',
  php: 'abstract and array as break case catch class clone const continue declare default die do echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile eval exit extends false final finally fn for foreach function global if implements include include_once instanceof insteadof interface isset list match namespace new null or print private protected public require require_once return static switch throw trait true try unset use var while xor yield',
  ruby: 'BEGIN END alias and begin break case class def defined? do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield',
  lua: 'and break do else elseif end false for function goto if in local nil not or repeat return then true until while',
  shell: 'if then else elif fi for while until do done case esac function in select time coproc',
  sql: 'select from where and or not insert into values update set delete create table view function procedure begin end as join left right inner outer on group by order having limit offset union all distinct null primary key foreign references index',
  css: '',
  html: '',
  xml: '',
  json: 'true false null',
  yaml: 'true false null yes no',
  toml: 'true false',
  ini: '',
  markdown: '',
};
const FUNCOES = {
  python: {
    print: 'print(*objetos)', len: 'len(objeto)', range: 'range(parada)', open: 'open(caminho)',
    str: 'str(objeto)', int: 'int(objeto)', list: 'list(objeto)', dict: 'dict()',
    isinstance: 'isinstance(objeto, tipo)', enumerate: 'enumerate(objeto)', zip: 'zip(*objetos)',
    sum: 'sum(objeto)', min: 'min(objeto)', max: 'max(objeto)', sorted: 'sorted(objeto)',
    type: 'type(objeto)', round: 'round(número)', abs: 'abs(número)', super: 'super()',
  },
  javascript: {
    parseInt: 'parseInt(texto)', parseFloat: 'parseFloat(texto)', isNaN: 'isNaN(valor)',
    setTimeout: 'setTimeout(função, ms)', fetch: 'fetch(url)', Number: 'Number(valor)',
    String: 'String(valor)', Object: 'Object(valor)', Array: 'Array()', JSON: 'JSON.parse(texto)',
    console: 'console.log(valor)',
  },
  php: { echo: 'echo texto', isset: 'isset(variável)', empty: 'empty(variável)', count: 'count(valor)' },
  lua: { print: 'print(...)', pairs: 'pairs(tabela)', ipairs: 'ipairs(tabela)', type: 'type(valor)', tostring: 'tostring(valor)' },
  ruby: { puts: 'puts(texto)', print: 'print(texto)', require: 'require(nome)', attr_reader: 'attr_reader(:nome)' },
  go: { println: 'println(valores)', len: 'len(valor)', make: 'make(tipo)', append: 'append(fatia, valor)', panic: 'panic(valor)' },
  rust: { println: 'println!(texto)', vec: 'vec![valores]', format: 'format!(texto)', Some: 'Some(valor)', Ok: 'Ok(valor)', Err: 'Err(erro)' },
  c: { printf: 'printf(formato)', malloc: 'malloc(tamanho)', free: 'free(ponteiro)', sizeof: 'sizeof(tipo)' },
  cpp: { printf: 'printf(formato)', std: 'std::' },
  java: { System: 'System.out.println(valor)' },
  shell: { echo: 'echo texto', cd: 'cd caminho', export: 'export NOME=valor', source: 'source arquivo' },
  sql: { count: 'count(coluna)', sum: 'sum(coluna)', avg: 'avg(coluna)', min: 'min(coluna)', max: 'max(coluna)' },
};
const VAZIAS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);
const PARES = { '(': ')', '[': ']', '{': '}', '"': '"', "'": "'" };
const PROXIMO = new Set([...')', ']', '}', '>', '"', "'", ',', ';', ':', ' ', '\n', '\t']);
const LIMITE = 200000;

let caixa;
let realce;
let area;
let listaEl;
let dicaEl;
let select;
let painel;
let funcoesEl;
let textoEl;
let atualizar = () => {};
let pedir = async () => ({ funcoes: [] });
let criar;
let ativo = false;
let linguagem = '';
let manual = false;
let ajustando = false;
let quadro = 0;
let esperaFuncoes = 0;
let sugestoes = [];
let indice = 0;
let prefixo = '';
let origemPrefixo = 0;
let dicas = [];
let dicaIndice = 0;
let pularAuto = false;

function escapar(valor) {
  return String(valor).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function sufixoDe(nome) {
  const achado = String(nome || '').toLowerCase().match(/\.([a-z0-9]+)$/);
  return achado ? achado[1] : '';
}

function pareceHtml(texto) {
  const amostra = String(texto || '').slice(0, 500).trim().toLowerCase();
  return ['<!doctype', '<html', '<head', '<script', '<style'].some((marca) => amostra.includes(marca));
}

export function detetar(nome, conteudo) {
  const suf = sufixoDe(nome);
  if (suf === 'html') return pareceHtml(conteudo) ? 'html' : '';
  return MAPA[suf] || '';
}

export function emCodigo() {
  return ativo;
}

export function linguagemAtual() {
  return ativo ? linguagem : '';
}

export function rotuloLinguagem() {
  return ativo ? (ROTULO[linguagem] || '') : '';
}

export function textoDoCodigo() {
  return ativo ? area.value.replace(/\r\n/g, '\n').replace(/\r/g, '\n') : '';
}

export function selecaoCodigo() {
  if (!ativo) return null;
  return { inicio: area.selectionStart, fim: area.selectionEnd };
}

export function selecionarCodigo(inicio, fim = inicio) {
  if (!ativo) return false;
  const n = area.value.length;
  const a = Math.max(0, Math.min(inicio, n));
  const b = Math.max(a, Math.min(fim, n));
  area.focus();
  area.setSelectionRange(a, b);
  return true;
}

export function textoSelecionado() {
  if (!ativo || area.selectionStart === area.selectionEnd) return '';
  return area.value.slice(area.selectionStart, area.selectionEnd);
}

export function definirLeitura(ligado) {
  if (area) area.readOnly = Boolean(ligado);
}

export function proximaNoCodigo(consulta) {
  if (!ativo || !consulta) return false;
  const val = area.value;
  const alvo = consulta.toLocaleLowerCase('pt-BR');
  const baixo = val.toLocaleLowerCase('pt-BR');
  let i = baixo.indexOf(alvo, area.selectionEnd);
  if (i < 0) i = baixo.indexOf(alvo);
  if (i < 0) return false;
  area.focus();
  area.setSelectionRange(i, i + consulta.length);
  return true;
}

function podeInserir(antes, depois, abre) {
  if (!PARES[abre]) return false;
  if ((abre === '"' || abre === "'") && antes && /[A-Za-z0-9_]/.test(antes.slice(-1))) return false;
  const prox = depois.slice(0, 1);
  return prox === '' || PROXIMO.has(prox);
}

function escrever(valor, a, b) {
  const ini = area.selectionStart;
  const fim = area.selectionEnd;
  area.setRangeText(valor, ini, fim, 'end');
  area.setSelectionRange(a, b);
  pintar();
  atualizar();
  agendarFuncoes();
}

function conjunto(id) {
  return new Set((CHAVES[id] || '').split(/\s+/).filter(Boolean));
}

function pintar() {
  const texto = area.value;
  const quebra = !caixa.classList.contains('sem-quebra');
  realce.style.whiteSpace = quebra ? 'pre-wrap' : 'pre';
  area.style.whiteSpace = quebra ? 'pre-wrap' : 'pre';
  if (texto.length > LIMITE) {
    realce.textContent = texto + '\n';
    return;
  }
  realce.innerHTML = segmentos(texto).map(([tipo, pedaco]) => (
    tipo === 'txt' ? escapar(pedaco) : `<span class="tok-${tipo}">${escapar(pedaco)}</span>`
  )).join('') + '\n';
}

function segmentos(texto) {
  const familia = FAMILIA[linguagem] || 'hash';
  const chaves = conjunto(linguagem);
  const saida = [];
  let i = 0;
  const n = texto.length;
  const empurrar = (tipo, a, b) => { if (b > a) saida.push([tipo, texto.slice(a, b)]); };
  while (i < n) {
    const c = texto[i];
    const d = texto[i + 1] || '';
    const t = texto[i + 2] || '';
    if ((familia === 'hash' || familia === 'php' || familia === 'ini') && c === '#') {
      let j = i;
      while (j < n && texto[j] !== '\n') j += 1;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if (familia === 'ini' && c === ';') {
      let j = i;
      while (j < n && texto[j] !== '\n') j += 1;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if (familia === 'lua' && c === '-' && d === '-') {
      let j;
      if (t === '[' && texto[i + 3] === '[') j = texto.indexOf(']]', i + 4), j = j < 0 ? n : j + 2;
      else { j = i; while (j < n && texto[j] !== '\n') j += 1; }
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if ((familia === 'c' || familia === 'php' || familia === 'css' || familia === 'sql') && c === '/' && d === '*') {
      const fim = texto.indexOf('*/', i + 2);
      const j = fim < 0 ? n : fim + 2;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if ((familia === 'c' || familia === 'php' || familia === 'sql') && c === '/' && d === '/') {
      let j = i;
      while (j < n && texto[j] !== '\n') j += 1;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if (familia === 'sql' && c === '-' && d === '-') {
      let j = i;
      while (j < n && texto[j] !== '\n') j += 1;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if (familia === 'html' && c === '<' && d === '!' && texto.slice(i, i + 4) === '<!--') {
      const fim = texto.indexOf('-->', i + 4);
      const j = fim < 0 ? n : fim + 3;
      empurrar('com', i, j);
      i = j;
      continue;
    }
    if (familia === 'html' && c === '<') {
      const fim = texto.indexOf('>', i + 1);
      const j = fim < 0 ? Math.min(n, i + 1) : fim + 1;
      const miolo = texto.slice(i, j);
      const nome = miolo.match(/^<\/?\s*([A-Za-z][\w:-]*)/);
      if (nome) {
        empurrar('txt', i, i + miolo.indexOf(nome[1]));
        empurrar('tag', i + miolo.indexOf(nome[1]), i + miolo.indexOf(nome[1]) + nome[1].length);
        empurrar('txt', i + miolo.indexOf(nome[1]) + nome[1].length, j);
      } else empurrar('txt', i, j);
      i = j;
      continue;
    }
    if (familia === 'md' && c === '#' && (i === 0 || texto[i - 1] === '\n')) {
      let j = i;
      while (j < n && texto[j] !== '\n') j += 1;
      empurrar('kw', i, j);
      i = j;
      continue;
    }
    if ((c === '"' || c === "'" || c === '`') && familia !== 'md') {
      let j = i + 1;
      const triplo = familia === 'hash' && d === c && t === c;
      if (triplo) {
        const fim = texto.indexOf(c + c + c, i + 3);
        j = fim < 0 ? n : fim + 3;
      } else if (c === '`') {
        while (j < n) {
          if (texto[j] === '\\') { j += 2; continue; }
          if (texto[j] === '`') { j += 1; break; }
          j += 1;
        }
      } else {
        while (j < n && texto[j] !== '\n') {
          if (texto[j] === '\\') { j += 2; continue; }
          if (texto[j] === c) { j += 1; break; }
          j += 1;
        }
      }
      empurrar('str', i, j);
      i = j;
      continue;
    }
    if (/[A-Za-z_\u00C0-\u024F]/.test(c)) {
      let j = i + 1;
      while (j < n && /[A-Za-z0-9_\u00C0-\u024F]/.test(texto[j])) j += 1;
      const palavra = texto.slice(i, j);
      let tipo = 'txt';
      if (chaves.has(palavra)) tipo = 'kw';
      else if (texto[j] === '(' || (FUNCOES[linguagem] && FUNCOES[linguagem][palavra])) tipo = 'fn';
      empurrar(tipo, i, j);
      i = j;
      continue;
    }
    if (/[0-9]/.test(c)) {
      let j = i + 1;
      while (j < n && /[0-9a-fA-FxX.]/.test(texto[j])) j += 1;
      empurrar('num', i, j);
      i = j;
      continue;
    }
    empurrar('txt', i, i + 1);
    i += 1;
  }
  return saida;
}

function fecharLista() {
  sugestoes = [];
  listaEl.hidden = true;
  listaEl.innerHTML = '';
}

function fecharDica() {
  dicas = [];
  dicaEl.hidden = true;
  dicaEl.textContent = '';
}

function mostrarLista(itens, origem, pre) {
  sugestoes = itens.slice(0, 12);
  origemPrefixo = origem;
  prefixo = pre;
  indice = 0;
  if (!sugestoes.length) {
    fecharLista();
    return;
  }
  listaEl.hidden = false;
  listaEl.innerHTML = '';
  sugestoes.forEach((item, i) => {
    listaEl.append(criar('li', {
      role: 'option',
      class: i === 0 ? 'on' : '',
      'aria-selected': i === 0 ? 'true' : 'false',
      onmousedown: (ev) => { ev.preventDefault(); indice = i; aceitar(); },
    }, item.rotulo));
  });
}

function marcarIndice() {
  [...listaEl.children].forEach((el, i) => {
    el.classList.toggle('on', i === indice);
    el.setAttribute('aria-selected', i === indice ? 'true' : 'false');
  });
}

function aceitar() {
  const item = sugestoes[indice];
  if (!item) return;
  const fim = area.selectionStart;
  area.setRangeText(item.texto, origemPrefixo, fim, 'end');
  fecharLista();
  pintar();
  atualizar();
  agendarFuncoes();
  if (item.texto.endsWith('(')) mostrarDica(true);
}

function palavrasDoArquivo() {
  const achados = area.value.match(/[A-Za-z_\u00C0-\u024F][\w\u00C0-\u024F]{1,63}/g) || [];
  return [...new Set(achados)].slice(0, 2000);
}

function completar(modo) {
  const pos = area.selectionStart;
  const antes = area.value.slice(0, pos);
  const pre = (antes.match(/[A-Za-z_\u00C0-\u024F][\w\u00C0-\u024F]*$/) || [''])[0];
  if (modo === 'auto' && pre.length < 2) {
    fecharLista();
    return;
  }
  const origem = pos - pre.length;
  const baixo = pre.toLocaleLowerCase('pt-BR');
  const itens = [];
  const vistos = new Set();
  const por = (textoItem, rotulo, grupo) => {
    if (!textoItem || vistos.has(textoItem) || textoItem.toLocaleLowerCase('pt-BR') === baixo) return;
    if (baixo && !textoItem.toLocaleLowerCase('pt-BR').startsWith(baixo)) return;
    vistos.add(textoItem);
    itens.push({ texto: textoItem, rotulo: `${rotulo}  ${grupo}` });
  };
  if (modo !== 'palavras') {
    for (const chave of conjunto(linguagem)) por(chave, chave, 'chave');
    for (const nome of Object.keys(FUNCOES[linguagem] || {})) por(`${nome}(`, nome, 'função');
  }
  if (modo !== 'funcoes') {
    for (const palavra of palavrasDoArquivo()) por(palavra, palavra, 'nota');
  }
  mostrarLista(itens, origem, pre);
}

function mostrarDica(forcar) {
  const antes = area.value.slice(0, area.selectionStart);
  const achado = antes.match(/([A-Za-z_]\w*)\s*\([^()]*$/);
  const tabela = FUNCOES[linguagem] || {};
  if (!achado || !tabela[achado[1]]) {
    if (!forcar) fecharDica();
    return;
  }
  dicas = [tabela[achado[1]]];
  dicaIndice = 0;
  dicaEl.hidden = false;
  dicaEl.textContent = dicas[0];
}

function aoDigitar(e) {
  if (area.readOnly) return;
  if (e.key === 'Escape') {
    fecharLista();
    fecharDica();
    return;
  }
  if (!listaEl.hidden && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
    e.preventDefault();
    indice = (indice + (e.key === 'ArrowDown' ? 1 : sugestoes.length - 1)) % sugestoes.length;
    marcarIndice();
    return;
  }
  if (!listaEl.hidden && (e.key === 'Tab' || e.key === 'Enter')) {
    e.preventDefault();
    aceitar();
    return;
  }
  if (!dicaEl.hidden && e.altKey && (e.key === 'ArrowDown' || e.key === 'ArrowUp') && dicas.length > 1) {
    e.preventDefault();
    dicaIndice = (dicaIndice + (e.key === 'ArrowDown' ? 1 : dicas.length - 1)) % dicas.length;
    dicaEl.textContent = dicas[dicaIndice];
    return;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key === ' ') {
    e.preventDefault();
    pularAuto = true;
    completar('funcoes');
    return;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key === 'Enter') {
    e.preventDefault();
    pularAuto = true;
    completar('palavras');
    return;
  }
  if (e.ctrlKey && e.shiftKey && e.key === ' ') {
    e.preventDefault();
    mostrarDica(true);
    return;
  }
  if (e.key === 'Tab' && !e.ctrlKey && !e.altKey && !e.metaKey) {
    e.preventDefault();
    const val = area.value;
    const a = area.selectionStart;
    const b = area.selectionEnd;
    if (val.slice(a, b).includes('\n') || (a !== b && val[a - 1] === '\n')) {
      const ini = val.lastIndexOf('\n', a - 1) + 1;
      const fimLinha = val.indexOf('\n', b);
      const bloco = val.slice(ini, fimLinha < 0 ? val.length : fimLinha);
      const linhas = bloco.split('\n').map((linha) => (
        e.shiftKey ? linha.replace(/^ {1,4}/, '') : `    ${linha}`
      ));
      area.setRangeText(linhas.join('\n'), ini, fimLinha < 0 ? val.length : fimLinha, 'end');
    } else {
      area.setRangeText('    ', a, b, 'end');
    }
    pintar();
    atualizar();
    return;
  }
  if (e.key === 'Enter' && !e.ctrlKey && !e.altKey && !e.metaKey && !e.shiftKey) {
    e.preventDefault();
    const val = area.value;
    const pos = area.selectionStart;
    const ini = val.lastIndexOf('\n', pos - 1) + 1;
    const linha = val.slice(ini, pos);
    const recuo = (linha.match(/^[ \t]*/) || [''])[0];
    const extra = /[:{]\s*$/.test(linha) ? '    ' : '';
    const salto = `\n${recuo}${extra}`;
    const onde = pos + salto.length;
    area.setRangeText(salto, pos, area.selectionEnd, 'end');
    area.setSelectionRange(onde, onde);
    pintar();
    atualizar();
    agendarFuncoes();
    return;
  }
  if (e.key === 'Backspace' && !e.ctrlKey && !e.altKey && !e.metaKey && area.selectionStart === area.selectionEnd) {
    const pos = area.selectionStart;
    const val = area.value;
    if (pos > 0 && PARES[val[pos - 1]] === val[pos]) {
      e.preventDefault();
      area.setRangeText('', pos - 1, pos + 1, 'end');
      pintar();
      atualizar();
      return;
    }
  }
  if (PARES[e.key] && !e.ctrlKey && !e.altKey && !e.metaKey) {
    const val = area.value;
    const a = area.selectionStart;
    const b = area.selectionEnd;
    if (a !== b) {
      e.preventDefault();
      const miolo = val.slice(a, b);
      area.setRangeText(e.key + miolo + PARES[e.key], a, b, 'end');
      area.setSelectionRange(a + 1, b + 1);
      pintar();
      atualizar();
      return;
    }
    if (val[a] === PARES[e.key] && (e.key === val[a] || PARES[e.key] === val[a])) {
      e.preventDefault();
      area.setSelectionRange(a + 1, a + 1);
      return;
    }
    if (podeInserir(val.slice(0, a), val.slice(a), e.key)) {
      e.preventDefault();
      area.setRangeText(e.key + PARES[e.key], a, a, 'end');
      area.setSelectionRange(a + 1, a + 1);
      pintar();
      atualizar();
      agendarFuncoes();
      return;
    }
  }
  if (e.key === '>' && (linguagem === 'html' || linguagem === 'xml') && area.selectionStart === area.selectionEnd) {
    const antes = area.value.slice(0, area.selectionStart);
    const tag = antes.match(/<([A-Za-z][\w:-]*)[^<>]*$/);
    if (tag && !antes.endsWith('/') && !VAZIAS.has(tag[1].toLowerCase())) {
      e.preventDefault();
      const pos = area.selectionStart;
      const fecha = `></${tag[1]}>`;
      area.setRangeText(fecha, pos, pos, 'end');
      area.setSelectionRange(pos + 1, pos + 1);
      pintar();
      atualizar();
      return;
    }
  }
}

function agendarFuncoes() {
  clearTimeout(esperaFuncoes);
  esperaFuncoes = setTimeout(() => { pedirFuncoes().catch(() => {}); }, 280);
}

async function pedirFuncoes() {
  if (!ativo) {
    painel.hidden = true;
    return;
  }
  const nome = document.getElementById('nome')?.value || '';
  const resposta = await pedir('/api/codigo/funcoes', {
    texto: area.value,
    linguagem,
    nome,
  });
  if (!ativo) return;
  const itens = Array.isArray(resposta.funcoes) ? resposta.funcoes : [];
  painel.hidden = false;
  funcoesEl.innerHTML = '';
  if (!itens.length) {
    funcoesEl.append(criar('p', { class: 'vazio' }, 'Nenhuma função reconhecida neste arquivo.'));
    return;
  }
  for (const item of itens) {
    funcoesEl.append(criar('button', {
      type: 'button',
      class: 'notas-item',
      ondblclick: () => irParaLinha(item.linha),
      onclick: () => irParaLinha(item.linha),
    }, criar('b', null, item.nome), criar('small', null, `${item.tipo === 'classe' ? 'Classe' : item.tipo === 'titulo' ? 'Título' : 'Função'} · linha ${item.linha}`)));
  }
}

function irParaLinha(numero) {
  const n = Math.max(1, Number(numero) || 1);
  const linhas = area.value.split('\n');
  let pos = 0;
  for (let i = 0; i < n - 1 && i < linhas.length; i += 1) pos += linhas[i].length + 1;
  area.focus();
  area.setSelectionRange(pos, pos);
  const altura = area.scrollHeight / Math.max(linhas.length, 1);
  area.scrollTop = Math.max(0, (n - 3) * altura);
  realce.scrollTop = area.scrollTop;
  atualizar();
}

function aplicarBarra(ligado) {
  document.querySelector('.notas-formato')?.classList.toggle('em-codigo', ligado);
  ajustando = true;
  select.value = ligado ? linguagem : 'texto';
  ajustando = false;
}

function entrar(id, conteudoInicial, focar = true) {
  linguagem = id;
  if (!ativo) {
    area.value = conteudoInicial == null ? (textoEl.innerText || '') : conteudoInicial;
    textoEl.hidden = true;
    caixa.hidden = false;
    ativo = true;
  } else if (conteudoInicial != null) {
    area.value = conteudoInicial;
  }
  aplicarBarra(true);
  pintar();
  if (focar) area.focus();
  agendarFuncoes();
  atualizar();
}

function sair(copiar) {
  if (ativo && copiar) textoEl.textContent = area.value;
  ativo = false;
  linguagem = '';
  caixa.hidden = true;
  textoEl.hidden = false;
  painel.hidden = true;
  fecharLista();
  fecharDica();
  aplicarBarra(false);
  atualizar();
}

export function carregar(nome, conteudo, codigoServidor, textoPuro = false) {
  manual = false;
  let id = detetar(nome, conteudo);
  if (!id && codigoServidor) id = MAPA[sufixoDe(nome)] || (sufixoDe(nome) === 'html' ? 'html' : '');
  // arquivo do disco: o campo de texto puro guarda cada quebra de linha como está
  if (!id && textoPuro) id = 'texto';
  if (!id) {
    sair(false);
    return false;
  }
  if (!ativo) {
    textoEl.hidden = true;
    caixa.hidden = false;
    ativo = true;
  }
  linguagem = id;
  area.value = conteudo || '';
  aplicarBarra(true);
  pintar();
  agendarFuncoes();
  return true;
}

export function limparCodigo() {
  manual = false;
  if (area) area.value = '';
  sair(false);
}

export function sincronizarQuebra(quebra) {
  caixa?.classList.toggle('sem-quebra', !quebra);
  if (ativo) pintar();
}

export function aoMudarNome(nome) {
  if (manual) return;
  const id = detetar(nome, ativo ? area.value : (textoEl?.innerText || ''));
  if (id && id !== linguagem) entrar(id, ativo ? null : undefined, false);
  else if (!id && sufixoDe(nome) && ativo && sufixoDe(nome) !== 'html') sair(true);
}

export function iniciarCodigo(opcoes) {
  textoEl = opcoes.texto;
  atualizar = opcoes.atualizar || atualizar;
  pedir = opcoes.post;
  criar = opcoes.criar;
  caixa = document.getElementById('codigoCaixa');
  realce = document.getElementById('codigoRealce');
  area = document.getElementById('codigo');
  listaEl = document.getElementById('codigoSugestoes');
  dicaEl = document.getElementById('codigoDica');
  select = document.getElementById('linguagem');
  painel = document.getElementById('funcoesPainel');
  funcoesEl = document.getElementById('funcoes');
  for (const [id, rotulo] of Object.entries(ROTULO)) {
    select.append(criar('option', { value: id }, rotulo));
  }
  select.addEventListener('change', () => {
    if (ajustando) return;
    manual = true;
    if (select.value === 'texto') sair(true);
    else entrar(select.value, ativo ? null : undefined, true);
  });
  area.addEventListener('keydown', aoDigitar);
  area.addEventListener('beforeinput', (e) => { if (area.readOnly) e.preventDefault(); });
  area.addEventListener('input', () => {
    cancelAnimationFrame(quadro);
    quadro = requestAnimationFrame(() => {
      pintar();
      if (pularAuto) pularAuto = false;
      else completar('auto');
      mostrarDica(false);
      atualizar();
      agendarFuncoes();
    });
  });
  area.addEventListener('scroll', () => {
    realce.scrollTop = area.scrollTop;
    realce.scrollLeft = area.scrollLeft;
  });
  area.addEventListener('click', () => { mostrarDica(false); atualizar(); });
  area.addEventListener('keyup', (e) => {
    if (e.key !== 'Escape' && listaEl.hidden) atualizar();
  });
}

export function definirDoCodigo(valor) {
  if (!ativo) return false;
  area.value = valor || '';
  pintar();
  agendarFuncoes();
  return true;
}

export function substituirSelecao(valor) {
  if (!ativo) return false;
  const a = area.selectionStart;
  const b = area.selectionEnd;
  if (a === b) {
    area.value = valor || '';
    area.setSelectionRange(area.value.length, area.value.length);
  } else area.setRangeText(valor || '', a, b, 'end');
  pintar();
  agendarFuncoes();
  return true;
}

export function focarCodigo() {
  if (ativo) area.focus();
}

// Abas do NotePad: cada uma guarda e devolve o próprio modo (texto formatado ou código).
export function estadoCodigo() {
  return { linguagem: ativo ? linguagem : '', manual, sel: ativo ? [area.selectionStart, area.selectionEnd] : null, rolagem: ativo ? area.scrollTop : 0 };
}

export function restaurarCodigo(estado, conteudo) {
  fecharLista();
  fecharDica();
  if (!estado || !estado.linguagem) {
    limparCodigo();
    manual = Boolean(estado?.manual);
    return false;
  }
  textoEl.hidden = true;
  caixa.hidden = false;
  ativo = true;
  linguagem = estado.linguagem;
  manual = estado.manual;
  area.value = conteudo || '';
  aplicarBarra(true);
  pintar();
  if (estado.sel) area.setSelectionRange(estado.sel[0], estado.sel[1]);
  area.scrollTop = estado.rolagem || 0;
  realce.scrollTop = area.scrollTop;
  agendarFuncoes();
  return true;
}
