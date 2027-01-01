"""Gurim PDF: a área das páginas (rolagem contínua), as miniaturas e o modo apresentação.

Leve de propósito: a área é um único Gtk.DrawingArea que implementa Gtk.Scrollable (sem um widget
por página e sem o limite de 32767 px de altura). Só as páginas visíveis são desenhadas; cada uma é
renderizada uma vez por zoom, num trabalho ocioso (uma página por vez) e guardada num cache pequeno.
Nada de timers: sem mexer em nada, o app não acorda.
"""
import bisect
import math
from collections import OrderedDict

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Poppler", "0.18")
from gi.repository import Gdk, GdkPixbuf, GLib, GObject, Gtk, Poppler  # noqa: E402

import gurim_pdf_doc as D  # noqa: E402

MARGEM, ESPACO = 18, 14
PT_PX = 96 / 72                      # 100% = tamanho real numa tela de 96 dpi
CACHE_BYTES = 96 * 1024 * 1024       # páginas renderizadas guardadas (as visíveis sempre ficam)
ZOOM_MIN, ZOOM_MAX = 0.1, 8.0

FERRAMENTAS_TEXTO = ("realce", "sublinhado", "tachado")
FERRAMENTAS_RET = ("texto_livre", "retangulo", "elipse", "assinatura", "texto", "imagem")


def _cor(hexa, a=1.0):
    h = hexa.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def noturno(cr, x, y, w, h, sup=None, esc_sup=1.0, esc=1.0):
    """Modo noturno: inverte a claridade (papel branco vira marinho escuro, texto preto vira claro) e
    devolve o matiz original, para o azul continuar azul e o amarelo, amarelo."""
    cr.save()
    cr.rectangle(x, y, w, h)
    cr.clip()
    cr.set_operator(cairo.OPERATOR_DIFFERENCE)
    cr.set_source_rgb(0.945, 0.925, 0.86)        # branco -> #0E1324
    cr.paint()
    if sup is not None:
        cr.set_operator(cairo.OPERATOR_HSL_HUE)
        cr.translate(x, y)
        if abs(esc_sup - esc) > 1e-6:
            cr.scale(esc / esc_sup, esc / esc_sup)
        cr.set_source_surface(sup, 0, 0)
        cr.paint()
    cr.restore()


