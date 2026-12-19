"""Edição do Gurim Fotos: cortar (livre ou em proporção), girar, espelhar, redimensionar, brilho/contraste/
saturação e olhos vermelhos. As operações guardam posições em fração da imagem (0..1), então a mesma lista vale
para a prévia reduzida (rápida) e para a foto inteira na hora de salvar. Salvar troca o arquivo e manda a versão
anterior para a lixeira; os dados da câmera (EXIF) são copiados pelo exiftool."""
import os
import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk  # noqa: E402
from PIL import Image, ImageEnhance  # noqa: E402

import gurim_fotos_nucleo as N  # noqa: E402

PROPORCOES = [("Livre", None), ("Original", "orig"), ("Quadrada 1:1", 1.0), ("4:3", 4 / 3), ("3:2", 3 / 2),
              ("16:9", 16 / 9), ("3:4 (em pé)", 3 / 4), ("2:3 (em pé)", 2 / 3), ("9:16 (em pé)", 9 / 16)]
FORMATOS = {".jpg": "JPEG", ".jpeg": "JPEG", ".jpe": "JPEG", ".jfif": "JPEG", ".png": "PNG", ".webp": "WEBP"}
PREVIA = 1600          # lado maior da prévia
AJUSTES_ZERO = {"brilho": 0, "contraste": 0, "saturacao": 0}


# ====================================================================== operações (sem GTK)
def de_pixbuf(pb):
    modo = "RGBA" if pb.get_has_alpha() else "RGB"
    w, h, rs = pb.get_width(), pb.get_height(), pb.get_rowstride()
    dados = pb.read_pixel_bytes().get_data()
    falta = rs * h - len(dados)   # a última linha do pixbuf não tem o enchimento
    if falta > 0:
        dados = dados + bytes(falta)
    return Image.frombytes(modo, (w, h), dados, "raw", modo, rs)


def para_pixbuf(img):
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if img.mode in ("LA", "PA", "P") else "RGB")
    alfa = img.mode == "RGBA"
    w, h = img.size
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(img.tobytes()), GdkPixbuf.Colorspace.RGB, alfa, 8, w, h,
                                           w * (4 if alfa else 3))


def reduzir(img, lado=PREVIA):
    w, h = img.size
    f = lado / max(w, h)
    return img.resize((max(1, round(w * f)), max(1, round(h * f))), Image.BILINEAR) if f < 1 else img


def _caixa(frac, w, h):
    x0, y0, x1, y1 = frac
    return (max(0, min(w - 1, round(x0 * w))), max(0, min(h - 1, round(y0 * h))),
            max(1, min(w, round(x1 * w))), max(1, min(h, round(y1 * h))))


def olhos_vermelhos(img, frac):
    """Dentro da caixa, pixel bem mais vermelho que verde/azul vira escuro (pupila)."""
    img = img.copy()
    px = img.load()
    w, h = img.size
    x0, y0, x1, y1 = _caixa(frac, w, h)
    for y in range(y0, y1):
        for x in range(x0, x1):
            p = px[x, y]
            r, g, b = p[0], p[1], p[2]
            m = (g + b) / 2
            if r > 60 and r > m * 1.6:
                px[x, y] = (int(m * 0.85), g, b) + tuple(p[3:])
    return img


def aplicar_op(img, op):
    tipo, v = op
    if tipo == "cortar":
        x0, y0, x1, y1 = _caixa(v, *img.size)
        return img.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1)))
    if tipo == "girar":   # quartos de volta no sentido horário
        return img.transpose([None, Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180,
                              Image.Transpose.ROTATE_90][v % 4]) if v % 4 else img
    if tipo == "espelhar":
        return img.transpose(Image.Transpose.FLIP_LEFT_RIGHT if v == "h" else Image.Transpose.FLIP_TOP_BOTTOM)
    if tipo == "redimensionar":
        rx, ry = v
        w, h = img.size
        return img.resize((max(1, round(w * rx)), max(1, round(h * ry))), Image.LANCZOS)
    if tipo == "olhos":
        return olhos_vermelhos(img, v)
    raise ValueError(tipo)


