"""Gurim OS: aparência das janelas dos apps do Gurim (Player, Loja, Boas-vindas, Jogos, Segurança,
Teclado). Escolha global, guardada em ~/.config/gurim/apps.json e feita pelo menu de cada app:

  cores      "gurim"   aparência original do Gurim (padrão)
             "plasma"  "Usar tema do sistema": fundo e barra com as cores do esquema do Plasma (as do
                       Breeze GTK, que o Plasma atualiza ao trocar o esquema ou claro/escuro); vale na hora
  fundo      "solido"      fundo de uma cor só (padrão)
             "translucido" escuro ou claro quase fechado, com o papel de parede aparecendo de leve
             "vidro"       "Vidro da Ilha": o KWin desfoca o que está atrás, como nos painéis da Ilha
                           os cantos são redondos nos três; a troca vale na hora em todos os apps abertos
  destaque   "gurim"   amarelo/cobalto do Gurim nos botões principais, abas e chaves (padrão)
             "sistema" "Cor de destaque do sistema": a cor de destaque do Plasma (kdeglobals), com a luz
                       ajustada para ler bem no fundo; vale na hora e acompanha a troca nas Configurações
  decoracao  "gurim"   barra própria do app, com os botões do Gurim (padrão)
             "sistema" barra de título do KWin (igual ao Dolphin); a barra do app vira uma faixa
                       dentro da janela; vale ao reabrir o app

Uso no app:
    import gurim_aparencia as AP
    AP.preparar(self, barra, "loja")   # no lugar de self.set_titlebar(barra)
    AP.adicionar(self, corpo)          # no lugar de self.add(corpo)
    AP.dialogo(self)                   # item "Aparência da janela…" do menu
    AP.botao(barra, self)              # apps sem menu: botão na barra que abre o diálogo
"""
import colorsys
import json
import math
import os
import sys

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

ARQUIVO = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                       "gurim", "apps.json")
PADRAO = {"cores": "gurim", "decoracao": "gurim", "destaque": "gurim", "fundo": "solido"}
_janelas = []   # (janela, classe, provedor) para trocar as cores na hora


def ler():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        dados = {}
    cfg = dict(PADRAO)
    for k, v in dados.items():
        if k in cfg and isinstance(v, str):
            cfg[k] = v
    return cfg


def gravar(cfg):
    os.makedirs(os.path.dirname(ARQUIVO), exist_ok=True)
    tmp = ARQUIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1)
    os.replace(tmp, ARQUIVO)


def decoracao_do_sistema():
    return ler()["decoracao"] == "sistema"


def css_plasma(classe):
    """Fundo, barra e texto com as cores do Plasma (nomes do Breeze GTK)."""
    c = f".{classe}"
    return f"""
@define-color gurim_fundo @theme_bg_color;
{c}, {c}.opaco {{ background-color: @theme_bg_color; background-image: none; color: @theme_fg_color; }}
{c} headerbar, {c}.opaco headerbar {{ background-color: @theme_header_background_breeze;
    background-image: none; color: @theme_header_foreground_breeze; }}
{c} headerbar:backdrop, {c}.opaco headerbar:backdrop {{
    background-color: @theme_header_background_backdrop_breeze; }}
{c} .barra-gurim {{ border-bottom: 1px solid alpha(@theme_fg_color, 0.10); }}
""".encode()


def destaque_do_sistema():
    """Cor de destaque do Plasma como '#rrggbb' (AccentColor do kdeglobals; sem ela, a cor de seleção
    do esquema de cores), ou '' se não der para ler."""
    caminho = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kdeglobals")
    grupos, grupo = {}, ""
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            for linha in f:
                linha = linha.strip()
                if linha.startswith("[") and linha.endswith("]"):
                    grupo = linha[1:-1]
                elif "=" in linha:
                    k, _, v = linha.partition("=")
                    grupos.setdefault(grupo, {})[k.strip()] = v.strip()
    except OSError:
        return ""
    for g, k in (("General", "AccentColor"), ("Colors:Selection", "BackgroundNormal")):
        v = grupos.get(g, {}).get(k, "")
        partes = [p for p in v.split(",") if p.strip().isdigit()]
        if len(partes) >= 3:
            r, gr, b = (max(0, min(255, int(x))) for x in partes[:3])
            return f"#{r:02x}{gr:02x}{b:02x}"
        if v.startswith("#") and len(v) in (7, 9):
            return v[:7]
    return ""


