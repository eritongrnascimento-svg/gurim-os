#!/usr/bin/env python3
"""Gera os temas do Gurim OS para o KDE Plasma (fork do MacTahoe-kde, LGPL-3,
de Vince Liuice), sem nenhuma marca da Apple e com as cores do Gurim:

  Tema global (look-and-feel)  org.gurim.escuro / org.gurim.claro e as versões -opaco (SEM layout:
                               trocar o tema, inclusive na troca automática dia/noite,
                               nunca mexe nos painéis)
  Cores                        GurimEscuro / GurimClaro
  Plasma style                 gurim-escuro / gurim-claro (vidro; foscos sem desfoque) e -opaco
  Bordas (Aurorae)             Gurim-Escuro / Gurim-Claro (botões estilo macOS)
  Kvantum                      Gurim + GurimDark (vidro), GurimFosco + GurimFoscoDark (vidro
                               fosco, com desfoque), GurimOpaco + GurimOpacoDark
  Tela de login (SDDM)         gurim (Breeze com o papel de parede do Gurim)

Uso: gerar-tema-plasma.py <mactahoe instalado (share/)> <kvantum gerado> <raiz> <logo.svg> <fundo>
     gerar-tema-plasma.py --barra-superior <plasma style>...   (só a correção da barra de cima)
"""
import json
import os
import re
import shutil
import subprocess
import sys


def barra_superior(d):
    """Painel no alto da tela (peças north-*): o MacTahoe deixa sem fundo nenhum (barra de menus
    do macOS) e a barra de cima do Gurim ficava 100% transparente, com ou sem desfoque. Ela passa a
    ter o mesmo fundo do centro do painel (vidro no translucent/, fosco na base)."""
    import gzip
    for arq in (os.path.join(d, "widgets/panel-background.svgz"),
                os.path.join(d, "translucent/widgets/panel-background.svgz")):
        if not os.path.exists(arq):
            continue
        with gzip.open(arq) as f:
            texto = f.read().decode("utf-8")
        centro = re.search(r'<rect\b[^>]*\bid="center"[^>]*>', texto)
        estilo = centro and re.search(r'style="([^"]*)"', centro.group(0))
        if not estilo:
            continue
        classe = ' class="ColorScheme-Background"' if "ColorScheme-Background" in centro.group(0) else ""
        trocas = 0

        def pintar(m):
            nonlocal trocas
            tag = m.group(0)
            st = re.search(r'style="([^"]*)"', tag)
            if not st or "fill:none" not in st.group(1):
                return tag
            trocas += 1
            novo = tag.replace(st.group(0), f'style="{estilo.group(1)}"')
            if classe and "class=" not in novo:
                novo = re.sub(r"\s*/?>$", lambda f: classe + f.group(0), novo, count=1)
            return novo
        texto = re.sub(r'<(?:rect|path)\b[^>]*\bid="north-(?:top|bottom|left|right|center|topleft|topright|'
                       r'bottomleft|bottomright)"[^>]*>', pintar, texto)
        if trocas:
            with gzip.open(arq, "wb") as f:
                f.write(texto.encode("utf-8"))
        print(f"barra de cima: {arq} ({trocas} peças)")


if len(sys.argv) > 1 and sys.argv[1] == "--barra-superior":
    for pasta in sys.argv[2:]:
        barra_superior(pasta)
    sys.exit(0)

MT, KVANTUM, RAIZ, LOGO, FUNDO = sys.argv[1:6]
AZUL, COBALTO, AMARELO = (59, 111, 224), (31, 63, 143), (246, 184, 0)
USR = os.path.join(RAIZ, "usr/share")
AUTOR = [{"Name": "Gurim OS"}, {"Name": "Vince Liuice (MacTahoe)", "Email": "vinceliuice@hotmail.com"}]

VARIANTES = {
    # id curto: (sufixo MacTahoe, nome visível, ícones, estilo Qt)
    "escuro": ("Dark", "Gurim Escuro", "Gurim-Icones-Claro", "Breeze"),
    "claro": ("Light", "Gurim Claro", "Gurim-Icones-Claro", "Breeze"),
}


