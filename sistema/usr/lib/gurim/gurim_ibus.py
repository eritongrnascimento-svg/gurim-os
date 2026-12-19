"""Gurim Segurança: métodos de entrada (IBus) — substitui a janela "Preferências do IBus" (ibus-setup).

Tudo do usuário, sem senha: os métodos e atalhos ficam no GSettings do IBus (o daemon lê na hora) e,
no Wayland do Plasma, o KWin precisa apontar o "teclado virtual" para o painel do IBus (kwinrc).
Instalar métodos novos (japonês, chinês...) passa pelo auxiliar do Gurim Segurança (pkexec, lista fixa).
"""
import gettext
import glob
import os
import shutil
import subprocess
import threading
import xml.etree.ElementTree as ET

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

GERAL = "org.freedesktop.ibus.general"
ATALHOS = "org.freedesktop.ibus.general.hotkey"
PAINEL = "org.freedesktop.ibus.panel"
EMOJI = "org.freedesktop.ibus.panel.emoji"
PAINEL_WAYLAND = "/usr/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop"
COMPONENTES = "/usr/share/ibus/component"

# Métodos que dá para instalar daqui (o auxiliar só aceita estes nomes)
EXTRAS = [("ibus-mozc", "Japonês (Mozc)"), ("ibus-libpinyin", "Chinês simplificado (Pinyin)"),
          ("ibus-chewing", "Chinês tradicional (Chewing)"), ("ibus-hangul", "Coreano (Hangul)"),
          ("ibus-unikey", "Vietnamita (Unikey)"), ("ibus-m17n", "Índico, tailandês e outros (m17n)")]

IDIOMAS = {"pt": "Português", "en": "Inglês", "es": "Espanhol", "fr": "Francês", "de": "Alemão",
           "it": "Italiano", "ja": "Japonês", "zh": "Chinês", "ko": "Coreano", "ru": "Russo",
           "ar": "Árabe", "he": "Hebraico", "el": "Grego", "hi": "Hindi", "th": "Tailandês",
           "vi": "Vietnamita", "uk": "Ucraniano", "pl": "Polonês", "tr": "Turco", "nl": "Holandês"}


def _schema(nome):
    fonte = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new(nome) if fonte and fonte.lookup(nome, True) else None


def motores_disponiveis():
    """[(nome, rótulo, idioma, layout)] lidos dos componentes do IBus (não precisa do daemon rodando)."""
    lista, vistos = [], set()
    for arq in sorted(glob.glob(os.path.join(COMPONENTES, "*.xml"))):
        try:
            raiz = ET.parse(arq).getroot()
        except (ET.ParseError, OSError):
            continue
        for e in raiz.iter("engine"):
            nome = (e.findtext("name") or "").strip()
            if not nome or nome in vistos:
                continue
            vistos.add(nome)
            rot = (e.findtext("longname") or nome).strip()
            if nome.startswith("xkb:"):   # nomes dos layouts traduzidos pelo xkeyboard-config
                rot = gettext.dgettext("xkeyboard-config", rot)
            lang = (e.findtext("language") or "").strip().split("_")[0]
            lista.append((nome, rot, lang, (e.findtext("layout") or "").strip()))
    return lista


def rotulo_idioma(lang):
    return IDIOMAS.get(lang, lang.upper() if lang else "Outros")


def kwin_usa_ibus():
    try:
        r = subprocess.run(["kreadconfig6", "--file", "kwinrc", "--group", "Wayland", "--key", "InputMethod"],
                           capture_output=True, text=True, timeout=5)
        return "IBus" in r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def ligar_no_kwin(ligar):
    """No Wayland o KWin só entrega o teclado ao IBus se ele for o "teclado virtual" da sessão."""
    if not shutil.which("kwriteconfig6"):
        return False
    args = ["kwriteconfig6", "--file", "kwinrc", "--group", "Wayland", "--key", "InputMethod"]
    subprocess.run(args + ([PAINEL_WAYLAND] if ligar else ["--delete"]), timeout=5)
    # o KWin relê a configuração sem reiniciar a sessão
    subprocess.run(["dbus-send", "--session", "--type=signal", "/KWin", "org.kde.KWin.reloadConfig"], timeout=5)
    return True


def _acel_legivel(acel):
    k, m = Gtk.accelerator_parse(acel.replace("Control+", "<Control>").replace("Alt+", "<Alt>"))
    return Gtk.accelerator_get_label(k, m) if k else acel


