"""Gurim OS: a janela dos apps web do Gurim (Bloco de Notas, Captura) igual à dos outros apps.

A página roda num WebKit; em volta dela, o mesmo que os apps GTK do Gurim têm:
  - barra própria (ou a do KWin) pelo gurim_aparencia, com o menu do app: "Aparência da janela…"
    (tema do sistema, cor de destaque, barra de título) e "Sobre";
  - claro/escuro do sistema pelo gurim_motor, trocando na hora;
  - a mesma escolha vale para a página: o tema e a cor de destaque chegam a ela antes de pintar
    (window.__gurimAparencia e a classe "app-gurim" no <html>) e de novo a cada troca
    (window.gurimAparencia(dados)).

Os módulos do Gurim ficam em /usr/lib/gurim. Fora do Gurim OS (sem eles), a janela abre como antes,
só com a página.

Uso:
    import gurim_janela_web as JW
    JW.montar(janela, vista, INFO)       # no lugar de janela.add(vista)
    INFO = {"nome", "icone", "versao", "resumo", "classe", "creditos": [(papel, nome)], "licenca"}
"""
from __future__ import annotations

import json
import sys

if "/usr/lib/gurim" not in sys.path:
    sys.path.append("/usr/lib/gurim")

try:
    import gurim_aparencia as AP
    import gurim_motor as M
except Exception:  # fora do Gurim OS
    AP = M = None

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

# As cores do gurim_motor (as mesmas da skill "vidro fino" nos apps GTK), em RGB para a página.
FUNDO = {True: "#0A1430", False: "#f3f4f8"}
DESTAQUE = {True: "#F6B800", False: "#1F3F8F"}


def escuro() -> bool:
    return M.escuro() if M is not None else True


def fundo() -> str:
    """solido, translucido ou vidro: a escolha de "Apps do Gurim" no app de Layout."""
    return AP.fundo_em_uso() if hasattr(AP, "fundo_em_uso") else "solido"


def aparencia() -> dict:
    """O que a página precisa saber: tema e cor de destaque (a do Gurim ou a do sistema)."""
    e = escuro()
    cor = DESTAQUE[e]
    if AP is not None and AP.ler().get("destaque") == "sistema":
        cor = AP.destaque_do_sistema() or cor
    sobre = AP.texto_sobre(cor) if AP is not None else ("#0c1a42" if e else "#ffffff")
    return {"tema": "gurim" if e else "claro", "escuro": e, "fundo": fundo(), "destaque": cor, "sobreDestaque": sobre}


def _script(dados: dict) -> str:
    texto = json.dumps(dados)
    return (
        "window.__gurimAparencia = " + texto + ";"
        "document.documentElement.classList.add('app-gurim');"
        "document.documentElement.classList.toggle('app-vidro', window.__gurimAparencia.fundo !== 'solido');"
        "document.documentElement.dataset.tema = window.__gurimAparencia.tema;"
        "if (window.gurimAparencia) window.gurimAparencia(window.__gurimAparencia);"
    )


class _Ponte:
    """Leva a aparência à página: antes de pintar (script do início) e na hora, a cada troca."""

    def __init__(self, vista):
        self.vista = vista
        self.conteudo = vista.get_user_content_manager()
        self.enviar()

    def enviar(self, *_):
        dados = aparencia()
        self.conteudo.remove_all_scripts()
        self.conteudo.add_script(WebKit2.UserScript(
            _script(dados), WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START, None, None))
        cor = Gdk.RGBA()
        cor.parse(FUNDO[dados["escuro"]])
        if dados["fundo"] != "solido":
            # o WebKit apaga a cor da janela na área dele: pinta a mesma, com a mesma transparência
            cor.alpha = AP.FECHADO[dados["fundo"]]
        self.vista.set_background_color(cor)
        try:
            self.vista.evaluate_javascript(_script(dados), -1, None, None, None, None, None)
        except (AttributeError, TypeError):
            self.vista.run_javascript(_script(dados), None, None, None)
        return False


def _rotulo(texto, classe=None, **k):
    r = Gtk.Label(label=texto, **k)
    if classe:
        r.get_style_context().add_class(classe)
    return r


