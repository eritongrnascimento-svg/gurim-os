"""Gurim OS: de onde o otimizador tira os sinais de cada app (D-Bus e PipeWire). Só leitura.

  janelas  script do KWin carregado na hora pelo D-Bus (org.kde.kwin.Scripting), que manda a lista de
           janelas (pid, app, tela cheia) para um nome D-Bus nosso. No serviço o script fica carregado e
           avisa cada janela que abre/fecha; no --simular ele manda a lista uma vez e é descarregado.
  bandeja  org.kde.StatusNotifierWatcher → dono de cada item → pid (GetConnectionUnixProcessID)
  mpris    org.mpris.MediaPlayer2.* com PlaybackStatus = Playing → pid
  audio    pactl -f json: fluxos de saída tocando e de entrada gravando → pid/binário/app
  inibe    login1 ListInhibitors (modo block, sleep/idle) → pid; PowerDevil ListInhibitions → nome
"""
import json
import os
import subprocess

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

INTERFACE = "org.gurim.Otimizador"
CAMINHO = "/org/gurim/Otimizador"

# Script do KWin. __NOME__ e __VIGIAR__ são trocados na hora. Conta só janelas "de app" (não painel,
# não dica, não menu). KWin 6: workspace.windowList(), windowAdded/windowRemoved, window.pid.
SCRIPT_KWIN = r"""
var DESTINO = "__NOME__";
function deApp(w) {
    if (!w) return false;
    if (w.desktopWindow || w.dock || w.notification || w.criticalNotification || w.onScreenDisplay ||
        w.tooltip || w.popupMenu || w.dropdownMenu || w.comboBox || w.dndIcon || w.appletPopup) return false;
    return true;
}
function info(w) {
    return {pid: w.pid || 0, app: String(w.desktopFileName || ""), classe: String(w.resourceClass || ""),
            id: String(w.internalId || ""), tela_cheia: !!w.fullScreen};
}
function enviar(tipo, dados) {
    callDBus(DESTINO, "/org/gurim/Otimizador", "org.gurim.Otimizador", "Janelas",
             JSON.stringify({tipo: tipo, janelas: dados}));
}
function lista() {
    var t = workspace.windowList(), r = [];
    for (var i = 0; i < t.length; i++) if (deApp(t[i])) r.push(info(t[i]));
    return r;
}
enviar("lista", lista());
if (__VIGIAR__) {
    function ligar(w) {
        if (!deApp(w)) return;
        w.fullScreenChanged.connect(function () { enviar("tela_cheia", [info(w)]); });
    }
    var t0 = workspace.windowList();
    for (var i = 0; i < t0.length; i++) ligar(t0[i]);
    workspace.windowAdded.connect(function (w) { if (deApp(w)) { ligar(w); enviar("abriu", [info(w)]); } });
    workspace.windowRemoved.connect(function (w) { if (deApp(w)) enviar("fechou", [info(w)]); });
}
"""

XML = f"""<node><interface name="{INTERFACE}">
  <method name="Janelas"><arg type="s" direction="in"/></method>
  <method name="Estado"><arg type="s" direction="out"/></method>
  <method name="LimparAgora"><arg type="s" direction="out"/></method>
  <method name="Recarregar"/>
</interface></node>"""


def sessao():
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _chamar(bus, nome, caminho, interface, metodo, args=None, tipo=None, tempo=1500):
    return bus.call_sync(nome, caminho, interface, metodo, args, GLib.VariantType(tipo) if tipo else None,
                         Gio.DBusCallFlags.NONE, tempo, None).unpack()


def pid_do_nome(bus, nome):
    try:
        return int(_chamar(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                           "GetConnectionUnixProcessID", GLib.Variant("(s)", (nome,)), "(u)", 800)[0])
    except GLib.Error:
        return 0


# ------------------------------------------------------------------ KWin
def _arquivo_script(nome_destino, vigiar):
    pasta = os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache")
    caminho = os.path.join(pasta, f"gurim-otimizador-{os.getpid()}.js")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(SCRIPT_KWIN.replace("__NOME__", nome_destino).replace("__VIGIAR__", "true" if vigiar else "false"))
    return caminho


def carregar_script_kwin(bus, nome_destino, plugin, vigiar):
    """Carrega (de novo) o script no KWin e manda rodar. Devolve True se o KWin aceitou."""
    try:
        _chamar(bus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                GLib.Variant("(s)", (plugin,)), "(b)")
        caminho = _arquivo_script(nome_destino, vigiar)
        sid = _chamar(bus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                      GLib.Variant("(ss)", (caminho, plugin)), "(i)")[0]
        if sid < 0:
            return False
        try:
            _chamar(bus, "org.kde.KWin", f"/Scripting/Script{sid}", "org.kde.kwin.Script", "run")
        except GLib.Error:
            _chamar(bus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start")
        return True
    except GLib.Error:
        return False


def descarregar_script_kwin(bus, plugin):
    try:
        _chamar(bus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                GLib.Variant("(s)", (plugin,)), "(b)")
    except GLib.Error:
        pass
    try:
        os.unlink(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache"),
                               f"gurim-otimizador-{os.getpid()}.js"))
    except OSError:
        pass