class PainelIBus(Gtk.Box):
    """Card "Métodos de entrada" no visual do Gurim Segurança (classes gs-*)."""

    def __init__(self, rotulo, botao, card, auxiliar=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._rotulo, self._botao, self._card, self._auxiliar = rotulo, botao, card, auxiliar
        self.geral, self.atalhos = _schema(GERAL), _schema(ATALHOS)
        self.painel, self.emoji = _schema(PAINEL), _schema(EMOJI)
        self.todos = {n: (r, l, lay) for n, r, l, lay in motores_disponiveis()}

        if not self.geral:
            c = card()
            c.pack_start(rotulo("<b>Métodos de entrada</b>", markup=True, wrap=False), False, False, 0)
            c.pack_start(rotulo("O IBus não está instalado neste sistema.", "gs-sub"), False, False, 0)
            self.pack_start(c, False, False, 0)
            return
        self.pack_start(self._card_ligar(), False, False, 0)
        self.pack_start(self._card_metodos(), False, False, 0)
        self.pack_start(self._card_atalhos(), False, False, 0)
        self.pack_start(self._card_opcoes(), False, False, 0)
        self.pack_start(self._card_mais(), False, False, 0)

    # ------------------------------------------------------------ ligar
    def _card_ligar(self):
        c = self._card()
        linha = Gtk.Box(spacing=14)
        tx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tx.pack_start(self._rotulo("<b>Usar métodos de entrada (IBus)</b>", markup=True, wrap=False),
                      False, False, 0)
        tx.pack_start(self._rotulo("Para escrever em japonês, chinês, coreano e outros alfabetos, e abrir o "
                                   "seletor de emojis. Desligado, o teclado funciona normalmente.", "gs-sub"),
                      False, False, 0)
        linha.pack_start(tx, True, True, 0)
        self.sw_ligar = Gtk.Switch(valign=Gtk.Align.CENTER, active=kwin_usa_ibus())
        self.sw_ligar.connect("state-set", lambda _s, v: (ligar_no_kwin(v), False)[1])
        linha.pack_end(self.sw_ligar, False, False, 0)
        c.pack_start(linha, False, False, 0)
        return c

    # ------------------------------------------------------------ métodos
    def _card_metodos(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Métodos ativos</b>", markup=True, wrap=False), False, False, 0)
        c.pack_start(self._rotulo("O primeiro é o padrão. Troque entre eles com o atalho abaixo.", "gs-sub"),
                     False, False, 0)
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        c.pack_start(self.lista, False, False, 0)
        acoes = Gtk.Box(spacing=8)
        self.btn_add = Gtk.MenuButton(label="Adicionar método")
        self.btn_add.get_style_context().add_class("gs-primario")
        self.btn_add.set_popover(self._popover_adicionar())
        acoes.pack_start(self.btn_add, False, False, 0)
        for texto, f in (("Subir", lambda: self._mover(-1)), ("Descer", lambda: self._mover(1)),
                         ("Remover", self._remover)):
            acoes.pack_start(self._botao(texto, "gs-secundario", f), False, False, 0)
        c.pack_start(acoes, False, False, 0)
        self._recarregar_lista()
        return c

    def _ativos(self):
        return list(self.geral.get_strv("preload-engines"))

    def _gravar_ativos(self, nomes):
        self.geral.set_strv("preload-engines", nomes)
        self.geral.set_strv("engines-order", nomes)
        self._recarregar_lista()

    def _recarregar_lista(self, selecionar=None):
        for f in self.lista.get_children():
            self.lista.remove(f)
        ativos = self._ativos()
        if not ativos:
            vazio = self._rotulo("Nenhum método escolhido: o IBus usa o layout do teclado.", "gs-sub")
            vazio.set_margin_start(8)
            vazio.set_margin_top(6)
            vazio.set_margin_bottom(6)
            self.lista.add(vazio)
        for i, n in enumerate(ativos):
            rot, lang, _lay = self.todos.get(n, (n, "", ""))
            linha = Gtk.Box(spacing=10, margin=6)
            linha.pack_start(self._rotulo(f"{i + 1:02d}", "gs-rotulo", wrap=False), False, False, 0)
            linha.pack_start(self._rotulo(rot, wrap=False), True, True, 0)
            linha.pack_end(self._rotulo(rotulo_idioma(lang).upper(), "gs-rotulo", wrap=False), False, False, 0)
            r = Gtk.ListBoxRow()
            r.add(linha)
            r.nome = n
            self.lista.add(r)
            if n == selecionar:
                self.lista.select_row(r)
        self.lista.show_all()

    def _selecionado(self):
        r = self.lista.get_selected_row()
        return getattr(r, "nome", None) if r else None

    def _mover(self, d):
        n = self._selecionado()
        a = self._ativos()
        if n not in a:
            return
        i = a.index(n)
        j = max(0, min(len(a) - 1, i + d))
        a[i], a[j] = a[j], a[i]
        self._gravar_ativos(a)
        self._recarregar_lista(n)

    def _remover(self):
        n = self._selecionado()
        if n:
            self._gravar_ativos([x for x in self._ativos() if x != n])

    def _popover_adicionar(self):
        pop = Gtk.Popover()
        pop.get_style_context().add_class("gs-programas")
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=10)
        busca = Gtk.SearchEntry(placeholder_text="Procurar idioma ou método")
        caixa.pack_start(busca, False, False, 0)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol.set_size_request(380, 320)
        lb = Gtk.ListBox()
        # idioma do sistema primeiro, depois em ordem alfabética
        meu = (os.environ.get("LANG") or "pt").split("_")[0]
        itens = sorted(self.todos.items(),
                       key=lambda kv: (kv[1][1] != meu, rotulo_idioma(kv[1][1]), kv[1][0].lower()))
        for n, (rot, lang, _lay) in itens:
            r = Gtk.ListBoxRow()
            b = Gtk.Box(spacing=8, margin=4)
            b.pack_start(Gtk.Label(label=rot, xalign=0), True, True, 0)
            b.pack_end(self._rotulo(rotulo_idioma(lang).upper(), "gs-rotulo", wrap=False), False, False, 0)
            r.add(b)
            r.nome, r.texto = n, f"{rot} {rotulo_idioma(lang)} {n}".lower()
            lb.add(r)
        lb.set_filter_func(lambda r: busca.get_text().lower() in r.texto)
        busca.connect("search-changed", lambda *_: lb.invalidate_filter())

        def escolheu(_lb, r):
            if r.nome not in self._ativos():
                self._gravar_ativos(self._ativos() + [r.nome])
            pop.popdown()
        lb.connect("row-activated", escolheu)
        rol.add(lb)
        caixa.pack_start(rol, True, True, 0)
        caixa.show_all()
        pop.add(caixa)
        return pop

    # ------------------------------------------------------------ atalhos
    def _card_atalhos(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Atalhos</b>", markup=True, wrap=False), False, False, 0)
        grade = Gtk.Grid(column_spacing=14, row_spacing=10)
        # O seletor de emojis do IBus fica sem atalho: Meta+. é do Gurim Emojis (insere com um clique)
        linhas = [("Trocar de método", self.atalhos, "triggers"),
                  ("Digitar código Unicode", self.emoji, "unicode-hotkey")]
        for i, (texto, sch, chave) in enumerate(linhas):
            if not sch:
                continue
            grade.attach(self._rotulo(texto, wrap=False), 0, i, 1, 1)
            b = Gtk.Button(label=self._texto_atalho(sch, chave))
            b.get_style_context().add_class("gs-escolher")
            b.connect("clicked", self._gravar_atalho, sch, chave)
            grade.attach(b, 1, i, 1, 1)
        c.pack_start(grade, False, False, 0)
        c.pack_start(self._rotulo("Clique no atalho e aperte a combinação nova. Esc cancela, Backspace limpa.",
                                  "gs-sub"), False, False, 0)
        if shutil.which("gurim-emojis"):
            emo = Gtk.Box(spacing=14)
            tx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tx.pack_start(self._rotulo("Emojis: Meta+.", wrap=False), False, False, 0)
            tx.pack_start(self._rotulo("O Gurim Emojis põe o emoji direto onde você está digitando, com um clique.",
                                       "gs-sub"), False, False, 0)
            emo.pack_start(tx, True, True, 0)
            b = self._botao("Abrir o Gurim Emojis", "gs-secundario",
                            lambda: subprocess.Popen(["gurim-emojis", "--abrir"], start_new_session=True))
            b.set_valign(Gtk.Align.CENTER)
            emo.pack_end(b, False, False, 0)
            c.pack_start(emo, False, False, 0)
        return c

    def _texto_atalho(self, sch, chave):
        v = sch.get_strv(chave)
        return _acel_legivel(v[0]) if v else "Nenhum"

    def _gravar_atalho(self, botao, sch, chave):
        botao.set_label("Aperte a combinação…")
        janela = botao.get_toplevel()

        def tecla(_w, ev):
            k = Gdk.keyval_to_lower(ev.keyval)
            mods = ev.state & Gtk.accelerator_get_default_mod_mask()
            if k == Gdk.KEY_Escape:
                pass
            elif k == Gdk.KEY_BackSpace and not mods:
                sch.set_strv(chave, [])
            elif Gtk.accelerator_valid(k, mods) or k == Gdk.KEY_space:
                sch.set_strv(chave, [Gtk.accelerator_name(k, mods)])
            else:
                return True   # só um modificador: espera a tecla
            janela.disconnect(janela._gurim_tecla)
            botao.set_label(self._texto_atalho(sch, chave))
            return True
        janela._gurim_tecla = janela.connect("key-press-event", tecla)

    # ------------------------------------------------------------ opções
    def _card_opcoes(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Opções</b>", markup=True, wrap=False), False, False, 0)
        opcoes = [("Usar o layout do teclado do sistema", "Os métodos não trocam o layout configurado no Plasma.",
                   self.geral, "use-system-keyboard-layout"),
                  ("Mesmo método em todos os apps", "Desligado, cada janela lembra o próprio método.",
                   self.geral, "use-global-engine"),
                  ("Mostrar o texto em composição dentro do app", "Em vez de numa janelinha separada.",
                   self.geral, "embed-preedit-text"),
                  ("Ícone do IBus na bandeja", "Mostra o método atual perto do relógio.",
                   self.painel, "show-icon-on-systray")]
        for titulo, nota, sch, chave in opcoes:
            if not sch:
                continue
            linha = Gtk.Box(spacing=14)
            tx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tx.pack_start(self._rotulo(titulo, wrap=False), False, False, 0)
            tx.pack_start(self._rotulo(nota, "gs-sub"), False, False, 0)
            linha.pack_start(tx, True, True, 0)
            sw = Gtk.Switch(valign=Gtk.Align.CENTER)
            sch.bind(chave, sw, "active", Gio.SettingsBindFlags.DEFAULT)
            linha.pack_end(sw, False, False, 0)
            c.pack_start(linha, False, False, 0)
        return c

    # ------------------------------------------------------------ instalar mais
    def _card_mais(self):
        c = self._card()
        c.pack_start(self._rotulo("<b>Mais idiomas</b>", markup=True, wrap=False), False, False, 0)
        c.pack_start(self._rotulo("Métodos que não vêm instalados. Pede a senha de administrador.", "gs-sub"),
                     False, False, 0)
        fluxo = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3,
                            column_spacing=8, row_spacing=8)
        for pacote, texto in EXTRAS:
            instalado = os.path.exists(f"/usr/share/doc/{pacote}")
            b = Gtk.Button(label=("✓ " if instalado else "") + texto, sensitive=not instalado)
            b.get_style_context().add_class("gs-secundario")
            b.connect("clicked", self._instalar, pacote)
            fluxo.add(b)
        c.pack_start(fluxo, False, False, 0)
        self.mais_estado = self._rotulo("", "gs-sub")
        c.pack_start(self.mais_estado, False, False, 0)
        return c

    def _instalar(self, botao, pacote):
        if not self._auxiliar:
            return
        botao.set_sensitive(False)
        self.mais_estado.set_text(f"Instalando {pacote}…")

        def tarefa():
            cod, _out, err = self._auxiliar("instalar-ferramentas", pacote, tempo=1800)
            GLib.idle_add(fim, cod, err)

        def fim(cod, err):
            if cod == 0:
                self.todos = {n: (r, l, lay) for n, r, l, lay in motores_disponiveis()}
                botao.set_label("✓ " + botao.get_label())
                self.mais_estado.set_text("Instalado. Adicione o método em \"Métodos ativos\".")
                self.btn_add.set_popover(self._popover_adicionar())
            else:
                botao.set_sensitive(True)
                self.mais_estado.set_text("Não foi possível instalar: " + (err.strip().splitlines() or ["?"])[-1])
            return False
        threading.Thread(target=tarefa, daemon=True).start()
