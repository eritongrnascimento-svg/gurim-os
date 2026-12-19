#!/usr/bin/python3
"""Papéis de parede do gaturamo em 5K (5120x2880) e a versão em desenho para o boot.

Entrada: artwork/wallpapers/originais/gaturamo-galho-4x.png (ampliada 4x pelo Upscayl, modelo
high-fidelity-4x, a partir de gaturamo-galho-original.png). Saída em artwork/wallpapers/gaturamo/.
  natural   a foto ampliada, cores originais (papel de parede padrão)
  manha     luz dourada mais quente e brilho suave
  noite     mais escura e fria, com vinheta (combina com o tema escuro)
  destaque  recorte mais perto do pássaro, fundo mais desfocado
  desenho   estilo cartoon (cores chapadas e contorno) para Plymouth e GRUB
  claro     luz alta e arejada, sombras abertas (combina com o tema claro)
  escuro    fundo bem escuro e frio, pássaro iluminado (combina com o tema escuro)

Sem artefatos: o Upscayl inventa uma textura de "tinta rachada" no fundo desfocado. Por isso a
ampliação dele só vale onde a foto tem detalhe de verdade (pássaro e galhos); no fundo, que já é
desfocado na foto, entra uma ampliação suave da original, com um grão fino contra faixas.
"""
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(RAIZ, "artwork/wallpapers/originais/gaturamo-galho-4x.png")
ORIG_PEQUENA = os.path.join(RAIZ, "artwork/wallpapers/originais/gaturamo-galho-original.png")
# --previa <pasta>: grava lá (para aprovar) em vez de artwork/
SAIDA = (sys.argv[sys.argv.index("--previa") + 1] if "--previa" in sys.argv
         else os.path.join(RAIZ, "artwork/wallpapers/gaturamo"))
W, H = 5120, 2880   # 5K: a ampliação do Upscayl (6688x3760) cobre sem ampliar de novo


def cobrir(img, w=W, h=H, foco=(0.5, 0.5)):
    """Redimensiona cobrindo w x h e recorta em volta do ponto de foco (frações da imagem)."""
    esc = max(w / img.width, h / img.height)
    nova = img.resize((round(img.width * esc), round(img.height * esc)), Image.LANCZOS)
    x = min(max(round(nova.width * foco[0] - w / 2), 0), nova.width - w)
    y = min(max(round(nova.height * foco[1] - h / 2), 0), nova.height - h)
    return nova.crop((x, y, x + w, y + h))


def vinheta(img, forca=0.55):
    m = Image.new("L", (img.width // 8, img.height // 8), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((-m.width * 0.25, -m.height * 0.3, m.width * 1.25, m.height * 1.3), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(m.width / 7)).resize(img.size, Image.BICUBIC)
    escuro = ImageEnhance.Brightness(img).enhance(1 - forca)
    return Image.composite(img, escuro, m)


def tom(img, r=1.0, g=1.0, b=1.0):
    canais = [c.point(lambda v, f=f: min(255, round(v * f))) for c, f in zip(img.split(), (r, g, b))]
    return Image.merge("RGB", canais)


def brilho_suave(img, forca=0.25):
    glow = img.filter(ImageFilter.GaussianBlur(28))
    return Image.blend(img, ImageChops.screen(img, glow), forca)


def desenho(img):
    """Cartoon: cores achatadas (regiões suavizadas e paleta reduzida) e contorno escuro só nas bordas fortes."""
    alvo = (1920, 1080)
    sat = ImageEnhance.Color(img).enhance(1.35)
    liso = sat.resize((640, 360), Image.LANCZOS)
    for _ in range(3):
        liso = liso.filter(ImageFilter.MedianFilter(5))
    liso = liso.resize(alvo, Image.BICUBIC).filter(ImageFilter.MedianFilter(9))
    base = liso.quantize(colors=28, method=Image.Quantize.MAXCOVERAGE, kmeans=4,
                         dither=Image.Dither.NONE).convert("RGB")
    base = base.filter(ImageFilter.ModeFilter(7))
    cinza = ImageOps.grayscale(sat.resize((960, 540), Image.LANCZOS).filter(ImageFilter.MedianFilter(5)))
    bordas = cinza.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 34 else 0)
    bordas = bordas.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))   # tira pontinhos soltos
    bordas = bordas.resize(alvo, Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.8)).point(lambda v: min(255, v * 2))
    linha = Image.new("RGB", alvo, (24, 34, 26))
    return Image.composite(linha, base, bordas)


def mascara_detalhe(peq, tamanho):
    """Onde a foto original tem detalhe (bordas nítidas): 255; fundo desfocado: 0. Suave nas bordas."""
    cinza = ImageOps.grayscale(peq)
    detalhe = ImageChops.difference(cinza, cinza.filter(ImageFilter.GaussianBlur(3)))
    m = detalhe.point(lambda v: 255 if v > 7 else 0)
    m = m.filter(ImageFilter.MinFilter(3))                          # tira pontos soltos do bokeh
    m = m.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(6))
    return m.resize(tamanho, Image.BICUBIC)


def base_limpa():
    grande = Image.open(ORIG).convert("RGB")
    peq = Image.open(ORIG_PEQUENA).convert("RGB")
    suave = peq.resize(grande.size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(2.5))
    ruido = Image.effect_noise(grande.size, 9).convert("RGB")
    suave = Image.blend(suave, ImageChops.overlay(suave, ruido), 0.08)
    return Image.composite(grande, suave, mascara_detalhe(peq, grande.size)), mascara_detalhe(peq, grande.size)


def curva(img, f):
    return img.point([f(v % 256) for v in range(768)])


