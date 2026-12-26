"""Peças usadas pela janela do Gurim Notes e pelas notas da área de trabalho."""
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

PROGRAMA = str(Path(__file__).resolve().parent / "gurim-notes")


def _rodar(*args):
    if os.environ.get("GURIM_SEM_JANELA") == "1":
        return
    subprocess.Popen(["/usr/bin/python3", PROGRAMA, *args], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


CSS_DIALOGO = """
.notes-dialogo, .notes-dialogo headerbar { background-color: @m_opaco; background-image: none; color: @m_texto; }
.notes-dialogo headerbar { border: none; border-bottom: 1px solid @m_linha; box-shadow: none; }
.notes-dialogo label { color: @m_texto; }
.notes-dialogo calendar { background-color: @m_card; color: @m_texto; border: 1px solid @m_linha; border-radius: 6px; padding: 4px; }
.notes-dialogo calendar.header, .notes-dialogo calendar.button { background: none; color: @m_texto; border: none; }
.notes-dialogo calendar:indeterminate { color: @m_suave; }
.notes-dialogo calendar:selected { background-color: @m_destaque; color: @m_sobre_destaque; border-radius: 4px; }
.notes-dialogo spinbutton { background-color: @m_campo; background-image: none; color: @m_texto; border: 1px solid @m_linha2; border-radius: 6px; box-shadow: none; }
.notes-dialogo spinbutton entry, .notes-dialogo spinbutton button { background: none; border: none; box-shadow: none; color: @m_texto; }
.notes-dialogo .dialog-action-area button { background-image: none; background-color: transparent; color: @m_texto; border: 1px solid @m_linha2; border-radius: 6px; box-shadow: none; padding: 5px 14px; margin: 0 0 8px 8px; }
.notes-dialogo .dialog-action-area button:hover { background-color: alpha(@m_destaque, 0.14); }
.notes-dialogo .dialog-action-area button.default { background-color: @m_destaque; border-color: @m_destaque; }
.notes-dialogo .dialog-action-area button.default label { color: @m_sobre_destaque; font-weight: 700; }
"""


def _vestir(d):
    """O visual do Gurim nos diálogos, também quando quem abre é uma nota da área de trabalho."""
    if "/usr/lib/gurim" not in sys.path:
        sys.path.append("/usr/lib/gurim")
    import gurim_motor as M
    d.get_style_context().add_class("notes-dialogo")
    M.aplicar(d, CSS_DIALOGO)
    d.set_skip_taskbar_hint(True)


def mostrar(ident):
    _rodar("--adesiva", ident)


def abrir_app():
    _rodar()


def confirmar(pai, titulo, texto, sim):
    d = Gtk.MessageDialog(transient_for=pai, modal=pai is not None, message_type=Gtk.MessageType.QUESTION, text=titulo, secondary_text=texto)
    d.set_title("Gurim Notes")
    _vestir(d)
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    d.add_button(sim, Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.CANCEL)
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def as_horas(dias, hora):
    d = datetime.now() + timedelta(days=dias)
    return d.replace(hour=hora, minute=0, second=0, microsecond=0).isoformat(timespec="minutes")


def dialogo_prazo(pai, atual=None):
    """(True, "2026-12-26T18:00"), (True, None) para tirar o prazo, ou (False, None) se cancelar."""
    try:
        quando = datetime.fromisoformat(atual) if atual else None
    except ValueError:
        quando = None
    quando = quando or datetime.fromisoformat(as_horas(1, 9))
    d = Gtk.Dialog(title="Prazo da nota", transient_for=pai, modal=pai is not None, resizable=False)
    _vestir(d)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=16)
    calendario = Gtk.Calendar()
    calendario.select_month(quando.month - 1, quando.year)
    calendario.select_day(quando.day)
    linha = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
    hora = Gtk.SpinButton.new_with_range(0, 23, 1)
    minuto = Gtk.SpinButton.new_with_range(0, 59, 5)
    for campo, valor in ((hora, quando.hour), (minuto, quando.minute)):
        campo.set_value(valor)
        campo.set_wrap(True)
        campo.set_orientation(Gtk.Orientation.HORIZONTAL)
        campo.set_width_chars(2)
        campo.connect("output", lambda c: c.set_text(f"{c.get_value_as_int():02d}") or True)
    for w in (Gtk.Label(label="Hora"), hora, Gtk.Label(label=":"), minuto):
        linha.add(w)
    caixa.add(calendario)
    caixa.add(linha)
    d.get_content_area().add(caixa)
    if atual:
        d.add_button("Tirar o prazo", 1)
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    d.add_button("Definir", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    d.show_all()
    r = d.run()
    ano, mes, dia = calendario.get_date()
    valor = datetime(ano, mes + 1, dia, hora.get_value_as_int(), minuto.get_value_as_int()).isoformat(timespec="minutes")
    d.destroy()
    if r == 1:
        return True, None
    return (True, valor) if r == Gtk.ResponseType.OK else (False, None)


if "/usr/lib/gurim" not in sys.path:
    sys.path.append("/usr/lib/gurim")
