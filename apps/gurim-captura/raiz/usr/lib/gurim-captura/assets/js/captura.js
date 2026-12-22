import { h, limpar, post, put, get, toast } from "/assets/js/ui.js";

const modosFoto = [
  ["regiao", "Região"],
  ["janela", "Janela ativa"],
  ["cursor", "Janela sob o cursor"],
  ["tela", "Tela atual"],
  ["todas", "Todas as telas"],
];
const modosVideo = [
  ["regiao", "Região"],
  ["janela", "Janela"],
  ["tela", "Tela"],
  ["webcam", "Só a webcam"],
];
const ferramentas = [
  ["caneta", "Caneta"],
  ["marca", "Marca-texto"],
  ["linha", "Linha"],
  ["seta", "Seta"],
  ["retangulo", "Retângulo"],
  ["elipse", "Elipse"],
  ["texto", "Texto"],
  ["numero", "Número"],
  ["borrar", "Borrar"],
  ["recorte", "Recortar"],
];

const ui = {
  modoFoto: "regiao",
  modoVideo: "tela",
  ferramenta: "caneta",
  id: null,
  caminho: null,
  numero: 1,
  undo: [],
  redo: [],
  gravando: false,
};

const canvas = document.getElementById("tela");
const ctx = canvas.getContext("2d");

function chip(grupo, valor, rotulo, atual, aoEscolher) {
  return h("button", {
    type: "button",
    class: valor === atual ? "on" : "",
    "aria-pressed": valor === atual ? "true" : "false",
    onclick: () => aoEscolher(valor),
  }, rotulo);
}

function desenharChips(id, itens, atual, aoEscolher) {
  limpar(document.getElementById(id), ...itens.map(([v, r]) => chip(id, v, r, atual, aoEscolher)));
}

function check(id, rotulo, marcado) {
  return h("label", {}, h("input", { type: "checkbox", id, checked: marcado }), rotulo);
}

function lerOpcoes(prefixo) {
  const p = (nome) => document.getElementById(prefixo + nome);
  return {
    ponteiro: p("ponteiro").checked,
    decoracao: p("decoracao") ? p("decoracao").checked : true,
    sombra: p("sombra") ? p("sombra").checked : true,
    ao_clicar: p("clique") ? p("clique").checked : false,
    microfone: p("mic") ? p("mic").checked : false,
    aplicativos: p("apps") ? p("apps").checked : false,
    webcam: p("cam") ? p("cam").checked : false,
    atraso_s: p("atraso") ? Number(p("atraso").value) || 0 : 0,
  };
}

function montarOpcoes(id, campos) {
  limpar(document.getElementById(id), ...campos);
}

function atualizar() {
  desenharChips("modosFoto", modosFoto, ui.modoFoto, (v) => { ui.modoFoto = v; atualizar(); });
  desenharChips("modosVideo", modosVideo, ui.modoVideo, (v) => { ui.modoVideo = v; atualizar(); });
  desenharChips("ferramentas", ferramentas, ui.ferramenta, (v) => { ui.ferramenta = v; atualizar(); });
}

function campoNumero(id, rotulo, valor, min, max) {
  return h("label", {}, rotulo, h("input", { type: "number", id, value: valor, min, max, style: { width: "4.5rem" } }));
}

