#!/usr/bin/python3
"""Papéis de parede "Ondas" do Gurim: desenho vetorial (cairo) nas cores do gaturamo, sem foto.

Sai nítido em qualquer resolução (sem ampliação, sem artefato). Duas versões: claro e escuro.
Uso: gerar-wallpapers-ondas.py <pasta de saída> [largura altura]   (padrão 5120x2880, 5K)
Gera <saída>/gurim-ondas-claro.png e gurim-ondas-escuro.png.

Como é feito: lâminas de "seda" (áreas abaixo de uma curva de Bézier que atravessa a tela),
cada uma com degradê próprio e desfoque maior quanto mais ao fundo (profundidade). A lâmina da
frente tem a borda nítida com um fio de luz dourada (o peito do gaturamo) e um brilho largo e
macio logo abaixo da borda, que dá o volume de dobra. Um grão fino no fim evita faixas (banding).
"""
import os
import sys

import cairo
from PIL import Image, ImageChops, ImageFilter

SAIDA = sys.argv[1] if len(sys.argv) > 1 else "."
W = int(sys.argv[2]) if len(sys.argv) > 2 else 5120
H = int(sys.argv[3]) if len(sys.argv) > 3 else 2880


def cor(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


# curvas em frações da tela: (y esquerda, controle 1 (x,y), controle 2 (x,y), y direita)
CURVAS = {
    "fundo2": (0.30, (0.30, 0.95), (0.62, 0.05), 0.20),
    "fundo1": (0.62, (0.28, 1.05), (0.66, 0.10), 0.34),
    "frente": (0.98, (0.38, 0.92), (0.58, 0.08), 0.16),
    "baixo":  (1.02, (0.45, 1.00), (0.75, 0.55), 0.62),
}

TEMAS = {
    "escuro": dict(
        ceu=("#040919", "#0a1430", "#16306e"),
        laminas={"fundo2": ("#1a3a86", "#0d1d48", 0.55, 0.030),
                 "fundo1": ("#234aa6", "#0f2257", 0.75, 0.014),
                 "frente": ("#2c5bd0", "#0b1a46", 1.00, 0.0),
                 "baixo":  ("#081236", "#1F3F8F", 0.92, 0.004)},
        brilho_dobra=("#6f9cff", 0.55), fio=("#F6B800", "#ffe38a"), luz=("#5d8bff", 0.22)),
    "claro": dict(
        ceu=("#fbfcff", "#e6eefb", "#c4d6f5"),
        laminas={"fundo2": ("#d6e3fb", "#aac2f2", 0.60, 0.030),
                 "fundo1": ("#aec6f5", "#7097e6", 0.80, 0.014),
                 "frente": ("#4f7fe0", "#1F3F8F", 1.00, 0.0),
                 "baixo":  ("#16327a", "#3c6ad6", 0.95, 0.004)},
        brilho_dobra=("#dfe9ff", 0.75), fio=("#F6B800", "#fff3c4"), luz=("#ffffff", 0.55)),
}


def caminho(cr, nome, fechar=True):
    y0, (c1x, c1y), (c2x, c2y), y1 = CURVAS[nome]
    cr.move_to(-0.05 * W, y0 * H)
    cr.curve_to(c1x * W, c1y * H, c2x * W, c2y * H, 1.05 * W, y1 * H)
    if fechar:
        cr.line_to(1.05 * W, 1.1 * H)
        cr.line_to(-0.05 * W, 1.1 * H)
        cr.close_path()


def camada():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    return s, cairo.Context(s)


def para_pil(s):
    return Image.frombuffer("RGBA", (W, H), bytes(s.get_data()), "raw", "BGRA", 0, 1).copy()


def desfocar(img, frac):
    """Desfoque proporcional à tela, feito em resolução menor (rápido em 5K). Só a transparência
    é desfocada; a cor das camadas é pintada na tela inteira (sem preto nas bordas)."""
    if frac <= 0:
        return img
    f = 4
    a = img.split()[3].resize((W // f, H // f), Image.BILINEAR)
    a = a.filter(ImageFilter.GaussianBlur(frac * H / f)).resize((W, H), Image.BICUBIC)
    rgb = img.convert("RGB")
    rgb.putalpha(a)
    return rgb


def mascara(desenhar_forma):
    """Transparência (L) de uma forma desenhada em branco."""
    s, cr = camada()
    cr.set_source_rgba(1, 1, 1, 1)
    desenhar_forma(cr)
    return para_pil(s).split()[3]


def pintura(fonte, alfa_global=1.0):
    """Cor/degradê na tela inteira, opaco (a forma vem da máscara)."""
    s, cr = camada()
    cr.set_source(fonte)
    cr.paint()
    img = para_pil(s).convert("RGB")
    return img


def compor(fonte, masc, alfa=1.0):
    img = pintura(fonte)
    if alfa < 1.0:
        masc = masc.point(lambda v: int(v * alfa))
    img.putalpha(masc)
    return img


def lamina(nome, c_topo, c_base, alfa):
    y0, _, _, y1 = CURVAS[nome]
    g = cairo.LinearGradient(0.2 * W, min(y0, y1) * H, 0.8 * W, H)
    g.add_color_stop_rgba(0, *cor(c_topo))
    g.add_color_stop_rgba(1, *cor(c_base))

    def forma(cr):
        caminho(cr, nome)
        cr.fill()
    return compor(g, mascara(forma), alfa)


def desenhar(tema):
    t = TEMAS[tema]
    s, cr = camada()
    g = cairo.LinearGradient(0, 0, 0.35 * W, H)
    for i, c in enumerate(t["ceu"]):
        g.add_color_stop_rgba(i / (len(t["ceu"]) - 1), *cor(c))
    cr.set_source(g)
    cr.paint()
    c, a = t["luz"]
    rg = cairo.RadialGradient(0.78 * W, 0.12 * H, 0, 0.78 * W, 0.12 * H, 0.6 * W)
    rg.add_color_stop_rgba(0, *cor(c, a))
    rg.add_color_stop_rgba(1, *cor(c, 0))
    cr.set_source(rg)
    cr.paint()
    img = para_pil(s)

    for nome in ("fundo2", "fundo1", "frente"):
        topo, base, alfa, blur = t["laminas"][nome]
        img = Image.alpha_composite(img, desfocar(lamina(nome, topo, base, alfa), blur))

        if nome == "frente":
            # volume da dobra: faixa larga e clara logo abaixo da borda, desfocada e recortada na lâmina
            cb, ab = t["brilho_dobra"]

            def faixa(cr):
                caminho(cr, "frente", fechar=False)
                cr.set_line_width(0.09 * H)
                cr.stroke()
            dobra = desfocar(compor(cairo.SolidPattern(*cor(cb)), mascara(faixa), ab), 0.035)

            def cheia(cr):
                caminho(cr, "frente")
                cr.fill()
            dobra.putalpha(ImageChops.multiply(dobra.split()[3], mascara(cheia)))
            img = Image.alpha_composite(img, dobra)

            # fio de luz dourada na borda: halo largo e fraco + linha fina e forte
            for larg, alfa_f, c_f, blur_f in ((0.018, 0.35, t["fio"][0], 0.012),
                                              (0.0055, 0.85, t["fio"][0], 0.002),
                                              (0.0016, 1.0, t["fio"][1], 0.0)):
                def linha(cr, larg=larg):
                    caminho(cr, "frente", fechar=False)
                    cr.set_line_width(larg * H)
                    cr.set_line_cap(cairo.LINE_CAP_ROUND)
                    cr.stroke()
                m = mascara(linha)
                # mais forte no meio da curva, sumindo na esquerda
                rampa = Image.linear_gradient("L").rotate(90, expand=True).transpose(Image.FLIP_LEFT_RIGHT).resize((W, H))
                rampa = rampa.point(lambda v: int(min(255, 60 + v * 1.4)) if v < 140 else int(255 - (v - 140) * 1.1))
                m = ImageChops.multiply(m, rampa)
                img = Image.alpha_composite(img, desfocar(compor(cairo.SolidPattern(*cor(c_f)), m, alfa_f), blur_f))

    topo, base, alfa, blur = t["laminas"]["baixo"]
    img = Image.alpha_composite(img, desfocar(lamina("baixo", topo, base, alfa), blur))

    img = img.convert("RGB")
    ruido = Image.effect_noise((W, H), 10).convert("RGB")
    return Image.blend(img, ImageChops.overlay(img, ruido), 0.05)


if __name__ == "__main__":
    os.makedirs(SAIDA, exist_ok=True)
    for tema in TEMAS:
        destino = os.path.join(SAIDA, f"gurim-ondas-{tema}.png")
        desenhar(tema).save(destino, optimize=True)
        print(destino)
