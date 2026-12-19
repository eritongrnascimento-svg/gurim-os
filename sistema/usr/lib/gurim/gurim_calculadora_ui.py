"""Gurim Calculadora: peças de interface comuns (rótulos, chips, campos, linhas de resultado)."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402


def classe(w, *nomes):
    ctx = w.get_style_context()
    for n in nomes:
        for k in n.split():
            ctx.add_class(k)
    return w


def rotulo(texto, *classes, xalign=0.0, wrap=False, markup=False):
    l = Gtk.Label(xalign=xalign)
    (l.set_markup if markup else l.set_text)(texto)
    if wrap:
        l.set_line_wrap(True)
        l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    return classe(l, *classes)


def chips(opcoes, ativo, ao_mudar, dicas=None):
    """Grupo de chips exclusivos (como rádio). Devolve (caixa, {valor: botão})."""
    caixa = Gtk.Box(spacing=4)
    botoes = {}

    def clicou(b, valor):
        if getattr(b, "_travado", False):
            return
        if not b.get_active():
            b._travado = True                 # não deixa desmarcar o ativo
            b.set_active(True)
            b._travado = False
            return
        for v, o in botoes.items():
            if v != valor and o.get_active():
                o._travado = True
                o.set_active(False)
                o._travado = False
        ao_mudar(valor)

    for valor, texto in opcoes:
        b = Gtk.ToggleButton(label=texto)
        b.set_can_focus(False)
        classe(b, "gc-chip")
        b.set_active(valor == ativo)
        if dicas and valor in dicas:
            b.set_tooltip_text(dicas[valor])
        b.connect("toggled", clicou, valor)
        caixa.pack_start(b, False, False, 0)
        botoes[valor] = b
    return caixa, botoes


def marcar_chip(botoes, valor):
    for v, b in botoes.items():
        b._travado = True
        b.set_active(v == valor)
        b._travado = False


def fluxo(caixa_de_chips):
    """Passa os chips de uma caixa para um FlowBox (quebram linha em janela estreita)."""
    fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=4, row_spacing=4,
                     max_children_per_line=12, homogeneous=False)
    for b in list(caixa_de_chips.get_children()):
        caixa_de_chips.remove(b)
        fb.add(b)
    return fb


def campo(texto="", ao_mudar=None, largura=8, xalign=1.0, dica=None):
    e = classe(Gtk.Entry(text=texto, width_chars=largura, xalign=xalign), "gc-campo")
    if dica:
        e.set_placeholder_text(dica)
    if ao_mudar:
        e.connect("changed", lambda *_: ao_mudar())
    return e


def valor(lab_grade, linha, nome, grande=False):
    """Linha 'nome ........ valor' numa Gtk.Grid. Devolve o rótulo do valor (com .nome)."""
    n = rotulo(nome, "gc-sub")
    lab_grade.attach(n, 0, linha, 1, 1)
    v = rotulo("—", "gc-medio" if grande else "gc-medida", xalign=1)
    v.set_selectable(True)
    v.set_can_focus(False)
    v.set_hexpand(True)
    v.set_line_wrap(True)
    v.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    v.set_justify(Gtk.Justification.RIGHT)
    lab_grade.attach(v, 1, linha, 1, 1)
    v.nome = n
    return v


def cartao(titulo=None, vertical=True, destaque=False, espaco=8):
    c = classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                       spacing=espaco), "gc-visor destaque" if destaque else "gc-card")
    if titulo:
        c.pack_start(rotulo(titulo, "gc-rotulo"), False, False, 0)
    return c