def texto_sobre(cor):
    """Preto azulado ou branco, o que ler melhor em cima da cor."""
    lum = _luminancia(cor)
    return "#0c1a42" if (lum + 0.05) / (_luminancia("#0c1a42") + 0.05) >= 1.05 / (lum + 0.05) else "#ffffff"


def _luminancia(cor):
    c = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def legivel(cor, escuro):
    """A mesma cor, clareada (fundo escuro) ou escurecida (fundo claro) só até o contraste chegar a 4,5."""
    fundo = _luminancia("#141e3a" if escuro else "#f3f4f8")
    h, luz, sat = colorsys.rgb_to_hls(*(int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    for _ in range(101):
        c = "#" + "".join(f"{round(x * 255):02x}" for x in colorsys.hls_to_rgb(h, luz, sat))
        a, b = sorted((_luminancia(c), fundo))
        if (b + 0.05) / (a + 0.05) >= 4.5:
            return c
        luz = min(1.0, luz + 0.01) if escuro else max(0.0, luz - 0.01)
    return "#ffffff" if escuro else "#000000"


def _cor(nome):
    """A cor nomeada que vale neste app, como '#rrggbb' (sem a transparência), ou ''."""
    ok, c = Gtk.StyleContext().lookup_color(nome)
    return "#" + "".join(f"{round(max(0, min(1, x)) * 255):02x}" for x in (c.red, c.green, c.blue)) if ok else ""


def _escura(cor):
    """O texto claro lê melhor que o escuro em cima desta cor?"""
    return _luminancia(cor) < 0.18


_sistema = {"escuro": None}


def _sistema_escuro():
    if _sistema["escuro"] is None:
        import gurim_motor as M
        _sistema["escuro"] = M._decidir()
    return _sistema["escuro"]


def _plasma_vale():
    """"Usar tema do sistema" só vale nos apps que a aceitam (o Player e o Effects têm temas próprios). Os
    desenhados só para fundo escuro (Jogos, Segurança, Teclado, Boas-vindas) têm letras claras fixas:
    com o sistema no claro ficam com o fundo deles, senão as letras somem."""
    return bool(_janelas) and ler()["cores"] == "plasma" and (_menus["tem_claro"] or _sistema_escuro())


def _fundo_do_app():
    return _cor("theme_bg_color" if _plasma_vale() else "gurim_fundo") or "#0a1430"


def _fundo_escuro():
    """A letra segue o fundo do próprio app, não o tema do sistema."""
    return _escura(_fundo_do_app())


def cor_escolhida():
    """A cor de destaque do sistema, pronta para usar nos apps, ou '' se a escolha é a do Gurim."""
    cor = destaque_do_sistema() if ler()["destaque"] == "sistema" else ""
    return legivel(cor, _fundo_escuro()) if cor else ""


# ---------------------------------------------------------------- a moldura de todos os apps do Gurim
RAIO = 14
MOLDURA = "gurim-janela"
# Quase fechado de propósito: transparência fina deixa faixas, bordas claras e restos da janela de trás.
# O vidro pode ser mais aberto porque o KWin desfoca o que está atrás, como nos painéis da Ilha.
FECHADO = {"translucido": 0.96, "vidro": 0.74}
_moldura = {"ligada": False, "css": None, "janelas": [], "avisos": []}


def _desfoque():
    try:
        import gurim_desfoque
        return gurim_desfoque
    except Exception:
        return None


def fundo_em_uso():
    """O fundo escolhido; sem desfoque no sistema (ou fora do KWin), o vidro vira translúcido."""
    fundo = ler()["fundo"]
    if fundo == "vidro":
        d = _desfoque()
        return "vidro" if d is not None and d.procurar() else "translucido"
    return fundo if fundo in FECHADO else "solido"


def css_moldura(fundo):
    """Cantos redondos em qualquer fundo e, fora do sólido, a janela inteira numa cor só, barra de título
    incluída. A cor é a do app: @gurim_fundo, que o Player e o Effects redefinem com a do tema deles."""
    c = f".{MOLDURA}.csd"
    j = f"{c}:not(.maximized):not(.fullscreen):not(.tiled)"
    css = f"""
{j} decoration {{ border-radius: {RAIO}px; border: none; }}
{j} {{ border-radius: 0 0 {RAIO}px {RAIO}px; }}
{j} headerbar, {j} .titlebar {{ border-radius: {RAIO}px {RAIO}px 0 0; }}
"""
    if fundo in FECHADO:
        css += f"""
{c}, {c} headerbar, {c} .titlebar {{ background-image: none; border: none; box-shadow: none;
    background-color: alpha(@gurim_fundo, {FECHADO[fundo]}); }}
{c} .titlebar headerbar, {c} headerbar headerbar {{ background-color: transparent; }}
{c} notebook, {c} notebook > header, {c} notebook > stack, {c} stack, {c} viewport, {c} scrolledwindow, {c} paned,
{c} notebook > header > tabs > tab:not(:checked):not(:hover) {{ background-image: none;
    background-color: transparent; }}
{c} notebook, {c} notebook > header, {c} notebook > stack {{ border: none; box-shadow: none; }}
{c} .gurim-fundo {{ background: none; }}
"""
    return css.encode()


# As cores do tema GTK (Breeze) que qualquer texto, botão, lista ou diálogo sem estilo próprio usa. Vêm do
# claro/escuro do sistema: num app de fundo próprio davam letra escura no escuro e clara no claro.
NOMES_DO_TEMA = """borders content_view_bg error_color error_color_backdrop error_color_insensitive
error_color_insensitive_backdrop insensitive_base_color insensitive_base_fg_color insensitive_bg_color
insensitive_borders insensitive_fg_color insensitive_selected_bg_color insensitive_selected_fg_color
insensitive_unfocused_bg_color insensitive_unfocused_fg_color insensitive_unfocused_selected_bg_color
insensitive_unfocused_selected_fg_color link_color link_visited_color success_color success_color_backdrop
success_color_insensitive success_color_insensitive_backdrop theme_base_color theme_bg_color
theme_button_background_backdrop theme_button_background_backdrop_insensitive theme_button_background_insensitive
theme_button_background_normal theme_button_decoration_focus theme_button_decoration_focus_backdrop
theme_button_decoration_focus_backdrop_insensitive theme_button_decoration_focus_insensitive
theme_button_decoration_hover theme_button_decoration_hover_backdrop
theme_button_decoration_hover_backdrop_insensitive theme_button_decoration_hover_insensitive
theme_button_foreground_active theme_button_foreground_active_backdrop
theme_button_foreground_active_backdrop_insensitive theme_button_foreground_active_insensitive
theme_button_foreground_backdrop theme_button_foreground_backdrop_insensitive theme_button_foreground_insensitive
theme_button_foreground_normal theme_fg_color theme_header_background theme_header_background_backdrop
theme_header_background_light theme_header_foreground theme_header_foreground_backdrop
theme_header_foreground_insensitive theme_header_foreground_insensitive_backdrop theme_hovering_selected_bg_color
theme_selected_bg_color theme_selected_fg_color theme_text_color theme_titlebar_background
theme_titlebar_background_backdrop theme_titlebar_background_light theme_titlebar_foreground
theme_titlebar_foreground_backdrop theme_titlebar_foreground_insensitive
theme_titlebar_foreground_insensitive_backdrop theme_unfocused_base_color theme_unfocused_bg_color
theme_unfocused_fg_color theme_unfocused_selected_bg_color theme_unfocused_selected_bg_color_alt
theme_unfocused_selected_fg_color theme_unfocused_text_color theme_unfocused_view_bg_color
theme_unfocused_view_text_color theme_view_active_decoration_color theme_view_hover_decoration_color
tooltip_background tooltip_border tooltip_text unfocused_borders unfocused_insensitive_borders warning_color
warning_color_backdrop warning_color_insensitive warning_color_insensitive_backdrop""".split()


def _mistura(a, b, quanto):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - quanto) + int(b[i:i + 2], 16) * quanto):02x}"
                         for i in (1, 3, 5))


