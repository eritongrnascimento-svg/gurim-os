// Gurim OS — monta a área de trabalho no layout escolhido em ~/.config/gurimrc
// ([Layout] Atual=mac | plank | 11). Usado no primeiro login e pelo gurim-layout.
//   mac    Gurim Mac: barra no topo com o Menu Gurim (estilo menu da maçã) + Dock com a
//          gaveta de apps (Plasma Drawer; sem ele, o Painel de aplicativos do Plasma)
//   plank  Gurim Mac com Plank: barra no topo com o Andromeda; o Dock é o Plank (só X11)
//   11     Gurim 11: barra embaixo, ícones no centro, gaturamo colorido e o Andromeda
//          flutuando no centro do painel
// Todos os painéis ficam translúcidos (vidro) mesmo com janela maximizada.
var layout = "mac";
try {
    var cfg = ConfigFile("gurimrc", "Layout");
    var lido = cfg.readEntry("Atual");
    if (lido == "plank" || lido == "11") layout = lido;
} catch (e) {}
// Temas globais "Layout Gurim …" (tools/gerar-temas-layout.py) escolhem o layout antes deste script
if (typeof GURIM_LAYOUT_FIXO != "undefined") layout = GURIM_LAYOUT_FIXO;

var LANCADORES = ["io.github.gurim.Files.desktop", "preferred://browser", "lume-store.desktop",
                  "io.github.gurim.Terminal.desktop", "gurim-gpu.desktop", "gurim-jogos.desktop",
                  "io.github.gurim.Captura.desktop", "systemsettings.desktop"];

function tentar(f, rotulo) {
    try { return f(); } catch (e) { print("gurim: " + (rotulo || "") + ": " + e); return null; }
}

// Um widget que não carrega (addWidget devolve undefined) não pode derrubar o layout inteiro
function widget(painel, plugin) {
    var w = tentar(function () { return painel.addWidget(plugin); }, plugin);
    if (!w) print("gurim: widget não carregou: " + plugin);
    return w || null;
}

function configurar(w, grupo, valores) {
    if (!w) return;
    w.currentConfigGroup = grupo;
    for (var k in valores) w.writeConfig(k, valores[k]);
}

function andromeda(painel, centro) {
    var m = widget(painel, "AndromedaLauncher");
    var cfg = { icon: "gurim-logo-symbolic", enableGreeting: true,
                customGreeting: "Olá! O que vamos fazer hoje?" };
    if (centro) {   // Gurim 11: abre flutuando, centralizado no painel, gaturamo colorido
        cfg.icon = "gurim-logo";
        cfg.launcherPosition = 2;
        cfg.floating = true;
    }
    configurar(m, ["General"], cfg);
    return m;
}

// Menu do sistema no canto (sobre, configurações, forçar encerramento, energia)
function menuGurim(painel) {
    var m = widget(painel, "org.gurim.menu");
    return m || andromeda(painel, false);
}

// Gaveta de aplicativos do Dock: Plasma Drawer, senão o Painel de aplicativos do Plasma
function gaveta(painel) {
    var g = widget(painel, "p-connor.plasma-drawer");
    if (g) {
        configurar(g, ["General"], { icon: "gurim-logo", useCustomButtonImage: false });
        return g;
    }
    g = widget(painel, "org.kde.plasma.kickerdash");
    configurar(g, ["General"], { icon: "gurim-logo" });
    return g;
}

// Vidro: translúcido sempre (o modo "adaptativo" do Plasma deixa opaco com janela maximizada)
function vidro(p) {
    tentar(function () { p.opacity = "translucent"; }, "opacidade");
}

// Monitores de CPU, GPU e memória em gráfico de pizza, nesta ordem (os mesmos widgets do Monitor do
// sistema do Plasma: org.kde.plasma.systemmonitor.cpu/.memory; GPU NVIDIA via nvidia-smi)
var AZUL_MONITOR = "59,111,224";
function monitor(painel, plugin, titulo, principal, total, extras, cor) {
    var w = widget(painel, plugin);
    if (!w) w = widget(painel, "org.kde.plasma.systemmonitor");
    configurar(w, ["Appearance"], { chartFace: "org.kde.ksysguard.piechart", title: titulo,
                                    updateRateLimit: 2000 });
    configurar(w, ["Sensors"], { highPrioritySensorIds: JSON.stringify([principal]),
                                 lowPrioritySensorIds: JSON.stringify(extras || []),
                                 totalSensors: JSON.stringify([total]) });
    configurar(w, ["SensorColors"], (function () { var o = {}; o[principal] = cor || AZUL_MONITOR; return o; })());
    return w;
}

