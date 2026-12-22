"""Envia uma captura para um programa, para a pasta ou para a impressão.

O vídeo e a foto já estão no disco. Esta janela só escolhe o destino.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, Gtk  # noqa: E402

from . import estilo  # noqa: E402

_IMAGENS = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".bmp"}


def tipo_mime(caminho: Path) -> str:
    tipo, _incerto = Gio.content_type_guess(caminho.name, None)
    return tipo or "application/octet-stream"


def _abrir_pasta(caminho: Path) -> None:
    if shutil.which("dolphin"):
        subprocess.Popen(["dolphin", "--select", str(caminho)], start_new_session=True)
        return
    subprocess.Popen(["xdg-open", str(caminho.parent)], start_new_session=True)


def _imprimir(janela: Gtk.Window, caminho: Path) -> None:
    pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(caminho))
    operacao = Gtk.PrintOperation()
    operacao.set_n_pages(1)
    operacao.set_job_name(caminho.name)

    def desenhar(_op, contexto, _pagina) -> None:
        cr = contexto.get_cairo_context()
        largura = contexto.get_width()
        altura = contexto.get_height()
        escala = min(largura / pixbuf.get_width(), altura / pixbuf.get_height())
        cr.scale(escala, escala)
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.paint()

    operacao.connect("draw-page", desenhar)
    operacao.run(Gtk.PrintOperationAction.PRINT_DIALOG, janela)


def _enviar(app: Gio.AppInfo, caminho: Path) -> str:
    try:
        ok = app.launch([Gio.File.new_for_path(str(caminho))], None)
    except Exception as exc:
        return str(exc)
    if ok is False:
        return "O programa não abriu o arquivo."
    return ""


def mostrar(caminho: Path) -> int:
    if not caminho.is_file():
        return 1
    mime = tipo_mime(caminho)
    janela = Gtk.Window()
    estilo.vestir(janela, "Abrir com…")
    janela.set_default_size(760, 500)
    janela.set_position(Gtk.WindowPosition.CENTER)
    janela.set_keep_above(True)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    caixa.set_margin_top(12)
    caixa.set_margin_bottom(12)
    caixa.set_margin_start(12)
    caixa.set_margin_end(12)
    titulo = Gtk.Label(label=caminho.name)
    titulo.set_halign(Gtk.Align.START)
    titulo.set_ellipsize(3)
    aviso = Gtk.Label(label="")
    aviso.set_halign(Gtk.Align.START)
    seletor = Gtk.AppChooserWidget(content_type=mime)
    seletor.set_show_default(True)
    seletor.set_show_recommended(True)
    seletor.set_show_fallback(True)
    seletor.set_show_other(True)
    seletor.set_vexpand(True)
    botoes = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    botoes.set_halign(Gtk.Align.END)
    botoes.get_style_context().add_class("gc-acoes")
    pasta = Gtk.Button(label="Abrir pasta")
    imprimir = Gtk.Button(label="Imprimir")
    cancelar = Gtk.Button(label="Fechar")
    enviar = Gtk.Button(label="Abrir")
    enviar.get_style_context().add_class("suggested-action")
    imprimir.set_sensitive(caminho.suffix.lower() in _IMAGENS)

    def falha(texto: str) -> None:
        aviso.set_text(texto)

    def disparar(app) -> None:
        if app is None:
            falha("Escolha um programa da lista.")
            return
        erro = _enviar(app, caminho)
        if erro:
            falha(erro)
            return
        Gtk.main_quit()

    pasta.connect("clicked", lambda *_: _abrir_pasta(caminho))
    imprimir.connect("clicked", lambda *_: _imprimir(janela, caminho))
    cancelar.connect("clicked", lambda *_: Gtk.main_quit())
    enviar.connect("clicked", lambda *_: disparar(seletor.get_app_info()))
    seletor.connect("application-activated", lambda _w, app: disparar(app))
    janela.connect("delete-event", lambda *_: Gtk.main_quit() or True)
    janela.connect("key-press-event", lambda _w, ev: Gtk.main_quit() if ev.keyval == 65307 else False)
    for botao in (pasta, imprimir, cancelar, enviar):
        botoes.pack_start(botao, False, False, 0)
    caixa.pack_start(titulo, False, False, 0)
    caixa.pack_start(seletor, True, True, 0)
    caixa.pack_start(aviso, False, False, 0)
    caixa.pack_start(botoes, False, False, 0)
    estilo.adicionar(janela, caixa)
    janela.show_all()
    janela.present()
    Gtk.main()
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        return 1
    return mostrar(Path(sys.argv[1]).expanduser())


if __name__ == "__main__":
    sys.exit(main())