class Vista(Gtk.DrawingArea, Gtk.Scrollable):
    __gtype_name__ = "GurimPdfVista"
    __gsignals__ = {
        "pagina-mudou": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        "zoom-mudou": (GObject.SignalFlags.RUN_FIRST, None, (float,)),
        # (ferramenta, página, dados): a janela transforma em operação no documento
        "editar": (GObject.SignalFlags.RUN_FIRST, None, (str, int, object)),
        # clique num campo de formulário: (página, campo)
        "campo": (GObject.SignalFlags.RUN_FIRST, None, (int, object)),
        # menu do botão direito: (evento, página, x, y em pontos)
        "menu": (GObject.SignalFlags.RUN_FIRST, None, (object, int, float, float)),
    }
    hadjustment = GObject.Property(type=Gtk.Adjustment)
    vadjustment = GObject.Property(type=Gtk.Adjustment)
    hscroll_policy = GObject.Property(type=Gtk.ScrollablePolicy, default=Gtk.ScrollablePolicy.MINIMUM)
    vscroll_policy = GObject.Property(type=Gtk.ScrollablePolicy, default=Gtk.ScrollablePolicy.MINIMUM)

    def __init__(self):
        super().__init__(can_focus=True)
        self.get_style_context().add_class("gpdf-vista")
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.doc = None
        self.tamanhos = []           # (largura, altura) visuais em pontos
        self.ys = []                 # topo de cada página em px, no zoom atual
        self.total = (1, 1)
        self.zoom = 1.0
        self.ajuste = "largura"      # "largura", "pagina" ou None (zoom livre)
        self.noturno = False
        self.cor_destaque = "#F6B800"
        self.ferramenta = "selecionar"
        self.cor_ferramenta = "#FFD84A"
        self.espessura = 2.0
        self.cache = OrderedDict()   # página -> (escala, superfície)
        self._fila = []
        self._ocioso = 0
        self._pagina = -1
        self._alvo = None            # (página, y em pontos) para quando houver tamanho
        self._textos = {}            # página -> D.TextoDaPagina (seleção)
        self._campos = {}            # página -> campos de formulário
        self._links = {}             # página -> [(ret, ação)]
        self.busca = {}              # página -> [ret]
        self.busca_atual = None      # (página, índice)
        self.selecao = None          # (página, [ret], texto)
        self._arraste = None         # dict com o que está sendo desenhado
        self._adj_ids = {}
        for nome in ("hadjustment", "vadjustment"):
            self.connect(f"notify::{nome}", self._nova_adj, nome)

    # ---------------------------------------------------------------- documento e layout
    def definir_documento(self, doc, manter=True):
        pos = self.posicao() if manter and self.doc is not None else None
        self.doc = doc
        self.tamanhos = [tuple(doc.get_page(i).get_size()) for i in range(doc.get_n_pages())] if doc else []
        self.limpar_cache()
        self.selecao = None
        self._pagina = -1
        self._relayout()
        if pos:
            self.ir_para(min(pos[0], len(self.tamanhos) - 1), pos[1])
        self.queue_draw()

    def limpar_cache(self):
        self.cache.clear()
        self._textos.clear()
        self._campos.clear()
        self._links.clear()
        self._fila = []

    @property
    def escala(self):
        return self.zoom * PT_PX

    def _zoom_do_ajuste(self):
        a = self.get_allocation()
        if not self.tamanhos or a.width <= 1:
            return self.zoom
        larg = max(w for w, _h in self.tamanhos)
        z = (a.width - 2 * MARGEM) / (larg * PT_PX)
        if self.ajuste == "pagina":
            p = max(0, self.pagina_atual())
            w, h = self.tamanhos[p]
            z = min((a.width - 2 * MARGEM) / (w * PT_PX), (a.height - 2 * MARGEM) / (h * PT_PX))
        return max(ZOOM_MIN, min(ZOOM_MAX, z))

    def _relayout(self):
        if self.ajuste:
            z = self._zoom_do_ajuste()
            if abs(z - self.zoom) > 1e-4:
                self.zoom = z
                GLib.idle_add(lambda: self.emit("zoom-mudou", self.zoom) and False)
        e = self.escala
        self.ys, y, larg = [], MARGEM, 0
        for w, h in self.tamanhos:
            self.ys.append(y)
            y += round(h * e) + ESPACO
            larg = max(larg, round(w * e))
        self.total = (larg + 2 * MARGEM, y - ESPACO + MARGEM if self.tamanhos else 1)
        self._atualizar_adjs()

    def _atualizar_adjs(self):
        a = self.get_allocation()
        for adj, total, pagina in ((self.props.hadjustment, self.total[0], a.width),
                                   (self.props.vadjustment, self.total[1], a.height)):
            if adj is None:
                continue
            valor = min(adj.get_value(), max(0, total - pagina))
            adj.configure(valor, 0, max(total, pagina), pagina * 0.1, pagina * 0.9, pagina)

    def _nova_adj(self, _o, _p, nome):
        adj = self.get_property(nome)
        velho = self._adj_ids.pop(nome, None)
        if velho:
            velho[0].disconnect(velho[1])
        if adj is not None:
            self._adj_ids[nome] = (adj, adj.connect("value-changed", self._rolou))
            self._atualizar_adjs()

    def do_size_allocate(self, alloc):
        Gtk.DrawingArea.do_size_allocate(self, alloc)
        self._relayout()
        if self._alvo and alloc.height > 1:
            p, y = self._alvo
            self._alvo = None
            GLib.idle_add(lambda: self.ir_para(p, y) and False)

    def do_get_preferred_width(self):
        return 200, 600

    def do_get_preferred_height(self):
        return 200, 600

    def _rolou(self, *_):
        self.queue_draw()
        p = self.pagina_atual()
        if p != self._pagina:
            self._pagina = p
            self.emit("pagina-mudou", p)

    # ---------------------------------------------------------------- posição
    def _origem_x(self, i):
        a = self.get_allocation()
        largura = max(a.width, self.total[0])
        hx = self.props.hadjustment.get_value() if self.props.hadjustment else 0
        return (largura - round(self.tamanhos[i][0] * self.escala)) / 2 - hx

    def _origem_y(self, i):
        vy = self.props.vadjustment.get_value() if self.props.vadjustment else 0
        return self.ys[i] - vy

    def pagina_atual(self):
        if not self.ys:
            return -1
        vy = self.props.vadjustment.get_value() if self.props.vadjustment else 0
        h = self.get_allocation().height
        alvo = vy + h * 0.35
        i = bisect.bisect_right(self.ys, alvo) - 1
        return max(0, min(i, len(self.ys) - 1))

    def visiveis(self):
        if not self.ys:
            return range(0)
        vy = self.props.vadjustment.get_value() if self.props.vadjustment else 0
        h = self.get_allocation().height
        a = max(0, bisect.bisect_right(self.ys, vy) - 1)
        b = bisect.bisect_right(self.ys, vy + h)
        return range(a, min(b, len(self.ys)))

    def posicao(self):
        """(página, y em pontos) no topo da área: para voltar ao mesmo lugar depois de recarregar."""
        p = self.pagina_atual()
        if p < 0:
            return None
        vy = self.props.vadjustment.get_value() if self.props.vadjustment else 0
        return p, max(0, (vy - self.ys[p]) / self.escala)

    def ir_para(self, pagina, y_pt=0.0, centralizar=False):
        if not self.ys or self.get_allocation().height <= 1:
            self._alvo = (pagina, y_pt)
            return
        pagina = max(0, min(pagina, len(self.ys) - 1))
        alvo = self.ys[pagina] + y_pt * self.escala - (MARGEM if not y_pt else 0)
        if centralizar:
            alvo -= self.get_allocation().height / 3
        adj = self.props.vadjustment
        adj.set_value(max(0, min(alvo, adj.get_upper() - adj.get_page_size())))
        self._rolou()

    def mostrar_ret(self, pagina, ret):
        """Rola só o necessário para o retângulo (em pontos) ficar à vista."""
        adj = self.props.vadjustment
        topo = self.ys[pagina] + ret[1] * self.escala
        fundo = self.ys[pagina] + ret[3] * self.escala
        v, h = adj.get_value(), adj.get_page_size()
        if topo < v + 20 or fundo > v + h - 20:
            self.ir_para(pagina, max(0, ret[1] - 40), centralizar=True)
        hx = self.props.hadjustment
        if hx and hx.get_upper() > hx.get_page_size():
            x0 = self._origem_x(pagina) + hx.get_value() + ret[0] * self.escala
            if x0 < hx.get_value() or x0 > hx.get_value() + hx.get_page_size() - 40:
                hx.set_value(max(0, x0 - 60))
        self.queue_draw()

    def ponto(self, x, y):
        """Pixel da área -> (página, x, y em pontos), ou None fora das páginas."""
        if not self.ys:
            return None
        vy = self.props.vadjustment.get_value()
        i = max(0, min(bisect.bisect_right(self.ys, y + vy) - 1, len(self.ys) - 1))
        px = (x - self._origem_x(i)) / self.escala
        py = (y - self._origem_y(i)) / self.escala
        w, h = self.tamanhos[i]
        if -4 <= px <= w + 4 and -4 <= py <= h + 4:
            return i, max(0, min(w, px)), max(0, min(h, py))
        return None

    def ponto_na_pagina(self, i, x, y):
        """Pixel -> pontos numa página fixa (o arraste continua na página onde começou)."""
        w, h = self.tamanhos[i]
        return (max(0, min(w, (x - self._origem_x(i)) / self.escala)),
                max(0, min(h, (y - self._origem_y(i)) / self.escala)))

    # ---------------------------------------------------------------- zoom
    def definir_zoom(self, z, ancora=None):
        """`ancora`: (x, y) em pixels que fica parado (Ctrl+roda)."""
        z = max(ZOOM_MIN, min(ZOOM_MAX, z))
        if not self.tamanhos:
            self.zoom = z
            return
        a = self.get_allocation()
        ax, ay = ancora or (a.width / 2, a.height / 2)
        alvo = self.ponto(ax, ay)
        pos = self.posicao()
        self.ajuste = None
        self.zoom = z
        self.cache.clear()
        self._relayout()
        if alvo:
            i, px, py = alvo
            adj = self.props.vadjustment
            adj.set_value(max(0, min(self.ys[i] + py * self.escala - ay, adj.get_upper() - adj.get_page_size())))
            hx = self.props.hadjustment
            largura = max(a.width, self.total[0])
            x_doc = (largura - round(self.tamanhos[i][0] * self.escala)) / 2 + px * self.escala
            hx.set_value(max(0, min(x_doc - ax, hx.get_upper() - hx.get_page_size())))
        elif pos:
            self.ir_para(*pos)
        self.emit("zoom-mudou", self.zoom)
        self.queue_draw()

    def definir_ajuste(self, modo):
        pos = self.posicao()
        self.ajuste = modo
        self.cache.clear()
        self._relayout()
        if pos:
            self.ir_para(pos[0], pos[1] if modo != "pagina" else 0)
        self.emit("zoom-mudou", self.zoom)
        self.queue_draw()

    # ---------------------------------------------------------------- renderização
    def _pedir(self, i):
        if i not in self._fila:
            self._fila.append(i)
        if not self._ocioso:
            self._ocioso = GLib.idle_add(self._renderizar_proximo, priority=GLib.PRIORITY_LOW)

    def _renderizar_proximo(self):
        vis = set(self.visiveis())
        while self._fila:
            i = self._fila.pop(0)
            if i in vis and self.doc is not None and i < len(self.tamanhos):
                sf = self.get_scale_factor()
                esc = self.escala * sf
                sup = D.renderizar(self.doc.get_page(i), esc)
                sup.set_device_scale(sf, sf)
                self.cache[i] = (self.escala, sup)
                self.cache.move_to_end(i)
                self._podar(vis)
                self.queue_draw()
                return bool(self._fila) or self._sair_ocioso()
        return self._sair_ocioso()

    def _sair_ocioso(self):
        self._ocioso = 0
        return False

    def _podar(self, vis):
        tam = sum(s.get_stride() * s.get_height() for _e, s in self.cache.values())
        for i in list(self.cache):
            if tam <= CACHE_BYTES:
                break
            if i in vis:
                continue
            _e, s = self.cache.pop(i)
            tam -= s.get_stride() * s.get_height()

    def _dados_da_pagina(self, i):
        if i not in self._campos:
            pg = self.doc.get_page(i)
            try:
                self._campos[i] = D.campos(pg)
            except Exception:
                self._campos[i] = []
            _w, h = pg.get_size()
            links = []
            for m in pg.get_link_mapping():
                a = m.area
                links.append(((a.x1, h - a.y2, a.x2, h - a.y1), m.action))
            self._links[i] = links

    def texto_da_pagina(self, i):
        t = self._textos.get(i)
        if t is None:
            t = self._textos[i] = D.TextoDaPagina(self.doc.get_page(i))
            if len(self._textos) > 12:
                self._textos.pop(next(iter(self._textos)))
        return t

    def do_draw(self, cr):
        a = self.get_allocation()
        Gtk.render_background(self.get_style_context(), cr, 0, 0, a.width, a.height)
        if not self.tamanhos:
            return False
        e = self.escala
        for i in self.visiveis():
            x0, y0 = self._origem_x(i), self._origem_y(i)
            w, h = round(self.tamanhos[i][0] * e), round(self.tamanhos[i][1] * e)
            # sombra curta e borda de 1 px (vidro fino)
            cr.set_source_rgba(0, 0, 0, 0.18)
            cr.rectangle(x0 + 1, y0 + 2, w, h)
            cr.fill()
            c = self.cache.get(i)
            if c is None or abs(c[0] - e) > 1e-6:
                self._pedir(i)
            cr.save()
            cr.rectangle(x0, y0, w, h)
            cr.clip()
            if c is None:
                cr.set_source_rgb(1, 1, 1)
                cr.paint()
            else:
                esc_cache, sup = c
                cr.translate(x0, y0)
                if abs(esc_cache - e) > 1e-6:
                    cr.scale(e / esc_cache, e / esc_cache)   # provisório até a nova renderização
                cr.set_source_surface(sup, 0, 0)
                cr.paint()
            cr.restore()
            if self.noturno:
                noturno(cr, x0, y0, w, h, c[1] if c else None, c[0] if c else e, e)
            cr.set_source_rgba(0, 0, 0, 0.22)
            cr.set_line_width(1)
            cr.rectangle(x0 - 0.5, y0 - 0.5, w + 1, h + 1)
            cr.stroke()
            self._desenhar_extras(cr, i, x0, y0, e)
        return False

    def _ret_px(self, cr, x0, y0, e, r):
        cr.rectangle(x0 + r[0] * e, y0 + r[1] * e, (r[2] - r[0]) * e, (r[3] - r[1]) * e)

    def _desenhar_extras(self, cr, i, x0, y0, e):
        self._dados_da_pagina(i)
        # campos de formulário: fundo azul claro, como em qualquer leitor
        for _id, tipo, _n, _v, r, _x in self._campos.get(i, []):
            if tipo == "botao":
                continue
            cr.set_source_rgba(0.23, 0.44, 0.88, 0.10)
            self._ret_px(cr, x0, y0, e, r)
            cr.fill_preserve()
            cr.set_source_rgba(0.23, 0.44, 0.88, 0.45)
            cr.set_line_width(1)
            cr.stroke()
        for k, r in enumerate(self.busca.get(i, [])):
            atual = self.busca_atual == (i, k)
            cr.set_source_rgba(*_cor(self.cor_destaque, 0.55 if atual else 0.28))
            self._ret_px(cr, x0, y0, e, r)
            cr.fill()
            if atual:
                cr.set_source_rgba(*_cor(self.cor_destaque, 1))
                cr.set_line_width(2)
                self._ret_px(cr, x0, y0, e, r)
                cr.stroke()
        if self.selecao and self.selecao[0] == i:
            cr.set_source_rgba(0.23, 0.44, 0.88, 0.30)
            for r in self.selecao[1]:
                self._ret_px(cr, x0, y0, e, r)
            cr.fill()
        arr = self._arraste
        if not arr or arr["pagina"] != i or not arr.get("movel"):
            return
        r, g, b, _a = _cor(self.cor_ferramenta)
        f = arr["ferramenta"]
        cr.set_line_width(max(1, self.espessura * e))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if f in FERRAMENTAS_TEXTO or f == "selecionar":
            cr.set_source_rgba(r, g, b, 0.40) if f != "selecionar" else cr.set_source_rgba(0.23, 0.44, 0.88, 0.30)
            for rr in arr.get("rets", []):
                self._ret_px(cr, x0, y0, e, rr)
            cr.fill()
        elif f == "tinta":
            cr.set_source_rgba(r, g, b, 1)
            pts = arr["pontos"]
            cr.move_to(x0 + pts[0][0] * e, y0 + pts[0][1] * e)
            for px, py in pts[1:]:
                cr.line_to(x0 + px * e, y0 + py * e)
            cr.stroke()
        elif f == "seta":
            (ax, ay), (bx, by) = arr["inicio"], arr["fim"]
            cr.set_source_rgba(r, g, b, 1)
            cr.move_to(x0 + ax * e, y0 + ay * e)
            cr.line_to(x0 + bx * e, y0 + by * e)
            ang = math.atan2(by - ay, bx - ax)
            p = max(8, self.espessura * 4)
            for s in (-0.45, 0.45):
                cr.move_to(x0 + bx * e, y0 + by * e)
                cr.line_to(x0 + (bx - p * math.cos(ang + s)) * e, y0 + (by - p * math.sin(ang + s)) * e)
            cr.stroke()
        elif f in FERRAMENTAS_RET:
            (ax, ay), (bx, by) = arr["inicio"], arr["fim"]
            rr = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
            cr.set_line_width(1.5)
            cr.set_dash([5, 4])
            cr.set_source_rgba(r, g, b, 1) if f in ("retangulo", "elipse") else cr.set_source_rgba(
                *_cor(self.cor_destaque, 1))
            if f == "elipse":
                cr.save()
                cx, cy = x0 + (rr[0] + rr[2]) / 2 * e, y0 + (rr[1] + rr[3]) / 2 * e
                rx, ry = max(1, (rr[2] - rr[0]) / 2 * e), max(1, (rr[3] - rr[1]) / 2 * e)
                cr.translate(cx, cy)
                cr.scale(rx, ry)
                cr.arc(0, 0, 1, 0, 2 * math.pi)
                cr.restore()
            else:
                self._ret_px(cr, x0, y0, e, rr)
            cr.stroke()
            cr.set_dash([])

    # ---------------------------------------------------------------- teclado e mouse
    def do_key_press_event(self, ev):
        if ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK) or not self.ys:
            return False
        adj, hx = self.props.vadjustment, self.props.hadjustment
        nome = Gdk.keyval_name(ev.keyval)
        tela = adj.get_page_size() * 0.9
        passos = {"Up": -56, "Down": 56, "Page_Up": -tela, "Page_Down": tela, "KP_Up": -56, "KP_Down": 56,
                  "space": -tela if ev.state & Gdk.ModifierType.SHIFT_MASK else tela, "BackSpace": -tela}
        if nome in passos:
            adj.set_value(max(0, min(adj.get_value() + passos[nome], adj.get_upper() - adj.get_page_size())))
        elif nome in ("Home", "KP_Home"):
            adj.set_value(0)
        elif nome in ("End", "KP_End"):
            adj.set_value(adj.get_upper() - adj.get_page_size())
        elif nome in ("Left", "Right"):
            d = -1 if nome == "Left" else 1
            if hx.get_upper() > hx.get_page_size() + 1:
                hx.set_value(max(0, min(hx.get_value() + d * 56, hx.get_upper() - hx.get_page_size())))
            else:
                self.ir_para(self.pagina_atual() + d)
        else:
            return False
        return True

    def do_scroll_event(self, ev):
        if ev.state & Gdk.ModifierType.CONTROL_MASK:
            ok, _dx, dy = ev.get_scroll_deltas()
            if not ok:
                dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(ev.direction, 0)
            if dy:
                self.definir_zoom(self.zoom * (1.1 ** -dy), (ev.x, ev.y))
            return True
        return False

    def _link_em(self, i, x, y):
        for r, acao in self._links.get(i, []):
            if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                return acao
        return None

    def _campo_em(self, i, x, y):
        for c in self._campos.get(i, []):
            r = c[4]
            if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                return c
        return None

    def do_button_press_event(self, ev):
        self.grab_focus()
        alvo = self.ponto(ev.x, ev.y)
        if ev.button == 3:
            if alvo:
                self.emit("menu", ev.copy(), *alvo)
            return True
        if ev.button != 1 or not alvo:
            return False
        i, x, y = alvo
        self._dados_da_pagina(i)
        f = self.ferramenta
        if ev.type == Gdk.EventType._2BUTTON_PRESS and f == "selecionar":
            rets, texto = self.texto_da_pagina(i).palavra(x, y)
            self.selecao = (i, rets, texto) if texto else None
            self._arraste = None
            self.queue_draw()
            return True
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if f == "selecionar":
            campo = self._campo_em(i, x, y)
            if campo:
                self.emit("campo", i, campo)
                return True
        self._arraste = {"ferramenta": f, "pagina": i, "inicio": (x, y), "fim": (x, y), "pontos": [(x, y)],
                         "px": (ev.x, ev.y), "movel": False}
        return True

    def do_motion_notify_event(self, ev):
        arr = self._arraste
        if not arr:
            alvo = self.ponto(ev.x, ev.y)
            cursor = None
            if alvo:
                i = alvo[0]
                self._dados_da_pagina(i)
                if self.ferramenta == "selecionar":
                    if self._link_em(*alvo) or self._campo_em(*alvo):
                        cursor = "pointer"
                    else:
                        cursor = "text"
                elif self.ferramenta in FERRAMENTAS_TEXTO:
                    cursor = "text"
                else:
                    cursor = "crosshair"
            win = self.get_window()
            if win:
                win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), cursor) if cursor else None)
            return False
        if not arr["movel"] and abs(ev.x - arr["px"][0]) + abs(ev.y - arr["px"][1]) < 4:
            return True
        arr["movel"] = True
        i = arr["pagina"]
        x, y = self.ponto_na_pagina(i, ev.x, ev.y)
        arr["fim"] = (x, y)
        f = arr["ferramenta"]
        if f == "tinta":
            ux, uy = arr["pontos"][-1]
            if abs(x - ux) + abs(y - uy) > 0.8 / self.zoom:
                arr["pontos"].append((x, y))
        elif f in FERRAMENTAS_TEXTO or f == "selecionar":
            arr["rets"] = self.texto_da_pagina(i).retangulos(*arr["inicio"], x, y)
        self._rolar_na_borda(ev.y)
        self.queue_draw()
        return True

    def _rolar_na_borda(self, y):
        adj = self.props.vadjustment
        h = self.get_allocation().height
        if y < 10:
            adj.set_value(max(0, adj.get_value() - 20))
        elif y > h - 10:
            adj.set_value(min(adj.get_upper() - adj.get_page_size(), adj.get_value() + 20))

    def do_button_release_event(self, ev):
        arr, self._arraste = self._arraste, None
        if ev.button != 1 or not arr:
            return False
        i, f = arr["pagina"], arr["ferramenta"]
        (ax, ay), (bx, by) = arr["inicio"], arr["fim"]
        ret = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        self.queue_draw()
        if f == "selecionar":
            if not arr["movel"]:
                self.selecao = None
                acao = self._link_em(i, ax, ay)
                if acao is not None:
                    self.emit("editar", "link", i, acao)
                return True
            texto = self.texto_da_pagina(i).selecionado(ax, ay, bx, by)
            self.selecao = (i, arr.get("rets", []), texto) if texto.strip() else None
            return True
        if f in FERRAMENTAS_TEXTO:
            rets = arr.get("rets") or []
            if rets:
                self.emit("editar", f, i, {"retangulos": rets})
            return True
        if f == "nota":
            self.emit("editar", f, i, {"x": ax, "y": ay})
        elif f == "tinta":
            if len(arr["pontos"]) > 1:
                self.emit("editar", f, i, {"tracos": [arr["pontos"]]})
        elif f == "seta":
            if arr["movel"]:
                self.emit("editar", f, i, {"de": (ax, ay), "para": (bx, by)})
        elif f in FERRAMENTAS_RET:
            if not arr["movel"] or ret[2] - ret[0] < 6 or ret[3] - ret[1] < 6:
                # clique simples: tamanho padrão a partir do ponto
                larg, alt = {"assinatura": (180, 60), "imagem": (160, 120), "texto_livre": (220, 40),
                             "texto": (220, 30), "retangulo": (120, 80), "elipse": (120, 80)}[f]
                w, h = self.tamanhos[i]
                x1, y1 = min(ax, w - larg), min(ay, h - alt)
                ret = (max(0, x1), max(0, y1), max(0, x1) + larg, max(0, y1) + alt)
            self.emit("editar", f, i, {"ret": ret})
        return True