def css_do_tema(fundo, destaque):
    """Todas as cores do tema GTK refeitas a partir do fundo do app: vale para janela, lista e diálogo."""
    escuro = _escura(fundo)
    texto = "#e8ecf6" if escuro else "#0c1a42"
    lista = _mistura(fundo, "#ffffff", 0.05 if escuro else 0.75)
    apagado, sobre = _mistura(fundo, texto, 0.50), texto_sobre(destaque)
    estados = {"error": "#ff9b9b" if escuro else "#b3261e", "success": "#7fe7b8" if escuro else "#1d7a4f",
               "warning": "#ffd46b" if escuro else "#8a5d00", "link": legivel(destaque, escuro)}

    def cor(n):
        desligada = "insensitive" in n
        if n.split("_")[0] in estados:
            c = estados[n.split("_")[0]]
            return _mistura(fundo, c, 0.5) if desligada else c
        if "decoration" in n:
            return _mistura(fundo, destaque, 0.4) if desligada else destaque
        if "borders" in n or n == "tooltip_border":
            return _mistura(fundo, texto, 0.10 if desligada else 0.20)
        letra = any(x in n for x in ("_fg", "foreground", "text"))
        if letra and desligada:
            return apagado
        if n in ("theme_selected_fg_color", "theme_button_foreground_active"):
            return sobre
        if letra:
            return texto
        if "selected_bg" in n:
            return _mistura(fundo, destaque, 0.15) if desligada else \
                _mistura(fundo, destaque, 0.25) if "unfocused" in n else destaque
        if "base" in n or "view" in n:
            return lista
        if "button" in n or "tooltip" in n:
            return _mistura(fundo, texto, 0.03 if desligada else 0.08)
        return fundo
    return "".join(f"@define-color {n}_breeze {cor(n)};\n@define-color {n} {cor(n)};\n"
                   for n in NOMES_DO_TEMA).encode()


