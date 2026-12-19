"""Gurim Agenda: peças de interface comuns (GTK 3, visual vidro fino)."""
from datetime import date

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

import gurim_agenda_dados as D  # noqa: E402


def classe(w, *nomes):
    ctx = w.get_style_context()
    for n in nomes:
        for x in n.split():
            ctx.add_class(x)
    return w


def rotulo(texto="", *classes, xalign=0.0, wrap=False, markup=False, ellipsize=False):
    r = Gtk.Label(xalign=xalign)
    if markup:
        r.set_markup(texto)
    else:
        r.set_text(texto)
    if wrap:
        r.set_line_wrap(True)
        r.set_max_width_chars(40)
    if ellipsize:
        from gi.repository import Pango
        r.set_ellipsize(Pango.EllipsizeMode.END)
    return classe(r, *classes) if classes else r


def chips(opcoes, ativo, ao_mudar):
    """Caixa de botões alternados (um ativo). opcoes: [(chave, texto)]. Devolve (caixa, {chave: botão})."""
    caixa = Gtk.Box(spacing=4)
    botoes = {}
    for chave, texto in opcoes:
        b = classe(Gtk.ToggleButton(label=texto.upper()), "ga-chip")
        b.set_can_focus(False)
        b.set_active(chave == ativo)
        caixa.pack_start(b, False, False, 0)
        botoes[chave] = b

    def clicou(b, chave):
        if getattr(b, "_travado", False):
            return
        if not b.get_active():
            b._travado = True
            b.set_active(True)
            b._travado = False
            return
        for k, o in botoes.items():
            if k != chave and o.get_active():
                o._travado = True
                o.set_active(False)
                o._travado = False
        ao_mudar(chave)
    for k, b in botoes.items():
        b.connect("toggled", clicou, k)
    return caixa, botoes


def marcar_chip(botoes, chave):
    for k, b in botoes.items():
        b._travado = True
        b.set_active(k == chave)
        b._travado = False


def cartao(titulo=None, destaque=False, espaco=8):
    caixa = classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=espaco), "ga-card")
    if destaque:
        classe(caixa, "destaque")
    if titulo:
        caixa.pack_start(rotulo(titulo.upper(), "ga-rotulo"), False, False, 0)
    return caixa


def botao(texto, *classes, icone=None, dica=None, acao=None):
    b = Gtk.Button()
    if icone and texto:
        caixa = Gtk.Box(spacing=6)
        caixa.pack_start(Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.MENU), False, False, 0)
        caixa.pack_start(Gtk.Label(label=texto), False, False, 0)
        b.add(caixa)
    elif icone:
        b.set_image(Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.MENU))
    else:
        b.set_label(texto)
    if dica:
        b.set_tooltip_text(dica)
    if acao:
        b.connect("clicked", lambda *_: acao())
    b.set_can_focus(False)
    return classe(b, *(classes or ("ga-contorno",)))


def campo(texto="", largura=None, dica=None):
    e = classe(Gtk.Entry(text=texto), "ga-campo")
    if largura:
        e.set_width_chars(largura)
    if dica:
        e.set_placeholder_text(dica)
    return e


class CampoData(Gtk.Box):
    """Entrada dd/mm/aaaa com botão de calendário."""

    def __init__(self, d=None, ao_mudar=None):
        super().__init__(spacing=0)
        classe(self, "linked")
        self.ao_mudar = ao_mudar
        self.entrada = campo("", 10)
        self.pack_start(self.entrada, True, True, 0)
        b = classe(Gtk.MenuButton(image=Gtk.Image.new_from_icon_name("x-office-calendar-symbolic",
                                                                      Gtk.IconSize.MENU)), "ga-contorno")
        b.set_can_focus(False)
        pop = Gtk.Popover()
        self.cal = Gtk.Calendar()
        self.cal.connect("day-selected", self._escolheu)
        self.cal.connect("day-selected-double-click", lambda *_: pop.popdown())
        self.cal.set_margin_start(6)
        self.cal.set_margin_end(6)
        self.cal.set_margin_top(6)
        self.cal.set_margin_bottom(6)
        pop.add(self.cal)
        self.cal.show()
        b.set_popover(pop)
        pop.connect("show", lambda *_: self._sincronizar())
        self.pack_start(b, False, False, 0)
        self.entrada.connect("changed", lambda *_: self.ao_mudar and self.ao_mudar())
        self.definir(d or date.today())

    def _sincronizar(self):
        try:
            d = self.obter()
        except ValueError:
            return
        self._sinc = True
        self.cal.select_month(d.month - 1, d.year)
        self.cal.select_day(d.day)
        self._sinc = False

    def _escolheu(self, cal):
        if getattr(self, "_sinc", False):
            return
        a, m, dia = cal.get_date()
        self.definir(date(a, m + 1, dia))

    def definir(self, d):
        self.entrada.set_text(D.data_curta(d))

    def obter(self):
        return D.ler_data(self.entrada.get_text())


