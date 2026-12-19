"""Gurim Calculadora: gráfico de y = f(x) em cairo.

Arrastar move, a roda do mouse aproxima (em volta do ponteiro), duplo clique volta ao centro.
Só desenha quando o GTK pede (sem timer); o ponteiro só pede um redesenho ao mexer em cima.
"""
import math

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gtk, Pango, PangoCairo  # noqa: E402

import gurim_calculadora_avaliador as A  # noqa: E402

CORES_ESCURO = ["#F6B800", "#6fb2ff", "#ff8a7a"]
CORES_CLARO = ["#1F3F8F", "#c2410c", "#1d7a4f"]


def passo_bonito(bruto):
    """1, 2 ou 5 × 10^k mais perto do passo pedido."""
    if bruto <= 0 or not math.isfinite(bruto):
        return 1.0
    exp = math.floor(math.log10(bruto))
    f = bruto / 10 ** exp
    m = 1 if f < 1.5 else 2 if f < 3.5 else 5 if f < 7.5 else 10
    return m * 10 ** exp


def rotulo_numero(v, passo):
    if abs(v) < passo * 1e-6:
        return "0"
    casas = max(0, -int(math.floor(math.log10(passo)))) if passo < 1 else 0
    if abs(v) >= 1e6 or abs(v) < 1e-4:
        return f"{v:.2g}".replace(".", ",").replace("-", "−")
    return f"{v:.{casas}f}".replace(".", ",").replace("-", "−")