def _acertar_tema():
    """Refaz as cores do tema quando o fundo do app muda (tema do app ou claro/escuro do sistema)."""
    if not _moldura["ligada"]:
        return False
    fundo = _fundo_do_app()
    nova = b"" if _plasma_vale() else css_do_tema(fundo, cor_escolhida() or ("#F6B800" if _escura(fundo)
                                                                             else "#1F3F8F"))
    if nova != _moldura.get("paleta"):
        _moldura["paleta"] = nova
        _moldura["tema"].load_from_data(nova)
        _recarregar_menus()
    return False


def _estilo_mudou(*_):
    if not _moldura.get("espera"):
        def agora():
            _moldura["espera"] = 0
            return _acertar_tema()
        _moldura["espera"] = GLib.idle_add(agora, priority=GLib.PRIORITY_HIGH_IDLE)


def _cor_do_fundo():
    return b"@define-color gurim_fundo @m_opaco;" if _menus["modo"] == "motor" or _tem_motor() \
        else b"@define-color gurim_fundo #0A1430;"


def _tem_motor():
    return Gtk.StyleContext().lookup_color("m_opaco")[0]


def _aplicar_moldura():
    fundo = fundo_em_uso()
    _moldura["css"].load_from_data(css_moldura(fundo))
    _moldura["cor"].load_from_data(_cor_do_fundo())
    _acertar_tema()
    d = _desfoque() if ler()["fundo"] == "vidro" or _moldura.get("vidro") else None
    _moldura["vidro"] = fundo == "vidro"
    for janela in list(_moldura["janelas"]):
        if d is not None:
            (d.ligar(janela, RAIO) if fundo == "vidro" else d.desligar(janela))
        janela.queue_draw()
    for avisar in _moldura["avisos"]:
        avisar()
    return False


def ao_mudar_fundo(funcao):
    """funcao() quando o fundo dos apps muda (páginas da web, que têm fundo próprio)."""
    _moldura["avisos"].append(funcao)


def _ao_realizar(janela, *_):
    """Toda janela do processo com barra própria, inclusive os diálogos abertos depois."""
    try:
        if isinstance(janela, Gtk.Window) and not getattr(janela, "_gurim_estilo", False):
            janela._gurim_estilo = True
            janela.connect("style-updated", _estilo_mudou)
        estilo = janela.get_style_context()
        if (isinstance(janela, Gtk.Window) and janela.get_window_type() == Gtk.WindowType.TOPLEVEL
                and estilo.has_class("csd") and not estilo.has_class("solid-csd")
                and janela not in _moldura["janelas"]):
            estilo.add_class(MOLDURA)
            _moldura["janelas"].append(janela)
            janela.connect("destroy", lambda j: j in _moldura["janelas"] and _moldura["janelas"].remove(j))
            janela.connect_after("draw", _arredondar_conteudo)
            if _moldura.get("vidro"):
                _desfoque().ligar(janela, RAIO)
    except Exception:
        pass
    return True


