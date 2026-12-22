"""Desenho das marcas (seta, caixa, texto…) com cairo e Pango: o mesmo traço no véu, no editor e na foto.

Antes cada lugar desenhava de um jeito e a foto final saía do PIL, sem suavização (borda serrilhada) e sem
efeito. Aqui tudo passa por um só desenhista, suavizado, com as cores vivas e os efeitos do Gurim.

Uma marca é um dict:
    f       ferramenta (ver FERRAMENTAS)
    pts     [[x, y], ...] no espaço de quem desenha (tela, no véu; pixels da foto, no editor)
    cor     [r, g, b]
    esp     espessura em pixels
    efeito  "nenhum" | "sombra" | "contorno" | "brilho"
    texto, fonte, tam   (texto)          n   (número)          modo  "pixelar" | "desfoque" | "censura"  (borrar)
"""
from __future__ import annotations

import math
import unicodedata

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_foreign("cairo")
from gi.repository import Pango, PangoCairo  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

FERRAMENTAS = ("selecao", "seta", "linha", "retangulo", "circulo", "caneta", "marca", "realce", "borrar",
               "texto", "numero")
# Cores vivas do Gurim: vermelho, amarelo do motor, azul, verde, rosa, branco e o marinho do sistema.
CORES = ((255, 59, 71), (246, 184, 0), (47, 140, 255), (34, 211, 107), (255, 79, 216), (255, 255, 255),
         (10, 20, 48))
EFEITOS = (("sombra", "Sombra"), ("contorno", "Contorno"), ("brilho", "Brilho"), ("nenhum", "Sem efeito"))
MODOS_BORRAR = (("pixelar", "Pixelar"), ("desfoque", "Desfoque"), ("censura", "Censura"))
FONTES_PREFERIDAS = ("Inter", "Inter Display", "JetBrains Mono", "DejaVu Serif", "Comic Sans MS", "DejaVu Sans",
                     "Noto Sans", "Liberation Sans")
ESPESSURA_MIN, ESPESSURA_MAX = 1, 40
TEXTO_MIN, TEXTO_MAX = 10, 160
ESTILO_PADRAO = {"cor": list(CORES[0]), "esp": 5, "efeito": "sombra", "fonte": "Inter", "tam": 28,
                 "modo": "pixelar"}
_FONTES: list[str] | None = None


def fontes() -> list[str]:
    """As fontes da lista que existem neste computador (na ordem da lista)."""
    global _FONTES
    if _FONTES is None:
        try:
            nomes = {f.get_name() for f in PangoCairo.FontMap.get_default().list_families()}
        except Exception:
            nomes = set()
        _FONTES = [f for f in FONTES_PREFERIDAS if f in nomes] or ["Sans"]
    return _FONTES


def limpar_texto(texto: str) -> str:
    """Tira caracteres de controle e invisíveis (viravam um quadrado na foto)."""
    return "".join(c for c in texto if c == "\n" or not unicodedata.category(c).startswith("C"))


def raio_numero(m: dict) -> float:
    return 10 + float(m.get("esp", 5)) * 2.2


def ponta_seta(a, b, esp: float):
    """Triângulo da ponta: (bico, esquerda, direita, base) — a base é onde a haste termina."""
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    tam = 10 + esp * 3
    abre = 0.42
    esq = (b[0] - tam * math.cos(ang - abre), b[1] - tam * math.sin(ang - abre))
    dir_ = (b[0] - tam * math.cos(ang + abre), b[1] - tam * math.sin(ang + abre))
    base = (b[0] - tam * 0.82 * math.cos(ang), b[1] - tam * 0.82 * math.sin(ang))
    return (b[0], b[1]), esq, dir_, base


def _claro(cor) -> bool:
    r, g, b = cor
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 150


def _caixa(m):
    (ax, ay), (bx, by) = m["pts"][0], m["pts"][-1]
    x0, x1 = sorted((float(ax), float(bx)))
    y0, y1 = sorted((float(ay), float(by)))
    return x0, y0, x1, y1


