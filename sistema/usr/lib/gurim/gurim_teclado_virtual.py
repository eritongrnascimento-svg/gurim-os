"""Gurim Teclado: página "Teclado virtual" — substitui o atalho e as Preferências do Onboard.

O teclado em si continua sendo o Onboard (o programa); aqui ficam abrir/fechar, abrir ao entrar na
sessão (autostart próprio: o do Onboard só vale no Unity/MATE), modelo, tema, encaixe na borda e as
opções que importam. Tudo do usuário (GSettings org.onboard), sem senha.
"""
import glob
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

PASTA = "/usr/share/onboard"
AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                         "autostart", "gurim-teclado-virtual.desktop")
DBUS_NOME, DBUS_CAMINHO, DBUS_IFACE = "org.onboard.Onboard", "/org/onboard/Onboard/Keyboard", \
    "org.onboard.Onboard.Keyboard"

MODELOS = [("Compact", "Compacto", "Letras, números e símbolos em abas"),
           ("Full Keyboard", "Completo", "Igual ao teclado físico, com teclado numérico"),
           ("Small", "Pequeno", "Para telas pequenas, com emojis"),
           ("Phone", "Celular", "Teclas grandes, no jeito do celular"),
           ("Whiteboard", "Lousa", "Setas, grego e símbolos para apresentações")]
TEMAS = {"Blackboard": "Lousa", "Charcoal": "Carvão", "DarkRoom": "Quarto escuro", "Droid": "Droid",
         "HighContrast": "Alto contraste", "LowContrast": "Baixo contraste", "Model M": "Clássico",
         "Nightshade": "Noturno", "ModelM": "Clássico", "Ambiance": "Ambiente", "AmbianceDark": "Ambiente escuro"}


def _schema(nome):
    fonte = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new(nome) if fonte and fonte.lookup(nome, True) else None


def _proxy():
    try:
        return Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                                              DBUS_NOME, DBUS_CAMINHO, DBUS_IFACE, None)
    except GLib.Error:
        return None


def rodando():
    p = _proxy()
    return bool(p and p.get_name_owner())