def sobre(pai, info: dict):
    """O "Sobre" dos apps do Gurim: ícone, nome, versão, o que faz e os créditos."""
    d = Gtk.Dialog(title=f"Sobre o {info['nome']}", transient_for=pai, modal=True, use_header_bar=False)
    d.set_default_size(420, -1)
    d.get_style_context().add_class(info["classe"])
    d.get_style_context().add_class("gw-sobre")
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=28)
    caixa.set_halign(Gtk.Align.CENTER)
    icone = Gtk.Image.new_from_icon_name(info["icone"], Gtk.IconSize.DIALOG)
    icone.set_pixel_size(82)
    caixa.add(icone)
    caixa.add(_rotulo(info["nome"], "gw-titulo", xalign=0.5))
    caixa.add(_rotulo(f"Versão {info['versao']}", "gw-sub", xalign=0.5))
    resumo = _rotulo(info["resumo"], xalign=0.5, wrap=True, max_width_chars=44, justify=Gtk.Justification.CENTER)
    caixa.add(resumo)
    cartao = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=8)
    cartao.get_style_context().add_class("gw-cartao")
    cartao.add(_rotulo("CRÉDITOS", "gw-rotulo", xalign=0))
    for papel, nome in info["creditos"]:
        linha = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        linha.add(_rotulo(nome, "gw-nome", xalign=0))
        linha.add(_rotulo(papel, "gw-sub", xalign=0))
        cartao.add(linha)
    caixa.add(cartao)
    caixa.add(_rotulo(info["licenca"], "gw-sub", xalign=0.5, margin_top=6))
    d.get_content_area().add(caixa)
    d.add_button("Fechar", Gtk.ResponseType.CLOSE)
    d.show_all()
    d.run()
    d.destroy()


CSS = """
.{c} headerbar {{ background-color: @m_opaco; background-image: none; border: none;
    border-bottom: 1px solid @m_linha; box-shadow: none; min-height: 40px; }}
.{c} headerbar:backdrop {{ background-color: @m_opaco; background-image: none; }}
.{c} headerbar, .{c} headerbar label, .{c} headerbar button {{ color: @m_texto; }}
.{c} headerbar .title {{ font-weight: 700; }}
.{c} headerbar button {{ background: none; border: none; box-shadow: none; }}
.{c} headerbar button:hover {{ background-color: alpha(@m_destaque, 0.16); }}
.{c} .gw-titulo {{ font-family: "Archivo", "Inter", sans-serif; font-size: 20px; font-weight: 800; }}
.{c} .gw-sub {{ color: @m_suave; font-size: 12px; }}
.{c} .gw-nome {{ font-weight: 700; }}
.{c} .gw-rotulo {{ font-family: "IBM Plex Mono", monospace; font-size: 10.5px; letter-spacing: 1.4px;
    color: @m_destaque; }}
.{c} .gw-cartao {{ background-color: @m_card; border: 1px solid @m_linha; border-radius: 4px;
    padding: 12px 14px; }}
.{c}.gw-sobre {{ background-color: @m_opaco; color: @m_texto; }}
.{c}.gw-sobre label {{ color: @m_texto; }}
.{c}.gw-sobre label.gw-sub {{ color: @m_suave; }}
.{c}.gw-sobre label.gw-rotulo {{ color: @m_destaque; }}
.{c}.gw-sobre .dialog-action-area button {{ background-image: none; background-color: @m_card2; color: @m_texto;
    border: 1px solid @m_linha2; border-radius: 4px; box-shadow: none; }}
.{c}.gw-sobre .dialog-action-area button label {{ color: @m_texto; }}
"""


def montar(janela, vista, info: dict):
    """No lugar de janela.add(vista): barra, menu, tema e a página."""
    ponte = _Ponte(vista)
    if AP is None or M is None:
        janela.add(vista)
        return ponte
    janela.get_style_context().add_class(info["classe"])
    M.aplicar(janela, CSS.format(c=info["classe"]))
    barra = Gtk.HeaderBar(show_close_button=True, title=info["nome"])
    menu = Gio.Menu()
    menu.append("Aparência da janela…", "win.aparencia")
    menu.append(f"Sobre o {info['nome']}", "win.sobre")
    botao = Gtk.MenuButton(menu_model=menu, relief=Gtk.ReliefStyle.NONE, tooltip_text="Menu")
    botao.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
    barra.pack_end(botao)
    for nome, funcao in (("aparencia", lambda *_: (AP.dialogo(janela), ponte.enviar())),
                         ("sobre", lambda *_: sobre(janela, info))):
        acao = Gio.SimpleAction.new(nome, None)
        acao.connect("activate", funcao)
        janela.add_action(acao)
    ponte.barra = barra
    visual = janela.get_screen().get_rgba_visual()
    if visual is not None and not janela.get_realized():
        janela.set_visual(visual)
    AP.preparar(janela, barra, info["classe"], menus="motor")
    AP.adicionar(janela, vista)
    M.ao_mudar(lambda _e: GLib.idle_add(ponte.enviar))
    if hasattr(AP, "ao_mudar_fundo"):
        AP.ao_mudar_fundo(ponte.enviar)
    return ponte
