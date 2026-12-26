"""Janela do Gurim Notes: escrever uma nota à esquerda, todas as notas à direita."""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import notes_comum as C  # noqa: E402  (põe /usr/lib/gurim no caminho)
import notes_dados as dados  # noqa: E402

import gurim_aparencia as AP  # noqa: E402
import gurim_motor as M  # noqa: E402

VERSAO = "1.0.0"
NOME = "Gurim Notes"
ESTADO = {"normal": "Sem prazo", "folga": "No prazo", "hoje": "Vence em breve", "perto": "Vencendo agora", "vencida": "Vencida"}
FILTROS = [("todas", "Todas"), ("prazo", "Com prazo"), ("vencida", "Vencidas")]

CSS = """
.notes { background-color: @m_opaco; color: @m_texto; }
.notes headerbar { background-color: @m_opaco; background-image: none; border: none; border-bottom: 1px solid @m_linha; box-shadow: none; min-height: 40px; }
.notes headerbar, .notes headerbar label, .notes headerbar button { color: @m_texto; }
.notes headerbar button { background: none; border: none; box-shadow: none; }
.notes headerbar button:hover { background-color: alpha(@m_destaque, 0.16); }
.notes label { color: @m_texto; }
.notes .suave { color: @m_suave; font-size: 12px; }
.notes .titulo { font-weight: 700; font-size: 14px; }
.notes .painel { background-color: @m_card; border: 1px solid @m_linha; border-radius: 8px; padding: 16px; }
.notes .escrever { border: 1px solid @m_linha2; border-radius: 6px; background-color: @m_campo; }
.notes textview, .notes textview text { background: transparent; color: @m_texto; font-size: 14px; }
.notes button.simples { background-image: none; background-color: transparent; color: @m_texto; border: 1px solid @m_linha2; border-radius: 6px; box-shadow: none; padding: 4px 10px; min-height: 22px; }
.notes button.simples:hover { background-color: alpha(@m_destaque, 0.14); }
.notes button.simples:checked { border-color: @m_destaque; background-color: alpha(@m_destaque, 0.20); }
.notes button.primario { background-image: none; background-color: @m_destaque; border: none; border-radius: 6px; box-shadow: none; padding: 7px 14px; }
.notes button.primario, .notes button.primario label { color: @m_sobre_destaque; font-weight: 700; }
.notes button.primario:disabled { opacity: 0.45; }
.notes button.filtro { background: none; border: none; border-bottom: 2px solid transparent; border-radius: 0; box-shadow: none; padding: 4px 8px; }
.notes button.filtro label { color: @m_suave; }
.notes button.filtro:checked { border-bottom-color: @m_destaque; }
.notes button.filtro:checked label { color: @m_texto; }
.notes flowbox, .notes scrolledwindow, .notes viewport { background: none; border: none; }
.notes flowboxchild { padding: 0; border-radius: 6px; outline: none; background: none; }
.notes button.icone { background: none; border: none; box-shadow: none; padding: 3px; min-width: 22px; min-height: 22px; border-radius: 4px; }
.notes button.icone:hover { background-color: alpha(@m_texto, 0.12); }
.notes .aviso { background-color: @m_opaco; border: 1px solid @m_linha2; border-radius: 6px; padding: 8px 12px; }
"""


def rotulo(texto, classe=None, **k):
    r = Gtk.Label(label=texto, **{"xalign": 0, **k})
    if classe:
        r.get_style_context().add_class(classe)
    return r


def botao(texto, classe, acao, tipo=Gtk.Button, **k):
    b = tipo(label=texto, **k)
    b.get_style_context().add_class(classe)
    b.connect("toggled" if tipo is Gtk.ToggleButton else "clicked", acao)
    return b