async function carregarAjustes() {
  const [a, op] = await Promise.all([get("/api/ajustes"), get("/api/opcoes")]);
  const guardar = (dados) => put("/api/ajustes", dados).catch((e) => { toast(e.message, "erro"); });
  montarOpcoes("opcoesFoto", [
    check("fponteiro", "Incluir o ponteiro", a.ponteiro),
    check("fdecoracao", "Incluir barra e bordas", a.decoracao),
    check("fsombra", "Incluir a sombra da janela", a.sombra),
    check("fclique", "Esperar um clique", false),
    campoNumero("fatraso", "Atraso (segundos)", a.atraso_s, 0, 30),
    escolha("fformato", "Formato", op.formatos, a.formato, (v) => guardar({ formato: v })),
  ]);
  montarOpcoes("opcoesVideo", [
    check("vponteiro", "Incluir o ponteiro", a.ponteiro),
    check("vapps", "Som dos aplicativos", a.aplicativos),
    check("vmic", "Incluir o microfone", a.microfone),
    check("vcam", op.webcams.length ? "Mostrar a webcam no canto" : "Webcam (nenhuma ligada)", a.webcam && op.webcams.length > 0),
    escolha("vformato", "Formato", op.videos, a.video_formato, (v) => guardar({ video_formato: v })),
    escolha("vresolucao", "Resolução", op.resolucoes, a.video_resolucao, (v) => guardar({ video_resolucao: v })),
    escolha("vfps", "FPS", op.taxas.map((t) => [String(t), String(t)]), String(a.video_fps), (v) => guardar({ video_fps: Number(v) })),
  ]);
  document.getElementById("vcam").disabled = !op.webcams.length;
}

function escolha(id, rotulo, itens, atual, aoMudar) {
  const campo = h("select", { id, onchange: (ev) => aoMudar(ev.target.value) },
    ...itens.map(([valor, nome]) => h("option", { value: valor, selected: valor === atual }, nome)));
  return h("label", {}, rotulo, campo);
}

function dormir(ms) { return new Promise((r) => setTimeout(r, ms)); }

async function contagem(segundos) {
  const el = document.getElementById("contagem");
  if (!segundos) return;
  for (let s = segundos; s > 0; s--) {
    el.hidden = false;
    el.textContent = String(s);
    await dormir(1000);
  }
  el.hidden = true;
}

function ponto(ev) {
  const r = canvas.getBoundingClientRect();
  return {
    x: (ev.clientX - r.left) * canvas.width / r.width,
    y: (ev.clientY - r.top) * canvas.height / r.height,
  };
}

function snapshot() {
  if (!canvas.width) return;
  ui.undo.push(ctx.getImageData(0, 0, canvas.width, canvas.height));
  if (ui.undo.length > 12) ui.undo.shift();
  ui.redo = [];
}

function restaurar(pilha, outra) {
  if (!pilha.length) return;
  outra.push(ctx.getImageData(0, 0, canvas.width, canvas.height));
  const img = pilha.pop();
  canvas.width = img.width;
  canvas.height = img.height;
  ctx.putImageData(img, 0, 0);
}

function mostrarCanvas() {
  canvas.hidden = false;
  document.getElementById("vazioEditor").hidden = true;
}

async function carregarUrl(url, id) {
  const blob = await (await fetch(url, { headers: { "X-Painel": "1" } })).blob();
  const bmp = await createImageBitmap(blob);
  canvas.width = bmp.width;
  canvas.height = bmp.height;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bmp, 0, 0);
  mostrarCanvas();
  ui.id = id;
  ui.undo = [];
  ui.redo = [];
  ui.caminho = null;
  document.getElementById("copiarCaminho").disabled = true;
  snapshot();
  ui.undo.pop();
}

function desenharSeta(a, b) {
  const ang = Math.atan2(b.y - a.y, b.x - a.x);
  const tam = 14 + Number(document.getElementById("espessura").value);
  ctx.beginPath();
  ctx.moveTo(a.x, a.y);
  ctx.lineTo(b.x, b.y);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(b.x, b.y);
  ctx.lineTo(b.x - tam * Math.cos(ang - 0.4), b.y - tam * Math.sin(ang - 0.4));
  ctx.lineTo(b.x - tam * Math.cos(ang + 0.4), b.y - tam * Math.sin(ang + 0.4));
  ctx.closePath();
  ctx.fill();
}

