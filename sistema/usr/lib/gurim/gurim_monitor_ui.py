"""Gurim Monitor: CSS (vidro fino do gurim_motor, claro/escuro) e pecinhas de interface comuns às páginas."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

CSS = """
.gmon { background-color: @m_pagina; color: @m_texto; }
.gmon.opaco { background-color: @m_opaco; }
.gmon headerbar { background: transparent; border: none; box-shadow: none; min-height: 40px; }
.gmon.opaco headerbar { background-color: @m_opaco; background-image: none; }
.gmon headerbar, .gmon headerbar label, .gmon headerbar button { color: @m_texto; }
.gmon label { color: @m_texto; }
.gmon label.gm-rotulo { font-family: "JetBrains Mono", monospace; font-size: 8pt; letter-spacing: 2px; color: @m_fraco; }
.gmon label.gm-sub { color: @m_suave; }
.gmon label.gm-fraco { color: @m_fraco; }
.gmon label.gm-mono, .gm-mono { font-family: "JetBrains Mono", monospace; }
.gmon label.gm-titulo { font-size: 13pt; font-weight: 800; }
.gmon label.gm-grande { font-size: 20pt; font-weight: 800; }
.gmon label.gm-medio { font-size: 12pt; font-weight: 700; }
.gmon label.gm-ok { color: @m_ok; }
.gmon label.gm-aviso { color: @m_aviso; }
.gmon label.gm-perigo { color: @m_perigo; }

/* abas: sem fundo, mono maiúsculo, filete de 2 px embaixo no ativo */
.gm-abas { border-bottom: 1px solid @m_linha; }
.gm-abas button { background: none; border: none; border-radius: 0; box-shadow: none; text-shadow: none;
    padding: 8px 12px; font-family: "JetBrains Mono", monospace; font-size: 8.5pt; letter-spacing: 1.5px; }
.gm-abas button label { color: @m_suave; }
.gm-abas button:hover label { color: @m_texto; }
.gm-abas button:checked { box-shadow: inset 0 -2px @m_destaque; }
.gm-abas button:checked label { color: @m_texto; }

/* cards de vidro: canto 4 px, borda 1 px */
.gm-card { background-color: @m_card; border: 1px solid @m_linha; border-radius: 4px; padding: 12px 14px; }
.gm-card.destaque { border-top: 2px solid @m_destaque; }

/* chips de estado */
.gmon label.gm-chip { font-family: "JetBrains Mono", monospace; font-size: 7pt; letter-spacing: 1px;
    border: 1px solid @m_linha2; border-radius: 3px; padding: 1px 5px; color: @m_suave; }
.gmon label.gm-chip.janela { border-color: alpha(@m_ok, 0.6); color: @m_ok; }
.gmon label.gm-chip.fundo { border-color: alpha(@m_aviso, 0.6); color: @m_aviso; }
.gmon label.gm-chip.essencial { border-color: @m_linha2; color: @m_fraco; }
.gmon label.gm-chip.permitido { border-color: alpha(@m_destaque, 0.7); color: @m_destaque; }
.gmon label.gm-chip.encerrar { border-color: alpha(@m_perigo, 0.7); color: @m_perigo; }

/* botões */
.gmon button.gm-plano { background: none; border: none; box-shadow: none; padding: 4px 6px; }
.gmon button.gm-plano:hover { background-color: @m_card2; }
.gmon button.gm-contorno { background-image: none; background-color: transparent; border: 1px solid @m_linha2;
    border-radius: 4px; box-shadow: none; padding: 4px 10px; text-shadow: none; }
.gmon button.gm-contorno label { font-family: "JetBrains Mono", monospace; font-size: 8pt; letter-spacing: 1px;
    color: @m_texto; }
.gmon button.gm-contorno:hover { border-color: @m_destaque; }
.gmon button.gm-contorno:disabled { opacity: 0.4; }
.gmon button.gm-contorno.perigo:hover { border-color: @m_perigo; }
.gmon button.gm-contorno.perigo label { color: @m_perigo; }
.gmon button.gm-primario { background-image: none; background-color: @m_destaque; border: 1px solid @m_destaque;
    border-radius: 4px; box-shadow: none; padding: 4px 12px; text-shadow: none; }
.gmon button.gm-primario label { color: @m_sobre_destaque; font-family: "JetBrains Mono", monospace; font-size: 8pt;
    letter-spacing: 1px; font-weight: 700; }
.gmon button.gm-primario:hover { background-color: shade(@m_destaque, 1.08); }

/* perfis do otimizador: cards que se marcam */
.gmon button.gm-perfil { background-image: none; background-color: @m_card; border: 1px solid @m_linha;
    border-radius: 4px; box-shadow: none; padding: 10px 12px; text-shadow: none; }
.gmon button.gm-perfil:hover { border-color: @m_linha2; background-color: @m_card2; }
.gmon button.gm-perfil:checked { border-color: @m_destaque; background-color: alpha(@m_destaque, 0.08);
    box-shadow: inset 0 2px @m_destaque; }
.gmon button.gm-perfil label.gm-medio { color: @m_texto; }

/* campos, chaves, listas */
.gmon entry.gm-campo { background-image: none; background-color: @m_campo; color: @m_texto;
    border: 1px solid @m_linha; border-radius: 4px; box-shadow: none; padding: 4px 8px; min-height: 28px; }
