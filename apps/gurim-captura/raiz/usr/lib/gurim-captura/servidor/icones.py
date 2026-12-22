"""Ícones da Captura desenhados em cairo (traço de 1,7 numa grade de 24, no estilo dos ícones do motor).

Vetor puro: ficam nítidos no véu, no editor e em telas com escala. desenhar(cr, nome, x, y, lado, rgba).
"""
from __future__ import annotations

import math

import cairo


def desenhar(cr, nome: str, x: float, y: float, lado: float, rgba=(1, 1, 1, 1)) -> None:
    f = _ICONES.get(nome)
    if f is None:
        return
    cr.save()
    cr.translate(x, y)
    cr.scale(lado / 24, lado / 24)
    cr.set_source_rgba(*rgba)
    cr.set_line_width(1.9)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.new_path()
    f(cr)
    cr.restore()


def existe(nome: str) -> bool:
    return nome in _ICONES


def superficie(nome: str, lado: int, escala: int = 2, rgba=(1, 1, 1, 1)) -> cairo.ImageSurface:
    """Ícone pronto para Gtk.Image.new_from_surface (com a escala da tela)."""
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, lado * escala, lado * escala)
    sup.set_device_scale(escala, escala)
    desenhar(cairo.Context(sup), nome, 0, 0, lado, rgba)
    return sup


def _linhas(cr, *pontos):
    cr.move_to(*pontos[0])
    for p in pontos[1:]:
        cr.line_to(*p)
    cr.stroke()


def _ret(cr, x, y, w, h, r=2.5):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _mover(cr):
    _linhas(cr, (12, 3), (12, 21))
    _linhas(cr, (3, 12), (21, 12))
    for a, b, c in (((9, 6), (12, 3), (15, 6)), ((9, 18), (12, 21), (15, 18)),
                    ((6, 9), (3, 12), (6, 15)), ((18, 9), (21, 12), (18, 15))):
        _linhas(cr, a, b, c)


def _seta(cr):
    _linhas(cr, (5, 19), (18, 6))
    cr.move_to(19.5, 4.5)
    cr.line_to(11, 6.5)
    cr.line_to(17.5, 13)
    cr.close_path()
    cr.fill()


def _linha(cr):
    _linhas(cr, (5, 19), (19, 5))
    for px, py in ((5, 19), (19, 5)):
        cr.arc(px, py, 1.6, 0, math.tau)
        cr.fill()


def _caixa(cr):
    _ret(cr, 4, 6, 16, 12)
    cr.stroke()


def _elipse(cr):
    cr.save()
    cr.translate(12, 12)
    cr.scale(8.5, 6.5)
    cr.arc(0, 0, 1, 0, math.tau)
    cr.restore()
    cr.stroke()


def _caneta(cr):
    cr.move_to(16.5, 3.5)
    cr.line_to(20.5, 7.5)
    cr.line_to(8, 20)
    cr.line_to(3.5, 20.5)
    cr.line_to(4, 16)
    cr.close_path()
    cr.stroke()
    _linhas(cr, (14, 6), (18, 10))


def _marca(cr):
    cr.move_to(14, 4)
    cr.line_to(20, 10)
    cr.line_to(12, 18)
    cr.line_to(6, 12)
    cr.close_path()
    cr.stroke()
    _linhas(cr, (6, 12), (3.5, 17.5), (6.5, 20.5), (12, 18))
    cr.save()
    cr.set_line_width(2.6)
    cr.set_source_rgba(1, 0.8, 0.1, 0.9)
    _linhas(cr, (13, 21.5), (21, 21.5))
    cr.restore()


def _realce(cr):
    _ret(cr, 6, 8, 12, 8, 1.5)
    cr.stroke()
    for a, b in (((12, 2.5), (12, 5)), ((12, 19), (12, 21.5)), ((2.5, 12), (4.5, 12)), ((19.5, 12), (21.5, 12)),
                 ((4.5, 4.5), (6.2, 6.2)), ((19.5, 4.5), (17.8, 6.2)), ((4.5, 19.5), (6.2, 17.8)),
                 ((19.5, 19.5), (17.8, 17.8))):
        _linhas(cr, a, b)


def _borrar(cr):
    for i in range(3):
        for j in range(3):
            if (i + j) % 2 == 0:
                cr.rectangle(4.5 + i * 5, 4.5 + j * 5, 5, 5)
    cr.fill()
    _ret(cr, 4, 4, 16, 16, 1.5)
    cr.stroke()


def _desfoque(cr):
    for r, a in ((8.5, 0.25), (6, 0.5), (3.5, 1)):
        cr.save()
        cr.set_source_rgba(*cr.get_source().get_rgba()[:3], a)
        cr.arc(12, 12, r, 0, math.tau)
        cr.fill()
        cr.restore()