# -------------------------------------------------------------------- miniaturas
class Miniaturas(Gtk.ScrolledWindow):
    """Miniaturas das páginas (Gtk.IconView): clique leva à página, arrastar reordena, seleção múltipla
    para as operações de página. Renderiza só as que aparecem."""
    __gsignals__ = {
        "ir": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        "reordenar": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "menu": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }
    LARGURA = 118

    def __init__(self):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.get_style_context().add_class("gpdf-miniaturas")
        self.modelo = Gtk.ListStore(GdkPixbuf.Pixbuf, str, int, bool)   # imagem, número, índice, pronta
        self.icones = Gtk.IconView(model=self.modelo, pixbuf_column=0, text_column=1, item_padding=6,
                                   margin=6, row_spacing=4, column_spacing=4, columns=1,
                                   item_width=self.LARGURA, reorderable=True,
                                   selection_mode=Gtk.SelectionMode.MULTIPLE, activate_on_single_click=True)
        self.icones.get_style_context().add_class("gpdf-miniaturas")
        self.add(self.icones)
        self.doc = None
        self._fila_id = 0
        self._bloqueio = False
        self._apagadas = 0
        self.icones.connect("item-activated", lambda _v, cam: self.emit("ir", self.modelo[cam][2]))
        self.icones.connect("button-press-event", self._botao)
        self.get_vadjustment().connect("value-changed", lambda *_: self._agendar())
        self.icones.connect("size-allocate", lambda *_: self._agendar())
        self.modelo.connect("row-deleted", self._linha_apagada)
        self.modelo.connect("rows-reordered", self._linha_apagada)

    def _vazia(self, w, h):
        larg = self.LARGURA - 8
        alt = max(8, int(larg * h / max(w, 1)))
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, larg, alt)
        pb.fill(0xF4F5F8FF)
        return pb

    def definir_documento(self, doc):
        self.doc = doc
        self._bloqueio = True
        self.modelo.clear()
        for i in range(doc.get_n_pages() if doc else 0):
            w, h = doc.get_page(i).get_size()
            self.modelo.append([self._vazia(w, h), str(i + 1), i, False])
        self._bloqueio = False
        self._agendar()

    def _agendar(self):
        if not self._fila_id and self.doc is not None:
            self._fila_id = GLib.idle_add(self._renderizar, priority=GLib.PRIORITY_LOW)

    def _renderizar(self):
        r = self.icones.get_visible_range()
        caminhos = [x for x in (r or ()) if isinstance(x, Gtk.TreePath)]
        if len(caminhos) < 2 or self.doc is None:
            self._fila_id = 0
            return False
        a, b = caminhos[0].get_indices()[0], caminhos[1].get_indices()[0]
        for k in range(max(0, a - 1), min(len(self.modelo), b + 2)):
            linha = self.modelo[k]
            if not linha[3]:
                pg = self.doc.get_page(linha[2])
                w, _h = pg.get_size()
                sf = self.get_scale_factor()
                sup = D.renderizar(pg, (self.LARGURA - 8) * sf / w)
                pb = Gdk.pixbuf_get_from_surface(sup, 0, 0, sup.get_width(), sup.get_height())
                if sf > 1:
                    pb = pb.scale_simple(max(1, pb.get_width() // sf), max(1, pb.get_height() // sf),
                                         GdkPixbuf.InterpType.BILINEAR)
                linha[0], linha[3] = pb, True
                return True        # uma por vez: a interface continua respondendo
        self._fila_id = 0
        return False

    def selecionar(self, i):
        """Acompanha a página atual (sem desfazer uma seleção de várias páginas feita à mão)."""
        if 0 <= i < len(self.modelo) and len(self.icones.get_selected_items()) <= 1:
            cam = Gtk.TreePath.new_from_indices([i])
            if not self.icones.path_is_selected(cam):
                self.icones.unselect_all()
                self.icones.select_path(cam)
            self.icones.scroll_to_path(cam, False, 0, 0)

    def selecionadas(self):
        return sorted(self.modelo[c][2] for c in self.icones.get_selected_items())

    def _linha_apagada(self, *_):
        # o IconView reordena inserindo a linha no lugar novo e apagando a velha
        if self._bloqueio:
            return
        ordem = [linha[2] for linha in self.modelo]
        if ordem != list(range(len(ordem))) and sorted(ordem) == list(range(len(ordem))):
            GLib.idle_add(lambda: self.emit("reordenar", ordem) and False)

    def _botao(self, _w, ev):
        if ev.button == 3:
            cam = self.icones.get_path_at_pos(int(ev.x), int(ev.y))
            if cam is not None and not self.icones.path_is_selected(cam):
                self.icones.unselect_all()
                self.icones.select_path(cam)
            self.emit("menu", ev.copy())
            return True
        return False


# -------------------------------------------------------------------- apresentação
class Apresentacao(Gtk.Window):
    """Tela cheia, uma página por vez no fundo preto. Setas, espaço, Page Up/Down, roda e clique
    passam; Esc sai."""

    def __init__(self, doc, pagina, noturno=False, ao_sair=None):
        super().__init__(title="Apresentação")
        self.doc, self.pagina, self.noturno, self.ao_sair = doc, pagina, noturno, ao_sair
        self.cache = {}
        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self._desenhar)
        self.add(self.area)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        self.connect("key-press-event", self._tecla)
        self.connect("button-press-event", self._clique)
        self.connect("scroll-event", self._roda)
        self.connect("destroy", lambda *_: self.ao_sair and self.ao_sair(self.pagina))
        self.fullscreen()
        self.show_all()

    def ir(self, p):
        p = max(0, min(p, self.doc.get_n_pages() - 1))
        if p != self.pagina:
            self.pagina = p
            self.area.queue_draw()

    def _tecla(self, _w, ev):
        k = Gdk.keyval_name(ev.keyval)
        if k in ("Escape", "q", "F5"):
            self.destroy()
        elif k in ("Right", "Down", "space", "Page_Down", "Return", "n"):
            self.ir(self.pagina + 1)
        elif k in ("Left", "Up", "BackSpace", "Page_Up", "p"):
            self.ir(self.pagina - 1)
        elif k == "Home":
            self.ir(0)
        elif k == "End":
            self.ir(self.doc.get_n_pages() - 1)
        return True

    def _clique(self, _w, ev):
        self.ir(self.pagina + (1 if ev.button == 1 else -1))
        return True

    def _roda(self, _w, ev):
        d = {Gdk.ScrollDirection.DOWN: 1, Gdk.ScrollDirection.UP: -1}.get(ev.direction)
        if d is None:
            ok, _dx, dy = ev.get_scroll_deltas()
            d = (1 if dy > 0 else -1) if ok and abs(dy) > 0.5 else 0
        if d:
            self.ir(self.pagina + d)
        return True

    def _desenhar(self, w, cr):
        a = w.get_allocation()
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        pg = self.doc.get_page(self.pagina)
        pw, ph = pg.get_size()
        e = min(a.width / pw, a.height / ph)
        sf = w.get_scale_factor()
        chave = (self.pagina, round(e, 4))
        sup = self.cache.get(chave)
        if sup is None:
            self.cache = {k: v for k, v in self.cache.items() if abs(k[0] - self.pagina) <= 1}
            sup = self.cache[chave] = D.renderizar(pg, e * sf)
            sup.set_device_scale(sf, sf)
        x, y = (a.width - pw * e) / 2, (a.height - ph * e) / 2
        cr.set_source_surface(sup, x, y)
        cr.paint()
        if self.noturno:
            noturno(cr, x, y, pw * e, ph * e, sup, e, e)
        return False