def main():
    os.makedirs(SAIDA, exist_ok=True)
    foto, sujeito = base_limpa()
    natural = cobrir(foto)
    salvar = lambda im, nome: (im.save(os.path.join(SAIDA, nome + ".jpg"), quality=94, subsampling=0, optimize=True),
                               print(nome, im.size))
    salvar(natural, "gaturamo-natural")
    manha = brilho_suave(tom(ImageEnhance.Contrast(natural).enhance(1.04), 1.08, 1.02, 0.88), 0.3)
    salvar(manha, "gaturamo-manha")
    noite = vinheta(tom(ImageEnhance.Brightness(natural).enhance(0.62), 0.86, 0.95, 1.12), 0.6)
    salvar(ImageEnhance.Color(noite).enhance(0.9), "gaturamo-noite")
    # claro: sombras abertas, verdes mais leves, um véu de luz
    claro = curva(natural, lambda v: round(44 + v * 0.84))
    claro = ImageEnhance.Color(tom(claro, 1.03, 1.02, 1.0)).enhance(0.92)
    salvar(brilho_suave(claro, 0.22), "gaturamo-claro")
    # escuro: ajuste de tons da foto inteira, sem máscara (máscara deixava halo e manchas no peito):
    # meios-tons bem mais escuros (gama 1.8), altas luzes preservadas (o amarelo e o azul seguem vivos),
    # tom frio e vinheta
    escuro = curva(natural, lambda v: round(255 * (v / 255) ** 1.8 * 0.95))
    escuro = ImageEnhance.Color(tom(escuro, 0.92, 0.97, 1.10)).enhance(1.08)
    salvar(vinheta(escuro, 0.45), "gaturamo-escuro")
    # o pássaro fica em ~(0.23, 0.45) da foto; recorte 75% do quadro com ele no terço esquerdo
    rec_w, rec_h = round(foto.width * 0.72), round(foto.height * 0.72)
    x0 = max(0, round(foto.width * 0.235 - rec_w * 0.30))
    y0 = max(0, min(round(foto.height * 0.45 - rec_h * 0.5), foto.height - rec_h))
    perto = foto.crop((x0, y0, x0 + rec_w, y0 + rec_h))
    perto = cobrir(perto)
    mascara = Image.new("L", perto.size, 0)
    ImageDraw.Draw(mascara).ellipse((0, perto.height * 0.02, perto.width * 0.62, perto.height * 1.05), fill=255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(180))
    salvar(Image.composite(perto, perto.filter(ImageFilter.GaussianBlur(14)), mascara), "gaturamo-destaque")
    cartoon = desenho(natural)
    cartoon.save(os.path.join(SAIDA, "gaturamo-desenho.png"), optimize=True)
    print("desenho", cartoon.size)
    for nome in ("natural", "manha", "noite", "destaque", "claro", "escuro"):   # miniaturas para conferir
        Image.open(os.path.join(SAIDA, f"gaturamo-{nome}.jpg")).resize((960, 540)).save(
            os.path.join(RAIZ, "testes/wallpapers", f"{nome}.jpg"), quality=85)
    cartoon.resize((960, 540)).save(os.path.join(RAIZ, "testes/wallpapers/desenho.jpg"), quality=85)


def da_foto(caminho, nome):
    """--foto <arquivo> <nome>: natural, claro e escuro de uma foto sem versão do Upscayl.
    Ampliação Lanczos (sem inventar detalhe), nitidez só onde a foto tem detalhe, grão fino no fundo.
    Sai em 4K: mais que isso, sem um ampliador por IA, só deixaria a foto mais mole."""
    global W, H
    W, H = 3840, 2160
    os.makedirs(SAIDA, exist_ok=True)
    peq = Image.open(caminho).convert("RGB")
    det = mascara_detalhe(peq, (W, H))
    base = cobrir(peq, W, H)
    nitida = base.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    base = Image.composite(nitida, base, cobrir(mascara_detalhe(peq, peq.size).convert("RGB"), W, H).convert("L"))
    ruido = Image.effect_noise((W, H), 9).convert("RGB")
    natural = Image.blend(base, ImageChops.overlay(base, ruido), 0.06)
    salvar = lambda im, n: (im.save(os.path.join(SAIDA, f"{nome}-{n}.jpg"), quality=95, subsampling=0, optimize=True),
                            print(nome, n, im.size))
    salvar(natural, "natural")
    # claro: sombras abertas e verdes mais leves, com véu de luz; o pássaro continua firme
    claro = curva(natural, lambda v: round(44 + v * 0.84))
    claro = brilho_suave(ImageEnhance.Color(claro).enhance(0.95), 0.18)
    salvar(claro, "claro")
    # escuro: ajuste de tons da foto inteira, sem máscara: meios-tons mais escuros, amarelo e azul vivos
    escuro = curva(natural, lambda v: round(255 * (v / 255) ** 1.8 * 0.95))
    escuro = ImageEnhance.Color(tom(escuro, 0.92, 0.97, 1.10)).enhance(1.08)
    salvar(vinheta(escuro, 0.45), "escuro")
    folha = Image.new("RGB", (1940, 560), "gray")
    for i, n in enumerate(("claro", "escuro")):
        folha.paste(Image.open(os.path.join(SAIDA, f"{nome}-{n}.jpg")).resize((960, 540)), (i * 980, 10))
    folha.save(os.path.join(SAIDA, f"{nome}-previa.jpg"), quality=88)


if __name__ == "__main__" and "--foto" in sys.argv:
    i = sys.argv.index("--foto")
    sys.exit(da_foto(sys.argv[i + 1], sys.argv[i + 2]))

if __name__ == "__main__":
    os.makedirs(os.path.join(RAIZ, "testes/wallpapers"), exist_ok=True)
    sys.exit(main())
