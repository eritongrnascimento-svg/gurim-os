"""Gurim Agenda: página do calendário (dia, semana, mês e ano) e o diálogo de evento."""
import calendar
import math
from datetime import date, datetime, timedelta

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import gurim_agenda_dados as D  # noqa: E402
import gurim_agenda_google as G  # noqa: E402
from gurim_agenda_ui import (CampoData, CampoHora, cartao, chips, classe, combo, confirmar, dialogo,  # noqa: E402
                             dias_da_semana, limpar, linha, marcar_chip, rotulo, rgba)

VISOES = [("dia", "Dia"), ("semana", "Semana"), ("mes", "Mês"), ("ano", "Ano")]
MAX_NA_CELULA = 3


def cor_categoria(cfg, cat):
    if cat == G.CATEGORIA:
        return G.COR
    for c in cfg.get("categorias", []):
        if c["id"] == cat:
            return c["cor"]
    return "#64748B"


def _inicio_semana(d, primeiro):
    return d - timedelta(days=(d.weekday() - primeiro) % 7)


def _cor_texto(w):
    return w.get_style_context().get_color(Gtk.StateFlags.NORMAL)


def _rect_arredondado(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# ====================================================================== grade de horas (dia / semana)
class GradeHoras(Gtk.DrawingArea):
    ALT_HORA = 44
    MARGEM = 54

    def __init__(self, pagina):
        super().__init__()
        self.pagina = pagina
        self.dias = []
        self.eventos = {}            # date -> [(inicio, fim, ev)]
        self.caixas = []             # (x, y, w, h, ev, inicio)
        self.set_size_request(300, 24 * self.ALT_HORA + 8)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("draw", self._desenhar)
        self.connect("button-press-event", self._clique)
        self.connect("motion-notify-event", self._mover)

    def definir(self, dias, eventos):
        self.dias, self.eventos = dias, eventos
        self.queue_draw()

    @staticmethod
    def _colunas(itens):
        """Distribui eventos que se sobrepõem lado a lado: [(inicio, fim, ev, coluna, n_colunas)]."""
        itens = sorted(itens, key=lambda x: (x[0], -(x[1] - x[0]).total_seconds()))
        saida, grupo, fim_grupo = [], [], None

        def fechar():
            fins = []
            atrib = []
            for it in grupo:
                for i, f in enumerate(fins):
                    if f <= it[0]:
                        fins[i] = it[1]
                        atrib.append((it, i))
                        break
                else:
                    fins.append(it[1])
                    atrib.append((it, len(fins) - 1))
            for it, i in atrib:
                saida.append((*it, i, len(fins)))
        for it in itens:
            if fim_grupo is not None and it[0] >= fim_grupo:
                fechar()
                grupo, fim_grupo = [], None
            grupo.append(it)
            fim_grupo = it[1] if fim_grupo is None else max(fim_grupo, it[1])
        if grupo:
            fechar()
        return saida

    def _desenhar(self, w, cr):
        larg = w.get_allocated_width()
        cor = _cor_texto(w)
        cfg = self.pagina.janela.d["config"]
        n = max(1, len(self.dias))
        col = (larg - self.MARGEM) / n
        h24 = cfg.get("formato_24h", True)
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription.from_string("JetBrains Mono 7.5"))
        # fim de semana e hoje
        hoje = date.today()
        for i, d in enumerate(self.dias):
            x = self.MARGEM + i * col
            if d == hoje:
                c = self.pagina.janela.cor("m_destaque")
                cr.set_source_rgba(c.red, c.green, c.blue, 0.06)
                cr.rectangle(x, 0, col, 24 * self.ALT_HORA)
                cr.fill()
            elif d.weekday() >= 5:
                cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.025)
                cr.rectangle(x, 0, col, 24 * self.ALT_HORA)
                cr.fill()
        # linhas das horas
        for hora in range(25):
            y = hora * self.ALT_HORA + 0.5
            cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.10)
            cr.move_to(self.MARGEM, y)
            cr.line_to(larg, y)
            cr.stroke()
            if hora < 24:
                cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.04)
                cr.move_to(self.MARGEM, y + self.ALT_HORA / 2)
                cr.line_to(larg, y + self.ALT_HORA / 2)
                cr.stroke()
                if hora:
                    lay.set_text(D.hora_texto(datetime(2000, 1, 1, hora), h24) if h24 else
                                 f"{hora % 12 or 12} {'AM' if hora < 12 else 'PM'}", -1)
                    cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.5)
                    tw = lay.get_pixel_size()[0]
                    cr.move_to(self.MARGEM - 8 - tw, y - 6)
                    PangoCairo.show_layout(cr, lay)
        for i in range(n + 1):
            x = int(self.MARGEM + i * col) + 0.5
            cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.10)
            cr.move_to(x, 0)
            cr.line_to(x, 24 * self.ALT_HORA)
            cr.stroke()
        # eventos
        self.caixas = []
        lay_t = PangoCairo.create_layout(cr)
        lay_t.set_font_description(Pango.FontDescription.from_string("Sans Bold 8.5"))
        lay_t.set_ellipsize(Pango.EllipsizeMode.END)
        lay_h = PangoCairo.create_layout(cr)
        lay_h.set_font_description(Pango.FontDescription.from_string("JetBrains Mono 7"))
        lay_h.set_ellipsize(Pango.EllipsizeMode.END)
        for i, d in enumerate(self.dias):
            ini_dia = datetime.combine(d, datetime.min.time())
            fim_dia = ini_dia + timedelta(days=1)
            itens = [(max(s, ini_dia), min(e, fim_dia), ev, s) for s, e, ev in self.eventos.get(d, [])]
            for s, e, ev, s_real, c, nc in self._colunas([(a, b, ev, sr) for a, b, ev, sr in itens]):
                y = (s - ini_dia).total_seconds() / 3600 * self.ALT_HORA
                h = max(18, (e - s).total_seconds() / 3600 * self.ALT_HORA - 2)
                x = self.MARGEM + i * col + 2 + c * (col - 4) / nc
                wd = (col - 4) / nc - 2
                cc = rgba(cor_categoria(cfg, ev.get("categoria")))
                cr.set_source_rgba(cc.red, cc.green, cc.blue, 0.24)
                _rect_arredondado(cr, x, y + 1, wd, h, 4)
                cr.fill()
                cr.set_source_rgba(cc.red, cc.green, cc.blue, 1)
                cr.rectangle(x, y + 1, 3, h)
                cr.fill()
                cr.save()
                cr.rectangle(x, y, wd, h + 1)
                cr.clip()
                cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.95)
                lay_t.set_width(int(max(10, wd - 10) * Pango.SCALE))
                lay_t.set_text(ev.get("titulo") or "(sem título)", -1)
                cr.move_to(x + 7, y + 3)
                PangoCairo.show_layout(cr, lay_t)
                if h > 30:
                    lay_h.set_width(int(max(10, wd - 10) * Pango.SCALE))
                    t = f"{D.hora_texto(s_real, h24)} – {D.hora_texto(s_real + (e - s), h24)}"
                    if ev.get("local"):
                        t += " · " + ev["local"]
                    lay_h.set_text(t, -1)
                    cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.7)
                    cr.move_to(x + 7, y + 17)
                    PangoCairo.show_layout(cr, lay_h)
                cr.restore()
                self.caixas.append((x, y, wd, h, ev, s_real))
        # linha de agora
        agora = datetime.now()
        if hoje in self.dias:
            i = self.dias.index(hoje)
            y = (agora.hour * 60 + agora.minute) / 60 * self.ALT_HORA
            c = self.pagina.janela.cor("m_perigo")
            cr.set_source_rgba(c.red, c.green, c.blue, 1)
            cr.set_line_width(2)
            cr.move_to(self.MARGEM + i * col, y)
            cr.line_to(self.MARGEM + (i + 1) * col, y)
            cr.stroke()
            cr.arc(self.MARGEM + i * col, y, 4, 0, 2 * math.pi)
            cr.fill()
        return False

    def _no_evento(self, x, y):
        for bx, by, bw, bh, ev, ini in reversed(self.caixas):
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return ev, ini
        return None, None

    def _mover(self, w, e):
        ev, _ = self._no_evento(e.x, e.y)
        janela = w.get_window()
        if janela:
            janela.set_cursor(Gdk.Cursor.new_from_name(w.get_display(), "pointer" if ev else "default"))

    def _clique(self, w, e):
        if e.button != 1 or not self.dias:
            return False
        ev, ini = self._no_evento(e.x, e.y)
        if ev is not None:
            if e.type == Gdk.EventType.BUTTON_PRESS:
                GLib.idle_add(lambda: self.pagina.editar(ev, ini) and False)
            return True
        col = (w.get_allocated_width() - self.MARGEM) / max(1, len(self.dias))
        i = int((e.x - self.MARGEM) // col)
        if not (0 <= i < len(self.dias)):
            return False
        minutos = int(e.y / self.ALT_HORA * 60) // 30 * 30
        d = self.dias[i]
        if e.type == Gdk.EventType._2BUTTON_PRESS:
            inicio = datetime.combine(d, datetime.min.time()) + timedelta(minutes=minutos)
            GLib.idle_add(lambda: self.pagina.novo(inicio) and False)
        else:
            self.pagina.selecionar(d, redesenhar=False)
        return True


# ====================================================================== mini mês (visão ano)
class MiniMes(Gtk.DrawingArea):
    def __init__(self, pagina, ano, mes):
        super().__init__()
        self.pagina, self.ano, self.mes = pagina, ano, mes
        self.set_size_request(196, 178)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self._desenhar)
        self.connect("button-press-event", self._clique)

    def _geometria(self):
        w = self.get_allocated_width()
        cel = min(28, (w - 4) / 7)
        return cel, (w - cel * 7) / 2, 40

    def _dias(self):
        primeiro = self.pagina.janela.d["config"].get("primeiro_dia", 6)
        ini = _inicio_semana(date(self.ano, self.mes, 1), primeiro)
        return [ini + timedelta(days=k) for k in range(42)]

    def _desenhar(self, w, cr):
        cor = _cor_texto(w)
        jan = self.pagina.janela
        dest, perigo = jan.cor("m_destaque"), jan.cor("m_perigo")
        cel, x0, y0 = self._geometria()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription.from_string("Sans Bold 10"))
        lay.set_text(D.MESES[self.mes - 1].capitalize(), -1)
        cr.set_source_rgba(cor.red, cor.green, cor.blue, 1)
        cr.move_to(x0 + 4, 2)
        PangoCairo.show_layout(cr, lay)
        lay.set_font_description(Pango.FontDescription.from_string("JetBrains Mono 7"))
        primeiro = jan.d["config"].get("primeiro_dia", 6)
        for k in range(7):
            lay.set_text(D.DIAS_LETRA[(primeiro + k) % 7], -1)
            tw = lay.get_pixel_size()[0]
            cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.45)
            cr.move_to(x0 + k * cel + (cel - tw) / 2, 24)
            PangoCairo.show_layout(cr, lay)
        lay.set_font_description(Pango.FontDescription.from_string("Sans 8"))
        hoje = date.today()
        marcas = self.pagina.marcas_ano
        for k, d in enumerate(self._dias()):
            if d.month != self.mes:
                continue
            cx, cy = x0 + (k % 7) * cel + cel / 2, y0 + (k // 7) * (cel - 6) + (cel - 6) / 2
            if d == hoje:
                cr.set_source_rgba(dest.red, dest.green, dest.blue, 1)
                cr.arc(cx, cy, cel / 2 - 3, 0, 2 * math.pi)
                cr.fill()
                sobre = jan.cor("m_sobre_destaque")
                cr.set_source_rgba(sobre.red, sobre.green, sobre.blue, 1)
            elif d in self.pagina.feriados_ano:
                cr.set_source_rgba(perigo.red, perigo.green, perigo.blue, 1)
            else:
                cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.55 if d.weekday() >= 5 else 0.88)
            lay.set_text(str(d.day), -1)
            tw, th = lay.get_pixel_size()
            cr.move_to(cx - tw / 2, cy - th / 2)
            PangoCairo.show_layout(cr, lay)
            if d in marcas and d != hoje:
                cc = rgba(marcas[d])
                cr.set_source_rgba(cc.red, cc.green, cc.blue, 1)
                cr.arc(cx, cy + th / 2 + 1, 1.6, 0, 2 * math.pi)
                cr.fill()
        return False

    def _clique(self, w, e):
        cel, x0, y0 = self._geometria()
        if e.y < y0 - 18:
            self.pagina.ir(date(self.ano, self.mes, 1), "mes")
            return True
        col, lin = int((e.x - x0) // cel), int((e.y - y0) // (cel - 6))
        if 0 <= col < 7 and 0 <= lin < 6:
            d = self._dias()[lin * 7 + col]
            if d.month == self.mes:
                self.pagina.ir(d, "dia")
        return True


# ====================================================================== página
class Calendario(Gtk.Box):
    def __init__(self, janela):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.janela = janela
        self.foco = date.today()
        self.visao = janela.d["config"].get("visao", "mes")
        if self.visao not in dict(VISOES):
            self.visao = "mes"
        self.marcas_ano, self.feriados_ano = {}, {}
        self._rolou = False

        topo = Gtk.Box(spacing=8)
        nav = classe(Gtk.Box(), "linked")
        for icone, dica, passo in (("go-previous-symbolic", "Anterior (PgUp)", -1), (None, "Hoje (T)", 0),
                                   ("go-next-symbolic", "Próximo (PgDn)", 1)):
            b = classe(Gtk.Button(label="HOJE") if icone is None else
                       Gtk.Button(image=Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.MENU)), "ga-contorno")
            b.set_tooltip_text(dica)
            b.set_can_focus(False)
            b.connect("clicked", lambda _b, p=passo: self.andar(p))
            nav.pack_start(b, False, False, 0)
        topo.pack_start(nav, False, False, 0)
        self.titulo = rotulo("", "ga-titulo")
        topo.pack_start(self.titulo, False, False, 6)
        novo = classe(Gtk.Button(label="+  EVENTO"), "ga-principal")
        novo.set_tooltip_text("Novo evento (Ctrl+N)")
        novo.set_can_focus(False)
        novo.connect("clicked", lambda *_: self.novo())
        topo.pack_end(novo, False, False, 0)
        caixa_v, self.chips_visao = chips(VISOES, self.visao, self.mudar_visao)
        topo.pack_end(caixa_v, False, False, 0)
        self.pack_start(topo, False, False, 0)

        corpo = Gtk.Box(spacing=12)
        self.pack_start(corpo, True, True, 0)
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=100)
        corpo.pack_start(self.pilha, True, True, 0)

        # mês
        self.grade_mes = classe(Gtk.Grid(column_homogeneous=True, row_homogeneous=False), "ga-mes")
        self.pilha.add_named(self.grade_mes, "mes")
        # dia / semana
        horas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.cab_horas = Gtk.Grid(column_homogeneous=True)
        cab = Gtk.Box()
        espaco = Gtk.Box()
        espaco.set_size_request(GradeHoras.MARGEM, -1)
        cab.pack_start(espaco, False, False, 0)
        cab.pack_start(self.cab_horas, True, True, 0)
        horas.pack_start(cab, False, False, 0)
        self.rolagem_horas = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.grade_horas = GradeHoras(self)
        self.rolagem_horas.add(self.grade_horas)
        horas.pack_start(self.rolagem_horas, True, True, 0)
        classe(horas, "ga-card", "sem-respiro")
        self.pilha.add_named(horas, "horas")
        # ano
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.grade_ano = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                     min_children_per_line=2, max_children_per_line=4, column_spacing=8,
                                     row_spacing=8)
        rol.add(self.grade_ano)
        self.pilha.add_named(rol, "ano")

        # lateral: dia escolhido, próximos e categorias
        rol_lat = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol_lat.set_size_request(236, -1)
        lat = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        rol_lat.add(lat)
        corpo.pack_start(rol_lat, False, False, 0)
        self.cartao_dia = cartao(destaque=True)
        self.rot_dia = rotulo("", "ga-rotulo")
        self.cartao_dia.pack_start(self.rot_dia, False, False, 0)
        self.lista_dia = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.cartao_dia.pack_start(self.lista_dia, False, False, 0)
        lat.pack_start(self.cartao_dia, False, False, 0)
        c = cartao("Próximos")
        self.lista_prox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c.pack_start(self.lista_prox, False, False, 0)
        lat.pack_start(c, False, False, 0)
        c = cartao("Categorias")
        self.lista_cat = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        c.pack_start(self.lista_cat, False, False, 0)
        lat.pack_start(c, False, False, 0)
        self.lateral = rol_lat

    def tique(self):
        pass

    # ---------------------------------------------------------------- navegação
    def mudar_visao(self, v):
        self.visao = v
        marcar_chip(self.chips_visao, v)
        self.janela.alterar(lambda d: d["config"].__setitem__("visao", v), recarregar=False)
        self.atualizar()

    def ir(self, d, visao=None):
        self.foco = d
        if visao:
            self.mudar_visao(visao)
        else:
            self.atualizar()

    def andar(self, passo):
        if passo == 0:
            self.foco = date.today()
        elif self.visao == "dia":
            self.foco += timedelta(days=passo)
        elif self.visao == "semana":
            self.foco += timedelta(days=7 * passo)
        elif self.visao == "mes":
            m = self.foco.month - 1 + passo
            ano, mes = self.foco.year + m // 12, m % 12 + 1
            self.foco = date(ano, mes, min(self.foco.day, calendar.monthrange(ano, mes)[1]))
        else:
            ano = self.foco.year + passo
            self.foco = date(ano, self.foco.month, min(self.foco.day, calendar.monthrange(ano, self.foco.month)[1]))
        self.atualizar()

    def selecionar(self, d, redesenhar=True):
        mudou_mes = d.month != self.foco.month
        self.foco = d
        if redesenhar or mudou_mes:
            self.atualizar()
        else:
            self._lateral()

    # ---------------------------------------------------------------- dados
    def _ocultas(self):
        return self.janela.d["config"].get("categorias_ocultas", [])

    def _eventos_por_dia(self, a, b):
        """{date: [(inicio, fim, ev)]} com eventos que tocam cada dia de a até b (date, exclusive)."""
        r = {}
        ini, fim = datetime.combine(a, datetime.min.time()), datetime.combine(b, datetime.min.time())
        for s, e, ev in D.eventos_entre(self.janela.d, ini, fim, self._ocultas()):
            d = max(s.date(), a)
            ultimo = (e - timedelta(microseconds=1)).date()
            while d <= ultimo and d < b:
                r.setdefault(d, []).append((s, e, ev))
                d += timedelta(days=1)
        return r

    def _especiais_entre(self, a, b):
        r = {}
        for es in self.janela.d["especiais"]:
            for ano in range(a.year, b.year + 1):
                try:
                    d = date(ano, int(es["mes"]), int(es["dia"]))
                except (ValueError, KeyError):
                    continue
                if a <= d < b:
                    r.setdefault(d, []).append(es)
        return r

    def _lembretes_entre(self, a, b):
        r = {}
        for lb in self.janela.d["lembretes"]:
            q = D.ler_dt(lb.get("quando"))
            if q and not lb.get("concluido") and a <= q.date() < b:
                r.setdefault(q.date(), []).append(lb)
        return r

    # ---------------------------------------------------------------- desenho
    def atualizar(self):
        cfg = self.janela.d["config"]
        h24 = cfg.get("formato_24h", True)
        if self.visao == "mes":
            self.titulo.set_text(f"{D.MESES[self.foco.month - 1].capitalize()} {self.foco.year}")
            self.pilha.set_visible_child_name("mes")
            self._mes(cfg, h24)
        elif self.visao in ("semana", "dia"):
            if self.visao == "semana":
                ini = _inicio_semana(self.foco, cfg.get("primeiro_dia", 6))
                dias = [ini + timedelta(days=k) for k in range(7)]
                a, b = dias[0], dias[-1]
                if a.month == b.month:
                    self.titulo.set_text(f"{a.day} – {b.day} de {D.MESES[b.month - 1]} de {b.year}")
                else:
                    self.titulo.set_text(f"{a.day} de {D.MESES_CURTOS[a.month - 1]} – {b.day} de "
                                         f"{D.MESES_CURTOS[b.month - 1]} de {b.year}")
            else:
                dias = [self.foco]
                self.titulo.set_text(D.data_extensa(self.foco).capitalize())
            self.pilha.set_visible_child_name("horas")
            self._horas(dias, cfg, h24)
        else:
            self.titulo.set_text(str(self.foco.year))
            self.pilha.set_visible_child_name("ano")
            self._ano(cfg)
        self._lateral()

    def _pilula(self, texto, cat, acao, dica=None):
        b = classe(Gtk.Button(), "ga-pill", "cat-" + cat)
        r = rotulo(texto, ellipsize=True)
        b.add(r)
        b.set_can_focus(False)
        if dica:
            b.set_tooltip_text(dica)
        b.connect("clicked", lambda *_: acao())
        return b

    def _mes(self, cfg, h24):
        g = self.grade_mes
        limpar(g)
        primeiro = cfg.get("primeiro_dia", 6)
        for k in range(7):
            r = rotulo(D.DIAS_CURTOS[(primeiro + k) % 7].upper(), "ga-rotulo", xalign=0.0)
            r.set_margin_start(8)
            r.set_margin_bottom(4)
            g.attach(r, k, 0, 1, 1)
        ini = _inicio_semana(date(self.foco.year, self.foco.month, 1), primeiro)
        ultimo = date(self.foco.year, self.foco.month, calendar.monthrange(self.foco.year, self.foco.month)[1])
        semanas = ((ultimo - ini).days // 7) + 1
        fim = ini + timedelta(days=7 * semanas)
        evs = self._eventos_por_dia(ini, fim)
        fer = D.feriados_entre(ini, fim, cfg)
        esp = self._especiais_entre(ini, fim)
        lbs = self._lembretes_entre(ini, fim)
        hoje = date.today()
        for k in range(7 * semanas):
            d = ini + timedelta(days=k)
            cel = classe(Gtk.EventBox(), "ga-celula")
            if d.month != self.foco.month:
                classe(cel, "fora")
            if d == self.foco:
                classe(cel, "escolhido")
            caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            caixa.set_size_request(-1, 92)
            cel.add(caixa)
            topo = Gtk.Box(spacing=4)
            num = rotulo(str(d.day), "ga-num")
            if d == hoje:
                classe(num, "hoje")
            topo.pack_start(num, False, False, 0)
            if d in fer:
                nome, tipo = fer[d][0]
                f = rotulo(nome, "ga-feriado" if tipo != "comemorativa" else "ga-comemorativa", ellipsize=True)
                f.set_tooltip_text("\n".join(n for n, _t in fer[d]))
                topo.pack_start(f, True, True, 0)
            caixa.pack_start(topo, False, False, 0)
            itens = []
            for es in esp.get(d, []):
                itens.append(("★ " + es["nome"], "especial", lambda es=es: self.janela.abrir_item("especial", es)))
            for s, e, ev in evs.get(d, []):
                quando = "" if ev.get("dia_inteiro") or s.date() < d else D.hora_texto(s, h24) + " "
                itens.append((quando + (ev.get("titulo") or "(sem título)"), ev.get("categoria") or "outros",
                              lambda ev=ev, s=s: self.editar(ev, s)))
            for lb in lbs.get(d, []):
                q = D.ler_dt(lb["quando"])
                itens.append(("◷ " + D.hora_texto(q, h24) + " " + lb.get("titulo", ""), "lembrete",
                              lambda lb=lb: self.janela.abrir_item("lembrete", lb)))
            for texto, cat, acao in itens[:MAX_NA_CELULA]:
                caixa.pack_start(self._pilula(texto, cat, acao, texto), False, False, 0)
            if len(itens) > MAX_NA_CELULA:
                mais = classe(Gtk.Button(label=f"+{len(itens) - MAX_NA_CELULA} mais"), "ga-mais")
                mais.set_can_focus(False)
                mais.connect("clicked", lambda _b, d=d: self.ir(d, "dia"))
                caixa.pack_start(mais, False, False, 0)
            cel.connect("button-press-event", self._clique_celula, d)
            g.attach(cel, k % 7, 1 + k // 7, 1, 1)
        g.show_all()

    def _clique_celula(self, _w, e, d):
        if e.button != 1:
            return False
        if e.type == Gdk.EventType._2BUTTON_PRESS:
            GLib.idle_add(lambda: self.novo(datetime.combine(d, datetime.min.time()).replace(hour=9)) and False)
        else:
            self.selecionar(d)
        return True

    def _horas(self, dias, cfg, h24):
        limpar(self.cab_horas)
        evs = self._eventos_por_dia(dias[0], dias[-1] + timedelta(days=1))
        fer = D.feriados_entre(dias[0], dias[-1], cfg)
        esp = self._especiais_entre(dias[0], dias[-1] + timedelta(days=1))
        com_hora = {}
        hoje = date.today()
        for i, d in enumerate(dias):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.set_margin_start(3)
            col.set_margin_end(3)
            col.set_margin_bottom(6)
            cab = Gtk.Box(spacing=6)
            cab.pack_start(rotulo(D.DIAS_CURTOS[d.weekday()].upper(), "ga-rotulo"), False, False, 0)
            n = rotulo(str(d.day), "ga-num-grande")
            if d == hoje:
                classe(n, "hoje")
            cab.pack_start(n, False, False, 0)
            ev_cab = Gtk.EventBox()
            ev_cab.add(cab)
            ev_cab.connect("button-press-event", lambda _w, _e, d=d: self.ir(d, "dia") or True)
            col.pack_start(ev_cab, False, False, 0)
            for nome, tipo in fer.get(d, []):
                col.pack_start(self._pilula(nome, "feriado" if tipo != "comemorativa" else "comemorativa",
                                            lambda: None), False, False, 0)
            for es in esp.get(d, []):
                col.pack_start(self._pilula("★ " + es["nome"], "especial",
                                            lambda es=es: self.janela.abrir_item("especial", es)), False, False, 0)
            com_hora[d] = []
            for s, e, ev in evs.get(d, []):
                if ev.get("dia_inteiro") or (e - s) >= timedelta(hours=24):
                    col.pack_start(self._pilula(ev.get("titulo") or "(sem título)", ev.get("categoria") or "outros",
                                                lambda ev=ev, s=s: self.editar(ev, s)), False, False, 0)
                else:
                    com_hora[d].append((s, e, ev))
            self.cab_horas.attach(col, i, 0, 1, 1)
        self.cab_horas.show_all()
        self.grade_horas.definir(dias, com_hora)
        if not self._rolou:
            self._rolou = True
            GLib.idle_add(self._rolar_para_manha)

    def _rolar_para_manha(self):
        adj = self.rolagem_horas.get_vadjustment()
        agora = datetime.now()
        alvo = max(0, (min(agora.hour, 17) - 1.5)) if self.foco == date.today() else 7
        adj.set_value(alvo * GradeHoras.ALT_HORA)
        return False

    def _ano(self, cfg):
        limpar(self.grade_ano)
        ano = self.foco.year
        a, b = date(ano, 1, 1), date(ano + 1, 1, 1)
        self.marcas_ano = {}
        for d, itens in self._eventos_por_dia(a, b).items():
            self.marcas_ano[d] = cor_categoria(cfg, itens[0][2].get("categoria"))
        for d in self._especiais_entre(a, b):
            self.marcas_ano.setdefault(d, D.COR_ESPECIAL)
        self.feriados_ano = {d: v for d, v in D.feriados_entre(a, b - timedelta(days=1), cfg).items()
                             if any(t != "comemorativa" for _n, t in v)}
        for mes in range(1, 13):
            c = classe(Gtk.Box(), "ga-card", "sem-respiro")
            c.pack_start(MiniMes(self, ano, mes), True, True, 0)
            self.grade_ano.add(c)
        self.grade_ano.show_all()

    def _lateral(self):
        cfg = self.janela.d["config"]
        h24 = cfg.get("formato_24h", True)
        d = self.foco
        self.rot_dia.set_text((("HOJE · " if d == date.today() else "") + D.data_extensa(d, com_ano=False)).upper())
        limpar(self.lista_dia)
        itens = []
        for nome, tipo in D.feriados_entre(d, d, cfg).get(d, []):
            itens.append((None, nome, "feriado" if tipo != "comemorativa" else "comemorativa", None))
        for es in self._especiais_entre(d, d + timedelta(days=1)).get(d, []):
            falta, anos = D.texto_especial(es, d)
            itens.append((None, "★ " + es["nome"] + (f" ({anos})" if anos else ""), "especial",
                          lambda es=es: self.janela.abrir_item("especial", es)))
        for s, e, ev in self._eventos_por_dia(d, d + timedelta(days=1)).get(d, []):
            quando = "Dia inteiro" if ev.get("dia_inteiro") else f"{D.hora_texto(s, h24)} – {D.hora_texto(e, h24)}"
            itens.append((quando, ev.get("titulo") or "(sem título)", ev.get("categoria") or "outros",
                          lambda ev=ev, s=s: self.editar(ev, s)))
        for lb in self._lembretes_entre(d, d + timedelta(days=1)).get(d, []):
            itens.append((D.hora_texto(D.ler_dt(lb["quando"]), h24), "◷ " + lb.get("titulo", ""), "lembrete",
                          lambda lb=lb: self.janela.abrir_item("lembrete", lb)))
        if not itens:
            vazio = rotulo("Nada marcado. Clique duas vezes num dia para criar um evento.", "ga-fraco", wrap=True)
            vazio.set_max_width_chars(26)
            self.lista_dia.pack_start(vazio, False, False, 0)
        for quando, titulo, cat, acao in itens:
            self.lista_dia.pack_start(self._item_lateral(quando, titulo, cat, acao), False, False, 0)
        self.lista_dia.show_all()

        limpar(self.lista_prox)
        prox = D.proximos(self.janela.d, n=8)
        if not prox:
            self.lista_prox.pack_start(rotulo("Nenhum compromisso nos próximos 30 dias.", "ga-fraco", wrap=True),
                                       False, False, 0)
        for quando, tipo, item in prox:
            if tipo == "evento":
                sub = D.dia_relativo(quando.date()) + ("" if item.get("dia_inteiro") else
                                                       " · " + D.hora_texto(quando, h24))
                self.lista_prox.pack_start(self._item_lateral(sub, item.get("titulo") or "(sem título)",
                                                              item.get("categoria") or "outros",
                                                              lambda ev=item, s=quando: self.editar(ev, s)),
                                           False, False, 0)
            elif tipo == "lembrete":
                self.lista_prox.pack_start(self._item_lateral(
                    D.dia_relativo(quando.date()) + " · " + D.hora_texto(quando, h24), "◷ " + item.get("titulo", ""),
                    "lembrete", lambda lb=item: self.janela.abrir_item("lembrete", lb)), False, False, 0)
            else:
                self.lista_prox.pack_start(self._item_lateral(
                    D.dia_relativo(quando.date()), "★ " + item.get("nome", ""), "especial",
                    lambda es=item: self.janela.abrir_item("especial", es)), False, False, 0)
        self.lista_prox.show_all()

        limpar(self.lista_cat)
        ocultas = set(cfg.get("categorias_ocultas", []))
        extra = [{"id": G.CATEGORIA, "nome": "Google Agenda"}] if G.ligada() else []
        for c in cfg.get("categorias", []) + extra:
            ch = Gtk.CheckButton()
            ch.set_active(c["id"] not in ocultas)
            caixa = Gtk.Box(spacing=8)
            caixa.pack_start(classe(Gtk.Box(), "ga-ponto", "cat-" + c["id"]), False, False, 0)
            caixa.pack_start(rotulo(c["nome"]), False, False, 0)
            ch.add(caixa)
            ch.set_can_focus(False)
            ch.connect("toggled", self._filtro, c["id"])
            self.lista_cat.pack_start(ch, False, False, 0)
        self.lista_cat.show_all()

    def _item_lateral(self, quando, titulo, cat, acao):
        b = classe(Gtk.Button(), "ga-item-lateral")
        b.set_can_focus(False)
        caixa = Gtk.Box(spacing=8)
        barra = classe(Gtk.Box(), "ga-barrinha", "cat-" + cat)
        caixa.pack_start(barra, False, False, 0)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        textos.pack_start(rotulo(titulo, "ga-item-titulo", ellipsize=True), False, False, 0)
        if quando:
            textos.pack_start(rotulo(quando, "ga-item-sub"), False, False, 0)
        caixa.pack_start(textos, True, True, 0)
        b.add(caixa)
        if acao:
            b.connect("clicked", lambda *_: acao())
        else:
            b.set_sensitive(True)
        return b

    def _filtro(self, ch, cat):
        def f(d):
            oc = set(d["config"].get("categorias_ocultas", []))
            if ch.get_active():
                oc.discard(cat)
            else:
                oc.add(cat)
            d["config"]["categorias_ocultas"] = sorted(oc)
        self.janela.alterar(f)

    # ---------------------------------------------------------------- eventos
    def novo(self, inicio=None):
        if inicio is None:
            agora = datetime.now()
            base = self.foco if self.foco != date.today() else agora.date()
            hora = (agora.hour + 1) if base == agora.date() and agora.hour < 23 else 9
            inicio = datetime.combine(base, datetime.min.time()).replace(hour=hora)
        editar_evento(self.janela, None, inicio)

    def editar(self, ev, ocorrencia=None):
        editar_evento(self.janela, ev, ocorrencia)

    def tecla(self, nome, ctrl):
        if ctrl:
            return False
        mapa = {"t": 0, "Page_Up": -1, "Page_Down": 1, "Left": -1, "Right": 1}
        if nome in mapa and not isinstance(self.janela.get_focus(), Gtk.Entry):
            self.andar(mapa[nome])
            return True
        visoes = {"d": "dia", "s": "semana", "m": "mes", "a": "ano"}
        if nome in visoes and not isinstance(self.janela.get_focus(), Gtk.Entry):
            self.mudar_visao(visoes[nome])
            return True
        return False


# ====================================================================== diálogo de evento
def editar_evento(janela, ev=None, inicio=None):
    """Cria (ev=None) ou edita um evento. inicio: datetime da ocorrência clicada ou do novo evento."""
    if ev and "google" in ev:
        return mostrar_do_google(janela, ev)
    cfg = janela.d["config"]
    novo = ev is None
    if novo:
        ini = inicio or datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        ev = {"titulo": "", "inicio": ini.isoformat(timespec="minutes"),
              "fim": (ini + timedelta(hours=1)).isoformat(timespec="minutes"), "dia_inteiro": False, "local": "",
              "descricao": "", "categoria": cfg["categorias"][0]["id"] if cfg["categorias"] else "outros",
              "aviso": cfg.get("aviso_evento", 15), "rec": {}, "excecoes": []}
    ini, fim = D.ler_dt(ev["inicio"]), D.ler_dt(ev.get("fim")) or D.ler_dt(ev["inicio"])
    dlg, g = dialogo(janela, "Novo evento" if novo else "Editar evento", excluir=not novo, largura=520)
    titulo = classe(Gtk.Entry(text=ev.get("titulo", ""), placeholder_text="Título do evento"), "ga-campo", "ga-grande")
    titulo.set_activates_default(True)
    g.attach(titulo, 0, 0, 3, 1)
    dia_inteiro = Gtk.Switch(active=bool(ev.get("dia_inteiro")), halign=Gtk.Align.START)
    linha(g, 1, "Dia inteiro", dia_inteiro)
    c_ini, c_fim = CampoData(ini.date()), CampoData(fim.date())
    h_ini, h_fim = CampoHora(ini.hour, ini.minute), CampoHora(fim.hour, fim.minute)
    lin_ini, lin_fim = Gtk.Box(spacing=8), Gtk.Box(spacing=8)
    lin_ini.pack_start(c_ini, False, False, 0)
    lin_ini.pack_start(h_ini, False, False, 0)
    lin_fim.pack_start(c_fim, False, False, 0)
    lin_fim.pack_start(h_fim, False, False, 0)
    linha(g, 2, "Começa", lin_ini)
    linha(g, 3, "Termina", lin_fim)
    local = classe(Gtk.Entry(text=ev.get("local", ""), placeholder_text="Endereço, sala ou link"), "ga-campo")
    linha(g, 4, "Local", local)
    cat = combo([(c["id"], c["nome"]) for c in cfg["categorias"]], ev.get("categoria"))
    linha(g, 5, "Categoria", cat)
    rec = ev.get("rec") or {}
    caixa_rec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    freq = combo(D.FREQS, rec.get("freq") or "")
    lin_int = Gtk.Box(spacing=6)
    intervalo = classe(Gtk.SpinButton.new_with_range(1, 99, 1), "ga-campo")
    intervalo.set_value(int(rec.get("intervalo") or 1))
    rot_int = rotulo("", "ga-sub")
    lin_int.pack_start(rotulo("A cada", "ga-sub"), False, False, 0)
    lin_int.pack_start(intervalo, False, False, 0)
    lin_int.pack_start(rot_int, False, False, 0)
    dias_caixa, dias_bt = dias_da_semana(rec.get("dias") or [ini.weekday()])
    termina = combo([("nunca", "Sem data para acabar"), ("ate", "Até uma data"), ("vezes", "Depois de algumas vezes")],
                    "ate" if rec.get("ate") else ("vezes" if rec.get("vezes") else "nunca"))
    ate = CampoData(D.ler_dt(rec["ate"]).date() if rec.get("ate") else ini.date() + timedelta(days=90))
    vezes = classe(Gtk.SpinButton.new_with_range(1, 999, 1), "ga-campo")
    vezes.set_value(int(rec.get("vezes") or 10))
    lin_term = Gtk.Box(spacing=6)
    lin_term.pack_start(termina, False, False, 0)
    lin_term.pack_start(ate, False, False, 0)
    lin_term.pack_start(vezes, False, False, 0)
    for w in (freq, lin_int, dias_caixa, lin_term):
        caixa_rec.pack_start(w, False, False, 0)
    linha(g, 6, "Repetir", caixa_rec)
    aviso = combo(D.AVISOS, int(ev.get("aviso", -1)))
    linha(g, 7, "Avisar", aviso)
    desc = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=6, right_margin=6, top_margin=4)
    desc.get_buffer().set_text(ev.get("descricao", ""))
    rol = classe(Gtk.ScrolledWindow(), "ga-campo-texto")
    rol.set_size_request(-1, 70)
    rol.add(desc)
    linha(g, 8, "Notas", rol)
    erro = rotulo("", "ga-erro")
    g.attach(erro, 0, 9, 3, 1)

    def ajustar(*_):
        di = dia_inteiro.get_active()
        h_ini.set_visible(not di)
        h_fim.set_visible(not di)
        f = freq.get_active_id()
        lin_int.set_visible(bool(f))
        lin_term.set_visible(bool(f))
        dias_caixa.set_visible(f == "semanal")
        rot_int.set_text({"diaria": "dia(s)", "semanal": "semana(s)", "mensal": "mês(es)", "anual": "ano(s)"}.get(f, ""))
        ate.set_visible(termina.get_active_id() == "ate")
        vezes.set_visible(termina.get_active_id() == "vezes")

    def ini_mudou(*_):
        # mantém a duração quando o início muda
        try:
            novo_ini = datetime.combine(c_ini.obter(), datetime.min.time()).replace(hour=h_ini.obter()[0],
                                                                                    minute=h_ini.obter()[1])
        except ValueError:
            return
        dur = (fim - ini) if fim > ini else timedelta(hours=1)
        nf = novo_ini + dur
        c_fim.definir(nf.date())
        h_fim.definir(nf.hour, nf.minute)
    for w in (dia_inteiro,):
        w.connect("notify::active", ajustar)
    freq.connect("changed", ajustar)
    termina.connect("changed", ajustar)
    c_ini.entrada.connect("changed", ini_mudou)
    h_ini.h.connect("value-changed", ini_mudou)
    h_ini.m.connect("value-changed", ini_mudou)
    dlg.show_all()
    ajustar()
    titulo.grab_focus()

    while True:
        r = dlg.run()
        if r == 2:
            ocorr = inicio.date() if inicio else None
            if (ev.get("rec") or {}).get("freq") and ocorr:
                escolha = _perguntar_serie(dlg)
                if escolha is None:
                    continue
                if escolha == "uma":
                    def so_uma(d):
                        x = D.achar(d["eventos"], ev["id"])
                        if x is not None:
                            x.setdefault("excecoes", []).append(ocorr.isoformat())
                    janela.alterar(so_uma)
                    break
            elif not confirmar(dlg, "Excluir este evento?", ev.get("titulo", "")):
                continue
            janela.alterar(lambda d: D.apagar_item(d, "eventos", ev["id"]))
            break
        if r != Gtk.ResponseType.OK:
            break
        try:
            di = dia_inteiro.get_active()
            a, b = c_ini.obter(), c_fim.obter()
            ha = (0, 0) if di else h_ini.obter()
            hb = (0, 0) if di else h_fim.obter()
            s = datetime.combine(a, datetime.min.time()).replace(hour=ha[0], minute=ha[1])
            e = datetime.combine(b, datetime.min.time()).replace(hour=hb[0], minute=hb[1])
            if e < s:
                raise ValueError("O fim está antes do começo.")
            if not di and e == s:
                e = s + timedelta(minutes=30)
            f = freq.get_active_id() or ""
            nova_rec = {}
            if f:
                nova_rec = {"freq": f, "intervalo": int(intervalo.get_value())}
                if f == "semanal":
                    nova_rec["dias"] = [i for i, bt in enumerate(dias_bt) if bt.get_active()] or [s.weekday()]
                if termina.get_active_id() == "ate":
                    nova_rec["ate"] = ate.obter().isoformat()
                elif termina.get_active_id() == "vezes":
                    nova_rec["vezes"] = int(vezes.get_value())
        except ValueError as x:
            erro.set_text(str(x))
            continue
        buf = desc.get_buffer()
        item = dict(ev)
        item.update({"titulo": titulo.get_text().strip() or "(sem título)", "dia_inteiro": di,
                     "inicio": s.date().isoformat() if di else s.isoformat(timespec="minutes"),
                     "fim": e.date().isoformat() if di else e.isoformat(timespec="minutes"),
                     "local": local.get_text().strip(), "categoria": cat.get_active_id(),
                     "aviso": int(aviso.get_active_id()), "rec": nova_rec,
                     "descricao": buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)})
        if novo:
            item["id"] = D.novo_id()
        janela.alterar(lambda d: D.trocar_item(d, "eventos", item))
        break
    dlg.destroy()