.gmon entry.gm-campo:focus { border-color: @m_destaque; }
.gmon switch { background-image: none; background-color: @m_campo; border: 1px solid @m_linha2; border-radius: 12px; }
.gmon switch:checked { background-color: @m_destaque; border-color: @m_destaque; }
.gmon switch slider { background-image: none; background-color: white; border: 1px solid @m_linha2;
    border-radius: 10px; box-shadow: none; }
.gmon check { background-image: none; border: 1px solid @m_linha2; background-color: @m_campo; border-radius: 3px; }
.gmon check:checked { background-color: @m_destaque; border-color: @m_destaque; color: @m_sobre_destaque; }
.gmon checkbutton label { color: @m_texto; }
.gmon list, .gmon list row { background-color: transparent; }
.gmon list row { border-bottom: 1px solid @m_linha; }
.gmon list row:hover { background-color: @m_card; }
.gmon list row:selected { background-color: alpha(@m_destaque, 0.12); }
.gmon scrolledwindow, .gmon viewport { background: transparent; border: none; }
.gmon treeview.view { background-color: transparent; color: @m_texto; font-size: 9.5pt; }
.gmon treeview.view:hover { background-color: @m_card; }
.gmon treeview.view:selected { background-color: alpha(@m_destaque, 0.22); color: @m_texto; }
.gmon treeview.view header button { background-image: none; background-color: transparent; color: @m_fraco;
    border: none; border-bottom: 1px solid @m_linha; box-shadow: none; font-family: "JetBrains Mono", monospace;
    font-size: 7.5pt; letter-spacing: 1px; padding: 4px 6px; }
.gmon treeview.view header button label { color: @m_fraco; }
.gmon combobox button { background-image: none; background-color: @m_campo; color: @m_texto;
    border: 1px solid @m_linha; border-radius: 4px; box-shadow: none; }
.gmon combobox button label, .gmon combobox cellview { color: @m_texto; }
.gmon spinbutton { background-color: @m_campo; color: @m_texto; border: 1px solid @m_linha; border-radius: 4px; }
.gmon spinbutton entry { background: none; border: none; box-shadow: none; color: @m_texto; }
.gmon spinbutton button { background: none; border: none; box-shadow: none; color: @m_suave; }
.gmon .gm-registro { background-color: @m_registro; border: 1px solid @m_linha; border-radius: 4px; }
.gmon .gm-registro label { color: @m_registro_texto; }
"""


def classe(w, *nomes):
    ctx = w.get_style_context()
    for n in nomes:
        for k in n.split():
            ctx.add_class(k)
    return w


def tirar(w, nome):
    w.get_style_context().remove_class(nome)
    return w


def rotulo(texto, *classes, xalign=0.0, wrap=False, markup=False, elipse=False, largura=None):
    lb = Gtk.Label(xalign=xalign)
    (lb.set_markup if markup else lb.set_text)(texto)
    if wrap:
        lb.set_line_wrap(True)
        lb.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if elipse:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    if largura:
        lb.set_width_chars(largura)
    return classe(lb, *classes)


def card(titulo=None, destaque=False, espaco=8):
    caixa = classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=espaco), "gm-card")
    if destaque:
        classe(caixa, "destaque")
    if titulo:
        caixa.pack_start(rotulo(titulo.upper(), "gm-rotulo"), False, False, 0)
    return caixa


def botao(texto, estilo="gm-contorno", dica=None, icone=None):
    if icone and not texto:
        b = Gtk.Button(image=Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.BUTTON))
    else:
        b = Gtk.Button(label=texto.upper() if estilo != "gm-plano" else texto)
    if dica:
        b.set_tooltip_text(dica)
    b.set_can_focus(False)
    return classe(b, estilo)


def chip(texto, tipo=""):
    return rotulo(texto.upper(), "gm-chip", tipo)


def linha_chave(titulo, descricao, ativo, ao_mudar):
    """Título + descrição à esquerda, chave à direita. Devolve (caixa, chave)."""
    caixa = Gtk.Box(spacing=12)
    textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    textos.pack_start(rotulo(titulo, "gm-medio"), False, False, 0)
    if descricao:
        textos.pack_start(rotulo(descricao, "gm-sub", wrap=True), False, False, 0)
    caixa.pack_start(textos, True, True, 0)
    sw = Gtk.Switch(active=ativo, valign=Gtk.Align.CENTER)
    sw.connect("notify::active", lambda s, _p: ao_mudar(s.get_active()))
    caixa.pack_end(sw, False, False, 0)
    return caixa, sw


def confirmar(pai, titulo, texto, sim="Continuar", perigo=True):
    d = Gtk.MessageDialog(transient_for=pai, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text=titulo)
    d.format_secondary_text(texto)
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    b = d.add_button(sim, Gtk.ResponseType.OK)
    if perigo:
        b.get_style_context().add_class("destructive-action")
    d.set_default_response(Gtk.ResponseType.CANCEL)
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def aviso(pai, titulo, texto):
    d = Gtk.MessageDialog(transient_for=pai, modal=True, message_type=Gtk.MessageType.INFO,
                          buttons=Gtk.ButtonsType.CLOSE, text=titulo)
    d.format_secondary_text(texto)
    d.run()
    d.destroy()