def _censura(cr):
    _ret(cr, 3, 8, 18, 8, 1.5)
    cr.fill()


def _texto(cr):
    _linhas(cr, (5, 6.5), (5, 4.5), (19, 4.5), (19, 6.5))
    _linhas(cr, (12, 4.5), (12, 19.5))
    _linhas(cr, (9, 19.5), (15, 19.5))


def _numero(cr):
    cr.arc(12, 12, 8.5, 0, math.tau)
    cr.stroke()
    _linhas(cr, (10, 9.5), (12.5, 7.5), (12.5, 16.5))
    _linhas(cr, (10, 16.5), (15, 16.5))


def _desfazer(cr):
    cr.arc_negative(12.5, 13.5, 6.5, math.pi * 0.05, -math.pi * 1.0)
    cr.stroke()
    _linhas(cr, (2.5, 10), (6, 13.5), (9.5, 10))


def _refazer(cr):
    cr.arc(11.5, 13.5, 6.5, math.pi * 0.95, math.pi * 2.0)
    cr.stroke()
    _linhas(cr, (21.5, 10), (18, 13.5), (14.5, 10))


def _copiar(cr):
    _ret(cr, 8, 8, 12, 12)
    cr.stroke()
    _linhas(cr, (5, 15.5), (4, 15.5), (4, 4), (15.5, 4), (15.5, 5))


def _salvar(cr):
    _linhas(cr, (12, 3.5), (12, 14.5))
    _linhas(cr, (7.5, 10), (12, 14.5), (16.5, 10))
    _linhas(cr, (4, 15), (4, 20), (20, 20), (20, 15))


def _salvar_como(cr):
    _ret(cr, 4, 4, 16, 16)
    cr.stroke()
    _linhas(cr, (8, 4), (8, 9), (15, 9), (15, 4))
    _ret(cr, 7.5, 13, 9, 7, 1)
    cr.stroke()


def _editar(cr):
    _linhas(cr, (11, 4), (5, 4), (4, 5), (4, 19), (5, 20), (19, 20), (20, 19), (20, 13))
    cr.move_to(17.5, 3)
    cr.line_to(21, 6.5)
    cr.line_to(12.5, 15)
    cr.line_to(8.5, 15.5)
    cr.line_to(9, 11.5)
    cr.close_path()
    cr.stroke()


def _exportar(cr):
    _linhas(cr, (14, 4), (20, 4), (20, 10))
    _linhas(cr, (20, 4), (11, 13))
    _linhas(cr, (17, 14), (17, 19), (16, 20), (5, 20), (4, 19), (4, 8), (5, 7), (10, 7))


def _compartilhar(cr):
    for px, py in ((18, 5.5), (6, 12), (18, 18.5)):
        cr.new_sub_path()
        cr.arc(px, py, 2.6, 0, math.tau)
        cr.stroke()
    _linhas(cr, (8.3, 10.8), (15.7, 6.8))
    _linhas(cr, (8.3, 13.2), (15.7, 17.2))


def _imprimir(cr):
    _linhas(cr, (7, 9), (7, 3.5), (17, 3.5), (17, 9))
    _ret(cr, 3.5, 9, 17, 8, 2)
    cr.stroke()
    _ret(cr, 7, 14, 10, 6.5, 0.5)
    cr.stroke()


def _selecao(cr):
    cr.save()
    cr.set_dash([2.6, 2.4])
    _ret(cr, 4, 5, 16, 14, 1)
    cr.stroke()
    cr.restore()


def _tela(cr):
    _ret(cr, 3, 4, 18, 12, 2)
    cr.stroke()
    _linhas(cr, (12, 16), (12, 20))
    _linhas(cr, (8, 20), (16, 20))


def _janela(cr):
    _ret(cr, 3, 4, 18, 16, 2)
    cr.stroke()
    _linhas(cr, (3, 8.5), (21, 8.5))
    for px in (6, 8.5):
        cr.arc(px, 6.3, 0.8, 0, math.tau)
        cr.fill()


def _cursor(cr):
    cr.move_to(6, 3.5)
    cr.line_to(6, 18.5)
    cr.line_to(10, 14.5)
    cr.line_to(13, 20.5)
    cr.line_to(15.5, 19.3)
    cr.line_to(12.5, 13.5)
    cr.line_to(18, 13.5)
    cr.close_path()
    cr.stroke()


def _gravar(cr):
    cr.arc(12, 12, 8.5, 0, math.tau)
    cr.stroke()
    cr.save()
    cr.set_source_rgba(1, 0.23, 0.28, 1)
    cr.arc(12, 12, 4.5, 0, math.tau)
    cr.fill()
    cr.restore()


def _atraso(cr):
    cr.arc(12, 13, 8, 0, math.tau)
    cr.stroke()
    _linhas(cr, (12, 9), (12, 13), (15, 15))
    _linhas(cr, (10, 2.5), (14, 2.5))


