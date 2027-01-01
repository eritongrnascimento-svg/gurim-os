"""Página "Teclado virtual" do Gurim Teclado: mostra e ajusta o Gurim Teclado Virtual (pacote próprio)."""
import json
import os
import shutil
import subprocess

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
CFG = os.path.join(CONF, "gurim", "teclado-virtual.json")
AUTOSTART = os.path.join(CONF, "autostart", "gurim-teclado-virtual.desktop")
PROGRAMA = "gurim-teclado-virtual"


def ler():
    try:
        with open(CFG, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar(chave, valor):
    d = ler()
    d[chave] = valor
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(CFG + ".tmp", CFG)


def chamar(opcao):
    subprocess.Popen([PROGRAMA, opcao], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ao_entrar(ligar):
    if ligar:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w", encoding="utf-8") as f:
            f.write(f"[Desktop Entry]\nType=Application\nName=Gurim Teclado Virtual\nExec={PROGRAMA} --iniciar\n"
                    "Icon=io.github.gurim.TecladoVirtual\nNoDisplay=true\n")
        chamar("--iniciar")
    elif os.path.exists(AUTOSTART):
        os.remove(AUTOSTART)


class PainelVirtual(Gtk.Box):
    def __init__(self, rotulo, botao, card):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._rotulo, self._card, self.d = rotulo, card, ler()
        self.pack_start(rotulo("TECLADO VIRTUAL", "gt-rotulo"), False, False, 0)
        self.pack_start(rotulo("Teclado na tela", "gt-titulo"), False, False, 0)
        if not shutil.which(PROGRAMA):
            self.pack_start(rotulo("O Gurim Teclado Virtual não está instalado. Ele está na Gurim Store.", "gt-sub"),
                            False, False, 0)
            return
        self.pack_start(rotulo("Para tela de toque, para quem tem dificuldade com o teclado físico ou quando ele falha. "
                               "Digita em qualquer app. Nada do que você escreve é guardado.", "gt-sub"), False, False, 0)
        c = card()
        acoes = Gtk.Box(spacing=8)
        acoes.pack_start(botao("Mostrar o teclado", "gt-primario", lambda: chamar("--mostrar")), False, False, 0)
        acoes.pack_start(botao("Esconder", "gt-secundario", lambda: chamar("--esconder")), False, False, 0)
        acoes.pack_end(rotulo("Meta Alt V", "gt-tecla"), False, False, 0)
        c.pack_start(acoes, False, False, 0)
        sw = Gtk.Switch(active=os.path.exists(AUTOSTART))
        sw.connect("notify::active", lambda s, _p: ao_entrar(s.get_active()))
        self._linha(c, "Deixar pronto ao entrar", "Fica escondido e abre mais rápido quando você chamar.", sw)
        self._linha(c, "Aparecer sozinho", "Abre ao entrar num campo de texto e some ao sair dele.",
                    self._chave("sozinho", False, self._sozinho))
        self.pack_start(c, False, False, 0)
        c = card()
        self._linha(c, "Modelo", "Completo tem setas e atalhos. Compacto tem teclas grandes.", self._opcoes(
            "modelo", "completo", (("completo", "Completo"), ("compacto", "Compacto"))))
        self._linha(c, "Tamanho", None, self._opcoes(
            "tamanho", "medio", (("pequeno", "Pequeno"), ("medio", "Médio"), ("grande", "Grande"))))
        self._linha(c, "Lugar", None, self._opcoes("borda", "baixo", (("baixo", "Embaixo"), ("cima", "Em cima"))))
        self._linha(c, "Empurrar as janelas", "O teclado não cobre o que você está escrevendo.", self._chave("encaixar", True))
        self._linha(c, "Teclas F1 a F12", "Uma linha a mais no modelo completo.", self._chave("funcoes", False))
        self.pack_start(c, False, False, 0)
        c = card()
        self._linha(c, "Sugerir palavras", "Mostra palavras do dicionário, já com acento.", self._chave("sugestoes", True))
        self._linha(c, "Som ao tocar", None, self._chave("som", False))
        self._linha(c, "Digitar sem clicar", "Pare o ponteiro sobre a tecla para apertá-la.", self._opcoes(
            "parado", "0", (("0", "Desligado"), ("700", "Rápido"), ("1100", "Normal"), ("1800", "Devagar")), int))
        self.pack_start(c, False, False, 0)

    def _linha(self, c, titulo, nota, w):
        linha = Gtk.Box(spacing=14)
        tx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        tx.pack_start(self._rotulo(f"<b>{titulo}</b>", markup=True), False, False, 0)
        if nota:
            tx.pack_start(self._rotulo(nota, "gt-sub"), False, False, 0)
        linha.pack_start(tx, True, True, 0)
        w.set_valign(Gtk.Align.CENTER)
        w.get_accessible().set_name(titulo)
        linha.pack_end(w, False, False, 0)
        c.pack_start(linha, False, False, 0)

    def _chave(self, chave, padrao, depois=None):
        sw = Gtk.Switch(active=bool(self.d.get(chave, padrao)))

        def mudou(s, _p):
            if depois:
                depois(s.get_active())
            gravar(chave, s.get_active())
        sw.connect("notify::active", mudou)
        return sw

    def _opcoes(self, chave, padrao, opcoes, tipo=str):
        cb = Gtk.ComboBoxText()
        for k, t in opcoes:
            cb.append(k, t)
        cb.set_active_id(str(self.d.get(chave, padrao)))
        if cb.get_active() < 0:
            cb.set_active_id(padrao)
        cb.connect("changed", lambda w: gravar(chave, tipo(w.get_active_id())))
        return cb

    @staticmethod
    def _sozinho(ligar):
        """Os apps só avisam onde está o foco com a acessibilidade ligada."""
        if ligar:
            try:
                Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                    "org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                    GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", True))), None, 0, 3000, None)
            except GLib.Error:
                pass
            ao_entrar(True)


