"""Confirma o que entra na gravação: mouse, som dos aplicativos, microfone e webcam.

    python -m servidor.pergunta_audio [tela|janela|regiao|webcam]

Imprime "app=0 mic=0 mouse=0 cam=0" ou "cancel".
"""
from __future__ import annotations

import sys

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gtk, GtkLayerShell  # noqa: E402

from . import ajustes, estilo, webcam  # noqa: E402

TITULOS = {"tela": "Gravar a tela", "janela": "Gravar uma janela", "regiao": "Gravar a seleção",
           "webcam": "Gravar a webcam"}
CSS = b"""
.gc-pergunta { background-color: transparent; }
.gc-pergunta > box { border-radius: 12px; border: 1px solid @m_linha2; background-color: @m_opaco; }
.gc-opcao { padding: 12px; border-radius: 8px; border: 1px solid @m_linha; background-color: @m_card; }
"""


def main() -> int:
    modo = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in TITULOS else "tela"
    resposta = {"texto": "cancel"}
    try:
        pref = ajustes.ler()
    except Exception:
        pref = dict(ajustes.PADRAO)
    gif = pref["video_formato"] == "gif"
    cameras = webcam.listar()

    janela = Gtk.Window(title="Gurim Captura")
    janela.get_style_context().add_class(estilo.CLASSE)
    if estilo.M is not None:
        estilo.M.aplicar(janela, estilo.CSS)
        provedor = Gtk.CssProvider()
        provedor.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provedor,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        janela.get_style_context().add_class("gc-pergunta")
        visual = janela.get_screen().get_rgba_visual()
        if visual is not None:
            janela.set_visual(visual)
    GtkLayerShell.init_for_window(janela)
    GtkLayerShell.set_layer(janela, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_keyboard_mode(janela, GtkLayerShell.KeyboardMode.EXCLUSIVE)

    def fechar(texto: str) -> bool:
        resposta["texto"] = texto
        Gtk.main_quit()
        return True

    fora = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=20)
    fora.add(caixa)
    topo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    topo.pack_start(estilo.rotulo(TITULOS[modo], "gc-titulo"), False, False, 0)
    resumo = estilo.rotulo(ajustes.resumo_video(pref), "gc-nota")
    topo.pack_start(resumo, False, False, 0)
    caixa.pack_start(topo, False, False, 0)

    chaves = {}
    grade = Gtk.Box(spacing=10, homogeneous=True)
    opcoes = [("app", "Som dos aplicativos", "O que sai no alto-falante", pref["aplicativos"], not gif),
              ("mic", "Microfone", "O padrão do sistema", pref["microfone"], not gif)]
    if modo != "webcam":
        opcoes.insert(0, ("mouse", "Ponteiro", "Mostra o mouse", pref["ponteiro"], True))
        opcoes.append(("cam", "Webcam", cameras[0][1] if cameras else "Nenhuma ligada", pref["webcam"], bool(cameras)))
    for codigo, nome, nota, ligada, pode in opcoes:
        cartao = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cartao.get_style_context().add_class("gc-opcao")
        chave = Gtk.Switch(active=bool(ligada and pode), halign=Gtk.Align.START, margin_bottom=6)
        chave.get_accessible().set_name(nome)
        chaves[codigo] = chave
        cartao.pack_start(chave, False, False, 0)
        cartao.pack_start(estilo.rotulo(nome), False, False, 0)
        cartao.pack_start(estilo.rotulo("O GIF não guarda som" if gif and codigo in ("app", "mic") else nota,
                                        "gc-nota", ellipsize=3, max_width_chars=22), False, False, 0)
        cartao.set_sensitive(pode)
        grade.pack_start(cartao, True, True, 0)
    caixa.pack_start(grade, False, False, 0)

    def configurar(_b) -> None:
        from .ajustes_ui import mostrar

        janela.hide()
        try:
            mostrar(None, "video")
        finally:
            novo = ajustes.ler()
            resumo.set_text(ajustes.resumo_video(novo))
            janela.show()

    acoes = Gtk.Box(spacing=8)
    acoes.get_style_context().add_class("gc-acoes")
    mudar = Gtk.Button(label="Configurações…")
    mudar.connect("clicked", configurar)
    cancelar = Gtk.Button(label="Cancelar")
    cancelar.connect("clicked", lambda *_: fechar("cancel"))
    gravar = Gtk.Button(label="Gravar")
    gravar.get_style_context().add_class("suggested-action")
    gravar.connect("clicked", lambda *_: fechar(" ".join(
        f"{codigo}={int(codigo in chaves and chaves[codigo].get_active())}" for codigo in ("app", "mic", "mouse", "cam"))))
    if modo == "webcam" and not cameras:
        resumo.set_text("Nenhuma webcam ligada. O celular também serve, pela Câmera do Gurim.")
        gravar.set_sensitive(False)
    acoes.pack_start(mudar, False, False, 0)
    acoes.pack_end(gravar, False, False, 0)
    acoes.pack_end(cancelar, False, False, 0)
    caixa.pack_start(acoes, False, False, 0)

    janela.connect("delete-event", lambda *_: fechar("cancel"))
    janela.connect("key-press-event", lambda _w, ev: fechar("cancel") if ev.keyval == Gdk.KEY_Escape else False)
    janela.add(fora)
    janela.show_all()
    gravar.grab_focus()
    janela.present()
    Gtk.main()
    print(resposta["texto"])
    return 0 if resposta["texto"] != "cancel" else 2


if __name__ == "__main__":
    sys.exit(main())
