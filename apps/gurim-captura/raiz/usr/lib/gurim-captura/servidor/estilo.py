"""A cara dos apps do Gurim nas janelas da Captura: barra, cores, cantos e fundo da base comum.

Fora do Gurim OS (sem /usr/lib/gurim) as janelas continuam funcionando, com o tema do GTK.
"""
from __future__ import annotations

import os
import sys

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

_LIB = os.environ.get("GURIM_LIB", "/usr/lib/gurim")
if _LIB not in sys.path:
    sys.path.append(_LIB)  # no fim: nada de lá passa na frente dos módulos da Captura
try:
    import gurim_aparencia as AP
    import gurim_motor as M
except Exception:
    AP = M = None

CLASSE = "gcaptura"
CSS = """
.gcaptura { background-color: @m_opaco; color: @m_texto; }
.gcaptura headerbar { background-color: @m_opaco; background-image: none; border: none; box-shadow: none;
    border-bottom: 1px solid @m_linha; min-height: 40px; }
.gcaptura headerbar label, .gcaptura headerbar button { color: @m_texto; }
.gcaptura headerbar .title { font-weight: 700; }
.gcaptura headerbar button { background: none; border: none; box-shadow: none; }
.gcaptura headerbar button:hover { background-color: alpha(@m_destaque, 0.16); }
.gcaptura label { color: @m_texto; }
.gcaptura label.dim-label, .gcaptura .gc-nota { color: @m_suave; opacity: 1; font-size: 12px; }
.gcaptura .gc-rotulo { font-family: "IBM Plex Mono", monospace; font-size: 10.5px; letter-spacing: 1.4px;
    color: @m_destaque; }
.gcaptura .gc-titulo { font-size: 17px; font-weight: 800; }
.gcaptura .gc-erro { color: @m_perigo; }
.gcaptura .gc-cartao { background-color: @m_card; border: 1px solid @m_linha; border-radius: 6px; }
.gcaptura .gc-linha { padding: 9px 14px; }
.gcaptura .gc-linha + .gc-linha { border-top: 1px solid @m_linha; }
.gcaptura .gc-lado { padding: 12px 10px; border-right: 1px solid @m_linha; }
.gcaptura .gc-lado row { background-image: none; border-radius: 6px; padding: 9px 12px; margin-bottom: 2px; }
.gcaptura list.gc-lado row:hover { background-color: @m_card; }
.gcaptura list.gc-lado row:selected { background-color: @m_card2; box-shadow: inset 3px 0 0 @m_destaque; }
.gcaptura list, .gcaptura scrolledwindow, .gcaptura viewport, .gcaptura stack { background-color: transparent; }
.gcaptura row, .gcaptura list row { background-color: transparent; background-image: none; color: @m_texto; }
.gcaptura treeview.view, .gcaptura textview, .gcaptura textview text { background-color: @m_card; color: @m_texto; }
.gcaptura treeview.view:selected { background-color: @m_destaque; color: @m_sobre_destaque; }
.gcaptura treeview.view header button { background: none; color: @m_suave; border: none; }
.gcaptura .gc-corpo button, .gcaptura .gc-acoes button, .gcaptura .gc-editor button,
.gcaptura .dialog-action-area button {
    background-image: none; background-color: @m_card2; color: @m_texto; border: 1px solid @m_linha2;
    border-radius: 6px; box-shadow: none; text-shadow: none; padding: 6px 14px; }
.gcaptura .gc-corpo button:hover, .gcaptura .gc-acoes button:hover, .gcaptura .gc-editor button:hover, .gcaptura .dialog-action-area button:hover {
    border-color: @m_destaque; }
.gcaptura .gc-corpo button:disabled label, .gcaptura .gc-acoes button:disabled label { color: @m_fraco; }
.gcaptura .gc-editor button:checked { background-color: alpha(@m_destaque, 0.28); border-color: @m_destaque; }
.gcaptura .gc-editor button:disabled label { color: @m_fraco; }
.gcaptura .gc-editor button.suggested-action, .gcaptura button.suggested-action, .gcaptura .gc-acoes button.suggested-action {
    background-color: @m_destaque; border-color: @m_destaque; }
.gcaptura button.suggested-action label { color: @m_sobre_destaque; font-weight: 700; }
.gcaptura button.gc-plano { background: none; border-color: transparent; padding: 6px 10px; }
.gcaptura button.gc-plano:hover { background-color: @m_card2; }
.gcaptura entry, .gcaptura spinbutton { background-image: none; background-color: @m_campo; color: @m_texto;
    border: 1px solid @m_linha2; border-radius: 6px; box-shadow: none; }
.gcaptura spinbutton entry, .gcaptura spinbutton button { border: none; background: none; }
.gcaptura switch { background-image: none; background-color: @m_card2; border: 1px solid @m_linha2;
    border-radius: 14px; padding: 2px; min-height: 0; }
.gcaptura switch:checked { background-color: @m_destaque; border-color: @m_destaque; }
.gcaptura switch slider { background-image: none; background-color: @m_suave; border: none; box-shadow: none;
    min-width: 18px; min-height: 18px; margin: 0; border-radius: 9px; }
.gcaptura switch:checked slider { background-color: @m_sobre_destaque; }
.gcaptura scale trough { background-color: @m_card2; border: none; }
.gcaptura scale highlight { background-color: @m_destaque; border: none; }
.gcaptura .gc-visor { background-color: @m_registro; border: 1px solid @m_linha; border-radius: 6px; }
"""
_pronto = {"css": False}


def vestir(janela, titulo: str) -> None:
    """Cores, barra e moldura. Chamar antes de mostrar a janela; depois, pôr o conteúdo com adicionar()."""
    janela.set_title(titulo)
    janela.set_icon_name("gurim-captura")
    if M is None:
        return
    janela.get_style_context().add_class(CLASSE)
    M.aplicar(janela, "" if _pronto["css"] else CSS)
    _pronto["css"] = True
    visual = janela.get_screen().get_rgba_visual()
    if visual is not None and not janela.get_realized():
        janela.set_visual(visual)
    barra = Gtk.HeaderBar(show_close_button=True, title=titulo)
    barra.show_all()
    AP.preparar(janela, barra, CLASSE, menus="motor")


def adicionar(janela, conteudo) -> None:
    if AP is None:
        janela.add(conteudo)
    else:
        AP.adicionar(janela, conteudo)


def vestir_dialogo(dialogo, titulo: str) -> None:
    """O mesmo para um Gtk.Dialog, que já tem a área de conteúdo dele."""
    dialogo.set_title(titulo)
    if M is None:
        return
    dialogo.get_style_context().add_class(CLASSE)
    M.aplicar(dialogo, "" if _pronto["css"] else CSS)
    _pronto["css"] = True
    barra = Gtk.HeaderBar(show_close_button=True, title=titulo)
    barra.show_all()
    AP.preparar(dialogo, barra, CLASSE, menus="motor")
    if getattr(dialogo, "_gurim_barra", None) is not None:
        dialogo._gurim_barra = None  # com a decoração do sistema o título do KWin basta


def rotulo(texto: str, classe: str | None = None, **k):
    r = Gtk.Label(label=texto, xalign=k.pop("xalign", 0), **k)
    if classe:
        r.get_style_context().add_class(classe)
    return r