def mostrar_do_google(janela, ev):
    """Evento do Google Agenda: só leitura, com o atalho para mudar no site."""
    h24 = janela.d["config"].get("formato_24h", True)
    ini, fim = D.ler_dt(ev["inicio"]), D.ler_dt(ev["fim"])
    dlg, g = dialogo(janela, "Evento do Google Agenda", "Abrir no Google Agenda", largura=500)
    dlg.get_widget_for_response(Gtk.ResponseType.CANCEL).set_label("Fechar")
    g.attach(rotulo(ev["titulo"], "ga-titulo", wrap=True), 0, 0, 3, 1)
    quando = D.data_extensa(ini.date())
    if ev.get("dia_inteiro"):
        quando += " · dia inteiro" if fim.date() == ini.date() else f" até {D.data_extensa(fim.date())}"
    elif fim.date() == ini.date():
        quando += f" · {D.hora_texto(ini, h24)} – {D.hora_texto(fim, h24)}"
    else:
        quando += f" {D.hora_texto(ini, h24)} até {D.data_extensa(fim.date())} {D.hora_texto(fim, h24)}"
    n = 1
    for nome, texto in (("Quando", quando), ("Local", ev.get("local")), ("Agenda", ev.get("google")),
                        ("Notas", (ev.get("descricao") or "")[:1500])):
        if texto:
            r = rotulo(texto, wrap=True)
            r.set_selectable(True)
            r.set_can_focus(False)
            r.set_max_width_chars(48)
            linha(g, n, nome, r)
            n += 1
    g.attach(rotulo("Para mudar ou apagar, abra no Google Agenda. A mudança aparece aqui na próxima busca.",
                    "ga-fraco", wrap=True), 0, n, 3, 1)
    dlg.show_all()
    if dlg.run() == Gtk.ResponseType.OK:
        Gtk.show_uri_on_window(janela, G.endereco_no_site(ev, ini), Gdk.CURRENT_TIME)
    dlg.destroy()


def _perguntar_serie(pai):
    d = Gtk.MessageDialog(transient_for=pai, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text="Este evento se repete")
    classe(d, "ga", "opaco")
    d.format_secondary_text("Excluir só esta vez ou todas as repetições?")
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    d.add_button("Só esta", 1)
    classe(d.add_button("Todas", 2), "ga-perigo")
    r = d.run()
    d.destroy()
    return {1: "uma", 2: "todas"}.get(r)