function prepararTraco() {
  const marca = ui.ferramenta === "marca";
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.lineWidth = marca ? 22 : Number(document.getElementById("espessura").value);
  ctx.strokeStyle = marca ? "rgba(246,184,0,.45)" : document.getElementById("cor").value;
  ctx.fillStyle = ctx.strokeStyle;
  ctx.globalCompositeOperation = "source-over";
}

let gesto = null;

canvas.addEventListener("pointerdown", (ev) => {
  if (!ui.id && canvas.hidden) return;
  if (ui.ferramenta === "texto") {
    const p = ponto(ev);
    const escrito = prompt("Texto");
    if (!escrito) return;
    snapshot();
    prepararTraco();
    ctx.font = `${18 + Number(document.getElementById("espessura").value) * 2}px sans-serif`;
    ctx.fillStyle = document.getElementById("cor").value;
    ctx.fillText(escrito, p.x, p.y);
    return;
  }
  if (ui.ferramenta === "numero") {
    const p = ponto(ev);
    snapshot();
    const n = ui.numero++;
    ctx.beginPath();
    ctx.fillStyle = document.getElementById("cor").value;
    ctx.arc(p.x, p.y, 16, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = "16px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(n), p.x, p.y);
    ctx.textAlign = "start";
    ctx.textBaseline = "alphabetic";
    return;
  }
  gesto = { a: ponto(ev), b: ponto(ev), base: ctx.getImageData(0, 0, canvas.width, canvas.height), pontos: [ponto(ev)] };
  if (ui.ferramenta === "caneta" || ui.ferramenta === "marca") snapshot();
  canvas.setPointerCapture(ev.pointerId);
});

canvas.addEventListener("pointermove", (ev) => {
  if (!gesto) return;
  gesto.b = ponto(ev);
  gesto.pontos.push(gesto.b);
  ctx.putImageData(gesto.base, 0, 0);
  prepararTraco();
  const { a, b } = gesto;
  if (ui.ferramenta === "caneta" || ui.ferramenta === "marca") {
    ctx.beginPath();
    ctx.moveTo(gesto.pontos[0].x, gesto.pontos[0].y);
    gesto.pontos.forEach((p) => ctx.lineTo(p.x, p.y));
    ctx.stroke();
  } else if (ui.ferramenta === "linha") {
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  } else if (ui.ferramenta === "seta") {
    desenharSeta(a, b);
  } else if (ui.ferramenta === "retangulo" || ui.ferramenta === "borrar" || ui.ferramenta === "recorte") {
    ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
  } else if (ui.ferramenta === "elipse") {
    ctx.beginPath();
    ctx.ellipse((a.x + b.x) / 2, (a.y + b.y) / 2, Math.abs(b.x - a.x) / 2, Math.abs(b.y - a.y) / 2, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
});

function retangulo(a, b) {
  const x = Math.round(Math.min(a.x, b.x));
  const y = Math.round(Math.min(a.y, b.y));
  const w = Math.round(Math.abs(b.x - a.x));
  const h = Math.round(Math.abs(b.y - a.y));
  return { x, y, w, h };
}

function borrar(r) {
  const tam = 14;
  const dados = ctx.getImageData(r.x, r.y, r.w, r.h);
  const d = dados.data;
  for (let y = 0; y < r.h; y += tam) {
    for (let x = 0; x < r.w; x += tam) {
      const i = (y * r.w + x) * 4;
      const cor = [d[i], d[i + 1], d[i + 2], d[i + 3]];
      for (let yy = 0; yy < tam && y + yy < r.h; yy++) {
        for (let xx = 0; xx < tam && x + xx < r.w; xx++) {
          const j = ((y + yy) * r.w + (x + xx)) * 4;
          d[j] = cor[0]; d[j + 1] = cor[1]; d[j + 2] = cor[2]; d[j + 3] = cor[3];
        }
      }
    }
  }
  ctx.putImageData(dados, r.x, r.y);
}

canvas.addEventListener("pointerup", () => {
  if (!gesto) return;
  const feito = gesto;
  gesto = null;
  const r = retangulo(feito.a, feito.b);
  if (ui.ferramenta === "linha" || ui.ferramenta === "seta" || ui.ferramenta === "retangulo" || ui.ferramenta === "elipse") {
    ctx.putImageData(feito.base, 0, 0);
    snapshot();
    prepararTraco();
    if (ui.ferramenta === "linha") {
      ctx.beginPath(); ctx.moveTo(feito.a.x, feito.a.y); ctx.lineTo(feito.b.x, feito.b.y); ctx.stroke();
    } else if (ui.ferramenta === "seta") desenharSeta(feito.a, feito.b);
    else if (ui.ferramenta === "retangulo") ctx.strokeRect(r.x, r.y, r.w, r.h);
    else {
      ctx.beginPath();
      ctx.ellipse(r.x + r.w / 2, r.y + r.h / 2, r.w / 2, r.h / 2, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  if ((ui.ferramenta === "borrar" || ui.ferramenta === "recorte") && r.w > 4 && r.h > 4) {
    ctx.putImageData(feito.base, 0, 0);
    snapshot();
    if (ui.ferramenta === "borrar") borrar(r);
    else {
      const pedaco = ctx.getImageData(r.x, r.y, r.w, r.h);
      canvas.width = r.w;
      canvas.height = r.h;
      ctx.putImageData(pedaco, 0, 0);
    }
  }
});

async function quadroAtual() {
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  const resp = await fetch(ui.id ? `/api/captura/quadro/${ui.id}` : "/api/captura/quadro", {
    method: "POST",
    headers: { "X-Painel": "1", "Content-Type": "application/octet-stream" },
    body: blob,
  });
  const dados = await resp.json();
  if (!resp.ok) throw new Error(dados.erro || "Não guardei a edição.");
  ui.id = dados.id;
  return dados;
}

async function salvar(formato) {
  if (canvas.hidden) { toast("Tire uma foto antes.", "erro"); return; }
  await quadroAtual();
  const salvo = await post("/api/captura/salvar", { id: ui.id, formato });
  ui.caminho = salvo;
  document.getElementById("copiarCaminho").disabled = false;
  toast(`Salvei ${salvo.nome}.`, "ok");
  listar();
  return salvo;
}

async function listar() {
  const { itens } = await get("/api/historico");
  const caixa = document.getElementById("listaRecentes");
  if (!itens.length) { limpar(caixa, h("div", { class: "vazio" }, "Nada salvo ainda.")); return; }
  limpar(caixa, ...itens.map((item) => {
    const midia = /\.pdf$/.test(item.nome) ? h("div", { class: "vazio" }, "PDF") : /\.(mp4|webm|mov|mkv)$/.test(item.nome)
      ? h("video", { class: "mini", src: `/api/captura/arquivo/${item.pasta}/${item.nome}`, controls: true })
      : h("img", { class: "mini", alt: "", src: `/api/captura/arquivo/${item.pasta}/${item.nome}` });
    return h("article", { class: "card" }, midia, h("h3", {}, item.nome), h("div", { class: "hero-cta" },
      h("button", { type: "button", class: "btn btn-sm", onclick: () => post("/api/captura/copiar", { tipo: "caminho", pasta: item.pasta, nome: item.nome }).then(() => toast("Caminho copiado.", "ok")) }, "Copiar caminho"),
      h("button", { type: "button", class: "btn btn-sm", onclick: () => post("/api/captura/abrir", { pasta: item.pasta }) }, "Abrir pasta")));
  }));
  window.motorRevelar?.(caixa);
}

document.getElementById("btnFoto").onclick = async () => {
  const op = lerOpcoes("f");
  try {
    await contagem(op.atraso_s);
    const foto = await post("/api/captura", {
      modo: ui.modoFoto, atraso_ms: 0, ponteiro: op.ponteiro, decoracao: op.decoracao,
      sombra: op.sombra, ao_clicar: op.ao_clicar,
    });
    await carregarUrl(foto.url, foto.id);
    toast("Foto pronta. Você pode marcar e salvar.", "ok");
    document.getElementById("editor").scrollIntoView({ behavior: "smooth" });
  } catch (e) { toast(e.message, "erro"); }
};

async function vigiar() {
  const est = await get("/api/gravar/estado");
  ui.gravando = est.gravando;
  document.getElementById("btnParar").hidden = !est.gravando;
  document.getElementById("btnGravar").hidden = est.gravando;
  document.getElementById("tempoVideo").textContent = est.gravando ? `Gravando há ${est.segundos} s` : (est.erro || (est.arquivo ? `Salvei ${est.arquivo}` : ""));
  if (est.arquivo) listar();
  if (est.gravando) setTimeout(vigiar, 500);
}

document.getElementById("btnGravar").onclick = async () => {
  const op = lerOpcoes("v");
  try {
    await post("/api/gravar", { modo: ui.modoVideo, ponteiro: op.ponteiro, microfone: op.microfone, aplicativos: op.aplicativos, webcam: op.webcam });
    toast("Grave. Para encerrar, use Parar.", "ok");
    vigiar();
  } catch (e) { toast(e.message, "erro"); }
};
document.getElementById("btnParar").onclick = async () => {
  const est = await post("/api/gravar/parar", {});
  if (est.erro) toast(est.erro, "erro");
  else toast(est.arquivo ? `Vídeo salvo: ${est.arquivo}` : "Gravação encerrada.", "ok");
  vigiar();
};

document.getElementById("salvarFoto").onclick = () => salvar(document.getElementById("fformato").value).catch((e) => toast(e.message, "erro"));
document.getElementById("abrirAjustes").onclick = () => { ui.configurando = true; post("/api/configurar", {}).catch((e) => toast(e.message, "erro")); };
window.addEventListener("focus", () => { if (!ui.configurando) return; ui.configurando = false; carregarAjustes().catch(() => {}); });
document.getElementById("copiarImg").onclick = async () => {
  try {
    if (canvas.hidden) throw new Error("Tire uma foto antes.");
    await quadroAtual();
    await post("/api/captura/copiar", { id: ui.id, tipo: "imagem" });
    toast("Imagem copiada.", "ok");
  } catch (e) { toast(e.message, "erro"); }
};
document.getElementById("copiarCaminho").onclick = async () => {
  if (!ui.caminho) return;
  await post("/api/captura/copiar", { tipo: "caminho", pasta: ui.caminho.pasta, nome: ui.caminho.nome });
  toast("Caminho copiado. No WhatsApp, anexe esse arquivo.", "ok");
};
document.getElementById("abrirImagens").onclick = () => post("/api/captura/abrir", { pasta: "imagens" });
document.getElementById("desfazer").onclick = () => restaurar(ui.undo, ui.redo);
document.getElementById("refazer").onclick = () => restaurar(ui.redo, ui.undo);
document.getElementById("abrirArquivo").onclick = () => document.getElementById("arquivoLocal").click();
document.getElementById("arquivoLocal").onchange = async (ev) => {
  const arquivo = ev.target.files[0];
  if (!arquivo) return;
  const buf = await arquivo.arrayBuffer();
  const resp = await fetch("/api/captura/quadro", {
    method: "POST", headers: { "X-Painel": "1", "Content-Type": "application/octet-stream" }, body: buf,
  });
  const dados = await resp.json();
  if (!resp.ok) { toast(dados.erro || "Não abri a imagem.", "erro"); return; }
  await carregarUrl(dados.url, dados.id);
};
atualizar();
carregarAjustes().then(listar).catch((e) => toast(e.message, "erro"));
const params = new URLSearchParams(location.search);
if (params.get("quadro")) carregarUrl(`/api/captura/imagem/${params.get("quadro")}`, params.get("quadro")).catch((e) => toast(e.message, "erro"));
vigiar();