class Janela(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=NOME, icon_name="gurim-notes")
        self.set_default_size(980, 580)
        self.get_style_context().add_class("notes")
        M.aplicar(self, CSS)
        self.prazo = None
        self.filtro = "todas"
        self.marcando = False
        self.apagada = None
        self.assinatura = None
        self.cores = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.cores, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        barra = Gtk.HeaderBar(show_close_button=True, title=NOME)
        menu = Gio.Menu()
        menu.append("Aparência da janela…", "win.aparencia")
        menu.append(f"Sobre o {NOME}", "win.sobre")
        m = Gtk.MenuButton(menu_model=menu, relief=Gtk.ReliefStyle.NONE, tooltip_text="Menu")
        m.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        barra.pack_end(m)
        for nome, acao in (("aparencia", lambda *_: AP.dialogo(self)), ("sobre", self.sobre)):
            a = Gio.SimpleAction.new(nome, None)
            a.connect("activate", acao)
            self.add_action(a)
        AP.preparar(self, barra, "notes", menus="motor")

        corpo = Gtk.Box(spacing=18, margin=16)
        corpo.pack_start(self.painel_escrever(), False, False, 0)
        corpo.pack_start(self.painel_notas(), True, True, 0)
        camada = Gtk.Overlay()
        camada.add(corpo)
        self.aviso = Gtk.Box(spacing=12, halign=Gtk.Align.END, valign=Gtk.Align.END, margin=16, no_show_all=True)
        self.aviso.get_style_context().add_class("aviso")
        self.aviso_texto = rotulo("Nota apagada.")
        self.aviso_botao = botao("Desfazer", "simples", self.desfazer)
        for w in (self.aviso_texto, self.aviso_botao):
            w.show()
            self.aviso.add(w)
        camada.add_overlay(self.aviso)
        AP.adicionar(self, camada)

        self.vigia = Gio.File.new_for_path(str(dados.arquivo())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.vigia.connect("changed", lambda *_: self.recarregar())
        M.ao_mudar(lambda _e: self.recarregar(True))
        GLib.timeout_add_seconds(30, lambda: self.recarregar() or True)   # o prazo muda a cor com o tempo
        self.connect("key-press-event", self.tecla)
        self.recarregar(True)
        self.escrever.grab_focus()

    # ── nova nota ──
    def painel_escrever(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        caixa.get_style_context().add_class("painel")
        caixa.set_size_request(290, -1)
        caixa.pack_start(rotulo("Nova nota", "titulo"), False, False, 0)
        rol = Gtk.ScrolledWindow(vexpand=True)
        rol.get_style_context().add_class("escrever")
        self.escrever = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                     left_margin=10, right_margin=10, top_margin=10, bottom_margin=10)
        self.escrever.get_buffer().connect("changed", self.escreveu)
        rol.add(self.escrever)
        caixa.pack_start(rol, True, True, 0)
        caixa.pack_start(rotulo("Prazo", "suave"), False, False, 0)
        grade = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        self.botoes_prazo = {}
        for i, (chave, texto) in enumerate((("nada", "Sem prazo"), ("hoje", "Hoje, 18h"), ("amanha", "Amanhã, 9h"), ("outro", "Escolher…"))):
            b = botao(texto, "simples", lambda *_: None, Gtk.ToggleButton)
            b.connect("button-release-event", lambda _b, _e, c=chave: self.escolher_prazo(c))
            b.connect("key-press-event", lambda _b, e, c=chave: e.keyval in (Gdk.KEY_Return, Gdk.KEY_space) and self.escolher_prazo(c))
            grade.attach(b, i % 2, i // 2, 1, 1)
            self.botoes_prazo[chave] = b
        caixa.pack_start(grade, False, False, 0)
        self.vidro = Gtk.CheckButton(label="Nota de vidro (translúcida)")
        caixa.pack_start(self.vidro, False, False, 0)
        self.colocar = botao("Colocar na área de trabalho", "primario", self.criar, tooltip_text="Ctrl+Enter")
        caixa.pack_start(self.colocar, False, False, 0)
        self.marcar_prazo("nada")
        self.escreveu()
        return caixa

    def texto(self):
        b = self.escrever.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), True).strip()

    def escreveu(self, *_):
        if hasattr(self, "colocar"):
            n = len(self.texto())
            self.colocar.set_sensitive(0 < n <= dados.LIMITE)
            self.colocar.set_label("Colocar na área de trabalho" if n <= dados.LIMITE else f"Passou {n - dados.LIMITE} caracteres")

    def marcar_prazo(self, chave):
        for c, b in self.botoes_prazo.items():
            b.set_active(c == chave)
        self.botoes_prazo["outro"].set_label(dados.instante(self.prazo).strftime("%d/%m, %H:%M") if chave == "outro" else "Escolher…")
        self.prazo_marcado = chave

    def escolher_prazo(self, chave):
        if chave == "outro":
            ok, valor = self.pedir_prazo(self.prazo)
            if ok:
                self.prazo = valor
            chave = ("outro" if valor else "nada") if ok else self.prazo_marcado
        else:
            self.prazo = {"nada": None, "hoje": C.as_horas(0, 18), "amanha": C.as_horas(1, 9)}[chave]
        self.marcar_prazo(chave)
        return True

    def pedir_prazo(self, atual):
        return C.dialogo_prazo(self, atual)

    def criar(self, *_):
        t = self.texto()
        if not 0 < len(t) <= dados.LIMITE:
            return
        n = dados.criar(t, self.prazo, "vidro" if self.vidro.get_active() else "gurim")
        C.mostrar(n["id"])
        self.escrever.get_buffer().set_text("")
        self.prazo = None
        self.marcar_prazo("nada")
        self.recarregar()

    # ── todas as notas ──
    def painel_notas(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        topo = Gtk.Box(spacing=4)
        self.filtros = {}
        for chave, texto in FILTROS:
            b = botao(texto, "filtro", lambda *_: None, Gtk.ToggleButton)
            b.connect("clicked", lambda _b, c=chave: self.filtrar(c))
            topo.pack_start(b, False, False, 0)
            self.filtros[chave] = b
        self.busca = Gtk.SearchEntry(placeholder_text="Procurar nas notas", width_chars=24)
        self.busca.connect("search-changed", lambda *_: self.recarregar(True))
        topo.pack_end(self.busca, False, False, 0)
        caixa.pack_start(topo, False, False, 0)
        self.grade = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3,
                                 max_children_per_line=5, column_spacing=10, row_spacing=10, valign=Gtk.Align.START)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol.add(self.grade)
        self.vazio = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.vazio_titulo = rotulo("", "titulo", xalign=0.5)
        self.vazio_texto = rotulo("", "suave", xalign=0.5, justify=Gtk.Justification.CENTER)
        self.vazio.add(self.vazio_titulo)
        self.vazio.add(self.vazio_texto)
        self.pilha = Gtk.Stack()
        self.pilha.add_named(rol, "notas")
        self.pilha.add_named(self.vazio, "vazio")
        caixa.pack_start(self.pilha, True, True, 0)
        return caixa

    def filtrar(self, chave):
        if self.marcando:       # set_active() também emite "clicked"
            return
        if self.filtro != chave:
            self.filtro = chave
            self.recarregar(True)
        elif not self.filtros[chave].get_active():
            self.marcando = True
            self.filtros[chave].set_active(True)
            self.marcando = False

    def recarregar(self, forcar=False):
        notas = [{**n, "nivel": dados.urgencia(n.get("vence_em")), "aberta": dados.viva(n)} for n in dados.ler()]
        chaves = ("id", "texto", "vence_em", "nivel", "aberta", "tema")
        nova = [[n.get(c) for c in chaves] for n in notas]
        if nova == self.assinatura and not forcar:
            return
        self.assinatura = nova
        vencidas = sum(n["nivel"] == "vencida" for n in notas)
        self.marcando = True
        for c, texto in FILTROS:
            self.filtros[c].set_active(c == self.filtro)
            self.filtros[c].set_label(f"{texto} ({len(notas) if c == 'todas' else vencidas})" if c != "prazo" else texto)
        self.marcando = False
        q = self.busca.get_text().strip().casefold()
        ordem = {"vencida": 0, "perto": 1, "hoje": 2, "folga": 3, "normal": 4}
        vistas = [n for n in reversed(notas) if q in str(n.get("texto") or "").casefold()
                  and (self.filtro == "todas" or (self.filtro == "prazo" and n.get("vence_em")) or n["nivel"] == self.filtro)]
        vistas.sort(key=lambda n: (ordem[n["nivel"]], n.get("vence_em") or ""))
        for w in self.grade.get_children():
            w.destroy()
        escuro = M.escuro()
        css = []
        for n in vistas:
            self.grade.add(self.cartao(n))
        for nivel in ordem:
            p = dados.cor_de(nivel, "gurim", escuro)
            borda = p["borda"]
            css.append(f".notes .nota-{nivel} {{ background-color: {p['fundo'] if nivel != 'normal' else '@m_card2'}; border: 1px solid {borda};"
                       f" border-top: 3px solid {p['destaque']}; border-radius: 6px; padding: 8px 6px 6px 12px; }}"
                       f" .notes .nota-{nivel} label.estado {{ color: {p['destaque']}; font-size: 11.5px; font-weight: 600; }}")
        self.cores.load_from_data("\n".join(css).encode())
        if not vistas:
            sem = not notas
            self.vazio_titulo.set_text("Nenhuma nota ainda" if sem else "Nada por aqui")
            self.vazio_texto.set_text("Escreva ao lado e coloque na área de trabalho.\nCom prazo, a cor muda e o sistema avisa quando estiver vencendo."
                                      if sem else "Nenhuma nota com esse filtro ou essa busca.")
        self.pilha.show_all()       # a pilha ignora a troca para uma página que ainda não foi mostrada
        self.pilha.set_visible_child_name("notas" if vistas else "vazio")

    def cartao(self, n):
        ident = n["id"]
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        caixa.get_style_context().add_class(f"nota-{n['nivel']}")
        caixa.set_size_request(190, 132)
        quando = dados.instante(n.get("vence_em"))
        estado = ESTADO[n["nivel"]] + (f" · {quando:%d/%m %H:%M}" if quando else "")
        topo = Gtk.Box()
        topo.pack_start(rotulo(estado, "estado", ellipsize=Pango.EllipsizeMode.END), True, True, 0)
        texto = rotulo((n.get("texto") or "").strip() or "Nota vazia", wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=4,
                       ellipsize=Pango.EllipsizeMode.END, max_width_chars=22, yalign=0, margin_end=6)
        texto.set_tooltip_text((n.get("texto") or "").strip()[:600] or None)
        pe = Gtk.Box(spacing=2)
        pe.pack_start(botao("Tirar da tela" if n["aberta"] else "Mostrar", "simples",
                            lambda *_: self.esconder(ident) if n["aberta"] else self.mostrar(ident)), False, False, 0)
        for icone, dica, acao in (("user-trash-symbolic", "Apagar", self.apagar), ("appointment-new-symbolic", "Mudar o prazo", self.mudar_prazo)):
            b = Gtk.Button(image=Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.MENU), tooltip_text=dica)
            b.get_style_context().add_class("icone")
            b.connect("clicked", lambda _b, a=acao: a(ident))
            pe.pack_end(b, False, False, 0)
        caixa.pack_start(topo, False, False, 0)
        caixa.pack_start(texto, True, True, 0)
        caixa.pack_start(pe, False, False, 0)
        return caixa

    def mostrar(self, ident):
        n = dados.atualizar(ident, na_mesa=True)
        if n and not dados.viva(n):
            C.mostrar(ident)

    def esconder(self, ident):
        dados.atualizar(ident, na_mesa=False)

    def mudar_prazo(self, ident):
        n = dados.nota(ident)
        if n:
            ok, valor = self.pedir_prazo(n.get("vence_em"))
            if ok:
                dados.definir_prazo(ident, valor)
                self.recarregar()

    def apagar(self, ident):
        self.apagada = dados.apagar(ident)
        self.recarregar()
        if self.apagada:
            self.aviso.show()
            atual = self.apagada
            GLib.timeout_add_seconds(8, lambda: self.aviso.hide() if self.apagada is atual else None)

    def desfazer(self, *_):
        n, self.apagada = self.apagada, None
        self.aviso.hide()
        if n:
            dados.devolver(n)
            if n.get("na_mesa"):
                C.mostrar(n["id"])
            self.recarregar()

    def tecla(self, _j, e):
        if e.state & Gdk.ModifierType.CONTROL_MASK:
            if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                self.criar()
                return True
            if e.keyval in (Gdk.KEY_f, Gdk.KEY_F):
                self.busca.grab_focus()
                return True
            if e.keyval in (Gdk.KEY_n, Gdk.KEY_N):
                self.escrever.grab_focus()
                return True
        return False

    def sobre(self, *_):
        d = Gtk.AboutDialog(transient_for=self, modal=True, program_name=NOME, version=VERSAO, logo_icon_name="gurim-notes",
                            comments="Notas adesivas na área de trabalho, com prazo e aviso.", website="https://gurimos.cloud",
                            license_type=Gtk.License.GPL_3_0,
                            authors=["Aryeh Yilut (Marcelo): desenvolvedor principal", "Ériton Nascimento: cooperação e revisão"])
        d.get_style_context().add_class("notes")
        d.run()
        d.destroy()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.gurim.Notes")
        self.janela = None

    def do_activate(self):
        if self.janela is None:
            self.janela = Janela(self)
            self.janela.connect("destroy", lambda *_: setattr(self, "janela", None))
            self.janela.show_all()
        self.janela.present()


def abrir():
    GLib.set_prgname("io.github.gurim.Notes")
    GLib.set_application_name(NOME)
    App().run([NOME])
