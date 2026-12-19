"""Gurim Monitor: gráficos de histórico desenhados em cairo (vidro fino: linha de 1,5 px, área com
degradê suave, grade discreta) e as barrinhas dos núcleos. Cores do tema pelo gurim_motor."""
from collections import deque

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Pango, PangoCairo  # noqa: E402

import gurim_motor as M  # noqa: E402

PONTOS = 60          # 60 leituras × 2 s = 2 minutos


def rgb(hexa):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4))


def cores():
    """Série 1 (destaque), série 2, série 3, grade, texto fraco — conforme o tema."""
    if M.escuro():
        return {"s": [rgb("#F6B800"), rgb("#7FB2FF"), rgb("#7fe7b8")], "grade": (1, 1, 1, 0.07),
                "texto": (0.91, 0.93, 0.96, 0.5), "fundo": (1, 1, 1, 0.03)}
    return {"s": [rgb("#1F3F8F"), rgb("#d99f00"), rgb("#1d7a4f")], "grade": (0.05, 0.1, 0.26, 0.09),
            "texto": (0.05, 0.1, 0.26, 0.5), "fundo": (1, 1, 1, 0.35)}


class Historico(Gtk.DrawingArea):
    """Linhas de histórico. maximo=None: escala automática (taxas); senão fixa (porcentagens)."""

    def __init__(self, series=1, maximo=100.0, altura=90, formato=None, area=True):
        super().__init__()
        self.dados = [deque(maxlen=PONTOS) for _ in range(series)]
        self.maximo = maximo
        self.formato = formato or (lambda v: f"{v:.0f}%")
        self.area = area
        self.set_size_request(120, altura)
        self.connect("draw", self._desenhar)

    def adicionar(self, *valores):
        for d, v in zip(self.dados, valores):
            d.append(float(v or 0))
        if self.get_mapped():
            self.queue_draw()

    def _escala(self):
        if self.maximo:
            return self.maximo
        m = max((max(d) for d in self.dados if d), default=1.0)
        # arredonda para cima num número "bonito"
        passo = 1.0
        while passo * 10 < m:
            passo *= 10
        for k in (1, 2, 5, 10):
            if passo * k >= m:
                return max(1.0, passo * k)
        return max(1.0, m)

    def _desenhar(self, _w, cr):
        a = self.get_allocation()
        w, h = a.width, a.height
        c = cores()
        cr.set_source_rgba(*c["fundo"])
        cr.rectangle(0, 0, w, h)
        cr.fill()
        cr.set_line_width(1)
        cr.set_source_rgba(*c["grade"])
        for i in range(1, 4):
            y = int(h * i / 4) + 0.5
            cr.move_to(0, y)
            cr.line_to(w, y)
        cr.stroke()
        escala = self._escala()
        passo = w / (PONTOS - 1)
        for idx in reversed(range(len(self.dados))):
            d = self.dados[idx]
            r, g, b = c["s"][idx % 3]
            if len(d) < 2:
                continue
            # a leitura mais nova fica na direita; o histórico cresce para a esquerda
            n = len(d)
            pts = [(w - (n - 1 - i) * passo, h - 2 - (h - 4) * min(1.0, v / escala)) for i, v in enumerate(d)]
            if self.area and idx == 0:
                cr.move_to(pts[0][0], h)
                for x, y in pts:
                    cr.line_to(x, y)
                cr.line_to(w, h)
                cr.close_path()
                grad = cairo.LinearGradient(0, 0, 0, h)
                grad.add_color_stop_rgba(0, r, g, b, 0.30)
                grad.add_color_stop_rgba(1, r, g, b, 0.02)
                cr.set_source(grad)
                cr.fill()
            cr.set_line_width(1.6)
            cr.set_source_rgb(r, g, b)
            for i, (x, y) in enumerate(pts):
                (cr.line_to if i else cr.move_to)(x, y)
            cr.stroke()
        # escala no canto
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("JetBrains Mono 7"))
        lay.set_text(self.formato(escala), -1)
        cr.set_source_rgba(*c["texto"])
        cr.move_to(4, 2)
        PangoCairo.show_layout(cr, lay)
        return False


class Nucleos(Gtk.DrawingArea):
    """Uma barrinha por núcleo, com a % embaixo (grade que se ajusta à largura)."""

    def __init__(self, n):
        super().__init__()
        self.valores = [0.0] * n
        self.connect("draw", self._desenhar)
        self.set_size_request(120, self._altura(n, 400))
        self.connect("size-allocate", self._alocado)

    @staticmethod
    def _colunas(n, largura):
        return max(1, min(n, int(largura // 46)))

    def _altura(self, n, largura):
        linhas = (n + self._colunas(n, largura) - 1) // self._colunas(n, largura)
        return linhas * 58

    def _alocado(self, _w, a):
        alt = self._altura(len(self.valores), a.width)
        if self.get_size_request()[1] != alt:
            self.set_size_request(120, alt)

    def definir(self, valores):
        if len(valores) == len(self.valores):
            self.valores = list(valores)
            if self.get_mapped():
                self.queue_draw()

    def _desenhar(self, _w, cr):
        a = self.get_allocation()
        n = len(self.valores)
        cols = self._colunas(n, a.width)
        larg = a.width / cols
        c = cores()
        r, g, b = c["s"][0]
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("JetBrains Mono 7"))
        for i, v in enumerate(self.valores):
            x0 = (i % cols) * larg + 4
            y0 = (i // cols) * 58 + 2
            bw, bh = larg - 8, 38
            cr.set_source_rgba(*c["fundo"])
            cr.rectangle(x0, y0, bw, bh)
            cr.fill()
            cr.set_source_rgba(*c["grade"])
            cr.set_line_width(1)
            cr.rectangle(x0 + 0.5, y0 + 0.5, bw - 1, bh - 1)
            cr.stroke()
            hh = bh * min(1.0, v / 100)
            cr.set_source_rgba(r, g, b, 0.85)
            cr.rectangle(x0 + 1, y0 + bh - hh, bw - 2, hh)
            cr.fill()
            lay.set_text(f"{i} · {v:.0f}%", -1)
            cr.set_source_rgba(*c["texto"])
            cr.move_to(x0, y0 + bh + 3)
            PangoCairo.show_layout(cr, lay)
        return False


class Barra(Gtk.DrawingArea):
    """Barra fina de uso (discos, VRAM)."""

    def __init__(self, altura=6):
        super().__init__()
        self.valor = 0.0
        self.set_size_request(60, altura)
        self.connect("draw", self._desenhar)

    def definir(self, pct):
        self.valor = max(0.0, min(100.0, pct or 0))
        self.queue_draw()

    def _desenhar(self, _w, cr):
        a = self.get_allocation()
        c = cores()
        cr.set_source_rgba(*c["grade"])
        cr.rectangle(0, 0, a.width, a.height)
        cr.fill()
        r, g, b = c["s"][0] if self.valor < 90 else ((0.75, 0.22, 0.17) if not M.escuro() else (1, 0.61, 0.61))
        cr.set_source_rgb(r, g, b)
        cr.rectangle(0, 0, a.width * self.valor / 100, a.height)
        cr.fill()
        return False