class Grafico(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.av = A.Avaliador(modo="float", angulo="rad")
        self.funcoes = [None, None, None]        # árvores já analisadas
        self.cx, self.cy, self.escala = 0.0, 0.0, 50.0    # centro (unidades) e pixels por unidade
        self.ponteiro = None
        self._arrasto = None
        self.escuro = True
        self.set_size_request(320, 260)
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK |
                        Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.desenhar)
        self.connect("button-press-event", self._apertou)
        self.connect("button-release-event", self._soltou)
        self.connect("motion-notify-event", self._moveu)
        self.connect("scroll-event", self._rolou)
        self.connect("leave-notify-event", self._saiu)

    # -- funções
    def definir(self, indice, texto):
        """Analisa f(x); devolve '' ou a mensagem de erro."""
        texto = (texto or "").strip()
        if texto.lower().startswith("y=") or texto.lower().startswith("y ="):
            texto = texto.split("=", 1)[1]
        if not texto:
            self.funcoes[indice] = None
            self.queue_draw()
            return ""
        try:
            arv = self.av.analisar(texto)
            self.funcoes[indice] = arv
            self.queue_draw()
            return ""
        except A.ErroCalculo as e:
            self.funcoes[indice] = None
            self.queue_draw()
            return str(e)

    def valor(self, indice, x):
        arv = self.funcoes[indice]
        if arv is None:
            return math.nan
        return self.av.avaliar(arv, x=x)

    # -- vista
    def zoom(self, fator, px=None, py=None):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        if px is None:
            px, py = w / 2, h / 2
        ux, uy = self.para_unidades(px, py)
        self.escala = min(max(self.escala * fator, 1e-4), 1e7)
        # mantém o ponto sob o ponteiro no mesmo lugar
        self.cx = ux - (px - w / 2) / self.escala
        self.cy = uy + (py - h / 2) / self.escala
        self.queue_draw()

    def centralizar(self):
        self.cx, self.cy, self.escala = 0.0, 0.0, 50.0
        self.queue_draw()

    def para_pixels(self, x, y):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        return w / 2 + (x - self.cx) * self.escala, h / 2 - (y - self.cy) * self.escala

    def para_unidades(self, px, py):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        return self.cx + (px - w / 2) / self.escala, self.cy - (py - h / 2) / self.escala

    # -- eventos
    def _apertou(self, _w, ev):
        self.grab_focus()
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.centralizar()
            return True
        if ev.button == 1:
            self._arrasto = (ev.x, ev.y, self.cx, self.cy)
        return True

    def _soltou(self, *_):
        self._arrasto = None
        return True

    def _moveu(self, _w, ev):
        if self._arrasto:
            x0, y0, cx, cy = self._arrasto
            self.cx = cx - (ev.x - x0) / self.escala
            self.cy = cy + (ev.y - y0) / self.escala
        self.ponteiro = (ev.x, ev.y)
        self.queue_draw()
        return True

    def _saiu(self, *_):
        self.ponteiro = None
        self.queue_draw()

    def _rolou(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.UP:
            f = 1.2
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            f = 1 / 1.2
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            _ok, _dx, dy = ev.get_scroll_deltas()
            f = 1.2 ** (-dy) if dy else 1
        else:
            return False
        self.zoom(f, ev.x, ev.y)
        return True

    # -- desenho
    def _cor(self, nome, padrao):
        ok, c = self.get_style_context().lookup_color(nome)
        return (c.red, c.green, c.blue, c.alpha) if ok else padrao

    def _texto(self, cr, txt, x, y, cor, alinhar="esq", fundo=None):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription.from_string("JetBrains Mono 8"))
        lay.set_text(txt, -1)
        tw, th = lay.get_pixel_size()
        if alinhar == "dir":
            x -= tw
        elif alinhar == "meio":
            x -= tw / 2
        if fundo:
            cr.set_source_rgba(*fundo)
            cr.rectangle(x - 4, y - 2, tw + 8, th + 4)
            cr.fill()
        cr.set_source_rgba(*cor)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, lay)
        return tw, th

    def desenhar(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        texto = self._cor("m_texto", (0.9, 0.92, 0.96, 1))
        fraco = texto[:3] + (0.55,)
        linha = texto[:3] + (0.07,)
        eixo = texto[:3] + (0.45,)
        fundo_rotulo = self._cor("m_opaco", (0.04, 0.08, 0.19, 1))[:3] + (0.85,)
        cores = CORES_ESCURO if self.escuro else CORES_CLARO
        destaque = self._cor("m_destaque", None)
        cr.set_line_width(1)

        x0, y1 = self.para_unidades(0, 0)
        x1, y0 = self.para_unidades(w, h)
        passo = passo_bonito(80 / self.escala)
        # grade
        cr.set_source_rgba(*linha)
        k = math.ceil(x0 / passo)
        while k * passo <= x1:
            px = round(self.para_pixels(k * passo, 0)[0]) + 0.5
            cr.move_to(px, 0)
            cr.line_to(px, h)
            k += 1
        k = math.ceil(y0 / passo)
        while k * passo <= y1:
            py = round(self.para_pixels(0, k * passo)[1]) + 0.5
            cr.move_to(0, py)
            cr.line_to(w, py)
            k += 1
        cr.stroke()
        # eixos
        ox, oy = self.para_pixels(0, 0)
        cr.set_source_rgba(*eixo)
        ex = min(max(round(ox) + 0.5, 0.5), w - 0.5)
        ey = min(max(round(oy) + 0.5, 0.5), h - 0.5)
        cr.move_to(ex, 0)
        cr.line_to(ex, h)
        cr.move_to(0, ey)
        cr.line_to(w, ey)
        cr.stroke()
        # números dos eixos
        k = math.ceil(x0 / passo)
        ly = min(max(ey + 4, 2), h - 16)
        while k * passo <= x1:
            if k:
                px = self.para_pixels(k * passo, 0)[0]
                self._texto(cr, rotulo_numero(k * passo, passo), px, ly, fraco, "meio")
            k += 1
        k = math.ceil(y0 / passo)
        lx = min(max(ex - 5, 40), w - 4)
        while k * passo <= y1:
            if k:
                py = self.para_pixels(0, k * passo)[1]
                self._texto(cr, rotulo_numero(k * passo, passo), lx, py - 7, fraco, "dir")
            k += 1
        # curvas: uma amostra por pixel; quebra o traço em descontinuidades (tan, 1/x)
        cr.set_line_width(2)
        cr.set_line_join(1)
        for i, arv in enumerate(self.funcoes):
            if arv is None:
                continue
            cor = destaque if (i == 0 and destaque) else _rgba(cores[i])
            cr.set_source_rgba(*cor)
            anterior = None
            for px in range(0, w + 1):
                x = x0 + px / self.escala
                y = self.av.avaliar(arv, x=x)
                if not isinstance(y, float) and not isinstance(y, int):
                    y = math.nan
                if not math.isfinite(y):
                    anterior = None
                    continue
                py = h / 2 - (y - self.cy) * self.escala
                if anterior is not None and abs(py - anterior) > h * 2:
                    anterior = None
                py = min(max(py, -h * 4), h * 5)
                if anterior is None:
                    cr.move_to(px, py)
                else:
                    cr.line_to(px, py)
                anterior = py
            cr.stroke()
        # leitura do ponteiro: x e o valor de cada função
        if self.ponteiro and not self._arrasto:
            px, py = self.ponteiro
            ux, uy = self.para_unidades(px, py)
            cr.set_source_rgba(*eixo[:3], 0.25)
            cr.set_line_width(1)
            cr.move_to(round(px) + 0.5, 0)
            cr.line_to(round(px) + 0.5, h)
            cr.stroke()
            linhas = [(f"x = {_curto(ux)}", fraco)]
            for i, arv in enumerate(self.funcoes):
                if arv is None:
                    continue
                y = self.av.avaliar(arv, x=ux)
                cor = destaque if (i == 0 and destaque) else _rgba(cores[i])
                if isinstance(y, (int, float)) and math.isfinite(y):
                    qy = self.para_pixels(ux, y)[1]
                    cr.set_source_rgba(*cor)
                    cr.arc(px, qy, 4, 0, 2 * math.pi)
                    cr.fill()
                    linhas.append((f"f{i + 1} = {_curto(y)}", cor))
            ty = 10
            for txt, cor in linhas:
                _tw, th = self._texto(cr, txt, w - 12, ty, cor, "dir", fundo_rotulo)
                ty += th + 6
        return False


def _curto(v):
    if abs(v) >= 1e6 or (abs(v) < 1e-4 and v):
        return f"{v:.4g}".replace(".", ",").replace("-", "−")
    return f"{v:.4f}".rstrip("0").rstrip(".").replace(".", ",").replace("-", "−") or "0"


def _rgba(hexa):
    c = Gdk.RGBA()
    c.parse(hexa)
    return (c.red, c.green, c.blue, 1.0)
