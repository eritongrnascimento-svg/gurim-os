"""Editor da captura: seta, formas, destaque, borrão e texto antes de copiar ou salvar.

O processo regrava o PNG recebido e imprime copiar, salvar, exportar ou cancel.
"""
from __future__ import annotations

import math
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_ACOES = ("copiar", "salvar", "exportar", "compartilhar")
_INICIAIS = _ACOES + ("salvar_como",)
_FONTES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
)


def caixa_de(a, b, largura: int, altura: int, minimo: int = 4):
    x1, y1 = a
    x2, y2 = b
    x, y = int(min(x1, x2)), int(min(y1, y2))
    w, h = int(abs(x2 - x1)), int(abs(y2 - y1))
    if x < 0:
        w += x
        x = 0
    if y < 0:
        h += y
        y = 0
    w = min(w, largura - x)
    h = min(h, altura - y)
    if w < minimo or h < minimo:
        return None
    return x, y, w, h


def pixelar(im: Image.Image, caixa, bloco: int = 14) -> Image.Image:
    """Troca a área por blocos da própria imagem, para esconder o que está escrito."""
    im = im.convert("RGBA")
    x, y, w, h = caixa
    recorte = im.crop((x, y, x + w, y + h))
    miudo = recorte.resize((max(1, w // bloco), max(1, h // bloco)), Image.Resampling.BOX)
    im.paste(miudo.resize((w, h), Image.Resampling.NEAREST), (x, y))
    return im


def destaque(im: Image.Image, caixa) -> Image.Image:
    im = im.convert("RGBA")
    velo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x, y, w, h = caixa
    ImageDraw.Draw(velo).rectangle((x, y, x + w, y + h), fill=(246, 184, 0, 110))
    return Image.alpha_composite(im, velo)


def _fonte(tamanho: int):
    for caminho in _FONTES:
        if Path(caminho).is_file():
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def _rgb(cor: tuple[int, int, int]) -> tuple[int, int, int, int]:
    return cor[0], cor[1], cor[2], 255


def aplicar(im: Image.Image, ferramenta: str, a, b, cor: tuple[int, int, int], espessura: int, texto: str = "") -> Image.Image:
    im = im.convert("RGBA")
    if ferramenta == "texto":
        if not texto.strip():
            return im
        draw = ImageDraw.Draw(im)
        draw.text((int(a[0]), int(a[1])), texto, font=_fonte(16 + espessura * 2), fill=_rgb(cor))
        return im
    area = caixa_de(a, b, im.width, im.height)
    if ferramenta == "borrar":
        return pixelar(im, area) if area else im
    if ferramenta == "destaque":
        return destaque(im, area) if area else im
    draw = ImageDraw.Draw(im)
    tinta = _rgb(cor)
    if ferramenta == "retangulo" and area:
        x, y, w, h = area
        draw.rectangle((x, y, x + w, y + h), outline=tinta, width=espessura)
    elif ferramenta == "circulo" and area:
        x, y, w, h = area
        draw.ellipse((x, y, x + w, y + h), outline=tinta, width=espessura)
    elif ferramenta == "seta":
        draw.line((a[0], a[1], b[0], b[1]), fill=tinta, width=espessura)
        angulo = math.atan2(b[1] - a[1], b[0] - a[0])
        tamanho = 14 + espessura
        ponta = (b[0], b[1])
        esquerda = (b[0] - tamanho * math.cos(angulo - 0.45), b[1] - tamanho * math.sin(angulo - 0.45))
        direita = (b[0] - tamanho * math.cos(angulo + 0.45), b[1] - tamanho * math.sin(angulo + 0.45))
        draw.polygon((ponta, esquerda, direita), fill=tinta)
    return im


def _pedir_texto() -> str:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from . import estilo

    dialogo = Gtk.Dialog(flags=Gtk.DialogFlags.MODAL)
    estilo.vestir_dialogo(dialogo, "Texto")
    dialogo.set_default_size(460, 80)
    dialogo.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    dialogo.add_button("Colocar", Gtk.ResponseType.OK)
    entrada = Gtk.Entry()
    entrada.set_placeholder_text("Escreva a anotação")
    caixa = dialogo.get_content_area()
    caixa.set_margin_top(12)
    caixa.set_margin_bottom(12)
    caixa.set_margin_start(12)
    caixa.set_margin_end(12)
    caixa.add(entrada)
    dialogo.show_all()
    entrada.grab_focus()
    resposta = dialogo.run()
    escrito = entrada.get_text()
    dialogo.destroy()
    return escrito if resposta == Gtk.ResponseType.OK else ""


def mostrar(caminho: Path, acao_inicial: str) -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    import cairo
    from gi.repository import Gdk, GLib, Gtk

    from . import desenho as D
    from . import estilo as VISUAL
    from . import icones as ICONES

    base = Image.open(caminho).convert("RGBA")
    estilo = D.estilo_ler()
    estado = {
        "base": base,
        "sup": D.superficie_de(base),
        "pintor": D.Pintor(base),
        "marcas": [],
        "refazer": [],
        "ferramenta": "seta",
        "cor": list(estilo["cor"]),
        "esp": estilo["esp"],
        "efeito": estilo["efeito"],
        "fonte": estilo["fonte"],
        "tam": estilo["tam"],
        "modo": estilo["modo"],
        "acao": "cancel",
        "gesto": None,
        "traco": None,
        "editando": None,
    }

    janela = Gtk.Window()
    VISUAL.vestir(janela, "Editar captura")
    janela.set_default_size(1180, 760)
    janela.set_icon_name("gurim-captura")
    css = Gtk.CssProvider()
    css.load_from_data(b"""
        .gc-barra { padding: 6px 8px; }
        .gc-barra button, .gc-barra radiobutton { min-height: 30px; padding: 2px 8px; }
        .gc-cor { min-width: 22px; min-height: 22px; padding: 2px; border-radius: 999px; }
        .gc-cor:checked { box-shadow: inset 0 0 0 2px #f6b800; }
        .gc-dica { opacity: 0.75; }
        .gc-zoom { opacity: 0.8; }
    """)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    raiz = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    raiz.get_style_context().add_class("gc-editor")
    raiz.set_margin_top(8)
    raiz.set_margin_bottom(8)
    raiz.set_margin_start(8)
    raiz.set_margin_end(8)
    area = Gtk.DrawingArea()
    area.set_hexpand(True)
    area.set_vexpand(True)
    area.set_can_focus(True)
    area.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK
        | Gdk.EventMask.BUTTON_RELEASE_MASK
        | Gdk.EventMask.POINTER_MOTION_MASK
    )

    def icone(nome: str, lado: int = 18, no_destaque: bool = False) -> Gtk.Image:
        contexto = janela.get_style_context()
        cor = contexto.get_color(Gtk.StateFlags.NORMAL)
        if no_destaque:  # em cima da cor de destaque, a mesma cor do texto do botão
            achou, sobre = contexto.lookup_color("m_sobre_destaque")
            cor = sobre if achou else cor
        escala = max(1, janela.get_scale_factor())
        return Gtk.Image.new_from_surface(ICONES.superficie(nome, lado, max(2, escala), (cor.red, cor.green, cor.blue, 1)))

    def encaixe():
        """Escala da foto na tela: cabe na janela, mas nunca passa de 1 pixel da foto por pixel da tela
        (ampliar além disso deixava a prévia borrada)."""
        largura = area.get_allocated_width()
        altura = area.get_allocated_height()
        foto = estado["base"]
        maximo = 1 / max(1, area.get_scale_factor())
        escala = min(largura / foto.width, altura / foto.height, maximo)
        if escala <= 0:
            return 1, 0, 0
        ox = round((largura - foto.width * escala) / 2)
        oy = round((altura - foto.height * escala) / 2)
        return escala, ox, oy

    def ponto(ev):
        escala, ox, oy = encaixe()
        x = (ev.x - ox) / escala
        y = (ev.y - oy) / escala
        foto = estado["base"]
        return [max(0.0, min(foto.width - 1.0, x)), max(0.0, min(foto.height - 1.0, y))]

    def redesenhar() -> None:
        area.queue_draw()
        desfazer_btn.set_sensitive(bool(estado["marcas"]))
        refazer_btn.set_sensitive(bool(estado["refazer"]))

    # ── barra 1: ferramentas ──
    ferramentas = Gtk.Box(spacing=4)
    ferramentas.get_style_context().add_class("gc-barra")
    grupo = None
    radios = {}

    def escolher(nome: str) -> None:
        encerrar_texto()
        estado["ferramenta"] = nome
        mostrar_opcoes()
        if nome == "ler":
            aviso.set_text("Arraste um retângulo sobre o parágrafo. Solte o mouse para ler só essa área.")
        elif nome == "texto":
            aviso.set_text("Clique onde quer o texto e digite. Enter termina · Shift+Enter quebra a linha · Esc desiste.")
        else:
            aviso.set_text(DICA)

    for nome, rotulo in (
        ("seta", "Seta"), ("linha", "Linha"), ("retangulo", "Caixa"), ("circulo", "Elipse"), ("caneta", "Caneta"),
        ("marca", "Marca-texto"), ("realce", "Realce"), ("borrar", "Borrar"), ("texto", "Texto"),
        ("numero", "Números"), ("ler", "Ler seleção"),
    ):
        botao = Gtk.RadioButton.new_from_widget(grupo)
        grupo = botao
        botao.set_mode(False)
        botao.set_label(rotulo)
        botao.set_image(icone(nome))
        botao.set_always_show_image(True)
        botao.set_tooltip_text(rotulo)
        if nome == "seta":
            botao.set_active(True)
        botao.connect("toggled", lambda b, n=nome: escolher(n) if b.get_active() else None)
        ferramentas.pack_start(botao, False, False, 0)
        radios[nome] = botao

    # ── barra 2: estilo ──
    estilo_barra = Gtk.Box(spacing=6)
    estilo_barra.get_style_context().add_class("gc-barra")
    grupo_cor = None
    cores = []

    def bolinha(rgb) -> Gtk.Image:
        sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, 40, 40)
        sup.set_device_scale(2, 2)
        cr = cairo.Context(sup)
        cr.arc(10, 10, 8.5, 0, math.tau)
        cr.set_source_rgba(0.04, 0.08, 0.19, 1)
        cr.fill()
        cr.arc(10, 10, 7, 0, math.tau)
        cr.set_source_rgb(*(c / 255 for c in rgb))
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.45)
        cr.set_line_width(1)
        cr.stroke()
        return Gtk.Image.new_from_surface(sup)

    def mudou_estilo(*_a) -> None:
        estado["esp"] = int(espessura.get_value())
        estado["tam"] = int(tamanho.get_value())
        estado["efeito"] = efeito.get_active_id() or "sombra"
        estado["fonte"] = fonte.get_active_id() or estado["fonte"]
        estado["modo"] = modo_borrar.get_active_id() or "pixelar"
        ed = estado.get("editando")
        if ed is not None:
            ed.update(cor=list(estado["cor"]), efeito=estado["efeito"], fonte=estado["fonte"], tam=estado["tam"])
        area.queue_draw()
        area.grab_focus()

    def escolher_cor(rgb) -> None:
        estado["cor"] = list(rgb)
        livre.set_rgba(Gdk.RGBA(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, 1))
        mudou_estilo()

    for rgb in D.CORES:
        b = Gtk.RadioButton.new_from_widget(grupo_cor)
        grupo_cor = b
        b.set_mode(False)
        b.set_image(bolinha(rgb))
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.get_style_context().add_class("gc-cor")
        b.set_active(list(rgb) == estado["cor"])
        b.connect("toggled", lambda w, c=rgb: escolher_cor(c) if w.get_active() else None)
        estilo_barra.pack_start(b, False, False, 0)
        cores.append(b)
    livre = Gtk.ColorButton()
    livre.set_tooltip_text("Outra cor")
    livre.set_rgba(Gdk.RGBA(*(c / 255 for c in estado["cor"]), 1))

    def cor_livre(_b) -> None:
        rgba = livre.get_rgba()
        estado["cor"] = [int(rgba.red * 255), int(rgba.green * 255), int(rgba.blue * 255)]
        mudou_estilo()

    livre.connect("color-set", cor_livre)
    estilo_barra.pack_start(livre, False, False, 0)

    caixa_esp = Gtk.Box(spacing=4)
    caixa_esp.pack_start(Gtk.Label(label="Espessura"), False, False, 0)
    espessura = Gtk.SpinButton.new_with_range(D.ESPESSURA_MIN, D.ESPESSURA_MAX, 1)
    espessura.set_value(estado["esp"])
    espessura.set_tooltip_text("Espessura em pixels da foto")
    caixa_esp.pack_start(espessura, False, False, 0)
    caixa_esp.pack_start(Gtk.Label(label="px"), False, False, 0)
    estilo_barra.pack_start(caixa_esp, False, False, 6)

    caixa_texto = Gtk.Box(spacing=4)
    fonte = Gtk.ComboBoxText()
    for nome in D.fontes():
        fonte.append(nome, nome)
    fonte.set_active_id(estado["fonte"])
    tamanho = Gtk.SpinButton.new_with_range(D.TEXTO_MIN, D.TEXTO_MAX, 2)
    tamanho.set_value(estado["tam"])
    caixa_texto.pack_start(icone("fonte"), False, False, 0)
    caixa_texto.pack_start(fonte, False, False, 0)
    caixa_texto.pack_start(tamanho, False, False, 0)
    caixa_texto.pack_start(Gtk.Label(label="px"), False, False, 0)
    estilo_barra.pack_start(caixa_texto, False, False, 6)

    caixa_efeito = Gtk.Box(spacing=4)
    efeito = Gtk.ComboBoxText()
    for nome, rotulo in D.EFEITOS:
        efeito.append(nome, rotulo)
    efeito.set_active_id(estado["efeito"])
    caixa_efeito.pack_start(icone("efeito"), False, False, 0)
    caixa_efeito.pack_start(efeito, False, False, 0)
    estilo_barra.pack_start(caixa_efeito, False, False, 6)

    caixa_borrar = Gtk.Box(spacing=4)
    modo_borrar = Gtk.ComboBoxText()
    for nome, rotulo in D.MODOS_BORRAR:
        modo_borrar.append(nome, rotulo)
    modo_borrar.set_active_id(estado["modo"])
    caixa_borrar.pack_start(icone("borrar"), False, False, 0)
    caixa_borrar.pack_start(modo_borrar, False, False, 0)
    estilo_barra.pack_start(caixa_borrar, False, False, 6)

    for w, sinal in ((espessura, "value-changed"), (tamanho, "value-changed"), (efeito, "changed"),
                     (fonte, "changed"), (modo_borrar, "changed")):
        w.connect(sinal, mudou_estilo)

    def mostrar_opcoes() -> None:
        f = estado["ferramenta"]
        caixa_texto.set_visible(f == "texto")
        caixa_esp.set_visible(f not in ("texto", "ler", "realce"))
        caixa_borrar.set_visible(f == "borrar")
        caixa_efeito.set_visible(f not in ("borrar", "marca", "realce", "ler"))

    vazio = Gtk.Box()
    estilo_barra.pack_start(vazio, True, True, 0)

    def desfazer(_b=None) -> None:
        encerrar_texto()
        if estado["marcas"]:
            estado["refazer"].append(estado["marcas"].pop())
        redesenhar()

    def refazer(_b=None) -> None:
        if estado["refazer"]:
            estado["marcas"].append(estado["refazer"].pop())
        redesenhar()

    desfazer_btn = Gtk.Button(label="Desfazer")
    desfazer_btn.set_image(icone("desfazer"))
    desfazer_btn.set_always_show_image(True)
    desfazer_btn.connect("clicked", desfazer)
    refazer_btn = Gtk.Button(label="Refazer")
    refazer_btn.set_image(icone("refazer"))
    refazer_btn.set_always_show_image(True)
    refazer_btn.connect("clicked", refazer)
    ler_btn = Gtk.Button(label="Ler texto")
    ler_btn.set_image(icone("ler"))
    ler_btn.set_always_show_image(True)
    for w in (desfazer_btn, refazer_btn, ler_btn):
        estilo_barra.pack_start(w, False, False, 0)

    # ── desenho ──
    def desenhar(_w, cr) -> bool:
        cr.set_source_rgb(0.06, 0.07, 0.10)
        cr.paint()
        escala, ox, oy = encaixe()
        cr.save()
        cr.translate(ox, oy)
        cr.scale(escala, escala)
        cr.set_source_surface(estado["sup"], 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD if escala < 1 else cairo.FILTER_NEAREST)
        cr.paint()
        # as marcas são vetores: saem nítidas na resolução da tela, sem passar pela foto
        cr.rectangle(0, 0, estado["base"].width, estado["base"].height)
        cr.clip()
        todas = list(estado["marcas"])
        for extra in (estado["traco"], estado["editando"]):
            if extra is not None:
                todas.append(extra)
        estado["pintor"].desenhar_todas(cr, todas, estado["editando"])
        cr.restore()
        gesto = estado["gesto"]
        if gesto and estado["ferramenta"] == "ler":
            ax, ay = ox + gesto[0][0] * escala, oy + gesto[0][1] * escala
            bx, by = ox + gesto[1][0] * escala, oy + gesto[1][1] * escala
            cr.rectangle(min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
            cr.set_source_rgba(1, 1, 1, 0.22)
            cr.fill_preserve()
            cr.set_source_rgba(0.965, 0.722, 0, 1)
            cr.set_line_width(2)
            cr.stroke()
        zoom.set_text(f"{round(escala * max(1, area.get_scale_factor()) * 100)} %  ·  "
                      f"{estado['base'].width} × {estado['base'].height} px")
        return False

    def nova_marca(p) -> dict:
        m = {"f": estado["ferramenta"], "pts": [p, list(p)], "cor": list(estado["cor"]), "esp": estado["esp"],
             "efeito": estado["efeito"]}
        if m["f"] == "borrar":
            m["modo"] = estado["modo"]
        return m

    def encerrar_texto() -> None:
        ed = estado.get("editando")
        estado["editando"] = None
        if ed is not None and ed.get("texto", "").strip():
            estado["marcas"].append(ed)
            estado["refazer"].clear()
        redesenhar()

    def pressiona(_w, ev) -> bool:
        area.grab_focus()
        if ev.button != 1:
            return False
        p = ponto(ev)
        f = estado["ferramenta"]
        if f == "texto":
            encerrar_texto()
            estado["editando"] = {"f": "texto", "pts": [p], "texto": "", "cor": list(estado["cor"]),
                                  "efeito": estado["efeito"], "fonte": estado["fonte"], "tam": estado["tam"]}
            redesenhar()
            return True
        encerrar_texto()
        if f == "numero":
            m = nova_marca(p)
            m.update(pts=[p], n=1 + sum(1 for x in estado["marcas"] if x["f"] == "numero"))
            estado["marcas"].append(m)
            estado["refazer"].clear()
            redesenhar()
            return True
        if f == "ler":
            estado["gesto"] = (p, p)
            return True
        estado["traco"] = nova_marca(p)
        return True

    def move(_w, ev) -> bool:
        if estado["gesto"] is not None:
            estado["gesto"] = (estado["gesto"][0], ponto(ev))
            area.queue_draw()
            return True
        traco = estado["traco"]
        if traco is None:
            return False
        p = ponto(ev)
        if traco["f"] in ("caneta", "marca"):
            ux, uy = traco["pts"][-1]
            if abs(p[0] - ux) + abs(p[1] - uy) >= 1.5:
                traco["pts"].append(p)
        else:
            traco["pts"][-1] = p
        area.queue_draw()
        return True

    def solta(_w, ev) -> bool:
        gesto = estado["gesto"]
        estado["gesto"] = None
        if gesto is not None:
            from .ocr import recortar

            recorte = recortar(estado["base"], gesto[0], gesto[1])
            area.queue_draw()
            if recorte is None:
                aviso.set_text("Arraste um retângulo maior sobre o parágrafo.")
                return True
            ler_texto(foto=recorte)
            return True
        traco = estado["traco"]
        estado["traco"] = None
        if traco is None:
            return True
        (xa, ya), (xb, yb) = traco["pts"][0], traco["pts"][-1]
        minimo = 8 if traco["f"] in ("seta", "linha") else 3
        if traco["f"] in ("caneta", "marca") or abs(xb - xa) >= minimo or abs(yb - ya) >= minimo:
            estado["marcas"].append(traco)
            estado["refazer"].clear()
        redesenhar()
        return True

    area.connect("draw", desenhar)
    area.connect("button-press-event", pressiona)
    area.connect("motion-notify-event", move)
    area.connect("button-release-event", solta)

    def foto_pronta() -> Image.Image:
        encerrar_texto()
        return D.queimar(estado["base"], estado["marcas"])

    def guardar_estilo() -> None:
        D.estilo_gravar({"cor": estado["cor"], "esp": estado["esp"], "efeito": estado["efeito"],
                         "fonte": estado["fonte"], "tam": estado["tam"], "modo": estado["modo"]})

    def fechar_acao(acao: str):
        def _(_b) -> None:
            guardar_estilo()
            if acao in ("cancel", "nova"):
                estado["acao"] = acao
            else:
                foto_pronta().save(caminho, "PNG")
                estado["acao"] = acao
            Gtk.main_quit()
        return _

    def salvar_como() -> None:
        from . import ajustes, imagem

        dialogo = Gtk.FileChooserDialog(title="Salvar como", parent=janela, action=Gtk.FileChooserAction.SAVE)
        dialogo.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialogo.add_button("Salvar", Gtk.ResponseType.ACCEPT)
        dialogo.set_do_overwrite_confirmation(True)
        dialogo.set_current_folder(str(imagem.pastas_usuario()["imagens"]))
        try:
            pref = ajustes.ler()
        except Exception:
            pref = dict(ajustes.PADRAO)
        dialogo.set_current_name(imagem.nome_arquivo(pref["formato"]))
        if dialogo.run() == Gtk.ResponseType.ACCEPT:
            destino = Path(dialogo.get_filename())
            foto = foto_pronta()
            # a extensão digitada manda; sem uma conhecida, vale o formato dos ajustes
            fotos = {f[0] for f in ajustes.FORMATOS_FOTO}
            try:
                formato = imagem.formato_da_extensao(destino.suffix)
            except ValueError:
                formato = ""
            if formato not in fotos:
                formato = pref["formato"]
                destino = destino.with_name(f"{destino.name}.{formato}")
            try:
                imagem.salvar_imagem(foto, destino, formato, max(90, pref["qualidade"]))
                aviso.set_text(f"Salvo em {destino}")
            except (OSError, RuntimeError, ValueError) as exc:
                aviso.set_text(f"Não salvei: {exc}")
        dialogo.destroy()

    def imprimir() -> None:
        from .exportar import _imprimir

        foto_pronta().save(caminho, "PNG")
        _imprimir(janela, caminho)

    def abrir_ajustes() -> None:
        from .ajustes_ui import mostrar as mostrar_ajustes

        mostrar_ajustes(janela)

    def alternar_ferramentas() -> None:
        visivel = not ferramentas.get_visible()
        ferramentas.set_visible(visivel)
        estilo_barra.set_visible(visivel)
        aviso.set_text("Ferramentas de anotação abertas." if visivel else "Ferramentas ocultas. Ctrl+E mostra de novo.")

    acoes = Gtk.Box(spacing=8)
    zoom = Gtk.Label(label="")
    zoom.get_style_context().add_class("gc-zoom")
    acoes.pack_start(zoom, False, False, 0)
    acoes.pack_start(Gtk.Box(), True, True, 0)
    for acao, rotulo, nome_icone in (
        ("cancel", "Cancelar", "cancelar"), ("copiar", "Copiar", "copiar"),
        ("compartilhar", "Compartilhar", "compartilhar"), ("imprimir", "Imprimir", "imprimir"),
        ("exportar", "Abrir com…", "exportar"), ("salvar_como", "Salvar como…", "salvar_como"),
        ("salvar", "Salvar", "salvar"),
    ):
        botao = Gtk.Button(label=rotulo)
        principal = acao == acao_inicial or (acao == "salvar" and acao_inicial not in _ACOES)
        botao.set_image(icone(nome_icone, no_destaque=principal))
        botao.set_always_show_image(True)
        if principal:
            botao.get_style_context().add_class("suggested-action")
        if acao == "imprimir":
            botao.connect("clicked", lambda *_: imprimir())
        elif acao == "salvar_como":
            botao.connect("clicked", lambda *_: salvar_como())
        else:
            botao.connect("clicked", fechar_acao(acao))
        acoes.pack_start(botao, False, False, 0)

    DICA = ("Ctrl+Z desfaz · Ctrl+Y refaz · Ctrl+C copia · Ctrl+S salva · Ctrl+P imprime · "
            "Ler seleção: arraste o parágrafo · Ctrl+T lê a foto inteira.")
    aviso = Gtk.Label(label=DICA)
    aviso.set_halign(Gtk.Align.START)
    aviso.set_line_wrap(True)
    aviso.get_style_context().add_class("gc-dica")
    raiz.pack_start(ferramentas, False, False, 0)
    raiz.pack_start(estilo_barra, False, False, 0)
    raiz.pack_start(area, True, True, 0)
    raiz.pack_start(aviso, False, False, 0)
    raiz.pack_start(acoes, False, False, 0)
    VISUAL.adicionar(janela, raiz)

    def mostrar_idiomas(pai, ao_fechar) -> None:
        from .traducao import baixar_idioma, idiomas, remover_idioma

        dialogo = Gtk.Dialog(parent=pai, flags=Gtk.DialogFlags.MODAL)
        VISUAL.vestir_dialogo(dialogo, "Idiomas da tradução")
        dialogo.set_default_size(700, 440)
        caixa = dialogo.get_content_area()
        caixa.set_spacing(8)
        caixa.set_margin_top(12)
        caixa.set_margin_bottom(12)
        caixa.set_margin_start(12)
        caixa.set_margin_end(12)
        nota = Gtk.Label(label="Cada idioma fica neste computador. A rede só é usada enquanto Baixar trabalha.")
        nota.set_halign(Gtk.Align.START)
        nota.set_line_wrap(True)
        nota.set_max_width_chars(48)
        store = Gtk.ListStore(str, str, str, str)
        cursor = {"linha": 0}

        def recarregar() -> None:
            store.clear()
            for indice, item in enumerate(idiomas()):
                estado_idioma = "Pronto" if item["pronto"] else "Não baixado"
                store.append([item["codigo"], item["nome"], f"{item['bytes'] / 1_000_000:.0f} MB", estado_idioma])
                if item["codigo"] == "pt":
                    cursor["linha"] = indice

        recarregar()
        vista = Gtk.TreeView(model=store)
        for indice, titulo in enumerate(("Idioma", "Tamanho", "Estado"), start=1):
            vista.append_column(Gtk.TreeViewColumn(titulo, Gtk.CellRendererText(), text=indice))
        if len(store):
            vista.set_cursor(str(cursor["linha"]))
        rolar = Gtk.ScrolledWindow()
        rolar.set_vexpand(True)
        rolar.add(vista)
        vivo = {"ok": True}
        baixando = {"ativo": False}
        fechou = {"ok": False}

        def selecionado():
            _modelo, it = vista.get_selection().get_selected()
            if it is None:
                return None
            return store[it][0], it

        def baixar(_b) -> None:
            if baixando["ativo"]:
                return
            alvo = selecionado()
            if alvo is None:
                nota.set_text("Escolha um idioma na lista.")
                return
            codigo, it = alvo
            baixando["ativo"] = True

            def progresso(_fracao, mensagem: str) -> None:
                def aplicar(mensagem=mensagem) -> bool:
                    if vivo["ok"]:
                        store.set_value(it, 3, mensagem)
                    return False

                GLib.idle_add(aplicar)

            def fim(erro: str | None) -> bool:
                baixando["ativo"] = False
                if vivo["ok"]:
                    recarregar()
                    nota.set_text(erro or "Idioma pronto. Já pode traduzir sem rede.")
                return False

            def trabalho() -> None:
                try:
                    baixar_idioma(codigo, progresso)
                    GLib.idle_add(fim, None)
                except Exception as exc:
                    GLib.idle_add(fim, str(exc))

            threading.Thread(target=trabalho, daemon=True).start()

        def remover(_b) -> None:
            if baixando["ativo"]:
                nota.set_text("Espere o download terminar.")
                return
            alvo = selecionado()
            if alvo is None:
                return
            try:
                remover_idioma(alvo[0])
                recarregar()
                nota.set_text("Idioma removido deste computador.")
            except Exception as exc:
                nota.set_text(str(exc))

        def ao_destruir(*_a) -> None:
            vivo["ok"] = False
            if not fechou["ok"]:
                fechou["ok"] = True
                ao_fechar()

        baixar_btn = Gtk.Button(label="Baixar")
        remover_btn = Gtk.Button(label="Remover")
        fechar_btn = Gtk.Button(label="Fechar")
        baixar_btn.connect("clicked", baixar)
        remover_btn.connect("clicked", remover)
        fechar_btn.connect("clicked", lambda *_: dialogo.destroy())
        dialogo.connect("destroy", ao_destruir)
        comandos = Gtk.Box(spacing=8)
        comandos.set_halign(Gtk.Align.END)
        comandos.pack_start(baixar_btn, False, False, 0)
        comandos.pack_start(remover_btn, False, False, 0)
        comandos.pack_start(fechar_btn, False, False, 0)
        caixa.pack_start(nota, False, False, 0)
        caixa.pack_start(rolar, True, True, 0)
        caixa.pack_start(comandos, False, False, 0)
        dialogo.show_all()

    def mostrar_texto(texto: str, confianca, erro: str | None) -> bool:
        estado["lendo"] = False
        if erro:
            aviso.set_text(erro)
            return False
        aviso.set_text("Texto lido. Ele continua só neste computador.")
        dialogo = Gtk.Dialog(parent=janela, flags=Gtk.DialogFlags.MODAL)
        VISUAL.vestir_dialogo(dialogo, "Texto da captura")
        dialogo.set_default_size(920, 500)
        caixa = dialogo.get_content_area()
        caixa.set_spacing(8)
        caixa.set_margin_top(12)
        caixa.set_margin_bottom(12)
        caixa.set_margin_start(12)
        caixa.set_margin_end(12)
        nota = "Nenhum texto encontrado nesta foto." if not texto else f"Confiança média: {confianca if confianca is not None else '—'}%"
        legenda = Gtk.Label(label=nota)
        legenda.set_halign(Gtk.Align.START)
        buf = Gtk.TextBuffer()
        buf.set_text(texto)
        vista = Gtk.TextView(buffer=buf, wrap_mode=Gtk.WrapMode.WORD)
        vista.set_left_margin(8)
        vista.set_right_margin(8)
        vista.set_top_margin(8)
        rolar = Gtk.ScrolledWindow()
        rolar.set_vexpand(True)
        rolar.set_min_content_height(120)
        rolar.add(vista)
        buf_tr = Gtk.TextBuffer()
        vista_tr = Gtk.TextView(buffer=buf_tr, wrap_mode=Gtk.WrapMode.WORD)
        vista_tr.set_left_margin(8)
        vista_tr.set_right_margin(8)
        vista_tr.set_top_margin(8)
        rolar_tr = Gtk.ScrolledWindow()
        rolar_tr.set_vexpand(True)
        rolar_tr.set_min_content_height(120)
        rolar_tr.add(vista_tr)
        legenda_tr = Gtk.Label(label="Tradução")
        legenda_tr.set_halign(Gtk.Align.START)
        de = Gtk.ComboBoxText()
        para = Gtk.ComboBoxText()

        def preencher_idiomas() -> None:
            from .traducao import idiomas_instalados

            atual_de = de.get_active_id()
            atual_para = para.get_active_id()
            de.remove_all()
            para.remove_all()
            instalados = idiomas_instalados()
            for codigo, rotulo in instalados:
                de.append(codigo, rotulo)
                para.append(codigo, rotulo)
            de.set_active_id(atual_de or "en")
            if de.get_active_id() is None:
                de.set_active(0)
            preferido = atual_para or ("pt" if any(codigo == "pt" for codigo, _rotulo in instalados) else None)
            if preferido:
                para.set_active_id(preferido)
            if para.get_active_id() is None and len(instalados) > 1:
                para.set_active(1)
            elif para.get_active_id() is None:
                para.set_active(0)

        preencher_idiomas()
        traduzindo = {"ativo": False}

        def aplicar_traducao(saida: str, erro: str | None) -> bool:
            traduzindo["ativo"] = False
            if erro:
                legenda_tr.set_text(erro)
            else:
                buf_tr.set_text(saida)
                legenda_tr.set_text("Tradução pronta. O texto não saiu deste computador.")
            return False

        def pedir_traducao(_b) -> None:
            if traduzindo["ativo"]:
                return
            origem = de.get_active_id()
            destino = para.get_active_id()
            conteudo = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
            if not origem or not destino:
                legenda_tr.set_text("Baixe um idioma em Idiomas.")
                return
            if origem == destino:
                buf_tr.set_text(conteudo)
                legenda_tr.set_text("O idioma de origem e o de destino são o mesmo.")
                return
            traduzindo["ativo"] = True
            legenda_tr.set_text("Traduzindo neste computador…")

            def trabalho() -> None:
                from . import traducao

                try:
                    saida = traducao.traduzir(conteudo, origem, destino)
                    GLib.idle_add(aplicar_traducao, saida, None)
                except Exception as exc:
                    GLib.idle_add(aplicar_traducao, "", str(exc))

            threading.Thread(target=trabalho, daemon=True).start()

        def copiar_buffer(buffer, mensagem: str):
            def acao(_b) -> None:
                conteudo = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True)
                subprocess.run(["wl-copy"], input=conteudo.encode(), check=False)
                aviso.set_text(mensagem)

            return acao

        traduzir_btn = Gtk.Button(label="Traduzir")
        idiomas_btn = Gtk.Button(label="Idiomas")
        traduzir_btn.connect("clicked", pedir_traducao)
        idiomas_btn.connect("clicked", lambda *_: mostrar_idiomas(dialogo, preencher_idiomas))
        linha = Gtk.Box(spacing=8)
        linha.pack_start(Gtk.Label(label="De"), False, False, 0)
        linha.pack_start(de, False, False, 0)
        linha.pack_start(Gtk.Label(label="Para"), False, False, 0)
        linha.pack_start(para, False, False, 0)
        linha.pack_start(traduzir_btn, False, False, 0)
        linha.pack_start(idiomas_btn, False, False, 0)
        copiar = Gtk.Button(label="Copiar texto")
        copiar_tr = Gtk.Button(label="Copiar tradução")
        fechar = Gtk.Button(label="Fechar")
        copiar.connect("clicked", copiar_buffer(buf, "Texto copiado."))
        copiar_tr.connect("clicked", copiar_buffer(buf_tr, "Tradução copiada."))
        fechar.connect("clicked", lambda *_: dialogo.destroy())
        botoes = Gtk.Box(spacing=8)
        botoes.set_halign(Gtk.Align.END)
        botoes.pack_start(copiar, False, False, 0)
        botoes.pack_start(copiar_tr, False, False, 0)
        botoes.pack_start(fechar, False, False, 0)
        # paisagem: o texto lido à esquerda, a tradução à direita
        lados = Gtk.Box(spacing=12, homogeneous=True)
        for legenda_lado, texto_lado in ((legenda, rolar), (legenda_tr, rolar_tr)):
            coluna = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            legenda_lado.set_ellipsize(3)
            coluna.pack_start(legenda_lado, False, False, 0)
            coluna.pack_start(texto_lado, True, True, 0)
            lados.pack_start(coluna, True, True, 0)
        linha.set_halign(Gtk.Align.END)
        caixa.pack_start(lados, True, True, 0)
        caixa.pack_start(linha, False, False, 0)
        caixa.pack_start(botoes, False, False, 0)
        dialogo.show_all()
        return False

    def ler_texto(_b=None, foto=None) -> None:
        if estado.get("lendo"):
            return
        estado["lendo"] = True
        aviso.set_text("Lendo o texto. A primeira vez demora um pouco.")
        if foto is None:
            foto = estado["base"].copy()

        def trabalho() -> None:
            from . import ocr

            try:
                texto, confianca = ocr.ler_imagem(foto)
                GLib.idle_add(mostrar_texto, texto, confianca, None)
            except Exception as exc:
                GLib.idle_add(mostrar_texto, "", None, str(exc))

        threading.Thread(target=trabalho, daemon=True).start()

    ler_btn.connect("clicked", ler_texto)

    def tecla(_w, ev) -> bool:
        from .atalhos import comando_interno

        ed = estado.get("editando")
        if ed is not None:
            k = ev.keyval
            if k == Gdk.KEY_Escape:
                estado["editando"] = None
            elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                if ev.state & Gdk.ModifierType.SHIFT_MASK:
                    ed["texto"] += "\n"
                else:
                    encerrar_texto()
            elif k == Gdk.KEY_BackSpace:
                ed["texto"] = ed["texto"][:-1]
            elif not ev.state & Gdk.ModifierType.CONTROL_MASK:
                codigo = Gdk.keyval_to_unicode(k)
                if codigo >= 32:
                    ed["texto"] += D.limpar_texto(chr(codigo))
            elif k in (Gdk.KEY_v, Gdk.KEY_V):
                colado = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
                if colado:
                    ed["texto"] += D.limpar_texto(colado)
            area.queue_draw()
            return True
        if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (Gdk.KEY_y, Gdk.KEY_Y) or \
                (ev.state & Gdk.ModifierType.CONTROL_MASK and ev.state & Gdk.ModifierType.SHIFT_MASK
                 and ev.keyval in (Gdk.KEY_z, Gdk.KEY_Z)):
            refazer()
            return True

        if ev.state & Gdk.ModifierType.CONTROL_MASK and not ev.state & Gdk.ModifierType.SHIFT_MASK and ev.keyval in (116, 84):
            ler_texto()
            return True
        if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (122, 90):
            desfazer()
            return True
        acao = comando_interno(ev.keyval, int(ev.state))
        if acao == "nova":
            fechar_acao("nova")(None)
            return True
        if acao == "salvar_como":
            salvar_como()
            return True
        if acao == "salvar":
            fechar_acao("salvar")(None)
            return True
        if acao == "copiar":
            fechar_acao("copiar")(None)
            return True
        if acao == "anotar":
            alternar_ferramentas()
            return True
        if acao == "imprimir":
            imprimir()
            return True
        if acao == "ajustes":
            abrir_ajustes()
            return True
        if acao == "sair" or ev.keyval == 65307:
            fechar_acao("cancel")(None)
            return True
        return False

    janela.connect("delete-event", lambda *_: fechar_acao("cancel")(None) or True)

    def ouvir(widget) -> None:
        widget.connect("key-press-event", tecla)
        if hasattr(widget, "get_children"):
            for filho in widget.get_children():
                ouvir(filho)

    ouvir(janela)
    mostrar_opcoes()
    redesenhar()
    if acao_inicial == "salvar_como":
        GLib.idle_add(salvar_como)
    janela.show_all()
    mostrar_opcoes()
    janela.present()
    GLib.idle_add(janela.maximize)
    try:
        Gtk.main()
    finally:
        from . import ocr, traducao

        ocr.encerrar()
        traducao.encerrar()
    print(estado["acao"])
    return 0 if estado["acao"] != "cancel" else 2


def main() -> int:
    if len(sys.argv) < 2:
        return 1
    acao = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in _INICIAIS else "salvar"
    return mostrar(Path(sys.argv[1]), acao)


if __name__ == "__main__":
    sys.exit(main())
