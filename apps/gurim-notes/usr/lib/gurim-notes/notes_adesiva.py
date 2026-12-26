"""Janela de uma nota na área de trabalho. A cor segue o prazo."""
from __future__ import annotations

import os
import subprocess

import signal

import notes_dados as dados


MIN_LARGURA = 200
MIN_ALTURA = 160


def novo_tamanho(bordas: str, x: int, y: int, w: int, h: int, dx: int, dy: int) -> tuple[int, int, int, int]:
    """Move as bordas pedidas. Esquerda e cima também empurram a posição."""
    if "w" in bordas:
        x += dx
        w -= dx
    if "e" in bordas:
        w += dx
    if "n" in bordas:
        y += dy
        h -= dy
    if "s" in bordas:
        h += dy
    if w < MIN_LARGURA:
        if "w" in bordas:
            x -= MIN_LARGURA - w
        w = MIN_LARGURA
    if h < MIN_ALTURA:
        if "n" in bordas:
            y -= MIN_ALTURA - h
        h = MIN_ALTURA
    if x < 0:
        if "w" in bordas:
            w += x
        x = 0
        w = max(MIN_LARGURA, w)
    if y < 0:
        if "n" in bordas:
            h += y
        y = 0
        h = max(MIN_ALTURA, h)
    return x, y, w, h


def _tema_nota(nota: dict | None) -> str:
    """O acabamento da nota: opaco ("gurim") ou vidro. O claro/escuro segue o sistema."""
    tema = str((nota or {}).get("tema") or "")
    return tema if tema in dados.ACABAMENTOS else "gurim"


def _motor():
    """O motor visual dos apps do Gurim (/usr/lib/gurim/gurim_motor.py), se estiver no sistema."""
    import sys

    if "/usr/lib/gurim" not in sys.path:
        sys.path.append("/usr/lib/gurim")
    try:
        import gurim_motor

        return gurim_motor
    except Exception:
        return None


_nota = dados.nota
_atualizar = dados.atualizar


def _camada_desktop():
    """Biblioteca que coloca a janela atrás de tudo no desktop Wayland. No X11, não existe."""
    try:
        import gi

        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell
    except (ImportError, ValueError):
        return None
    if not GtkLayerShell.is_supported():
        return None
    return GtkLayerShell


