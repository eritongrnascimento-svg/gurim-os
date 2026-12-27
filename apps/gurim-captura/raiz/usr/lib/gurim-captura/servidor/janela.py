"""A interface do Gurim Captura numa janela do Gurim (WebKit), não no navegador.

Igual à dos outros apps do Gurim: barra, menu (Aparência da janela, Sobre) e o tema do sistema,
que também vale para a página (gurim_janela_web.py). A janela só abre o endereço local da Captura:
qualquer outro link é recusado.

    python -m servidor.janela [ID do quadro]

A janela liga o próprio servidor, numa porta sorteada, e só ela tem a chave dele (servidor_privado.py).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from . import VERSAO
from .config import RAIZ

APP_ID = "io.github.gurim.Captura"
NOME = "Gurim Captura"


def abrir(quadro: str = "") -> int:
    # Sem estas duas, o WebKit deste sistema derruba o processo Python (o mesmo do Bloco).
    os.environ["WEBKIT_DISABLE_COMPOSITING_MODE"] = "1"
    os.environ["WEBKIT_DISABLE_DMABUF_RENDERER"] = "1"
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gio, GLib, Gtk, WebKit2

    sys.path.insert(0, str(RAIZ))
    import gurim_janela_web as JW
    from servidor_privado import Servidor

    GLib.set_prgname("gurim-captura")
    Gtk.Window.set_default_icon_name("gurim-captura")

    class App(Gtk.Application):
        def __init__(self):
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
            self.janela = None
            self.vista = None
            self.servidor = None

        def do_command_line(self, linha):
            pedido = (linha.get_arguments() or [""])[1:]
            self.mostrar(pedido[0] if pedido else "")
            return 0

        def mostrar(self, ident):
            parametros = {"quadro": ident} if re.fullmatch(r"[0-9a-f]{16}", ident) else {}
            if self.servidor is None or self.servidor.processo.poll() is not None:
                self.servidor = Servidor([sys.executable, str(RAIZ / "iniciar_servidor.py")], RAIZ)
                try:
                    self.servidor.esperar()
                except RuntimeError as erro:
                    d = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                          text=f"Não abri o {NOME}", secondary_text=str(erro))
                    d.run()
                    d.destroy()
                    return
            endereco = self.servidor.entrada(**parametros)
            if self.janela is not None:
                self.vista.load_uri(endereco)
                self.janela.present()
                return
            self.janela = Gtk.ApplicationWindow(application=self, title=NOME)
            self.janela.set_default_size(1100, 740)
            self.vista = WebKit2.WebView()
            ajustes = self.vista.get_settings()
            ajustes.set_enable_developer_extras(False)
            ajustes.set_enable_back_forward_navigation_gestures(False)
            ajustes.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
            self.vista.connect("decide-policy", self.ao_decidir)
            self.vista.connect("run-file-chooser", self.ao_arquivo)
            WebKit2.WebContext.get_default().connect("download-started", self.ao_download)
            JW.montar(self.janela, self.vista, {
                "nome": NOME, "icone": "gurim-captura", "versao": VERSAO, "classe": "gcaptura",
                "resumo": "Foto e vídeo da tela e da webcam, em vários formatos, com anotação e cópia direta.",
                "creditos": [("Desenvolvedor principal", "Aryeh Yilut (Marcelo)"),
                             ("Cooperação e revisão", "Ériton Nascimento")],
                "licenca": "Feito para o Gurim OS",
            })
            self.vista.load_uri(endereco)
            self.janela.show_all()
            self.janela.present()

        def ao_decidir(self, _vista, decisao, tipo):
            if tipo in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
                acao = decisao.get_navigation_action()
                uri = acao.get_request().get_uri() if acao is not None else ""
                if tipo == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION or not uri.startswith(self.servidor.base):
                    decisao.ignore()
                else:
                    decisao.use()
            else:
                decisao.use()
            return True

        def ao_arquivo(self, _vista, pedido):
            d = Gtk.FileChooserNative(title="Abrir imagem", transient_for=self.janela,
                                      action=Gtk.FileChooserAction.OPEN, accept_label="Abrir", cancel_label="Cancelar")
            filtro = pedido.get_mime_types_filter()
            if filtro is not None:
                d.add_filter(filtro)
            if d.run() == Gtk.ResponseType.ACCEPT:
                pedido.select_files(d.get_filenames())
            else:
                pedido.cancel()
            d.destroy()
            return True

        def ao_download(self, _contexto, download):
            download.connect("decide-destination", self.ao_destino)

        def ao_destino(self, download, nome):
            d = Gtk.FileChooserNative(title="Salvar", transient_for=self.janela, action=Gtk.FileChooserAction.SAVE,
                                      accept_label="Salvar", cancel_label="Cancelar")
            d.set_current_name(nome or "captura.png")
            d.set_do_overwrite_confirmation(True)
            if d.run() == Gtk.ResponseType.ACCEPT:
                download.set_allow_overwrite(True)
                download.set_destination(Path(d.get_filename()).as_uri())
            else:
                download.cancel()
            d.destroy()
            return True

    return App().run([sys.argv[0], *([quadro] if quadro else [])])


if __name__ == "__main__":
    raise SystemExit(abrir(sys.argv[1] if len(sys.argv) > 1 else ""))