def _layout(cr, m, cursor: bool = False):
    lay = PangoCairo.create_layout(cr)
    desc = Pango.FontDescription.from_string(m.get("fonte") or "Inter")
    desc.set_weight(Pango.Weight.SEMIBOLD)
    desc.set_absolute_size(max(1.0, float(m.get("tam", 28))) * Pango.SCALE)
    lay.set_font_description(desc)
    texto = limpar_texto(str(m.get("texto", "")))
    lay.set_text(texto + ("▏" if cursor else ""), -1)
    return lay


def caixa_do_texto(m, cr=None) -> tuple[float, float, float, float]:
    """Retângulo ocupado por um texto (para o cursor e para clicar em cima)."""
    if cr is None:
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
    lay = _layout(cr, m)
    _tinta, logico = lay.get_pixel_extents()
    x, y = m["pts"][0]
    return x, y, x + logico.width, y + logico.height


class Pintor:
    """Desenha marcas num contexto cairo já posto no espaço das marcas.

    fundo: a imagem por baixo (para pixelar e desfocar); ponto do fundo = (ponto - origem) * escala."""

    def __init__(self, fundo: Image.Image | None = None, origem=(0.0, 0.0), escala: float = 1.0):
        self.fundo = fundo
        self.origem = origem
        self.escala = escala
        self._borroes: dict = {}

    # ── geometria ──
    def _caminho(self, cr, m, folga: float = 0.0) -> str:
        """Monta o caminho da forma. Devolve "traco" (stroke) ou "cheio" (fill)."""
        f = m["f"]
        pts = m["pts"]
        esp = float(m.get("esp", 5))
        (ax, ay), (bx, by) = pts[0], pts[-1]
        cr.new_path()
        if f == "linha":
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            return "traco"
        if f == "seta":
            bico, esq, dir_, base = ponta_seta((ax, ay), (bx, by), esp)
            cr.move_to(ax, ay)
            cr.line_to(*base)
            return "seta"
        if f == "caneta":
            cr.move_to(*pts[0])
            if len(pts) == 1:
                cr.line_to(pts[0][0] + 0.01, pts[0][1])
            # Curva pelos pontos médios (o traço da mão sai sem quinas): cada ponto vira o controle de uma
            # curva quadrática, escrita como cúbica para o cairo.
            px, py = pts[0]
            for i in range(1, len(pts) - 1):
                cx, cy = pts[i]
                mx, my = (cx + pts[i + 1][0]) / 2, (cy + pts[i + 1][1]) / 2
                cr.curve_to(px + 2 / 3 * (cx - px), py + 2 / 3 * (cy - py),
                            mx + 2 / 3 * (cx - mx), my + 2 / 3 * (cy - my), mx, my)
                px, py = mx, my
            if len(pts) > 1:
                cr.line_to(*pts[-1])
            return "traco"
        if f == "retangulo":
            x0, y0, x1, y1 = _caixa(m)
            r = min(esp * 0.8, (x1 - x0) / 2, (y1 - y0) / 2)
            _retangulo_redondo(cr, x0, y0, x1 - x0, y1 - y0, r)
            return "traco"
        if f == "circulo":
            x0, y0, x1, y1 = _caixa(m)
            if x1 - x0 < 1 or y1 - y0 < 1:
                return "nada"
            cr.save()
            cr.translate((x0 + x1) / 2, (y0 + y1) / 2)
            cr.scale((x1 - x0) / 2, (y1 - y0) / 2)
            cr.arc(0, 0, 1, 0, math.tau)
            cr.restore()
            return "traco"
        if f == "numero":
            cr.arc(ax, ay, raio_numero(m), 0, math.tau)
            return "cheio"
        return "nada"

    def _passada(self, cr, m, rgba, alarga: float, dx: float = 0, dy: float = 0) -> None:
        """Uma camada da forma: alarga engrossa o traço (contorno, brilho, sombra)."""
        esp = float(m.get("esp", 5))
        cr.save()
        cr.translate(dx, dy)
        cr.set_source_rgba(*rgba)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        tipo = self._caminho(cr, m)
        if tipo in ("traco", "seta"):
            cr.set_line_width(esp + alarga)
            cr.stroke()
        if tipo == "seta":
            (ax, ay), (bx, by) = m["pts"][0], m["pts"][-1]
            bico, esq, dir_, _base = ponta_seta((ax, ay), (bx, by), esp)
            cr.move_to(*bico)
            cr.line_to(*esq)
            cr.line_to(*dir_)
            cr.close_path()
            if alarga:
                cr.set_line_width(alarga)
                cr.stroke_preserve()
            cr.fill()
        elif tipo == "cheio":
            if alarga:
                cr.set_line_width(alarga)
                cr.stroke_preserve()
            cr.fill()
        cr.restore()

    def _efeitos(self, cr, m, desenhar) -> None:
        """Aplica o efeito escolhido em volta de desenhar(rgba, alarga, dx, dy)."""
        cor = [c / 255 for c in m.get("cor", CORES[0])]
        esp = float(m.get("esp", 5))
        k = max(1.0, esp / 4)
        efeito = m.get("efeito", "sombra")
        if efeito == "sombra":
            desloca = 1.5 + k
            for i, a in ((3, 0.06), (2, 0.10), (1, 0.16)):
                desenhar((0, 0, 0, a), 2 * i * k, desloca * 0.4, desloca)
            desenhar((0, 0, 0, 0.28), 0, desloca * 0.4, desloca)
        elif efeito == "contorno":
            fundo = (0.04, 0.08, 0.19, 1) if _claro(m.get("cor", CORES[0])) else (1, 1, 1, 1)
            desenhar(fundo, 2 * max(2.0, esp * 0.45), 0, 0)
        elif efeito == "brilho":
            for i, a in ((4, 0.07), (3, 0.10), (2, 0.14), (1, 0.22)):
                desenhar((*cor, a), 3 * i * k, 0, 0)
        desenhar((*cor, 1), 0, 0, 0)
        if efeito == "brilho":
            desenhar((1, 1, 1, 0.35), -esp * 0.6, 0, 0)    # reflexo no meio do traço

    # ── tipos ──
    def desenhar(self, cr, m, cursor: bool = False) -> None:
        f = m.get("f")
        if not m.get("pts"):
            return
        cr.save()
        cr.set_antialias(cairo.ANTIALIAS_BEST)
        if f == "borrar":
            self._borrar(cr, m)
        elif f in ("marca", "realce"):
            self._marca(cr, m)
        elif f == "texto":
            self._texto(cr, m, cursor)
        elif f == "numero":
            self._efeitos(cr, m, lambda rgba, al, dx, dy: self._passada(cr, m, rgba, al, dx, dy))
            self._numero_dentro(cr, m)
        else:
            self._efeitos(cr, m, lambda rgba, al, dx, dy: self._passada(cr, m, rgba, al, dx, dy))
        cr.restore()

    def desenhar_todas(self, cr, marcas, editando=None) -> None:
        for m in marcas:
            self.desenhar(cr, m, cursor=m is editando)

    def _numero_dentro(self, cr, m) -> None:
        (ax, ay) = m["pts"][0]
        r = raio_numero(m)
        lay = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription.from_string("Inter")
        desc.set_weight(Pango.Weight.BOLD)
        desc.set_absolute_size(r * 1.15 * Pango.SCALE)
        lay.set_font_description(desc)
        lay.set_text(str(m.get("n", 1)), -1)
        tinta, _log = lay.get_pixel_extents()
        cr.set_source_rgba(*((0.04, 0.08, 0.19, 1) if _claro(m.get("cor", CORES[0])) else (1, 1, 1, 1)))
        cr.move_to(ax - tinta.x - tinta.width / 2, ay - tinta.y - tinta.height / 2)
        PangoCairo.show_layout(cr, lay)

    def _marca(self, cr, m) -> None:
        """Marca-texto e realce. Duas camadas: multiplicada (no fundo claro o texto continua preto e nítido)
        e uma tinta por cima (no fundo escuro do tema a marca também aparece)."""
        if m["f"] == "realce":
            x0, y0, x1, y1 = _caixa(m)
            cor = (1, 0.84, 0.1)
            for operador, alfa in ((cairo.OPERATOR_MULTIPLY, 0.85), (cairo.OPERATOR_OVER, 0.22)):
                cr.set_operator(operador)
                cr.set_source_rgba(*cor, alfa)
                _retangulo_redondo(cr, x0, y0, x1 - x0, y1 - y0, 3)
                cr.fill()
            cr.set_operator(cairo.OPERATOR_OVER)
            cr.set_source_rgba(*cor, 0.9)
            cr.set_line_width(max(1.5, float(m.get("esp", 5)) * 0.4))
            _retangulo_redondo(cr, x0, y0, x1 - x0, y1 - y0, 3)
            cr.stroke()
            return
        cor = [c / 255 for c in m.get("cor", CORES[1])]
        pts = m["pts"]
        for operador, alfa in ((cairo.OPERATOR_MULTIPLY, 0.6), (cairo.OPERATOR_OVER, 0.3)):
            cr.set_operator(operador)
            cr.set_source_rgba(*cor, alfa)
            cr.set_line_cap(cairo.LINE_CAP_SQUARE)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.set_line_width(float(m.get("esp", 5)) * 3 + 8)
            cr.move_to(*pts[0])
            for pt in pts[1:] or [(pts[0][0] + 0.01, pts[0][1])]:
                cr.line_to(*pt)
            cr.stroke()
        cr.set_operator(cairo.OPERATOR_OVER)

    def _texto(self, cr, m, cursor: bool) -> None:
        lay = _layout(cr, m, cursor)
        x, y = m["pts"][0]
        cor = [c / 255 for c in m.get("cor", CORES[0])]
        tam = float(m.get("tam", 28))
        k = max(1.0, tam / 18)
        efeito = m.get("efeito", "sombra")

        def contorno(rgba, largura, dx=0.0, dy=0.0):
            cr.save()
            cr.move_to(x + dx, y + dy)
            PangoCairo.layout_path(cr, lay)
            cr.set_source_rgba(*rgba)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            if largura > 0:
                cr.set_line_width(largura)
                cr.stroke_preserve()
            cr.fill()
            cr.restore()

        if efeito == "sombra":
            for i, a in ((3, 0.07), (2, 0.11), (1, 0.18)):
                contorno((0, 0, 0, a), 2 * i * k, 0.6 * k, 1.8 * k)
            contorno((0, 0, 0, 0.3), 0, 0.6 * k, 1.8 * k)
        elif efeito == "contorno":
            fundo = (0.04, 0.08, 0.19, 1) if _claro(m.get("cor", CORES[0])) else (1, 1, 1, 1)
            contorno(fundo, max(3.0, tam * 0.14))
        elif efeito == "brilho":
            for i, a in ((4, 0.07), (3, 0.10), (2, 0.15), (1, 0.24)):
                contorno((*cor, a), 2.5 * i * k)
        cr.move_to(x, y)
        cr.set_source_rgba(*cor, 1)
        PangoCairo.show_layout(cr, lay)

    # ── borrar: pixelar, desfoque e censura ──
    def _borrar(self, cr, m) -> None:
        x0, y0, x1, y1 = _caixa(m)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        modo = m.get("modo", "pixelar")
        if modo == "censura" or self.fundo is None:
            cr.set_source_rgba(0.02, 0.03, 0.06, 1)
            _retangulo_redondo(cr, x0, y0, x1 - x0, y1 - y0, 2)
            cr.fill()
            return
        sup = self._borrao(x0, y0, x1, y1, modo)
        if sup is None:
            return
        superficie, largura_px, altura_px = sup
        cr.save()
        cr.rectangle(x0, y0, x1 - x0, y1 - y0)
        cr.clip()
        cr.translate(x0, y0)
        cr.scale((x1 - x0) / largura_px, (y1 - y0) / altura_px)
        cr.set_source_surface(superficie, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST if modo == "pixelar" else cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()

    def _borrao(self, x0, y0, x1, y1, modo):
        ox, oy = self.origem
        e = self.escala
        fx0, fy0 = max(0, int((x0 - ox) * e)), max(0, int((y0 - oy) * e))
        fx1 = min(self.fundo.width, int(math.ceil((x1 - ox) * e)))
        fy1 = min(self.fundo.height, int(math.ceil((y1 - oy) * e)))
        if fx1 - fx0 < 2 or fy1 - fy0 < 2:
            return None
        chave = (fx0, fy0, fx1, fy1, modo)
        if chave in self._borroes:
            return self._borroes[chave]
        recorte = self.fundo.crop((fx0, fy0, fx1, fy1)).convert("RGB")
        w, h = recorte.size
        if modo == "desfoque":
            # Desfoque forte o bastante para texto não voltar a ser lido (raio ~ 1/5 da altura da letra).
            raio = max(6.0, 9 * e)
            margem = int(raio * 2)
            maior = self.fundo.crop((max(0, fx0 - margem), max(0, fy0 - margem),
                                     min(self.fundo.width, fx1 + margem), min(self.fundo.height, fy1 + margem)))
            maior = maior.convert("RGB").filter(ImageFilter.GaussianBlur(raio)).filter(ImageFilter.GaussianBlur(raio))
            dx, dy = fx0 - max(0, fx0 - margem), fy0 - max(0, fy0 - margem)
            pronto = maior.crop((dx, dy, dx + w, dy + h))
        else:
            bloco = max(6, int(round(12 * e)))
            pronto = recorte.resize((max(1, w // bloco), max(1, h // bloco)), Image.Resampling.BOX)
        superficie = superficie_de(pronto.convert("RGBA"))
        valor = (superficie, pronto.width, pronto.height)
        self._borroes[chave] = valor
        return valor


def _retangulo_redondo(cr, x, y, w, h, r) -> None:
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# ── PIL ↔ cairo ──
def superficie_de(im: Image.Image) -> cairo.ImageSurface:
    im = im.convert("RGBA")
    w, h = im.size
    passo = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    dados = bytearray(im.tobytes("raw", "BGRa", passo))
    return cairo.ImageSurface.create_for_data(dados, cairo.FORMAT_ARGB32, w, h, passo)


def imagem_de(sup: cairo.ImageSurface) -> Image.Image:
    sup.flush()
    w, h = sup.get_width(), sup.get_height()
    return Image.frombuffer("RGBA", (w, h), bytes(sup.get_data()), "raw", "BGRa", sup.get_stride(), 1).copy()


def queimar(im: Image.Image, marcas: list[dict], origem=(0.0, 0.0), escala: float = 1.0) -> Image.Image:
    """Grava as marcas na foto, na resolução cheia dela. origem/escala levam do espaço das marcas aos pixels."""
    base = im.convert("RGBA")
    if not marcas:
        return base
    sup = superficie_de(base)
    cr = cairo.Context(sup)
    cr.scale(escala, escala)
    cr.translate(-origem[0], -origem[1])
    fo = cairo.FontOptions()
    fo.set_antialias(cairo.ANTIALIAS_GRAY)
    fo.set_hint_style(cairo.HINT_STYLE_NONE)
    fo.set_hint_metrics(cairo.HINT_METRICS_OFF)
    cr.set_font_options(fo)
    Pintor(base, origem, escala).desenhar_todas(cr, marcas)
    return imagem_de(sup)


# ── estilo lembrado entre uma captura e outra (cor, espessura, efeito, fonte…) ──
def _arquivo_estilo():
    import os
    from pathlib import Path

    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "gurim" / "captura-estilo.json"


def estilo_normalizar(dados: dict | None) -> dict:
    e = dict(ESTILO_PADRAO)
    d = dados if isinstance(dados, dict) else {}
    try:
        cor = [int(c) for c in d.get("cor", e["cor"])][:3]
        if len(cor) == 3 and all(0 <= c <= 255 for c in cor):
            e["cor"] = cor
    except (TypeError, ValueError):
        pass
    for chave, mini, maxi in (("esp", ESPESSURA_MIN, ESPESSURA_MAX), ("tam", TEXTO_MIN, TEXTO_MAX)):
        try:
            e[chave] = min(maxi, max(mini, int(d.get(chave, e[chave]))))
        except (TypeError, ValueError):
            pass
    if d.get("efeito") in dict(EFEITOS):
        e["efeito"] = d["efeito"]
    if d.get("modo") in dict(MODOS_BORRAR):
        e["modo"] = d["modo"]
    if isinstance(d.get("fonte"), str) and d["fonte"] in fontes():
        e["fonte"] = d["fonte"]
    elif e["fonte"] not in fontes():
        e["fonte"] = fontes()[0]
    return e


def estilo_ler() -> dict:
    import json

    try:
        return estilo_normalizar(json.loads(_arquivo_estilo().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return estilo_normalizar(None)


def estilo_gravar(dados: dict) -> None:
    import json
    import os

    caminho = _arquivo_estilo()
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = caminho.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(estilo_normalizar(dados)), encoding="utf-8")
        os.replace(tmp, caminho)
    except OSError:
        pass