def ajustar(img, ajustes):
    if not ajustes or all(v == 0 for v in ajustes.values()):
        return img
    alfa = img.getchannel("A") if img.mode == "RGBA" else None
    rgb = img.convert("RGB")
    if ajustes.get("brilho"):
        rgb = ImageEnhance.Brightness(rgb).enhance(1 + ajustes["brilho"] / 150)
    if ajustes.get("contraste"):
        rgb = ImageEnhance.Contrast(rgb).enhance(1 + ajustes["contraste"] / 120)
    if ajustes.get("saturacao"):
        rgb = ImageEnhance.Color(rgb).enhance(1 + ajustes["saturacao"] / 100)
    if alfa is not None:
        rgb.putalpha(alfa)
    return rgb


def aplicar(img, ops, ajustes=None):
    for op in ops:
        img = aplicar_op(img, op)
    return ajustar(img, ajustes)


def dims_depois(w, h, ops):
    for tipo, v in ops:
        if tipo == "cortar":
            x0, y0, x1, y1 = _caixa(v, w, h)
            w, h = max(1, x1 - x0), max(1, y1 - y0)
        elif tipo == "girar" and v % 2:
            w, h = h, w
        elif tipo == "redimensionar":
            w, h = max(1, round(w * v[0])), max(1, round(h * v[1]))
    return w, h


def formato_de(caminho):
    return FORMATOS.get(os.path.splitext(caminho)[1].lower())