def abrir(ident: str) -> None:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gio, GLib, Gtk, Pango

    import notes_comum as C

    nota = _nota(ident)
    if nota is None:
        raise SystemExit("Nota adesiva não encontrada.")
    _atualizar(ident, pid=os.getpid(), na_mesa=True)

    GLib.set_prgname("io.github.gurim.Notes")
    Gtk.init([])
    camada = _camada_desktop()
    janela = Gtk.Window(title="Nota adesiva")
    janela.set_decorated(False)
    largura0 = nota.get("largura") if isinstance(nota.get("largura"), int) else 300
    altura0 = nota.get("altura") if isinstance(nota.get("altura"), int) else 248
    largura0 = max(MIN_LARGURA, largura0)
    altura0 = max(MIN_ALTURA, altura0)
    janela.set_default_size(largura0, altura0)
    janela.set_skip_taskbar_hint(True)
    janela.set_skip_pager_hint(True)
    janela.set_focus_on_map(False)
    janela.set_keep_above(False)
    janela.set_app_paintable(True)
    visual = janela.get_screen().get_rgba_visual()
    if visual is not None:
        janela.set_visual(visual)
    janela.get_style_context().add_class("adesiva")
    pos_x = nota.get("x") if isinstance(nota.get("x"), int) else 48
    pos_y = nota.get("y") if isinstance(nota.get("y"), int) else 48
    if camada is not None:
        # No Wayland a nota fica na camada do desktop, atrás das janelas normais. A camada cobre a
        # tela inteira, transparente, e só recebe clique onde a nota está (região de entrada):
        # arrastar e redimensionar mexem a nota por dentro, sem mover a superfície. Mover a
        # superfície a cada movimento do mouse (margens do layer-shell) engasgava: cada passo
        # esperava o compositor, e a posição do ponteiro, relativa à própria nota, oscilava.
        camada.init_for_window(janela)
        camada.set_layer(janela, camada.Layer.BOTTOM)
        camada.set_namespace(janela, "gurim-adesiva")
        camada.set_exclusive_zone(janela, -1)
        camada.set_keyboard_mode(janela, camada.KeyboardMode.ON_DEMAND)
        for borda in (camada.Edge.LEFT, camada.Edge.RIGHT, camada.Edge.TOP, camada.Edge.BOTTOM):
            camada.set_anchor(janela, borda, True)
    else:
        janela.set_keep_below(True)
        janela.move(pos_x, pos_y)

    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    caixa.set_margin_top(14)
    caixa.set_margin_bottom(12)
    caixa.set_margin_start(14)
    caixa.set_margin_end(14)
    caixa.get_style_context().add_class("cartao")
    topo = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    arraste = Gtk.EventBox()
    prazo = Gtk.Label(xalign=0)
    prazo.set_hexpand(True)
    prazo.set_ellipsize(Pango.EllipsizeMode.END)
    prazo.get_style_context().add_class("prazo")
    arraste.add(prazo)
    fechar = Gtk.Button(label="×", tooltip_text="Tirar da tela (a nota continua no Gurim Notes)")
    fechar.set_relief(Gtk.ReliefStyle.NONE)
    fechar.get_style_context().add_class("fechar")
    mais = Gtk.Button(label="+", tooltip_text="Nova nota")
    menu = Gtk.MenuButton(label="⋯", tooltip_text="Opções da nota")
    for b in (mais, menu):
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.get_style_context().add_class("fechar")
    opcoes = Gtk.Popover()
    opcoes.get_style_context().add_class("adesiva-opcoes")
    menu.set_popover(opcoes)
    itens = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=4)
    opcoes.add(itens)
    botao_tema = Gtk.ModelButton(text="Acabamento")
    topo.pack_start(arraste, True, True, 0)
    topo.pack_end(fechar, False, False, 0)
    topo.pack_end(menu, False, False, 0)
    topo.pack_end(mais, False, False, 0)
    rolagem = Gtk.ScrolledWindow()
    rolagem.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    rolagem.set_shadow_type(Gtk.ShadowType.NONE)
    rolagem.set_vexpand(True)
    vista = Gtk.TextView()
    vista.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    vista.set_left_margin(2)
    vista.set_right_margin(2)
    vista.set_top_margin(2)
    vista.set_bottom_margin(2)
    vista.get_buffer().set_text(str(nota.get("texto") or ""))
    rolagem.add(vista)
    caixa.pack_start(topo, False, False, 0)
    caixa.pack_start(rolagem, True, True, 0)
    caixa.set_hexpand(True)
    caixa.set_vexpand(True)
    corpo = Gtk.Overlay()
    corpo.add(caixa)
    cursores = {
        "nw": Gdk.CursorType.TOP_LEFT_CORNER,
        "n": Gdk.CursorType.TOP_SIDE,
        "ne": Gdk.CursorType.TOP_RIGHT_CORNER,
        "w": Gdk.CursorType.LEFT_SIDE,
        "e": Gdk.CursorType.RIGHT_SIDE,
        "sw": Gdk.CursorType.BOTTOM_LEFT_CORNER,
        "s": Gdk.CursorType.BOTTOM_SIDE,
        "se": Gdk.CursorType.BOTTOM_RIGHT_CORNER,
    }
    lugar = {
        "nw": (Gtk.Align.START, Gtk.Align.START),
        "n": (Gtk.Align.CENTER, Gtk.Align.START),
        "ne": (Gtk.Align.END, Gtk.Align.START),
        "w": (Gtk.Align.START, Gtk.Align.CENTER),
        "e": (Gtk.Align.END, Gtk.Align.CENTER),
        "sw": (Gtk.Align.START, Gtk.Align.END),
        "s": (Gtk.Align.CENTER, Gtk.Align.END),
        "se": (Gtk.Align.END, Gtk.Align.END),
    }

    def alca(bordas: str):
        area = Gtk.EventBox()
        area.set_visible_window(False)
        miolo = Gtk.Box()
        miolo.set_halign(Gtk.Align.CENTER)
        miolo.set_valign(Gtk.Align.CENTER)
        miolo.get_style_context().add_class("pega")
        if len(bordas) == 2:
            miolo.get_style_context().add_class("canto")
            miolo.set_size_request(5, 5)
            area.set_size_request(18, 18)
        elif bordas in {"n", "s"}:
            miolo.get_style_context().add_class("barra")
            miolo.set_size_request(22, 2)
            area.set_size_request(36, 16)
        else:
            miolo.get_style_context().add_class("barra")
            miolo.set_size_request(2, 22)
            area.set_size_request(16, 36)
        area.add(miolo)
        horizontal, vertical = lugar[bordas]
        area.set_halign(horizontal)
        area.set_valign(vertical)
        if "n" in bordas:
            area.set_margin_top(7)
        if "s" in bordas:
            area.set_margin_bottom(7)
        if "w" in bordas:
            area.set_margin_start(7)
        if "e" in bordas:
            area.set_margin_end(7)
        area.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK
        )

        def cursor(widget, _evento):
            gdk = widget.get_window()
            if gdk is None:
                gdk = janela.get_window()
            if gdk is not None:
                gdk.set_cursor(Gdk.Cursor.new_for_display(widget.get_display(), cursores[bordas]))
            return False

        def sair(widget, _evento):
            if redim["ativo"]:
                return False
            gdk = janela.get_window()
            if gdk is not None:
                gdk.set_cursor(None)
            return False

        area.connect("enter-notify-event", cursor)
        area.connect("leave-notify-event", sair)
        area.bordas = bordas
        corpo.add_overlay(area)
        return area

    pecas = {nome: alca(nome) for nome in cursores}
    corpo.set_size_request(largura0, altura0)
    # Onde a nota está dentro da camada (Wayland). No X11 a janela é a nota.
    pos = {"x": max(0, pos_x), "y": max(0, pos_y)}
    if camada is not None:
        fixo = Gtk.Fixed()
        fixo.put(corpo, pos["x"], pos["y"])
        janela.add(fixo)
    else:
        fixo = None
        janela.add(corpo)

    def regiao_de_entrada(*_):
        """Só a nota recebe clique; o resto da camada deixa o clique passar para a área de trabalho."""
        if camada is None:
            return False
        import cairo

        if opcoes.get_visible():    # menu aberto: a tela toda recebe clique, e clicar fora fecha o menu
            janela.input_shape_combine_region(None)
            return False
        w, h = medida()
        janela.input_shape_combine_region(cairo.Region(cairo.RectangleInt(pos["x"], pos["y"], w, h)))
        return False

    def limitar(x, y, w, h):
        """Mantém a nota inteira na tela."""
        if camada is None:
            return max(0, x), max(0, y)
        tela_w = max(janela.get_allocated_width(), w)
        tela_h = max(janela.get_allocated_height(), h)
        return min(max(0, x), tela_w - w), min(max(0, y), tela_h - h)

    estilo = Gtk.CssProvider()
    motor = _motor()
    if motor is not None:
        motor.aplicar(janela)
        motor.ao_mudar(lambda _escuro: pintar())

    def _rgba(cor: str, alfa: str) -> str:
        return f"rgba({int(cor[1:3], 16)}, {int(cor[3:5], 16)}, {int(cor[5:7], 16)}, {alfa})"

    def pintar():
        atual = _nota(ident) or nota
        nivel = dados.urgencia(atual.get("vence_em"))
        escuro = motor.escuro() if motor is not None else True
        paleta = dados.cor_de(nivel, _tema_nota(atual), escuro)
        fundo = _rgba(paleta["fundo"], paleta["opacidade"])
        destaque = paleta["destaque"]
        estilo.load_from_data(f"""
            window.adesiva {{ background: transparent; }}
            window.adesiva .cartao {{
                background-color: {fundo};
                background-image: linear-gradient(to bottom, {destaque}, {destaque});
                background-size: 100% 3px;
                background-repeat: no-repeat;
                border: 1px solid {paleta['borda']};
                border-radius: 4px;
                padding: 10px 12px 8px 12px;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.22);
            }}
            window.adesiva textview, window.adesiva textview text {{
                background: transparent;
                color: {paleta['texto']};
                font-family: "Archivo", "Inter", sans-serif;
                font-size: 15px;
            }}
            window.adesiva textview text selection {{ background-color: {_rgba(destaque, "0.35")}; }}
            window.adesiva textview border {{ background: none; border: none; }}
            window.adesiva scrolledwindow {{ background: transparent; border: none; }}
            window.adesiva label.prazo {{
                color: {destaque};
                font-family: "IBM Plex Mono", "JetBrains Mono", monospace;
                font-size: 10.5px;
                font-weight: 600;
                letter-spacing: 1.4px;
            }}
            window.adesiva .pega {{
                background: {destaque};
                opacity: 0;
            }}
            window.adesiva:hover .pega,
            window.adesiva.redimensionando .pega {{ opacity: 0.85; }}
            window.adesiva .pega.canto {{ border-radius: 1px; }}
            window.adesiva .pega.barra {{ border-radius: 99px; }}
            window.adesiva button.fechar {{
                background: transparent;
                color: {_rgba(paleta['texto'], "0.62")};
                border: 1px solid transparent;
                border-radius: 4px;
                box-shadow: none;
                min-width: 0;
                min-height: 0;
                font-family: "IBM Plex Mono", "JetBrains Mono", monospace;
                transition: 160ms ease;
            }}
            window.adesiva button.fechar {{ min-width: 22px; min-height: 22px; padding: 0; font-size: 15px; }}
            window.adesiva .adesiva-opcoes {{ background-color: {paleta['fundo']}; border: 1px solid {paleta['borda']}; border-radius: 6px; box-shadow: none; }}
            window.adesiva .adesiva-opcoes modelbutton {{ color: {paleta['texto']}; padding: 5px 10px; border-radius: 4px; }}
            window.adesiva .adesiva-opcoes modelbutton:hover {{ background-color: {_rgba(destaque, "0.22")}; }}
            window.adesiva button.fechar:hover {{
                color: {paleta['texto']};
                border-color: {_rgba(destaque, "0.55")};
            }}
        """.encode())
        botao_tema.set_property("text", "Deixar opaca" if _tema_nota(atual) == "vidro" else "Deixar de vidro")
        quando = dados.data_brasil(atual.get("vence_em"))
        nomes = {
            "normal": "SEM PRAZO",
            "folga": "NO PRAZO",
            "hoje": "VENCE EM BREVE",
            "perto": "VENCENDO AGORA",
            "vencida": "VENCIDA",
        }
        # O estado primeiro (é o que importa de relance), depois o dia e a hora, curtos.
        curto = ""
        instante = dados.instante(atual.get("vence_em"))
        if instante is not None:
            curto = instante.strftime("%d/%m %H:%M")
        prazo.set_text(f"{nomes[nivel]}\n{curto}" if curto else nomes[nivel])
        prazo.set_tooltip_text(quando or None)
        _avisar(atual, nivel)

    def _avisar(atual, nivel):
        avisos = list(atual.get("avisos") or [])
        if nivel in {"hoje", "perto", "vencida"} and nivel not in avisos:
            avisos.append(nivel)
            _atualizar(ident, avisos=avisos)
            frases = {
                "hoje": "Esta nota vence nas próximas horas.",
                "perto": "Esta nota está vencendo agora.",
                "vencida": "Esta nota venceu.",
            }
            subprocess.run(
                ["notify-send", "-a", "Gurim Notes", "-i", "gurim-notes", "Nota adesiva", frases[nivel]],
                check=False,
            )

    tela = Gdk.Screen.get_default()
    Gtk.StyleContext.add_provider_for_screen(tela, estilo, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    espera_texto = {"id": 0}

    def guardar_texto(*_):
        if espera_texto["id"]:
            GLib.source_remove(espera_texto["id"])
            espera_texto["id"] = 0
        buffer = vista.get_buffer()
        _atualizar(ident, texto=buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True))
        return False

    def texto_mudou(*_):
        # Grava uma vez, meio segundo depois da última tecla (antes: o arquivo inteiro a cada tecla).
        if espera_texto["id"]:
            GLib.source_remove(espera_texto["id"])
        espera_texto["id"] = GLib.timeout_add(500, guardar_texto)

    def lugar_atual():
        if camada is not None:
            return pos["x"], pos["y"]
        x, y = janela.get_position()
        return int(x), int(y)

    def guardar_lugar(*_):
        if camada is not None:
            return False
        x, y = lugar_atual()
        _atualizar(ident, x=x, y=y)
        return False

    def medida():
        w, h = corpo.get_size_request()
        if w < MIN_LARGURA or h < MIN_ALTURA:
            w = max(MIN_LARGURA, corpo.get_allocated_width())
            h = max(MIN_ALTURA, corpo.get_allocated_height())
        return int(w), int(h)

    def mover_para(x, y):
        pos["x"], pos["y"] = x, y
        fixo.move(corpo, x, y)
        regiao_de_entrada()

    def aplicar_tamanho(x, y, w, h):
        if camada is not None:
            corpo.set_size_request(w, h)
            mover_para(x, y)
            return
        janela.move(x, y)
        corpo.set_size_request(w, h)
        janela.resize(w, h)

    fechada_pelo_usuario = {"sim": False}

    def ao_fechar(*_):
        if _nota(ident) is None:    # apagada pelo app: não há o que gravar
            Gtk.main_quit()
            return
        guardar_texto()
        x, y = lugar_atual()
        w, h = medida()
        mudancas = dict(x=x, y=y, largura=w, altura=h, pid=None)
        # O × tira a nota da área de trabalho (ela fica na lista do Gurim Notes). Fim de sessão
        # (SIGTERM do logout) não conta como fechar: a nota volta no próximo login.
        if fechada_pelo_usuario["sim"]:
            mudancas["na_mesa"] = False
        _atualizar(ident, **mudancas)
        Gtk.main_quit()

    arraste_de = {"ativo": False, "px": 0, "py": 0, "mx": 0, "my": 0}
    redim = {"ativo": False, "alca": None, "bordas": "", "px": 0, "py": 0, "x": 0, "y": 0, "w": 0, "h": 0}

    def comecar_redim(widget, evento):
        if int(evento.button) != 1:
            return False
        redim["ativo"] = True
        redim["alca"] = widget
        janela.get_style_context().add_class("redimensionando")
        redim["bordas"] = widget.bordas
        redim["px"] = evento.x_root
        redim["py"] = evento.y_root
        redim["x"], redim["y"] = lugar_atual()
        redim["w"], redim["h"] = medida()
        widget.grab_add()
        return True

    def mover_redim(_widget, evento):
        if not redim["ativo"]:
            return False
        dx = int(evento.x_root - redim["px"])
        dy = int(evento.y_root - redim["py"])
        x, y, w, h = novo_tamanho(redim["bordas"], redim["x"], redim["y"], redim["w"], redim["h"], dx, dy)
        if camada is not None:
            w = min(w, max(MIN_LARGURA, janela.get_allocated_width() - x))
            h = min(h, max(MIN_ALTURA, janela.get_allocated_height() - y))
        aplicar_tamanho(x, y, w, h)
        return True

    def soltar_redim(_widget, _evento):
        if not redim["ativo"]:
            return False
        alca_ativa = redim["alca"]
        redim["ativo"] = False
        redim["alca"] = None
        janela.get_style_context().remove_class("redimensionando")
        if alca_ativa is not None:
            alca_ativa.grab_remove()
        x, y = lugar_atual()
        w, h = medida()
        _atualizar(ident, x=x, y=y, largura=w, altura=h)
        return True

    def comecar_arraste(_w, evento):
        if int(evento.button) != 1:
            return False
        if camada is None:
            janela.begin_move_drag(1, int(evento.x_root), int(evento.y_root), evento.time)
            return True
        arraste_de["ativo"] = True
        arraste_de["px"] = evento.x_root
        arraste_de["py"] = evento.y_root
        arraste_de["mx"], arraste_de["my"] = lugar_atual()
        _w.grab_add()
        return True

    def mover_arraste(_w, evento):
        if camada is None or not arraste_de["ativo"]:
            return False
        # A camada fica parada no canto da tela: x_root/y_root são estáveis durante o arraste.
        w, h = medida()
        nx, ny = limitar(arraste_de["mx"] + int(evento.x_root - arraste_de["px"]),
                         arraste_de["my"] + int(evento.y_root - arraste_de["py"]), w, h)
        if (nx, ny) != (pos["x"], pos["y"]):
            mover_para(nx, ny)
        return True

    def soltar_arraste(_w, _evento):
        if not arraste_de["ativo"]:
            return False
        arraste_de["ativo"] = False
        _w.grab_remove()
        x, y = lugar_atual()
        _atualizar(ident, x=x, y=y)
        return True

    def abaixar(*_):
        if camada is not None:
            return False
        janela.set_keep_below(True)
        gdk = janela.get_window()
        if gdk is not None:
            gdk.set_keep_below(True)
            gdk.lower()
        return False

    arraste.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK
    )
    arraste.connect("button-press-event", comecar_arraste)
    arraste.connect("motion-notify-event", mover_arraste)
    arraste.connect("button-release-event", soltar_arraste)
    for peca in pecas.values():
        peca.connect("button-press-event", comecar_redim)
        peca.connect("motion-notify-event", mover_redim)
        peca.connect("button-release-event", soltar_redim)
    vista.get_buffer().connect("changed", texto_mudou)
    janela.connect("configure-event", guardar_lugar)
    janela.connect("size-allocate", regiao_de_entrada)
    janela.connect("map-event", abaixar)
    janela.connect("destroy", ao_fechar)
    def fechar_clicado(*_):
        fechada_pelo_usuario["sim"] = True
        janela.destroy()

    fechar.connect("clicked", fechar_clicado)
    def trocar_tema(*_):
        ordem = dados.ACABAMENTOS
        atual = _tema_nota(_nota(ident))
        proximo = ordem[(ordem.index(atual) + 1) % len(ordem)]
        _atualizar(ident, tema=proximo)
        pintar()

    def item(rotulo, acao):
        b = rotulo if isinstance(rotulo, Gtk.Widget) else Gtk.ModelButton(text=rotulo)
        b.connect("clicked", lambda *_: (opcoes.popdown(), GLib.idle_add(lambda: acao() and False)))
        itens.pack_start(b, False, False, 0)

    def mudar_prazo():
        atual = _nota(ident) or {}
        ok, valor = C.dialogo_prazo(None, atual.get("vence_em"))
        if ok:
            dados.definir_prazo(ident, valor)
            pintar()

    def apagar():
        if C.confirmar(None, "Apagar esta nota?", "Ela sai da área de trabalho e do Gurim Notes.", "Apagar"):
            dados.apagar(ident)
            janela.destroy()

    def nova(*_):
        x, y = lugar_atual()
        C.mostrar(dados.criar("", tema=_tema_nota(_nota(ident)), x=x + 32, y=y + 32)["id"])

    def todas():
        C.abrir_app()

    mais.connect("clicked", nova)
    item("Prazo…", mudar_prazo)
    item(botao_tema, trocar_tema)
    item("Ver todas as notas", todas)
    item("Apagar…", apagar)
    itens.show_all()
    opcoes.connect("notify::visible", lambda *_: GLib.idle_add(regiao_de_entrada))

    # O Gurim Notes muda o prazo, tira da tela ou apaga: a nota acompanha na hora.
    visto = {"prazo": nota.get("vence_em"), "tema": nota.get("tema")}

    def conferir():
        atual = _nota(ident)
        if atual is None or atual.get("na_mesa") is False:
            fechada_pelo_usuario["sim"] = True
            janela.destroy()
            return False
        novo = {"prazo": atual.get("vence_em"), "tema": atual.get("tema")}
        if novo != visto:
            visto.update(novo)
            pintar()
        return False

    vigia = Gio.File.new_for_path(str(dados.arquivo())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    vigia.connect("changed", lambda *_: conferir())

    def encerrar(*_):   # fim de sessão: grava o que falta e sai, sem tirar a nota da tela
        janela.destroy()
        return False

    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, encerrar)
    pintar()
    GLib.timeout_add_seconds(60, lambda: pintar() or True)
    janela.show_all()
    abaixar()
    Gtk.main()