def mostrar(ligar):
    p = _proxy()
    if p and p.get_name_owner():
        try:
            p.call_sync("Show" if ligar else "Hide", None, Gio.DBusCallFlags.NONE, 2000, None)
            return
        except GLib.Error:
            pass
    if ligar and shutil.which("onboard"):
        # XWayland: o Onboard ainda não fala o protocolo de teclado virtual do Wayland
        subprocess.Popen(["onboard"], start_new_session=True, env={**os.environ, "GDK_BACKEND": "x11"},
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def abre_ao_entrar():
    return os.path.exists(AUTOSTART)


def mudar_autostart(ligar):
    if not ligar:
        try:
            os.remove(AUTOSTART)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
    with open(AUTOSTART, "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Teclado virtual (Gurim)\n"
                "Exec=env GDK_BACKEND=x11 onboard --startup-delay=3.0\nIcon=onboard\n"
                "X-GNOME-Autostart-enabled=true\nNoDisplay=true\n")


def temas():
    """[(caminho, rótulo)] dos temas instalados do Onboard."""
    out = []
    for arq in sorted(glob.glob(os.path.join(PASTA, "themes", "*.theme"))):
        nome = os.path.splitext(os.path.basename(arq))[0]
        out.append((arq, TEMAS.get(nome, nome)))
    return out


class PainelOnboard(Gtk.Box):
    """Página no visual do Gurim Teclado (classes gt-*)."""

    def __init__(self, rotulo, botao, card):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._rotulo, self._botao, self._card = rotulo, botao, card
        self.geral = _schema("org.onboard")
        self.janela_s = _schema("org.onboard.window")
        self.auto = _schema("org.onboard.auto-show")
        self.tecla = _schema("org.onboard.keyboard")
        self.sugestoes = _schema("org.onboard.typing-assistance.word-suggestions")
        self.pack_start(rotulo("TECLADO VIRTUAL", "gt-rotulo"), False, False, 0)
        self.pack_start(rotulo("Teclado na tela", "gt-titulo"), False, False, 0)
        if not (self.geral and shutil.which("onboard")):
            self.pack_start(rotulo("O teclado virtual (Onboard) não está instalado.", "gt-sub"), False, False, 0)
            return
        self.pack_start(rotulo("Para telas sensíveis ao toque, para quem tem dificuldade com o teclado físico "
                               "ou quando ele falha. Digita em qualquer app.", "gt-sub"), False, False, 0)
        self.pack_start(self._card_uso(), False, False, 0)
        self.pack_start(self._card_modelo(), False, False, 0)
        self.pack_start(self._card_aparencia(), False, False, 0)
        self.pack_start(self._card_opcoes(), False, False, 0)

    def _linha(self, titulo, nota, widget):
        linha = Gtk.Box(spacing=14)
        tx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tx.pack_start(self._rotulo(f"<b>{titulo}</b>" if nota is None else titulo, markup=nota is None),
                      False, False, 0)
        if nota:
            tx.pack_start(self._rotulo(nota, "gt-sub"), False, False, 0)
        linha.pack_start(tx, True, True, 0)
        widget.set_valign(Gtk.Align.CENTER)
        linha.pack_end(widget, False, False, 0)
        return linha

    def _chave(self, sch, chave):
        sw = Gtk.Switch()
        if sch and chave in sch.list_keys():
            sch.bind(chave, sw, "active", Gio.SettingsBindFlags.DEFAULT)
        else:
            sw.set_sensitive(False)
        return sw

    # ------------------------------------------------------------ uso
    def _card_uso(self):
        c = self._card()
        acoes = Gtk.Box(spacing=8)
        acoes.pack_start(self._botao("Mostrar o teclado", "gt-primario", lambda: mostrar(True)), False, False, 0)
        acoes.pack_start(self._botao("Esconder", "gt-secundario", lambda: mostrar(False)), False, False, 0)
        c.pack_start(acoes, False, False, 0)
        sw = Gtk.Switch(active=abre_ao_entrar())
        sw.connect("notify::active", lambda s, _p: mudar_autostart(s.get_active()))
        c.pack_start(self._linha("Abrir ao entrar no sistema", "Fica pronto (minimizado no ícone da bandeja) "
                                 "desde o login.", sw), False, False, 0)
        c.pack_start(self._linha("Começar escondido", "Ao abrir sozinho, só aparece quando você chamar.",
                                 self._chave(self.geral, "start-minimized")), False, False, 0)
        return c

    # ------------------------------------------------------------ modelo
    def _card_modelo(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Modelo</b>", markup=True), False, False, 0)
        atual = os.path.splitext(os.path.basename(self.geral.get_string("layout") or "Compact"))[0]
        fluxo = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, min_children_per_line=2,
                            column_spacing=10, row_spacing=10, homogeneous=True)
        self.cartoes_modelo = {}
        for nome, titulo, desc in MODELOS:
            arq = os.path.join(PASTA, "layouts", f"{nome}.onboard")
            if not os.path.exists(arq):
                continue
            k = self._card()
            k.pack_start(self._rotulo(f"<b>{titulo}</b>", markup=True), False, False, 0)
            k.pack_start(self._rotulo(desc, "gt-sub"), False, False, 0)
            ev = Gtk.EventBox()
            ev.add(k)
            ev.connect("button-press-event", lambda *_a, n=nome, a=arq: self._escolher_modelo(n, a))
            self.cartoes_modelo[nome] = k
            fluxo.add(ev)
        c.pack_start(fluxo, False, False, 0)
        self._marcar_modelo(atual if atual in self.cartoes_modelo else "Compact")
        return c

    def _marcar_modelo(self, nome):
        for n, k in self.cartoes_modelo.items():
            (k.get_style_context().add_class if n == nome else k.get_style_context().remove_class)("marcado")

    def _escolher_modelo(self, nome, arq):
        self.geral.set_string("layout", arq)
        self._marcar_modelo(nome)

    # ------------------------------------------------------------ aparência
    def _card_aparencia(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Aparência e posição</b>", markup=True), False, False, 0)
        tema = Gtk.ComboBoxText()
        tema.append("", "Acompanhar o sistema")
        for arq, rot in temas():
            tema.append(arq, rot)
        tema.set_active_id(self.geral.get_string("theme") if self.geral.get_boolean("system-theme-tracking-enabled")
                           is False else "")
        if tema.get_active() < 0:
            tema.set_active(0)

        def mudou_tema(cb):
            arq = cb.get_active_id() or ""
            self.geral.set_boolean("system-theme-tracking-enabled", not arq)
            if arq:
                self.geral.set_string("theme", arq)
        tema.connect("changed", mudou_tema)
        c.pack_start(self._linha("Tema das teclas", "Cores e formato das teclas.", tema), False, False, 0)
        c.pack_start(self._linha("Encaixar na borda da tela", "Ocupa a largura toda e empurra as janelas "
                                 "para não ficar por cima do que você digita.",
                                 self._chave(self.janela_s, "docking-enabled")), False, False, 0)
        borda = Gtk.ComboBoxText()
        for k, t in (("bottom", "Embaixo"), ("top", "Em cima")):
            borda.append(k, t)
        if self.janela_s:
            self.janela_s.bind("docking-edge", borda, "active-id", Gio.SettingsBindFlags.DEFAULT)
        c.pack_start(self._linha("Borda", "Onde o teclado encaixado fica.", borda), False, False, 0)
        transp = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 80, 5)
        transp.set_size_request(220, -1)
        transp.set_value_pos(Gtk.PositionType.RIGHT)
        if self.janela_s:
            self.janela_s.bind("transparency", transp.get_adjustment(), "value", Gio.SettingsBindFlags.DEFAULT)
        c.pack_start(self._linha("Transparência", "Deixa ver o que está atrás do teclado.", transp), False, False, 0)
        return c

    # ------------------------------------------------------------ opções
    def _card_opcoes(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Digitação</b>", markup=True), False, False, 0)
        for titulo, nota, sch, chave in (
                ("Sugestão de palavras", "Mostra palavras prováveis acima das teclas e aprende com o uso.",
                 self.sugestoes, "enabled"),
                ("Som ao tocar", "Um clique a cada tecla.", self.tecla, "audio-feedback-enabled"),
                ("Aparecer sozinho num campo de texto", "Abre ao tocar onde se digita e some ao usar o teclado "
                 "físico. Funciona nos apps que avisam o foco (acessibilidade).", self.auto, "enabled"),
                ("Ícone na bandeja", "Um toque no ícone mostra ou esconde o teclado.", self.geral,
                 "show-status-icon")):
            c.pack_start(self._linha(titulo, nota, self._chave(sch, chave)), False, False, 0)
        return c