def ler(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def gravar(p, texto):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(texto)


def copiar(origem, destino):
    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(origem, destino, symlinks=True)


def rgb(c):
    return ",".join(str(x) for x in c)


def recolorir(texto):
    """Azul do MacTahoe/Breeze vira o azul do Gurim."""
    for velho in ("49,91,239", "61,174,233", "41,128,185", "0,122,255", "10,132,255"):
        texto = texto.replace(velho, rgb(AZUL))
    for velho in ("#315bef", "#3daee9", "#007aff", "#0a84ff"):
        texto = re.sub(velho, "#3b6fe0", texto, flags=re.I)
    return texto


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contraste(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def legivel(fg, bg, minimo):
    """Clareia ou escurece fg (mantendo o tom) até ter `minimo`:1 de contraste com bg."""
    if _contraste(fg, bg) >= minimo:
        return fg
    alvo = (255, 255, 255) if _lum(bg) < 0.35 else (0, 0, 0)
    for passo in range(1, 101):
        t = passo / 100
        novo = tuple(round(c + (a - c) * t) for c, a in zip(fg, alvo))
        if _contraste(novo, bg) >= minimo:
            return novo
    return alvo


def contraste_esquema(texto):
    """Item 13: todo texto do esquema com contraste WCAG AA sobre o próprio fundo.
    Texto normal/link/ativo 4,5:1; inativo/visitado 3,5:1 (secundário, ainda legível no vidro)."""
    minimos = {"ForegroundNormal": 7.0, "ForegroundLink": 4.5, "ForegroundActive": 4.5,
               "ForegroundNegative": 4.5, "ForegroundNeutral": 4.5, "ForegroundPositive": 4.5,
               "ForegroundInactive": 3.5, "ForegroundVisited": 3.5}
    saida, grupo, linhas = [], None, texto.splitlines()
    fundos = {}
    for l in linhas:
        m = re.match(r"^\[(.*)\]$", l)
        if m:
            grupo = m.group(1)
        elif grupo and l.startswith("BackgroundNormal="):
            fundos[grupo] = tuple(int(x) for x in l.split("=", 1)[1].split(",")[:3])
    grupo = None
    for l in linhas:
        m = re.match(r"^\[(.*)\]$", l)
        if m:
            grupo = m.group(1)
        chave, _, valor = l.partition("=")
        if grupo in fundos and chave in minimos and re.fullmatch(r"\d+,\d+,\d+(,\d+)?", valor):
            fg = tuple(int(x) for x in valor.split(",")[:3])
            l = f"{chave}={rgb(legivel(fg, fundos[grupo], minimos[chave]))}"
        saida.append(l)
    return "\n".join(saida) + "\n"


def metadata(id_, nome, descricao, estrutura=None, extra=None):
    m = {"KPlugin": {"Authors": AUTOR, "Description": descricao, "Id": id_,
                     "License": "LGPL-3.0-or-later", "Name": nome, "Version": "0.2",
                     "Website": "https://github.com/eritongrnascimento-svg"}}
    if estrutura:
        m["KPackageStructure"] = estrutura
    if extra:
        m.update(extra)
    return json.dumps(m, indent=4, ensure_ascii=False) + "\n"


# Plasma style: o Plasma usa translucent/ quando o desfoque do KWin está ativo e a pasta
# base quando não está. O vidro do MacTahoe (feito para ter desfoque atrás) vai para
# translucent/; a base vira vidro fosco, quase opaco: sem desfoque (modo fosco, captura de
# tela, placas fracas) painéis, menus e dicas continuam legíveis, como na boas-vindas.
FOSCO_PLASMA = {"dialogs/background": 0.90, "widgets/tooltip": 0.92, "widgets/panel-background": 0.80}
# No fosco a borda do Dock aparece: ícones com mais folga da margem (MacTahoe: 8 px).
# Só no painel de baixo (south-): a barra de cima é fina e perderia os ícones.
MARGENS_FOSCO = {"widgets/panel-background": {"top": 12, "bottom": 12}}
PECAS = r"(?:(?:north|south|east|west|floating)-)?(?:top|bottom|left|right|center|topleft|topright|bottomleft|bottomright)"


# Opaco (tema global "Gurim Escuro/Claro Opaco", para quem não gosta de transparência)
# (widgets/background já é 96% opaco e tem linhas de brilho com a cor do esquema: fica como está)
OPACO_PLASMA = {"dialogs/background": 1.0, "widgets/tooltip": 1.0, "widgets/panel-background": 1.0}


def plasma_fosco(d, alvos=None, translucido=True):
    import gzip
    for nome, alvo in (alvos or FOSCO_PLASMA).items():
        arq = os.path.join(d, nome + ".svgz")
        if not os.path.exists(arq):
            continue
        with gzip.open(arq) as f:
            texto = f.read().decode("utf-8")
        if translucido:
            tr = os.path.join(d, "translucent", nome + ".svgz")
            os.makedirs(os.path.dirname(tr), exist_ok=True)
            shutil.copy(arq, tr)
        # camada de fundo de cada peça da moldura: a forma com a cor do esquema
        # (ColorScheme-Background) ou a de cor sólida mais opaca; o brilho e a borda ficam
        trocas = 0

        def subir(m):
            nonlocal trocas
            tag = m.group(0)
            st = re.search(r'style="([^"]*)"', tag)
            if not st or "url(" in st.group(1):
                return tag
            op = re.search(r"(?:^|;)opacity:([0-9.]+)", st.group(1))
            if not op:
                return tag
            base = "ColorScheme-Background" in tag or float(op.group(1)) >= 0.5
            if not base or float(op.group(1)) >= alvo:
                return tag
            trocas += 1
            novo = re.sub(r"(^|;)opacity:[0-9.]+", rf"\g<1>opacity:{alvo}", st.group(1), count=1)
            if "ColorScheme-Background" in tag:
                # o MacTahoe pinta o painel de branco fixo (um brilho leve sobre o desfoque);
                # no fosco a camada é grossa: usa a cor de fundo do esquema (escuro ou claro)
                novo = re.sub(r"(^|;)fill:#[0-9a-fA-F]{3,6}", r"\g<1>fill:currentColor", novo)
            return tag.replace(st.group(0), f'style="{novo}"')

        def grupo(m):
            return re.sub(r"<(?:rect|path)\b[^>]*>", subir, m.group(0))

        # peças que são a própria forma e peças que são grupos de formas
        texto = re.sub(rf'<(?:rect|path)\b[^>]*\bid="{PECAS}"[^>]*>', subir, texto)
        texto = re.sub(rf'<g\b[^>]*\bid="{PECAS}"[^>]*>.*?</g>', grupo, texto, flags=re.S)
        for lado, px in MARGENS_FOSCO.get(nome, {}).items():
            # as laterais são retângulos girados 90°: a espessura é sempre a altura. Margens
            # quase zero (Dock encostado na lateral de propósito) ficam como estão.
            def margem(m, px=px):
                h = re.search(r'\bheight="([0-9.]+)"', m.group(0))
                if not h or float(h.group(1)) < 4 or float(h.group(1)) >= px:
                    return m.group(0)
                return m.group(0).replace(h.group(0), f'height="{px}"')
            texto = re.sub(rf'<rect\b[^>]*\bid="south-hint-{lado}-margin"[^>]*>',
                           margem, texto)
        with gzip.open(arq, "wb") as f:
            f.write(texto.encode("utf-8"))
        print(f"fosco: {os.path.basename(d)}/{nome} ({trocas} camadas a {alvo:.0%})")


def magick(*args):
    subprocess.run(["magick", *args], check=True)


for curto, (suf, nome, icones, estilo) in VARIANTES.items():
    pascal = nome.replace(" ", "")              # GurimEscuro
    traco = "Gurim-" + curto.capitalize()       # Gurim-Escuro
    minusc = "gurim-" + curto                   # gurim-escuro

    # ---------------------------------------------------------------- cores
    cores = recolorir(ler(os.path.join(MT, f"color-schemes/MacTahoe{suf}.colors")))
    cores = re.sub(r"(?m)^ColorScheme=.*$", f"ColorScheme={pascal}", cores)
    cores = re.sub(r"(?m)^Name=.*$", f"Name={nome}", cores)
    cores = contraste_esquema(cores)
    gravar(os.path.join(USR, f"color-schemes/{pascal}.colors"), cores)

    # ---------------------------------------------------------------- Plasma style
    d = os.path.join(USR, "plasma/desktoptheme", minusc)
    copiar(os.path.join(MT, f"plasma/desktoptheme/MacTahoe-{suf}"), d)
    for arq in ("metadata.desktop",):
        if os.path.exists(os.path.join(d, arq)):
            os.remove(os.path.join(d, arq))
    gravar(os.path.join(d, "metadata.json"),
           metadata(minusc, nome, f"Plasma style {nome} (vidro), fork do MacTahoe",
                    extra={"X-Plasma-API-Minimum-Version": "6.0"}))
    if os.path.exists(os.path.join(d, "colors")):
        gravar(os.path.join(d, "colors"), recolorir(ler(os.path.join(d, "colors"))))
    plasma_fosco(d)
    barra_superior(d)

    # ---------------------------------------------------------------- bordas (Aurorae)
    a = os.path.join(USR, "aurorae/themes", traco)
    copiar(os.path.join(MT, f"aurorae/themes/MacTahoe-{suf}"), a)
    os.rename(os.path.join(a, f"MacTahoe-{suf}rc"), os.path.join(a, f"{traco}rc"))
    for arq in ("metadata.desktop", "metadata.json"):
        p = os.path.join(a, arq)
        if os.path.exists(p):
            gravar(p, ler(p).replace(f"MacTahoe-{suf}", traco))

    # ---------------------------------------------------------------- tema global
    lnf_id = f"org.gurim.{curto}"
    lnf = os.path.join(USR, "plasma/look-and-feel", lnf_id)
    shutil.rmtree(lnf, ignore_errors=True)
    origem = os.path.join(MT, f"plasma/look-and-feel/com.github.vinceliuice.MacTahoe-{suf}")
    # Só a tela de abertura vem do MacTahoe; layouts e prévias (com a maçã) ficam de fora
    copiar(os.path.join(origem, "contents/splash"), os.path.join(lnf, "contents/splash"))
    img = os.path.join(lnf, "contents/splash/images")
    # o fundo (o Release, o mesmo do Plymouth) já traz a marca do Gurim OS: o logo do centro fica vazio
    with open(os.path.join(img, "logo.svg"), "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>\n')
    magick(FUNDO, "-resize", "1920x1080^", "-gravity", "center", "-extent", "1920x1080",
           "-quality", "88", os.path.join(img, "background.jpeg"))
    prev = os.path.join(lnf, "contents/previews")
    os.makedirs(prev)
    magick(FUNDO, "-resize", "1920x1080^", "-gravity", "center", "-extent", "1920x1080",
           "-quality", "85", os.path.join(prev, "fullscreenpreview.jpg"))
    magick(FUNDO, "-resize", "600x338^", "-gravity", "center", "-extent", "600x338",
           os.path.join(prev, "preview.png"))
    shutil.copy(os.path.join(prev, "preview.png"), os.path.join(prev, "splash.png"))
    gravar(os.path.join(lnf, "contents/defaults"), f"""[kdeglobals][General]
ColorScheme={pascal}

[kdeglobals][Icons]
Theme={icones}

[kdeglobals][KDE]
widgetStyle={estilo}

[plasmarc][Theme]
name={minusc}

[kcminputrc][Mouse]
cursorTheme=Gurim

[kwinrc][org.kde.kdecoration2]
library=org.kde.kwin.aurorae
theme=__aurorae__svg__{traco}

[ksplashrc][KSplash]
Theme={lnf_id}

[Wallpaper]
Image=Gurim-LencoisMaranhenses
""")
    gravar(os.path.join(lnf, "metadata.json"),
           metadata(lnf_id, nome, f"{nome}: vidro com as cores do Gurim OS. Não altera o layout dos painéis.",
                    "Plasma/LookAndFeel"))

    # ---------------------------------------------------------------- versão opaca
    # Plasma style e tema global sem transparência (sem translucent/: igual com ou sem
    # desfoque). O Kvantum opaco (GurimOpaco) e o desfoque desligado vêm do gurim-tema opaco,
    # que o login aplica sozinho quando este tema global é escolhido nas Configurações.
    d_op = d + "-opaco"
    copiar(d, d_op)
    shutil.rmtree(os.path.join(d_op, "translucent"), ignore_errors=True)
    plasma_fosco(d_op, OPACO_PLASMA, translucido=False)
    gravar(os.path.join(d_op, "metadata.json"),
           metadata(minusc + "-opaco", nome + " Opaco", f"Plasma style {nome} sem transparência",
                    extra={"X-Plasma-API-Minimum-Version": "6.0"}))
    lnf_op = lnf + "-opaco"
    copiar(lnf, lnf_op)
    padroes = ler(os.path.join(lnf, "contents/defaults"))
    padroes = padroes.replace(f"[plasmarc][Theme]\nname={minusc}\n", f"[plasmarc][Theme]\nname={minusc}-opaco\n")
    gravar(os.path.join(lnf_op, "contents/defaults"), padroes)
    gravar(os.path.join(lnf_op, "metadata.json"),
           metadata(lnf_id + "-opaco", nome + " Opaco",
                    f"{nome} Opaco: cores do Gurim OS sem transparência nem desfoque. Não altera o layout dos painéis.",
                    "Plasma/LookAndFeel"))

# -------------------------------------------------------------------- Kvantum
# "Gurim" (claro) e "GurimDark" (escuro): o estilo kvantum-dark do tema escuro
# usa a variante Dark sozinho. Versões opacas para placas sem desfoque.
K = os.path.join(USR, "Kvantum")


# Vidro fosco: camada colorida quase opaca (88%) COM o desfoque do KWin atrás (fosco = vidro
# jateado). Na captura de tela o desfoque fica (KWin do Gurim, sem piscada no OBS).
OPACO = {"translucent_windows": "false", "reduce_window_opacity": "0", "blurring": "false",
         "popup_blurring": "false", "reduce_menu_opacity": "0"}
FOSCO = {"translucent_windows": "true", "reduce_window_opacity": "12", "blurring": "true",
         "popup_blurring": "true", "reduce_menu_opacity": "8", "blur_translucent": "true"}


def neutralizar(texto):
    """Fosco escuro sem o cinza-azulado do Spectrum: cinzas azulados/arroxeados (pouca
    saturação) viram cinza neutro com a mesma luminosidade, como o fundo do esquema
    Gurim Escuro (36,36,36). O azul do Gurim e as cores fortes ficam."""
    import colorsys

    def troca(m):
        cor, alfa = m.group(1), m.group(2) or ""
        r, g, b = (int(cor[i:i + 2], 16) / 255 for i in (0, 2, 4))
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        if not (180 <= h * 360 <= 300 and s < 0.45):
            return m.group(0)
        v = round(l * 255)
        return f"#{v:02x}{v:02x}{v:02x}{alfa}"
    return re.sub(r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?(?![0-9a-fA-F])", troca, texto)


def kv_tema(origem, nome_origem, destino, nome, ajustes=None, neutro=False):
    os.makedirs(destino, exist_ok=True)
    texto = ler(os.path.join(origem, f"{nome_origem}.kvconfig"))
    for chave, valor in (ajustes or {}).items():
        if re.search(rf"(?m)^{chave}=", texto):
            texto = re.sub(rf"(?m)^{chave}=.*$", f"{chave}={valor}", texto)
        else:
            texto = texto.replace("[%General]\n", f"[%General]\n{chave}={valor}\n", 1)
    svg = ler(os.path.join(origem, f"{nome_origem}.svg"))
    if neutro:
        texto, svg = neutralizar(texto), neutralizar(svg)
    gravar(os.path.join(destino, f"{nome}.kvconfig"), texto)
    gravar(os.path.join(destino, f"{nome}.svg"), svg)


for pasta, ajustes in (("Gurim", None), ("GurimFosco", FOSCO), ("GurimOpaco", OPACO)):
    shutil.rmtree(os.path.join(K, pasta), ignore_errors=True)
    kv_tema(os.path.join(KVANTUM, "GurimGlassLight"), "GurimGlassLight", os.path.join(K, pasta), pasta, ajustes)
    neutro = pasta in ("GurimFosco", "GurimOpaco")
    kv_tema(os.path.join(KVANTUM, "GurimSpectrum"), "GurimSpectrum", os.path.join(K, pasta), pasta + "Dark",
            ajustes, neutro)
    # a variante escura também como pasta própria (as duas formas são aceitas pelo Kvantum)
    shutil.rmtree(os.path.join(K, pasta + "Dark"), ignore_errors=True)
    kv_tema(os.path.join(KVANTUM, "GurimSpectrum"), "GurimSpectrum", os.path.join(K, pasta + "Dark"),
            pasta + "Dark", ajustes, neutro)

# -------------------------------------------------------------------- SDDM
breeze = os.path.join(USR, "sddm/themes/breeze")
sddm = os.path.join(USR, "sddm/themes/gurim")
if os.path.isdir(breeze):
    copiar(breeze, sddm)
    fundo_sddm = os.path.join(sddm, "fundo-gurim.jpg")
    magick(FUNDO, "-resize", "2560x1440^", "-gravity", "center", "-extent", "2560x1440",
           "-quality", "88", fundo_sddm)
    conf = os.path.join(sddm, "theme.conf")
    texto = ler(conf) if os.path.exists(conf) else "[General]\n"
    texto = re.sub(r"(?m)^background=.*\n?", "", texto)
    texto = re.sub(r"(?m)^type=.*\n?", "", texto)
    texto = texto.replace("[General]\n", "[General]\ntype=image\nbackground=fundo-gurim.jpg\n", 1)
    gravar(conf, texto)
    gravar(os.path.join(sddm, "theme.conf.user"), "")
    for arq in ("metadata.desktop",):
        p = os.path.join(sddm, arq)
        if os.path.exists(p):
            t = re.sub(r"(?m)^Name(\[[^]]*\])?=.*\n?", "", ler(p))
            t = t.replace("[SddmGreeterTheme]\n", "[SddmGreeterTheme]\nName=Gurim OS\n", 1)
            gravar(p, t)
else:
    print("aviso: tema Breeze do SDDM não encontrado; o SDDM usa o padrão")

print("temas Plasma: org.gurim.escuro, org.gurim.claro (vidro e fosco); Kvantum: Gurim, GurimFosco, GurimOpaco; SDDM: gurim")