class CampoHora(Gtk.Box):
    """Hora e minuto em dois SpinButton com zero à esquerda."""

    def __init__(self, h=9, m=0, passo_min=5, vertical=False):
        super().__init__(spacing=2)
        self.h = self._spin(23, h, 1, vertical)
        self.m = self._spin(59, m, passo_min, vertical)
        self.pack_start(self.h, False, False, 0)
        self.pack_start(rotulo(":", "ga-mono"), False, False, 0)
        self.pack_start(self.m, False, False, 0)

    @staticmethod
    def _spin(maximo, valor, passo, vertical):
        s = classe(Gtk.SpinButton.new_with_range(0, maximo, 1), "ga-campo", "ga-mono")
        s.set_increments(passo, passo * 2)
        s.set_wrap(True)
        s.set_numeric(True)
        s.set_width_chars(2)
        s.set_value(valor)
        s.connect("output", lambda sp: sp.set_text(f"{int(sp.get_value()):02d}") or True)
        if vertical:
            s.set_orientation(Gtk.Orientation.VERTICAL)
        s.set_valign(Gtk.Align.CENTER)
        return s

    def obter(self):
        return int(self.h.get_value()), int(self.m.get_value())

    def definir(self, h, m):
        self.h.set_value(h)
        self.m.set_value(m)


def combo(opcoes, ativo=None):
    c = Gtk.ComboBoxText()
    for chave, texto in opcoes:
        c.append(str(chave), texto)
    if ativo is not None:
        c.set_active_id(str(ativo))
    if c.get_active() < 0:
        c.set_active(0)
    return c


def dialogo(pai, titulo, botao_ok="Salvar", excluir=False, largura=460):
    """Diálogo do app (Cancelar / Excluir / Salvar). Devolve (dialogo, grade)."""
    d = Gtk.Dialog(title=titulo, transient_for=pai, modal=True, use_header_bar=False)
    classe(d, "ga", "ga-dialogo", "opaco")
    d.set_default_size(largura, -1)
    if excluir:
        b = d.add_button("Excluir", 2)
        classe(b, "ga-perigo")
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    ok = d.add_button(botao_ok, Gtk.ResponseType.OK)
    classe(ok, "ga-principal")
    d.set_default_response(Gtk.ResponseType.OK)
    area = d.get_content_area()
    area.set_spacing(10)
    cab = rotulo(titulo, "ga-titulo")
    cab.set_margin_start(18)
    cab.set_margin_top(14)
    area.pack_start(cab, False, False, 0)
    grade = Gtk.Grid(row_spacing=10, column_spacing=12, margin=18, margin_top=4)
    area.pack_start(grade, True, True, 0)
    return d, grade


def linha(grade, n, texto, widget, largura=1):
    if texto is not None:
        r = rotulo(texto, "ga-sub", xalign=1.0)
        r.set_valign(Gtk.Align.CENTER)
        grade.attach(r, 0, n, 1, 1)
    widget.set_hexpand(True)
    grade.attach(widget, 1, n, largura, 1)


def dias_da_semana(ativos, ao_mudar=None):
    """7 botões redondos S T Q Q S S D. Devolve (caixa, lista de botões)."""
    caixa = Gtk.Box(spacing=4)
    bs = []
    for i, letra in enumerate(D.DIAS_LETRA):
        b = classe(Gtk.ToggleButton(label=letra), "ga-dia")
        b.set_tooltip_text(D.DIAS_LONGOS[i])
        b.set_active(i in (ativos or []))
        b.set_can_focus(False)
        if ao_mudar:
            b.connect("toggled", lambda *_: ao_mudar())
        caixa.pack_start(b, False, False, 0)
        bs.append(b)
    return caixa, bs


def rgba(cor, alfa=1.0):
    c = Gdk.RGBA()
    c.parse(cor)
    c.alpha = alfa
    return c


def confirmar(pai, pergunta, detalhe="", sim="Excluir"):
    d = Gtk.MessageDialog(transient_for=pai, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text=pergunta)
    classe(d, "ga", "opaco")
    if detalhe:
        d.format_secondary_text(detalhe)
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    classe(d.add_button(sim, Gtk.ResponseType.OK), "ga-perigo")
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def limpar(caixa):
    for c in caixa.get_children():
        caixa.remove(c)
        c.destroy()