def janelas_uma_vez(tempo=4.0):
    """Lista de janelas agora (ou None se o KWin não responder). Para o --simular e o Gurim Monitor."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return None
    nome = f"org.gurim.Otimizador.Consulta{os.getpid()}"
    plugin = f"gurim-otimizador-consulta-{os.getpid()}"
    resultado = {"janelas": None}
    laco = GLib.MainLoop()

    def metodo(_c, _r, _caminho, _i, nome_m, params, inv):
        if nome_m == "Janelas":
            try:
                resultado["janelas"] = json.loads(params.unpack()[0]).get("janelas", [])
            except ValueError:
                resultado["janelas"] = []
            inv.return_value(None)
            laco.quit()
        else:
            inv.return_value(GLib.Variant("(s)", ("{}",)) if nome_m in ("Estado", "LimparAgora") else None)

    no = Gio.DBusNodeInfo.new_for_xml(XML)
    reg = bus.register_object(CAMINHO, no.interfaces[0], metodo, None, None)
    dono = Gio.bus_own_name_on_connection(bus, nome, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)
    try:
        if carregar_script_kwin(bus, nome, plugin, vigiar=False):
            GLib.timeout_add(int(tempo * 1000), laco.quit)
            laco.run()
    finally:
        descarregar_script_kwin(bus, plugin)
        Gio.bus_unown_name(dono)
        bus.unregister_object(reg)
    return resultado["janelas"]


# ------------------------------------------------------------------ bandeja, MPRIS, inibições, áudio
def bandeja_pids(bus):
    pids = set()
    try:
        itens = _chamar(bus, "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher",
                        "org.freedesktop.DBus.Properties", "Get",
                        GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")),
                        "(v)")[0]
    except GLib.Error:
        return pids
    for item in itens or []:
        nome = item.split("/", 1)[0]
        pid = pid_do_nome(bus, nome)
        if pid:
            pids.add(pid)
    return pids


def nomes_no_barramento(bus):
    try:
        return _chamar(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                       "ListNames", None, "(as)")[0]
    except GLib.Error:
        return []


def mpris_tocando(bus, nomes=None):
    pids = set()
    for n in nomes if nomes is not None else nomes_no_barramento(bus):
        if not n.startswith("org.mpris.MediaPlayer2."):
            continue
        try:
            st = _chamar(bus, n, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus")), "(v)", 600)[0]
        except GLib.Error:
            continue
        if st == "Playing":
            pid = pid_do_nome(bus, n)
            if pid:
                pids.add(pid)
    return pids


def inibicoes(bus):
    """(pids, nomes). login1: só modo block de sleep/idle (o 'delay' de antes de suspender não conta)."""
    pids, nomes = set(), set()
    try:
        sistema = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        lista = _chamar(sistema, "org.freedesktop.login1", "/org/freedesktop/login1",
                        "org.freedesktop.login1.Manager", "ListInhibitors", None, "(a(ssssuu))")[0]
        for what, _who, _why, modo, uid, pid in lista:
            if modo == "block" and uid == os.getuid() and ("sleep" in what or "idle" in what):
                pids.add(int(pid))
    except GLib.Error:
        pass
    try:
        lista = _chamar(bus, "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/PolicyAgent",
                        "org.kde.Solid.PowerManagement.PolicyAgent", "ListInhibitions", None, "(a(ss))")[0]
        for quem, _porque in lista:
            if quem:
                nomes.add(quem)
    except GLib.Error:
        pass
    return pids, nomes


def audio_ativo():
    """(pids, nomes): fluxos tocando (sink-inputs não pausados) e gravando (source-outputs)."""
    pids, nomes = set(), set()
    for tipo in ("sink-inputs", "source-outputs"):
        try:
            r = subprocess.run(["pactl", "-f", "json", "list", tipo], capture_output=True, text=True, timeout=3,
                               stdin=subprocess.DEVNULL)
            dados = json.loads(r.stdout or "[]")
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        for f in dados:
            if f.get("corked"):
                continue
            pr = f.get("properties", {})
            if pr.get("media.class", "").startswith("Stream/Input") and pr.get("node.virtual") == "true":
                continue
            # monitores de pico (visualizadores, o próprio Plasma) não são gravação de verdade
            if tipo == "source-outputs" and pr.get("stream.monitor") == "true":
                continue
            try:
                pids.add(int(pr.get("application.process.id", 0)))
            except ValueError:
                pass
            for k in ("application.process.binary", "pipewire.access.portal.app_id", "application.id"):
                if pr.get(k):
                    nomes.add(pr[k])
    pids.discard(0)
    return pids, nomes


def preencher(q, janelas=None, consultar_janelas=True):
    """Preenche um Quadro com todos os sinais (o que falhar fica vazio; janelas None = desconhecido)."""
    try:
        bus = sessao()
    except GLib.Error:
        bus = None
    if janelas is not None:
        q.janelas = janelas
    elif consultar_janelas:
        q.janelas = janelas_uma_vez()
    if bus is not None:
        q.bandeja = bandeja_pids(bus)
        q.mpris = mpris_tocando(bus)
        q.inibe, q.inibe_nomes = inibicoes(bus)
    q.audio, q.audio_nomes = audio_ativo()
    q.aplicar_sinais()
    return q