function monitores(painel) {
    monitor(painel, "org.kde.plasma.systemmonitor.cpu", "Uso total da CPU", "cpu/all/usage",
            "cpu/all/usage", ["cpu/all/cpuCount", "cpu/all/coreCount"]);
    // gpu/all, nunca gpu/gpuN: o número da placa segue a ordem das placas de vídeo no boot (com o
    // simpledrm a NVIDIA vira gpu1) e muda de uma versão para outra; gpu0 inexistente = widget vazio
    // Com NVIDIA (o gurim-layout passa GURIM_GPU_NVIDIA = "gpuN", lido de /sys/class/drm na hora):
    // uso da placa e a temperatura, em verde. Pelo tema global do Plasma a variável não existe; o
    // gurim-layout --consertar-gpu faz a mesma troca no próximo login.
    if (typeof GURIM_GPU_NVIDIA != "undefined") {
        var g = "gpu/" + GURIM_GPU_NVIDIA;
        monitor(painel, "org.kde.plasma.systemmonitor.cpu", "Uso da GPU", g + "/usage", g + "/usage",
                [g + "/temperature"], "59,224,103");
    } else {
        monitor(painel, "org.kde.plasma.systemmonitor.cpu", "Uso da GPU", "gpu/all/usage",
                "gpu/all/usage", ["gpu/all/usedVram", "gpu/all/totalVram"]);
    }
    monitor(painel, "org.kde.plasma.systemmonitor.memory", "Uso da memória", "memory/physical/used",
            "memory/physical/usedPercent", ["memory/physical/total"]);
}

// Bandeja com notificações, rede, som e área de transferência sempre à vista
function bandeja(painel) {
    var b = widget(painel, "org.kde.plasma.systemtray");
    if (b) tentar(function () {
        var interno = desktopById(b.readConfig("SystrayContainmentId"));
        configurar(interno, ["General"], {
            shownItems: ["org.kde.plasma.notifications", "org.kde.plasma.networkmanagement",
                         "org.kde.plasma.volume", "org.kde.plasma.clipboard"].join(","),
            hiddenItems: ""
        });
    });
    return b;
}

// Botão da visão de Multitarefas (Visão geral do KWin), ao lado do menu
function multitarefas(painel) {
    var w = widget(painel, "org.kde.plasma.icon");
    configurar(w, ["General"], { url: "file:///usr/share/applications/gurim-multitarefas.desktop" });
    return w;
}

function relogio(painel) {
    var r = widget(painel, "org.kde.plasma.digitalclock");
    configurar(r, ["Appearance"], { showDate: true, dateDisplayFormat: 1, dateFormat: "custom",
                                    customDateFormat: "ddd d MMM", showSeconds: 0 });
    return r;
}

function barraTopo() {
    var p = new Panel;
    p.location = "top";
    p.height = Math.max(26, Math.round(gridUnit * 1.6));
    tentar(function () { p.floating = false; });
    p.hiding = "none";
    vidro(p);
    // Widgets em modo suspenso (cada um com fundo próprio, "floatingApplets"): não é propriedade da
    // API de script, fica na vista do painel em plasmashellrc
    tentar(function () {
        var vistas = ConfigFile("plasmashellrc", "PlasmaViews");
        ConfigFile(vistas, "Panel " + p.id).writeEntry("floatingApplets", true);
    }, "widgets suspensos");
    if (layout == "plank") andromeda(p, false); else menuGurim(p);
    multitarefas(p);
    widget(p, "org.kde.plasma.appmenu");
    widget(p, "org.kde.plasma.panelspacer");
    monitores(p);
    bandeja(p);
    relogio(p);
    return p;
}

function tarefas(painel, icones) {
    var t = widget(painel, "org.kde.plasma.icontasks");
    configurar(t, ["General"], { launchers: LANCADORES.map(function (a) { return a.indexOf("://") > 0 ? a : "applications:" + a; }).join(","),
                                 showOnlyCurrentDesktop: false, iconSpacing: icones ? 0 : 2 });
    return t;
}

function dock() {
    var d = new Panel;
    print("gurim: dock criado " + (d ? "sim" : "não"));
    d.location = "bottom";
    d.height = Math.round(gridUnit * 3.4);
    d.alignment = "center";
    tentar(function () { d.lengthMode = "fit"; });
    tentar(function () { d.floating = true; });
    d.hiding = "dodgewindows";
    vidro(d);
    print("gurim: dock posicionado");
    gaveta(d);
    tarefas(d, true);
    print("gurim: tarefas no dock");
    widget(d, "org.kde.plasma.marginsseparator");
    tentar(function () { widget(d, "org.kde.plasma.trash"); });
    return d;
}

function barra11() {
    var p = new Panel;
    p.location = "bottom";
    p.height = Math.round(gridUnit * 3);
    tentar(function () { p.floating = true; });
    p.hiding = "none";
    vidro(p);
    widget(p, "org.kde.plasma.panelspacer");
    andromeda(p, true);
    tarefas(p, false);
    widget(p, "org.kde.plasma.panelspacer");
    monitores(p);
    bandeja(p);
    relogio(p);
    widget(p, "org.kde.plasma.showdesktop");
    return p;
}

print("gurim: layout " + layout);
if (layout == "11") {
    tentar(barra11, "barra 11");
} else {
    tentar(barraTopo, "barra do topo");
    if (layout == "mac") tentar(dock, "dock");
}
print("gurim: painéis " + panels().length);