def _arredondar_conteudo(janela, cr):
    """O GTK3 não corta os filhos pelo canto da janela (página da web, vídeo e listas saíam com a ponta
    reta). Limpa só as quatro pontas e devolve a sombra que fica nelas."""
    estado = janela.get_window().get_state() if janela.get_window() else 0
    if estado & (Gdk.WindowState.MAXIMIZED | Gdk.WindowState.FULLSCREEN | Gdk.WindowState.TILED):
        return False
    d = _desfoque()
    ret = d.retangulo(janela) if d is not None else None
    if ret is None:
        return False
    x, y, x2, y2 = ret[0], ret[1], ret[0] + ret[2], ret[1] + ret[3]
    r, q = RAIO, math.pi / 2
    cr.save()
    for cx, cy, px, py, ang in ((x + r, y + r, x, y, 2), (x2 - r, y + r, x2, y, 3),
                                (x2 - r, y2 - r, x2, y2, 0), (x + r, y2 - r, x, y2, 1)):
        cr.new_sub_path()
        cr.move_to(px, py)
        cr.arc(cx, cy, r, ang * q, (ang + 1) * q)
        cr.close_path()
    cr.clip()
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    sombra = Gtk.StyleContext()
    caminho = janela.get_path().copy()
    for classe in janela.get_style_context().list_classes():
        caminho.iter_add_class(-1, classe)
    caminho.append_type(GObject.TYPE_NONE)
    caminho.iter_set_object_name(-1, "decoration")
    sombra.set_path(caminho)
    sombra.set_screen(janela.get_screen())
    sombra.set_state(janela.get_style_context().get_state())
    Gtk.render_background(sombra, cr, x, y, x2 - x, y2 - y)
    cr.restore()
    return False


def ligar_moldura():
    """Uma vez por processo. O gurim_motor chama isto: quem usa as cores do Gurim já ganha a moldura."""
    tela = Gdk.Screen.get_default()
    if _moldura["ligada"] or tela is None:
        return
    _moldura["ligada"] = True
    for nome, prioridade in (("cor", Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION - 1),
                             ("css", Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1),
                             # acima do colors.css que o Plasma grava na pasta da pessoa (USER)
                             ("tema", Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)):
        _moldura[nome] = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(tela, _moldura[nome], prioridade)
    GObject.add_emission_hook(Gtk.Window, "realize", _ao_realizar)
    _aplicar_moldura()
    _vigiar()


def css_destaque(classe, cor):
    """Troca o destaque do Gurim pela cor do sistema: nos apps do motor (@m_destaque) e, nos que
    têm cores próprias, nos botões principais, abas, chaves, caixas e barras de progresso."""
    c, t = f".{classe}", texto_sobre(cor)
    return f"""
@define-color m_destaque {cor};
@define-color m_sobre_destaque {t};
{c} button.{classe}-primario {{ background-image: none; background-color: {cor}; color: {t}; }}
{c} button.{classe}-primario label {{ color: {t}; }}
{c} stackswitcher button:checked {{ border-bottom-color: {cor}; }}
{c} notebook tab:checked {{ box-shadow: inset 0 -2px {cor}; }}
{c} switch:checked {{ background-color: {cor}; border-color: {cor}; }}
{c} check:checked, {c} radio:checked {{ background-color: {cor}; border-color: {cor}; color: {t}; }}
{c} progressbar progress {{ background-image: none; background-color: {cor}; }}
{c} .cartao.marcado {{ border-color: {cor}; }}
""".encode()


