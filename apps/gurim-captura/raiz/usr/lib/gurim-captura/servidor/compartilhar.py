"""Compartilhar uma captura: celular (Gurim Smart), e-mail, área de transferência, outro programa, pasta, impressão.

    python3 -m servidor.compartilhar ARQUIVO            janela de compartilhar
    python3 -m servidor.compartilhar --imprimir ARQUIVO  só a impressão
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import estilo  # noqa: E402
from . import icones as ICONES  # noqa: E402


def destinos() -> list[tuple[str, str, str, str]]:
    """(código, ícone, rótulo, explicação) dos destinos que este computador tem."""
    lista = []
    if shutil.which("gurim-smart"):
        lista.append(("celular", "celular", "Enviar ao celular", "Pelo Gurim Smart, para o celular pareado"))
    if shutil.which("xdg-email"):
        lista.append(("email", "email", "Mandar por e-mail", "Abre o programa de e-mail com a imagem anexada"))
    if shutil.which("wl-copy"):
        lista.append(("imagem", "copiar", "Copiar a imagem", "Para colar em conversas e documentos"))
        lista.append(("caminho", "pasta", "Copiar o caminho do arquivo", "Para colar em terminal ou formulário"))
    lista.append(("programa", "exportar", "Abrir com outro programa…", "Editor de imagens, mensageiro, navegador…"))
    lista.append(("pasta", "pasta", "Mostrar na pasta", "Abre o Dolphin com o arquivo marcado"))
    lista.append(("imprimir", "imprimir", "Imprimir", "Escolhe a impressora e o tamanho do papel"))
    return lista


def comando(codigo: str, caminho: Path) -> list[str] | None:
    """Comando de cada destino (separado para ser testado sem abrir nada)."""
    arquivo = str(caminho)
    if codigo == "celular":
        return ["gurim-smart", "--enviar", arquivo]
    if codigo == "email":
        return ["xdg-email", "--subject", caminho.name, "--attach", arquivo]
    if codigo == "pasta":
        if shutil.which("dolphin"):
            return ["dolphin", "--select", arquivo]
        return ["xdg-open", str(caminho.parent)]
    if codigo == "programa":
        return [sys.executable, "-m", "servidor.exportar", arquivo]
    return None


def _copiar(dados: bytes, tipo: str) -> bool:
    try:
        subprocess.run(["wl-copy", "-t", tipo], input=dados, check=True, timeout=10)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _em_png(caminho: Path) -> bytes:
    """Os programas colam PNG; WebP, TIFF e os outros formatos são convertidos."""
    if caminho.suffix.lower() == ".png":
        return caminho.read_bytes()
    from PIL import Image

    from .imagem import png_de_imagem

    with Image.open(caminho) as im:
        return png_de_imagem(im.convert("RGBA"))


def imprimir(caminho: Path, pai: Gtk.Window | None = None) -> None:
    from .exportar import _imprimir

    janela = pai or Gtk.Window(title="Imprimir")
    _imprimir(janela, caminho)


def mostrar(caminho: Path) -> int:
    if not caminho.is_file():
        return 1
    janela = Gtk.Window()
    estilo.vestir(janela, "Compartilhar")
    janela.set_default_size(820, -1)
    janela.set_position(Gtk.WindowPosition.CENTER)
    janela.set_keep_above(True)
    # paisagem: a captura à esquerda, os destinos à direita
    fora = Gtk.Box(spacing=18, margin=18)
    esquerda = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    fora.pack_start(esquerda, False, False, 0)
    fora.pack_start(caixa, True, True, 0)
    titulo = Gtk.Label(label=caminho.name)
    titulo.set_halign(Gtk.Align.START)
    titulo.set_ellipsize(3)
    titulo.get_style_context().add_class("dim-label")
    try:
        from gi.repository import GdkPixbuf

        mini = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(caminho), 340, 300, True)
        esquerda.pack_start(Gtk.Image.new_from_pixbuf(mini), False, False, 0)
    except GLib.Error:
        pass
    titulo.set_max_width_chars(40)
    esquerda.pack_start(titulo, False, False, 0)
    aviso = Gtk.Label(label="")
    aviso.set_halign(Gtk.Align.START)
    lista = Gtk.ListBox()
    lista.set_selection_mode(Gtk.SelectionMode.NONE)
    lista.get_style_context().add_class("gc-cartao")
    cor = janela.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    escala = max(2, janela.get_scale_factor())

    def agir(codigo: str) -> None:
        if codigo == "imagem":
            try:
                dados = _em_png(caminho)
            except (OSError, ValueError):
                aviso.set_text("Este formato não dá para copiar como imagem.")
                return
            ok = _copiar(dados, "image/png")
            aviso.set_text("Imagem copiada." if ok else "Não deu para copiar a imagem.")
            return
        if codigo == "caminho":
            ok = _copiar(str(caminho).encode(), "text/plain;charset=utf-8")
            aviso.set_text("Caminho copiado." if ok else "Não deu para copiar o caminho.")
            return
        if codigo == "imprimir":
            imprimir(caminho, janela)
            return
        cmd = comando(codigo, caminho)
        if cmd is None:
            return
        from . import config

        try:
            subprocess.Popen(cmd, cwd=config.RAIZ, start_new_session=True)
        except OSError as exc:
            aviso.set_text(f"Não abriu: {exc}")
            return
        Gtk.main_quit()

    for codigo, icone, rotulo, explica in destinos():
        botao = Gtk.Button()
        botao.set_relief(Gtk.ReliefStyle.NONE)
        botao.get_style_context().add_class("gc-plano")
        linha = Gtk.Box(spacing=12)
        for lado in ("top", "bottom"):
            getattr(linha, f"set_margin_{lado}")(4)
        linha.pack_start(Gtk.Image.new_from_surface(
            ICONES.superficie(icone, 22, escala, (cor.red, cor.green, cor.blue, 1))), False, False, 0)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        nome = Gtk.Label(label=rotulo)
        nome.set_halign(Gtk.Align.START)
        detalhe = Gtk.Label(label=explica)
        detalhe.set_halign(Gtk.Align.START)
        detalhe.get_style_context().add_class("dim-label")
        textos.pack_start(nome, False, False, 0)
        textos.pack_start(detalhe, False, False, 0)
        linha.pack_start(textos, True, True, 0)
        botao.add(linha)
        botao.connect("clicked", lambda _b, c=codigo: agir(c))
        lista.add(botao)
    caixa.pack_start(lista, False, False, 0)
    caixa.pack_start(aviso, False, False, 0)
    fechar = Gtk.Button(label="Fechar")
    fechar.connect("clicked", lambda *_: Gtk.main_quit())
    acoes = Gtk.Box(halign=Gtk.Align.END)
    acoes.get_style_context().add_class("gc-acoes")
    acoes.add(fechar)
    caixa.pack_start(acoes, False, False, 0)
    estilo.adicionar(janela, fora)
    janela.connect("delete-event", lambda *_: Gtk.main_quit() or True)
    janela.connect("key-press-event", lambda _w, ev: Gtk.main_quit() if ev.keyval == Gdk.KEY_Escape else False)
    janela.show_all()
    janela.present()
    Gtk.main()
    return 0


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--imprimir"] and len(args) > 1:
        caminho = Path(args[1]).expanduser()
        if not caminho.is_file():
            return 1
        imprimir(caminho)
        return 0
    if not args:
        return 1
    return mostrar(Path(args[0]).expanduser())


if __name__ == "__main__":
    sys.exit(main())