def _ajustes(cr):
    for y, x in ((6, 15), (12, 8), (18, 13)):
        _linhas(cr, (4, y), (20, y))
        cr.new_sub_path()
        cr.arc(x, y, 2.2, 0, math.tau)
        cr.save()
        cr.set_source_rgba(0.04, 0.08, 0.19, 1)
        cr.fill_preserve()
        cr.restore()
        cr.stroke()


def _sobre(cr):
    cr.arc(12, 12, 8.5, 0, math.tau)
    cr.stroke()
    _linhas(cr, (12, 11), (12, 16.5))
    cr.arc(12, 7.8, 1.1, 0, math.tau)
    cr.fill()


def _cancelar(cr):
    _linhas(cr, (6, 6), (18, 18))
    _linhas(cr, (18, 6), (6, 18))


def _efeito(cr):
    cr.move_to(12, 2.5)
    for a in range(1, 9):
        ang = -math.pi / 2 + a * math.pi / 4
        r = 9.5 if a % 2 == 0 else 3.2
        cr.line_to(12 + r * math.cos(ang), 12 + r * math.sin(ang))
    cr.close_path()
    cr.fill()


def _fonte(cr):
    _linhas(cr, (3, 19), (8, 5), (13, 19))
    _linhas(cr, (5, 14), (11, 14))
    cr.arc(17.5, 15.5, 3.2, 0, math.tau)
    cr.stroke()
    _linhas(cr, (20.7, 12), (20.7, 19))


def _menos(cr):
    _linhas(cr, (6, 12), (18, 12))


def _mais(cr):
    _linhas(cr, (6, 12), (18, 12))
    _linhas(cr, (12, 6), (12, 18))


def _ler(cr):
    _linhas(cr, (4, 8), (4, 4), (8, 4))
    _linhas(cr, (16, 4), (20, 4), (20, 8))
    _linhas(cr, (4, 16), (4, 20), (8, 20))
    _linhas(cr, (16, 20), (20, 20), (20, 16))
    _linhas(cr, (8, 9.5), (16, 9.5))
    _linhas(cr, (8, 12.5), (16, 12.5))
    _linhas(cr, (8, 15.5), (13, 15.5))


def _pasta(cr):
    cr.move_to(3, 7)
    cr.line_to(3, 18.5)
    cr.line_to(4, 19.5)
    cr.line_to(20, 19.5)
    cr.line_to(21, 18.5)
    cr.line_to(21, 9)
    cr.line_to(20, 8)
    cr.line_to(11.5, 8)
    cr.line_to(9.5, 5)
    cr.line_to(4, 5)
    cr.close_path()
    cr.stroke()


def _celular(cr):
    _ret(cr, 7, 2.5, 10, 19, 2.2)
    cr.stroke()
    _linhas(cr, (11, 18.5), (13, 18.5))


def _email(cr):
    _ret(cr, 3, 5.5, 18, 13, 2)
    cr.stroke()
    _linhas(cr, (3.5, 7), (12, 13), (20.5, 7))


def _webcam(cr):
    cr.arc(12, 9.5, 6.5, 0, 6.2832)
    cr.stroke()
    cr.arc(12, 9.5, 2.4, 0, 6.2832)
    cr.stroke()
    _linhas(cr, (12, 16), (12, 19))
    _linhas(cr, (7, 20.5), (17, 20.5))


def _som(cr):
    _linhas(cr, (4, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (4, 14.5), (4, 9.5))
    cr.arc(12.5, 12, 4, -0.8, 0.8)
    cr.stroke()
    cr.arc(12.5, 12, 7.5, -0.8, 0.8)
    cr.stroke()


_ICONES = {
    "selecao": _mover, "seta": _seta, "linha": _linha, "retangulo": _caixa, "circulo": _elipse,
    "caneta": _caneta, "marca": _marca, "realce": _realce, "borrar": _borrar, "pixelar": _borrar,
    "desfoque": _desfoque, "censura": _censura, "texto": _texto, "numero": _numero,
    "desfazer": _desfazer, "refazer": _refazer, "copiar": _copiar, "salvar": _salvar,
    "salvar_como": _salvar_como, "editar": _editar, "exportar": _exportar, "compartilhar": _compartilhar,
    "imprimir": _imprimir, "retangulo_modo": _selecao, "tela": _tela, "janela": _janela, "cursor": _cursor,
    "gravar": _gravar, "atraso": _atraso, "ajustes": _ajustes, "sobre": _sobre, "cancelar": _cancelar,
    "efeito": _efeito, "fonte": _fonte, "menos": _menos, "mais": _mais, "ler": _ler, "pasta": _pasta,
    "celular": _celular, "email": _email, "webcam": _webcam, "som": _som,
}