def _aplicar_cores(janela, classe, provedor):
    tela = Gdk.Screen.get_default()
    Gtk.StyleContext.remove_provider_for_screen(tela, provedor)
    css = b""
    if _plasma_vale():
        css += css_plasma(classe)
    cor = cor_escolhida()
    if cor:
        css += css_destaque(classe, cor)
    if css:
        provedor.load_from_data(css)
        # acima do CSS do próprio app (APPLICATION), abaixo do gtk.css do usuário (USER)
        Gtk.StyleContext.add_provider_for_screen(tela, provedor, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


# Menus suspensos e menus de contexto: no GTK3 a lista de uma caixa de seleção abre por cima do item
# escolhido e, perto da borda da tela ou com o Wayland limitando a posição, fica cortada com setinhas
# de rolagem. Com wrap_width a lista abre embaixo do campo, inteira, como num menu normal.
# Os menus são janelas à parte (não herdam a classe da janela do app): CSS para a tela toda do app,
# com as cores @gm_* do jeito do app: sempre a partir do fundo que o app tem na hora (@gurim_fundo).
# "Usar tema do sistema" e "Cor de destaque do sistema" valem por cima.
CSS_MENUS = b"""
window.popup, window.popup decoration { background-color: transparent; box-shadow: none; border-radius: 8px; }
menu, .menu, .context-menu {
    background-color: @gm_fundo; background-image: none; color: @gm_texto;
    border: 1px solid @gm_borda; border-radius: 8px; padding: 5px;
}
menu menuitem {
    min-height: 30px; padding: 2px 12px; border-radius: 5px; margin: 1px 0; border: none; outline: none;
    color: @gm_texto; background-image: none; text-shadow: none;
}
menu menuitem:hover { background-color: alpha(@gm_destaque, 0.18); color: @gm_texto;
    box-shadow: none; border: none; outline: none; }
menu menuitem:disabled { color: @gm_fraco; }
menu menuitem accelerator { color: @gm_fraco; }
menu menuitem arrow, menu menuitem check, menu menuitem radio { min-width: 16px; min-height: 16px; }
menu separator { background-color: @gm_linha; min-height: 1px; margin: 4px 6px; }
menu > arrow { background-color: @gm_fundo; color: @gm_fraco; border: none; min-height: 18px; }
"""
# Controles que o app não estiliza ficavam nas cores do tema GTK (campos e chaves marrons sobre o azul).
# Vai abaixo do CSS do app: quem já tem estilo próprio continua com ele.
CSS_CONTROLES = b"""
combobox button.combo, spinbutton, entry {
    background-image: none; background-color: alpha(@gm_texto, 0.06); color: @gm_texto;
    border: 1px solid @gm_borda; border-radius: 8px; box-shadow: none; }
combobox button.combo:disabled, entry:disabled { color: @gm_fraco; }
combobox arrow { color: @gm_fraco; }
button:not(.suggested-action):not(.destructive-action), entry image { color: @gm_texto; }
button:not(.suggested-action):not(.destructive-action):disabled { color: @gm_fraco; }
switch { background-image: none; background-color: alpha(@gm_texto, 0.14); border: 1px solid @gm_borda;
    border-radius: 14px; padding: 2px; min-height: 0; }
switch:checked { background-color: @gm_destaque; border-color: @gm_destaque; }
switch slider { background-image: none; background-color: @gm_texto; border: none; box-shadow: none;
    min-width: 18px; min-height: 18px; margin: 0; border-radius: 9px; }
switch:checked slider { background-color: @gm_sobre; }
scale trough { background-image: none; background-color: alpha(@gm_texto, 0.14); border: none; }
scale highlight { background-image: none; background-color: @gm_destaque; border: none; }
scale slider { background-image: none; background-color: @gm_texto; border: none; box-shadow: none; }
check, radio { background-image: none; background-color: alpha(@gm_texto, 0.06); border: 1px solid @gm_borda;
    color: @gm_texto; box-shadow: none; }
check:checked, radio:checked { background-color: @gm_destaque; border-color: @gm_destaque; color: @gm_sobre; }
.dim-label { opacity: 0.80; }
/* sem foco, o Breeze trocava a cor do texto: a letra escura de um botao colorido ficava branca */
label:backdrop { color: inherit; }
headerbar .subtitle { opacity: 1; }
"""
_menus = {"ligado": False, "modo": "escuro", "cores": None, "tem_claro": False}


def _css_cores_menus():
    plasma, escuro = _plasma_vale(), _fundo_escuro()
    if plasma:
        c = {"fundo": "@theme_bg_color", "texto": "@theme_fg_color", "borda": "alpha(@theme_fg_color, 0.18)",
             "linha": "alpha(@theme_fg_color, 0.10)", "fraco": "alpha(@theme_fg_color, 0.65)",
             "destaque": "@theme_selected_bg_color", "sobre": "@theme_selected_fg_color"}
    elif escuro:
        c = {"fundo": _fundo_do_app(), "texto": "#e8ecf6", "borda": "alpha(white, 0.18)",
             "linha": "alpha(white, 0.09)", "fraco": "alpha(#e8ecf6, 0.55)", "destaque": "#F6B800",
             "sobre": "#0c1a42"}
    else:
        c = {"fundo": _fundo_do_app(), "texto": "#0c1a42", "borda": "alpha(#0c1a42, 0.22)",
             "linha": "alpha(#0c1a42, 0.11)", "fraco": "alpha(#0c1a42, 0.65)", "destaque": "#1F3F8F",
             "sobre": "#ffffff"}
    cor = cor_escolhida()
    if cor:
        c["destaque"], c["sobre"] = cor, texto_sobre(cor)
    # a dica dentro dos campos vazios tem nome próprio no GTK
    return ("".join(f"@define-color gm_{k} {v};\n" for k, v in c.items()) +
            "@define-color placeholder_text_color @gm_fraco;\n").encode()


def _recarregar_menus():
    prov = _menus["cores"]
    if prov is not None:
        prov.load_from_data(_css_cores_menus())


def _combo_embaixo(combo, *_):
    # o gancho vale para o sinal "realize" de qualquer widget: filtrar as caixas de seleção
    if not isinstance(combo, Gtk.ComboBox):
        return True
    try:
        if not combo.get_wrap_width() and combo.get_model() is not None and not combo.get_has_entry():
            combo.set_wrap_width(1)
            combo.connect("size-allocate", _largura_da_lista)
            _largura_da_lista(combo)
    except Exception:
        pass
    return True


def _largura_da_lista(combo, *_):
    """Com wrap_width o GTK não alarga a lista até o campo: no mínimo a largura do campo (acertada
    antes de abrir, a cada mudança de tamanho do campo)."""
    acc = combo.get_popup_accessible()
    menu = acc.get_widget() if acc else None
    largura = combo.get_allocated_width() - 10   # 10 = padding do menu
    if menu is not None and largura > 0 and menu.get_size_request()[0] != largura:
        menu.set_size_request(largura, -1)


def _ligar_menus(modo):
    if _menus["ligado"]:
        return
    _menus["ligado"] = True
    _menus["modo"] = modo
    # a Loja usa o motor por conta própria: quem o carregou sabe desenhar no claro
    _menus["tem_claro"] = modo == "motor" or "gurim_motor" in sys.modules
    tela = Gdk.Screen.get_default()
    if modo == "motor":
        try:
            import gurim_motor as M
            M.aplicar(None)   # garante as cores @m_* na tela
            M.ao_mudar(lambda _e: _recarregar_menus())
        except Exception:
            _menus["modo"] = "escuro"
    cores = _menus["cores"] = Gtk.CssProvider()
    cores.load_from_data(_css_cores_menus())
    Gtk.StyleContext.add_provider_for_screen(tela, cores, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    prov = Gtk.CssProvider()
    prov.load_from_data(CSS_MENUS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    controles = Gtk.CssProvider()
    controles.load_from_data(CSS_CONTROLES)
    Gtk.StyleContext.add_provider_for_screen(tela, controles, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION - 1)
    _vigiar()
    # toda caixa de seleção do processo, inclusive as dos diálogos abertos depois
    GObject.add_emission_hook(Gtk.ComboBox, "realize", _combo_embaixo)


_vigias = []


def _vigiar():
    """A escolha feita em um app e a cor de destaque do Plasma valem na hora nos apps abertos."""
    if _vigias:
        return
    espera = [0]

    def agora():
        espera[0] = 0
        recarregar_cores()
        # o KWin leva um instante para ligar ou desligar o desfoque, e o portal para saber do tema novo
        GLib.timeout_add(1500, recarregar_cores)
        return False

    def mudou(*_):
        if espera[0]:
            GLib.source_remove(espera[0])
        espera[0] = GLib.timeout_add(200, agora)
    pasta = os.path.dirname(os.path.dirname(ARQUIVO))
    for arq in (ARQUIVO, os.path.join(pasta, "kdeglobals"), os.path.join(pasta, "kwinrc")):
        try:
            v = Gio.File.new_for_path(arq).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error:
            continue
        v.connect("changed", mudou)
        _vigias.append(v)


def preparar(janela, barra, classe, cores=True, menus="escuro"):
    """No lugar de janela.set_titlebar(barra). cores=False: o app tem temas próprios (Player)
    e a opção "Cores do Plasma" não vale para ele. menus: "escuro" (app sempre marinho) ou "motor"
    (app que segue o claro/escuro do sistema pelo gurim_motor)."""
    janela._gurim_cores = cores
    _ligar_menus(menus)
    ligar_moldura()
    if cores:
        provedor = Gtk.CssProvider()
        _janelas.append((janela, classe, provedor))
        _aplicar_cores(janela, classe, provedor)
    if decoracao_do_sistema():
        # sem barra própria o GTK pede a decoração ao KWin (protocolo server-decoration)
        barra.set_show_close_button(False)
        barra.get_style_context().add_class("barra-gurim")
        janela._gurim_barra = barra
    else:
        janela._gurim_barra = None
        janela.set_titlebar(barra)


def adicionar(janela, conteudo):
    """No lugar de janela.add(conteudo): com a decoração do sistema a barra do app entra no topo."""
    barra = getattr(janela, "_gurim_barra", None)
    if barra is None:
        janela.add(conteudo)
        return
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    caixa.pack_start(barra, False, False, 0)
    caixa.pack_start(conteudo, True, True, 0)
    caixa.show_all()
    janela.add(caixa)


def recarregar_cores():
    _sistema["escuro"] = None
    for janela, classe, provedor in _janelas:
        _aplicar_cores(janela, classe, provedor)
    _recarregar_menus()
    if _moldura["ligada"]:
        _aplicar_moldura()


def dialogo(pai):
    cfg = ler()
    d = Gtk.Dialog(title="Aparência da janela", transient_for=pai, modal=True, use_header_bar=False)
    d.add_button("Fechar", Gtk.ResponseType.CLOSE)
    grade = Gtk.Grid(row_spacing=10, column_spacing=14, margin=18)
    d.get_content_area().add(grade)

    def linha(n, rotulo, chave, opcoes, nota):
        r = Gtk.Label(label=rotulo, xalign=1)
        combo = Gtk.ComboBoxText()
        for valor, texto in opcoes:
            combo.append(valor, texto)
        combo.set_active_id(cfg[chave])
        grade.attach(r, 0, n, 1, 1)
        grade.attach(combo, 1, n, 1, 1)
        dica = Gtk.Label(label=nota, xalign=0, wrap=True, max_width_chars=44)
        dica.get_style_context().add_class("dim-label")
        grade.attach(dica, 1, n + 1, 1, 1)

        def mudou(c):
            cfg[chave] = c.get_active_id()
            gravar(cfg)
            if chave != "decoracao":
                recarregar_cores()
        combo.connect("changed", mudou)

    n = 0
    if getattr(pai, "_gurim_cores", True):
        linha(0, "Aparência", "cores", (("gurim", "Original do Gurim"), ("plasma", "Usar tema do sistema")),
              "O tema do sistema segue o esquema de cores do Plasma e o modo claro/escuro.")
        linha(2, "Fundo", "fundo", (("solido", "Sólido"), ("translucido", "Translúcido"), ("vidro", "Vidro da Ilha")),
              "Translúcido deixa o papel de parede aparecer de leve. Vidro da Ilha desfoca o que está atrás. Vale "
              "para todos os apps do Gurim.")
        linha(4, "Cor de destaque", "destaque", (("gurim", "Do Gurim"), ("sistema", "Cor de destaque do sistema")),
              "Botões principais, abas e chaves na cor escolhida nas Configurações do Plasma.")
        n = 6
    linha(n, "Barra de título", "decoracao",
          (("gurim", "Barra do app"), ("sistema", "Decoração do sistema (KWin)")),
          "Vale para todos os apps do Gurim. A decoração muda ao reabrir o app.")
    d.show_all()
    d.run()
    d.destroy()


def botao(barra, janela):
    """Botão de engrenagem na barra, para os apps que não têm menu."""
    b = Gtk.Button(image=Gtk.Image.new_from_icon_name("applications-graphics-symbolic", Gtk.IconSize.BUTTON),
                   relief=Gtk.ReliefStyle.NONE, tooltip_text="Aparência da janela")
    b.connect("clicked", lambda *_: dialogo(janela))
    barra.pack_end(b)
    return b