def gravar(img, destino, qualidade=92, exif_de=None):
    """Grava em JPEG/PNG/WebP (pela extensão) num temporário ao lado, copia os dados da câmera do original e só
    então troca. Se já existia um arquivo no destino, ele vai para a lixeira. Devolve o aviso para o usuário."""
    formato = formato_de(destino)
    if not formato:
        raise OSError(0, "Formato não suportado para salvar: use .jpg, .png ou .webp")
    pasta, nome = os.path.split(destino)
    ext = os.path.splitext(nome)[1]
    tmp = os.path.join(pasta, f".gurim-tmp-{os.getpid()}{ext}")
    im = img
    try:
        if formato == "JPEG":
            if im.mode in ("RGBA", "LA", "P"):
                fundo = Image.new("RGB", im.size, (255, 255, 255))
                im = im.convert("RGBA")
                fundo.paste(im, mask=im.getchannel("A"))
                im = fundo
            im.convert("RGB").save(tmp, "JPEG", quality=int(qualidade), optimize=True, progressive=True,
                                   subsampling=0 if qualidade >= 90 else 2)
        elif formato == "WEBP":
            im.save(tmp, "WEBP", quality=int(qualidade), method=4)
        else:
            im.save(tmp, "PNG", optimize=True)
        if exif_de and os.path.exists(exif_de) and shutil.which("exiftool"):
            subprocess.run(["exiftool", "-q", "-q", "-overwrite_original", "-TagsFromFile", exif_de, "-all:all",
                            "-ThumbnailImage=", "-Orientation=1", "-n", tmp],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        aviso = "Foto salva."
        if os.path.exists(destino):
            try:
                N.para_lixeira(destino)
                aviso = "Foto salva. A versão anterior está na lixeira."
            except GLib.Error:   # disco sem lixeira: guarda a anterior ao lado
                base, e = os.path.splitext(destino)
                reserva = f"{base} (antes de editar){e}"
                k = 2
                while os.path.exists(reserva):
                    reserva = f"{base} (antes de editar {k}){e}"
                    k += 1
                os.rename(destino, reserva)
                aviso = f"Foto salva. A anterior ficou como “{os.path.basename(reserva)}”."
        os.replace(tmp, destino)
        return aviso
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ====================================================================== ferramentas na tela
class _Retangulo:
    """Base: retângulo em fração da imagem, desenhado sobre a foto. T = (x0, y0, escala, largura, altura)."""
    ALCA = 14

    def __init__(self, editor):
        self.ed = editor
        self.r = None
        self.arr = None

    @staticmethod
    def frac(px, py, T):
        x0, y0, s, w, h = T
        return (max(0.0, min(1.0, (px - x0) / (w * s))), max(0.0, min(1.0, (py - y0) / (h * s))))

    def na_tela(self, T):
        x0, y0, s, w, h = T
        r = self.r
        return x0 + r[0] * w * s, y0 + r[1] * h * s, x0 + r[2] * w * s, y0 + r[3] * h * s


class Corte(_Retangulo):
    def __init__(self, editor, proporcao):
        super().__init__(editor)
        self.definir_proporcao(proporcao)

    def definir_proporcao(self, p):
        W, H = self.ed.dims()
        self.R = (W / H) if p == "orig" else p
        self.r = self._maior()
        self.ed.j.tela.queue_draw()

    def _maior(self):
        if not self.R:
            return [0.0, 0.0, 1.0, 1.0]
        W, H = self.ed.dims()
        if W / H > self.R:
            f = self.R * H / W
            return [(1 - f) / 2, 0.0, (1 + f) / 2, 1.0]
        f = W / (self.R * H)
        return [0.0, (1 - f) / 2, 1.0, (1 + f) / 2]

    def apertar(self, px, py, T):
        sx0, sy0, sx1, sy1 = self.na_tela(T)
        r = self.r
        for cx, cy, ax, ay in ((sx0, sy0, r[2], r[3]), (sx1, sy0, r[0], r[3]),
                               (sx0, sy1, r[2], r[1]), (sx1, sy1, r[0], r[1])):
            if abs(px - cx) <= self.ALCA and abs(py - cy) <= self.ALCA:
                self.arr = ("canto", ax, ay)
                return
        fx, fy = self.frac(px, py, T)
        if sx0 < px < sx1 and sy0 < py < sy1:
            self.arr = ("mover", fx, fy, list(r))
        else:
            self._antes = list(r)
            self.arr = ("canto", fx, fy)

    def mover(self, px, py, T):
        if not self.arr:
            return
        fx, fy = self.frac(px, py, T)
        if self.arr[0] == "mover":
            _, f0x, f0y, r0 = self.arr
            w, h = r0[2] - r0[0], r0[3] - r0[1]
            nx = max(0.0, min(1 - w, r0[0] + fx - f0x))
            ny = max(0.0, min(1 - h, r0[1] + fy - f0y))
            self.r = [nx, ny, nx + w, ny + h]
        else:
            _, ax, ay = self.arr
            dx, dy = fx - ax, fy - ay
            if self.R:
                W, H = self.ed.dims()
                wpx, hpx = abs(dx) * W, abs(dy) * H
                if hpx and wpx / hpx > self.R:
                    wpx = hpx * self.R
                else:
                    hpx = wpx / self.R
                dx = (wpx / W) * (1 if dx >= 0 else -1)
                dy = (hpx / H) * (1 if dy >= 0 else -1)
            self.r = [min(ax, ax + dx), min(ay, ay + dy), max(ax, ax + dx), max(ay, ay + dy)]
        self.ed.j.tela.queue_draw()

    def soltar(self):
        if self.r[2] - self.r[0] < 0.01 or self.r[3] - self.r[1] < 0.01:
            self.r = getattr(self, "_antes", None) or self._maior()   # clique sem arrastar não some com o corte
        self.arr = None
        self.ed.j.tela.queue_draw()

    def tamanho_px(self):
        W, H = self.ed.dims()
        return round((self.r[2] - self.r[0]) * W), round((self.r[3] - self.r[1]) * H)

    def desenhar(self, cr, T):
        import cairo
        x0, y0, s, w, h = T
        sx0, sy0, sx1, sy1 = self.na_tela(T)
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(x0, y0, w * s, h * s)
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.set_source_rgba(0, 0, 0, 0.58)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.45)
        cr.set_line_width(1)
        for k in (1, 2):   # regra dos terços
            x = sx0 + (sx1 - sx0) * k / 3
            y = sy0 + (sy1 - sy0) * k / 3
            cr.move_to(x + 0.5, sy0)
            cr.line_to(x + 0.5, sy1)
            cr.move_to(sx0, y + 0.5)
            cr.line_to(sx1, y + 0.5)
        cr.stroke()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(1.5)
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.stroke()
        cr.set_line_width(4)
        L = 18
        for cx, cy, dx, dy in ((sx0, sy0, 1, 1), (sx1, sy0, -1, 1), (sx0, sy1, 1, -1), (sx1, sy1, -1, -1)):
            cr.move_to(cx + dx * L, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + dy * L)
        cr.stroke()
        tw, th = self.tamanho_px()
        texto = f"{tw} × {th}"
        cr.select_font_face("JetBrains Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11)
        ext = cr.text_extents(texto)
        bx, by = sx0 + 8, sy0 + 8
        cr.set_source_rgba(0, 0, 0, 0.6)
        cr.rectangle(bx, by, ext.width + 12, 20)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(bx + 6, by + 14)
        cr.show_text(texto)
        cr.restore()


class Olhos(_Retangulo):
    def apertar(self, px, py, T):
        fx, fy = self.frac(px, py, T)
        self.arr = (fx, fy)
        self.r = [fx, fy, fx, fy]

    def mover(self, px, py, T):
        if not self.arr:
            return
        fx, fy = self.frac(px, py, T)
        ax, ay = self.arr
        self.r = [min(ax, fx), min(ay, fy), max(ax, fx), max(ay, fy)]
        self.ed.j.tela.queue_draw()

    def soltar(self):
        if self.r and self.r[2] - self.r[0] > 0.003 and self.r[3] - self.r[1] > 0.003:
            self.ed.adicionar(("olhos", tuple(self.r)))
        self.arr, self.r = None, None
        self.ed.j.tela.queue_draw()

    def desenhar(self, cr, T):
        if not self.r:
            return
        sx0, sy0, sx1, sy1 = self.na_tela(T)
        cr.save()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(1.5)
        cr.set_dash([5, 4])
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.stroke()
        cr.restore()


# ====================================================================== painel
def _classe(w, *nomes):
    for n in nomes:
        w.get_style_context().add_class(n)
    return w


def _rot(texto, *classes, **kw):
    return _classe(Gtk.Label(label=texto, xalign=kw.pop("xalign", 0), **kw), *classes)


class Editor(Gtk.Revealer):
    """Painel da direita no modo edição. A janela chama iniciar()/sair(); a Tela chama a ferramenta ativa."""

    def __init__(self, janela):
        super().__init__(transition_type=Gtk.RevealerTransitionType.SLIDE_LEFT, transition_duration=150)
        self.j = janela
        self.ativo = False
        self.ops, self.ajustes, self.historico = [], dict(AJUSTES_ZERO), []
        self._fonte = None
        self._mexendo = False
        caixa = _classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=300), "painel")
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=16)
        rol.add(c)
        caixa.pack_start(rol, True, True, 0)
        self.add(caixa)

        topo = Gtk.Box()
        topo.pack_start(_rot("Editar foto", "titulo"), True, True, 0)
        self.l_dims = _rot("", "mono")
        topo.pack_end(self.l_dims, False, False, 0)
        c.pack_start(topo, False, False, 0)

        def secao(t):
            c.pack_start(_rot(t, "mono", margin_top=14), False, False, 0)

        # cortar
        secao("CORTAR")
        self.c_prop = Gtk.ComboBoxText()
        for nome, _v in PROPORCOES:
            self.c_prop.append_text(nome)
        self.c_prop.set_active(0)
        self.c_prop.connect("changed", self._proporcao_mudou)
        self.b_cortar = _classe(Gtk.ToggleButton(label="Escolher área"), "normal")
        self.b_cortar.connect("toggled", self._alternar_corte)
        linha = Gtk.Box(spacing=6)
        linha.pack_start(self.c_prop, True, True, 0)
        linha.pack_start(self.b_cortar, False, False, 0)
        c.pack_start(linha, False, False, 0)
        self.linha_corte = Gtk.Box(spacing=6)
        self.b_aplicar_corte = _classe(Gtk.Button(label="Cortar  ⏎"), "primario")
        self.b_aplicar_corte.connect("clicked", lambda *_: self.aplicar_corte())
        b = _classe(Gtk.Button(label="Cancelar"), "normal")
        b.connect("clicked", lambda *_: self.b_cortar.set_active(False))
        self.linha_corte.pack_end(self.b_aplicar_corte, False, False, 0)
        self.linha_corte.pack_end(b, False, False, 0)
        self.linha_corte.set_no_show_all(True)
        c.pack_start(self.linha_corte, False, False, 0)

        # girar e espelhar
        secao("GIRAR E ESPELHAR")
        linha = Gtk.Box(spacing=6)
        for icone, dica, op in (("object-rotate-left-symbolic", "Girar para a esquerda", ("girar", 3)),
                                ("object-rotate-right-symbolic", "Girar para a direita", ("girar", 1)),
                                ("object-flip-horizontal-symbolic", "Espelhar na horizontal", ("espelhar", "h")),
                                ("object-flip-vertical-symbolic", "Espelhar na vertical", ("espelhar", "v"))):
            b = _classe(Gtk.Button(image=Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.BUTTON), tooltip_text=dica),
                        "normal")
            b.connect("clicked", lambda *_a, op=op: self.adicionar(op))
            linha.pack_start(b, True, True, 0)
        c.pack_start(linha, False, False, 0)

        # tamanho
        secao("TAMANHO (PIXELS)")
        linha = Gtk.Box(spacing=6)
        self.s_larg = Gtk.SpinButton.new_with_range(1, 100000, 1)
        self.s_alt = Gtk.SpinButton.new_with_range(1, 100000, 1)
        for s in (self.s_larg, self.s_alt):
            s.set_width_chars(6)
            s.connect("value-changed", self._tamanho_mudou)
        linha.pack_start(self.s_larg, True, True, 0)
        linha.pack_start(_rot("×", "suave"), False, False, 0)
        linha.pack_start(self.s_alt, True, True, 0)
        c.pack_start(linha, False, False, 0)
        linha = Gtk.Box(spacing=6)
        self.k_prop = Gtk.CheckButton(label="Manter proporção", active=True)
        linha.pack_start(self.k_prop, True, True, 0)
        self.b_tamanho = _classe(Gtk.Button(label="Aplicar"), "normal")
        self.b_tamanho.connect("clicked", lambda *_: self.aplicar_tamanho())
        linha.pack_end(self.b_tamanho, False, False, 0)
        c.pack_start(linha, False, False, 0)

        # ajustes
        secao("LUZ E COR")
        self.escalas = {}
        for chave, nome in (("brilho", "Brilho"), ("contraste", "Contraste"), ("saturacao", "Saturação")):
            c.pack_start(_rot(nome, "rot"), False, False, 0)
            e = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -100, 100, 1)
            e.set_value(0)
            e.set_digits(0)
            e.set_value_pos(Gtk.PositionType.RIGHT)
            e.add_mark(0, Gtk.PositionType.BOTTOM, None)
            e.connect("value-changed", self._ajuste_mudou, chave)
            c.pack_start(e, False, False, 0)
            self.escalas[chave] = e
        b = _classe(Gtk.Button(label="Zerar luz e cor", halign=Gtk.Align.START), "normal")
        b.connect("clicked", lambda *_: self.zerar_ajustes())
        c.pack_start(b, False, False, 0)

        # olhos vermelhos
        secao("OLHOS VERMELHOS")
        self.b_olhos = _classe(Gtk.ToggleButton(label="Marcar os olhos"), "normal")
        self.b_olhos.connect("toggled", self._alternar_olhos)
        c.pack_start(self.b_olhos, False, False, 0)
        c.pack_start(_rot("Arraste um retângulo em volta de cada olho.", "suave", wrap=True, max_width_chars=34),
                     False, False, 0)

        # qualidade
        secao("QUALIDADE AO SALVAR (JPEG E WEBP)")
        self.e_qual = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 1)
        self.e_qual.set_value(float(self.j.cfg.get("qualidade", 92)))
        self.e_qual.set_value_pos(Gtk.PositionType.RIGHT)
        self.e_qual.connect("value-changed", lambda e: self.j.cfg.__setitem__("qualidade", int(e.get_value())))
        c.pack_start(self.e_qual, False, False, 0)

        # rodapé
        rod = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        l1 = Gtk.Box(spacing=6)
        self.b_desfazer = _classe(Gtk.Button(image=Gtk.Image.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON),
                                             tooltip_text="Desfazer (Ctrl+Z)"), "normal")
        self.b_desfazer.connect("clicked", lambda *_: self.desfazer())
        b_canc = _classe(Gtk.Button(label="Cancelar"), "normal")
        b_canc.connect("clicked", lambda *_: self.j.sair_da_edicao())
        self.b_salvar_como = _classe(Gtk.Button(label="Salvar como…"), "normal")
        self.b_salvar_como.connect("clicked", lambda *_: self.salvar_como())
        l1.pack_start(self.b_desfazer, False, False, 0)
        l1.pack_start(b_canc, True, True, 0)
        l1.pack_start(self.b_salvar_como, True, True, 0)
        rod.pack_start(l1, False, False, 0)
        self.b_salvar = _classe(Gtk.Button(label="Salvar"), "primario")
        self.b_salvar.connect("clicked", lambda *_: self.salvar())
        rod.pack_start(self.b_salvar, False, False, 0)
        caixa.pack_end(rod, False, False, 0)
        caixa.pack_end(Gtk.Separator(), False, False, 0)
        caixa.show_all()
        self.conteudo = caixa

    # ---------------------------------------------------------------- ciclo
    def iniciar(self, caminho, pixbuf):
        self.caminho = caminho
        self.pb_cheio = pixbuf
        self.base = reduzir(de_pixbuf(pixbuf))
        self.W0, self.H0 = pixbuf.get_width(), pixbuf.get_height()
        self.ops, self.ajustes, self.historico = [], dict(AJUSTES_ZERO), []
        self._mexendo = True
        for e in self.escalas.values():
            e.set_value(0)
        self._mexendo = False
        self.b_cortar.set_active(False)
        self.b_olhos.set_active(False)
        self.c_prop.set_active(0)
        self.b_salvar.set_tooltip_text(None if formato_de(caminho) else
                                       "Este formato não é gravado: o Salvar cria uma cópia em .jpg ao lado")
        self.ativo = True
        self.set_reveal_child(True)
        self._renderizar()

    def sair(self):
        self.ativo = False
        self.j.tela.ferramenta = None
        self.set_reveal_child(False)

    def mudou(self):
        return bool(self.ops) or any(self.ajustes.values())

    def dims(self):
        return dims_depois(self.W0, self.H0, self.ops)

    # ---------------------------------------------------------------- operações
    def _guardar(self):
        self.historico.append((list(self.ops), dict(self.ajustes)))
        del self.historico[:-50]

    def adicionar(self, op):
        self._guardar()
        self.ops.append(op)
        if op[0] in ("girar", "cortar", "redimensionar") and self.b_cortar.get_active():
            self.b_cortar.set_active(False)
        self._renderizar()

    def desfazer(self):
        if not self.historico:
            return
        self.ops, self.ajustes = self.historico.pop()
        self._mexendo = True
        for k, e in self.escalas.items():
            e.set_value(self.ajustes.get(k, 0))
        self._mexendo = False
        self._renderizar()

    def zerar_ajustes(self):
        if not any(self.ajustes.values()):
            return
        self._guardar()
        self.ajustes = dict(AJUSTES_ZERO)
        self._mexendo = True
        for e in self.escalas.values():
            e.set_value(0)
        self._mexendo = False
        self._renderizar()

    def _ajuste_mudou(self, e, chave):
        if self._mexendo:
            return
        if not getattr(self, "_ajuste_aberto", None):   # um arrasto inteiro = um passo no desfazer
            self._guardar()
        else:
            GLib.source_remove(self._ajuste_aberto)
        self._ajuste_aberto = GLib.timeout_add(700, self._fechar_ajuste)
        self.ajustes[chave] = int(e.get_value())
        self._agendar()

    def _fechar_ajuste(self):
        self._ajuste_aberto = None
        return False

    def _proporcao_mudou(self, *_):
        if isinstance(self.j.tela.ferramenta, Corte):
            self.j.tela.ferramenta.definir_proporcao(PROPORCOES[self.c_prop.get_active()][1])

    def _alternar_corte(self, b):
        if b.get_active():
            self.b_olhos.set_active(False)
            self.j.tela.ferramenta = Corte(self, PROPORCOES[max(0, self.c_prop.get_active())][1])
            self.linha_corte.show_all()
        else:
            if isinstance(self.j.tela.ferramenta, Corte):
                self.j.tela.ferramenta = None
            self.linha_corte.hide()
        self.j.tela.queue_draw()

    def _alternar_olhos(self, b):
        if b.get_active():
            self.b_cortar.set_active(False)
            self.j.tela.ferramenta = Olhos(self)
        elif isinstance(self.j.tela.ferramenta, Olhos):
            self.j.tela.ferramenta = None
        self.j.tela.queue_draw()

    def aplicar_corte(self):
        f = self.j.tela.ferramenta
        if not isinstance(f, Corte):
            return
        if f.r != [0.0, 0.0, 1.0, 1.0]:
            self.adicionar(("cortar", tuple(f.r)))
        self.b_cortar.set_active(False)

    def _tamanho_mudou(self, s):
        if self._mexendo or not self.k_prop.get_active():
            return
        W, H = self.dims()
        self._mexendo = True
        if s is self.s_larg:
            self.s_alt.set_value(max(1, round(s.get_value() * H / W)))
        else:
            self.s_larg.set_value(max(1, round(s.get_value() * W / H)))
        self._mexendo = False

    def aplicar_tamanho(self):
        W, H = self.dims()
        nw, nh = int(self.s_larg.get_value()), int(self.s_alt.get_value())
        if (nw, nh) != (W, H):
            self.adicionar(("redimensionar", (nw / W, nh / H)))

    def esc(self):
        """Esc: primeiro solta a ferramenta; sem ferramenta, devolve False (a janela pergunta se sai)."""
        if self.b_cortar.get_active():
            self.b_cortar.set_active(False)
            return True
        if self.b_olhos.get_active():
            self.b_olhos.set_active(False)
            return True
        return False

    # ---------------------------------------------------------------- prévia
    def _agendar(self):
        if self._fonte:
            GLib.source_remove(self._fonte)
        self._fonte = GLib.timeout_add(45, self._renderizar)

    def _renderizar(self):
        self._fonte = None
        img = aplicar(self.base, self.ops, self.ajustes)
        self.j.tela.mostrar_edicao(para_pixbuf(img))
        W, H = self.dims()
        self.l_dims.set_text(f"{W} × {H}")
        self._mexendo = True
        self.s_larg.set_range(1, W * 4)
        self.s_alt.set_range(1, H * 4)
        self.s_larg.set_value(W)
        self.s_alt.set_value(H)
        self._mexendo = False
        self.b_desfazer.set_sensitive(bool(self.historico))
        self.b_salvar.set_sensitive(self.mudou())
        if isinstance(self.j.tela.ferramenta, Corte):   # imagem mudou de forma: refaz o retângulo
            self.j.tela.ferramenta.definir_proporcao(PROPORCOES[max(0, self.c_prop.get_active())][1])
        return False

    # ---------------------------------------------------------------- salvar
    def salvar(self):
        if not formato_de(self.caminho):   # HEIC, AVIF, GIF…: grava uma cópia JPEG ao lado
            base = os.path.splitext(self.caminho)[0]
            destino = base + " (editada).jpg"
            k = 2
            while os.path.exists(destino):
                destino = f"{base} (editada {k}).jpg"
                k += 1
            self._gravar(destino)
        else:
            self._gravar(self.caminho)

    def salvar_como(self):
        d = Gtk.FileChooserNative.new("Salvar como", self.j, Gtk.FileChooserAction.SAVE, "Salvar", "Cancelar")
        d.set_do_overwrite_confirmation(True)
        d.set_current_folder(os.path.dirname(self.caminho))
        base, ext = os.path.splitext(os.path.basename(self.caminho))
        d.set_current_name(base + " (editada)" + (ext if formato_de(self.caminho) else ".jpg"))
        for nome, padroes in (("JPEG", ("*.jpg", "*.jpeg")), ("PNG", ("*.png",)), ("WebP", ("*.webp",))):
            f = Gtk.FileFilter()
            f.set_name(nome)
            for p in padroes:
                f.add_pattern(p)
            d.add_filter(f)
        r = d.run()
        destino = d.get_filename()
        d.destroy()
        if r != Gtk.ResponseType.ACCEPT or not destino:
            return
        if not formato_de(destino):
            destino += ".jpg"
        self._gravar(destino)

    def _gravar(self, destino, pronto=None):
        """Aplica tudo na foto inteira numa thread. pronto(destino, aviso, erro) é chamado na thread do GTK."""
        self.conteudo.set_sensitive(False)
        self.j.avisar("Salvando…", tempo=0)
        ops, ajustes, qual = list(self.ops), dict(self.ajustes), int(self.e_qual.get_value())
        original = self.caminho

        def tarefa():
            erro = aviso = None
            try:
                img = aplicar(de_pixbuf(self.pb_cheio), ops, ajustes)
                aviso = gravar(img, destino, qual, exif_de=original)
            except (OSError, ValueError, GLib.Error) as e:
                erro = getattr(e, "strerror", None) or getattr(e, "message", None) or str(e)
            GLib.idle_add(lambda: (self._gravou(destino, aviso, erro, pronto), False)[1])
        threading.Thread(target=tarefa, daemon=True).start()

    def _gravou(self, destino, aviso, erro, pronto):
        self.conteudo.set_sensitive(True)
        if pronto:
            pronto(destino, aviso, erro)
        if erro:
            self.j.avisar(f"Não deu para salvar: {erro}")
            return
        self.j.depois_de_salvar(destino, aviso)