def destino_do_link(doc, acao):
    """Ação de link/sumário -> ('pagina', índice, y em pontos) ou ('uri', endereço) ou None."""
    if acao is None:
        return None
    t = acao.type
    if t == Poppler.ActionType.GOTO_DEST:
        dest = acao.goto_dest.dest
        if dest is None:
            return None
        if dest.type == Poppler.DestType.NAMED:
            try:
                nome = dest.named_dest
            except UnicodeDecodeError as e:      # nome em UTF-16 ou Latin-1
                achado = D.destino_por_bytes(doc, e.object)
                if achado is None:
                    return None
                pagina, topo = achado
                _w, h = doc.get_page(pagina).get_size()
                return ("pagina", pagina, 0.0 if topo is None else max(0.0, h - topo))
            dest = doc.find_dest(nome)
            if dest is None:
                return None
        pagina = max(0, dest.page_num - 1)
        y = 0.0
        if dest.change_top:
            _w, h = doc.get_page(pagina).get_size()
            y = max(0.0, h - dest.top)
        return ("pagina", pagina, y)
    if t == Poppler.ActionType.URI:
        try:
            return ("uri", acao.uri.uri)
        except UnicodeDecodeError as e:
            texto = D.texto_de_bytes(e.object)     # em UTF-16 o Poppler corta no primeiro byte zero
            return ("uri", texto) if texto else None
    if t == Poppler.ActionType.NAMED:
        try:
            return ("nomeada", acao.named.named_dest)
        except UnicodeDecodeError:
            return None
    return None
