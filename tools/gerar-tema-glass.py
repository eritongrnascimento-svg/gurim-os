#!/usr/bin/env python3
"""Gera os temas do Gurim OS (forks) para GTK 2/3/4, Cinnamon, Muffin, Plank e Kvantum.
Roda dentro do chroot do build (hook 55).

  Gurim-Glass-Dark   fork da Space-transparency (GPL-3): GTK, Cinnamon e bordas,
                     destaque trocado pelo azul/amarelo do Gurim, painel e menus de vidro
  Gurim-Glass-Light  gerado do escuro: tons neutros invertidos, destaques mantidos;
                     bordas de janela do WhiteSur-Light (claras)
  Gurim-CyberDusk    apps (GTK 3/4) do CyberDusk-RoundedGlass; painel e bordas do Gurim-Glass-Dark
  Gurim-Nord         apps do CDRG-Nord;   painel e bordas do Gurim-Glass-Dark
  Gurim-Square       apps do CDRG-opaque-square; painel e bordas do Gurim-Glass-Dark
  Kvantum            GurimSpectrum (fork do Spectrum-Dark) e GurimGlassLight (KvMojaveLight)
  Plank              Gurim-Glass-Dark e Gurim-Glass-Light

Uso: gerar-tema-glass.py <temas_base> <temas_sistema> <kvantum_sistema> <raiz_saida>
"""
import colorsys
import os
import re
import shutil
import sys

BASE, TEMAS_SISTEMA, KVANTUM_SISTEMA, RAIZ = sys.argv[1:5]
TEMAS = os.path.join(RAIZ, "usr/share/themes")
AZUL = (59, 111, 224)        # #3b6fe0 — azul Gurim (seleção, foco, links)
AMARELO = (246, 184, 0)      # #f6b800 — amarelo Gurim (estados ativos, interruptores)


# ------------------------------------------------------------------ cores
def hsl(r, g, b):
    return colorsys.rgb_to_hls(r / 255, g / 255, b / 255)


def rgb(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return round(r * 255), round(g * 255), round(b * 255)


def destaque_gurim(r, g, b):
    """Azul-violeta da Space (#495aff, #3f51ff...) vira azul Gurim; o verde-neon vira amarelo."""
    h, l, s = hsl(r, g, b)
    if s < 0.35:
        return r, g, b
    if 225 / 360 <= h <= 255 / 360:
        return rgb(hsl(*AZUL)[0], l, s)
    if 130 / 360 <= h <= 160 / 360:          # #71f79f e vizinhos
        return rgb(hsl(*AMARELO)[0], max(l, 0.45), s)
    return r, g, b


def claro(r, g, b):
    """Tons neutros (fundos, textos, bordas) invertidos; cores de destaque ficam."""
    h, l, s = hsl(r, g, b)
    if s > 0.22:
        return r, g, b
    # Fundos escuros viram claros (bem claros); textos claros viram escuros (bom contraste)
    l2 = 1.0 - l * 0.55 if l < 0.5 else (1.0 - l) * 0.62
    return rgb(h, l2, s * 0.6)


def mapear_cores(css, funcao):
    def hexa(m):
        v = m.group(0)
        r, g, b = (int(v[i:i + 2], 16) for i in (1, 3, 5))
        return "#%02x%02x%02x" % funcao(r, g, b)

    def rgba(m):
        nums = [x.strip() for x in m.group(2).split(",")]
        r, g, b = funcao(*(int(float(x)) for x in nums[:3]))
        resto = (", " + nums[3]) if len(nums) > 3 else ""
        return f"{m.group(1)}({r}, {g}, {b}{resto})"

    css = re.sub(r"#[0-9a-fA-F]{6}\b", hexa, css)
    css = re.sub(r"\b(rgba?)\(([0-9.,\s]+)\)", rgba, css)
    # brancos/pretos por nome
    if funcao is claro:
        css = re.sub(r"(?<![\w-])(white)(?![\w-])", "#1d2027", css)
        css = re.sub(r"(?<![\w-])(black)(?![\w-])", "#ffffff", css)
    return css


def ler(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def gravar(p, texto):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(texto)


def transformar_css(pasta, funcao, pastas=("gtk-3.0", "gtk-4.0", "cinnamon")):
    for sub in pastas:
        raiz = os.path.join(pasta, sub)
        if not os.path.isdir(raiz):
            continue
        for nome in os.listdir(raiz):
            if nome.endswith(".css"):
                p = os.path.join(raiz, nome)
                gravar(p, mapear_cores(ler(p), funcao))


def index_theme(pasta, nome, comentario, metacity, icones):
    gravar(os.path.join(pasta, "index.theme"), f"""[Desktop Entry]
Type=X-GNOME-Metatheme
Name={nome}
Comment={comentario}
Encoding=UTF-8

[X-GNOME-Metatheme]
GtkTheme={nome}
MetacityTheme={metacity}
IconTheme={icones}
CursorTheme=Gurim
ButtonLayout=close,minimize,maximize:
""")


# ------------------------------------------------------------------ vidro do Cinnamon
# A Blur Cinnamon desfoca o que está atrás; o tema só deixa o fundo translúcido.
# Sem sombras externas nem setas: a área desfocada coincide com o menu/painel
# (era isso que formava o "retângulo de sombra" em volta).
VIDRO_CINNAMON = {
    "escuro": """
/* ===== Gurim Glass (escuro) ===== */
#panel { background-color: rgba(18, 20, 28, 0.42); box-shadow: none; }
.panel-top { border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
.panel-bottom { border-top: 1px solid rgba(255, 255, 255, 0.06); }
.menu, .popup-menu, .popup-combo-menu {
  background-color: rgba(20, 23, 32, 0.62); border: 1px solid rgba(255, 255, 255, 0.10);
  border-radius: 14px; box-shadow: none; }
.popup-menu-boxpointer, .menu-boxpointer { -arrow-rise: 0; -arrow-base: 0; -arrow-border-width: 0;
  -arrow-background-color: transparent; -arrow-border-color: transparent; }
#notification, .notification { background-color: rgba(20, 23, 32, 0.66); border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.10); box-shadow: none; }
.switcher-list { background-color: rgba(20, 23, 32, 0.55); border-radius: 20px;
  border: 1px solid rgba(255, 255, 255, 0.12); box-shadow: none; }
.osd-window, .info-osd { background-color: rgba(20, 23, 32, 0.60); border-radius: 18px; box-shadow: none; }
""",
    "claro": """
/* ===== Gurim Glass (claro) ===== */
#panel { background-color: rgba(250, 251, 255, 0.40); box-shadow: none; }
.panel-top { border-bottom: 1px solid rgba(255, 255, 255, 0.45); }
.panel-bottom { border-top: 1px solid rgba(255, 255, 255, 0.45); }
.menu, .popup-menu, .popup-combo-menu {
  background-color: rgba(248, 249, 253, 0.66); border: 1px solid rgba(255, 255, 255, 0.60);
  border-radius: 14px; box-shadow: none; }
.popup-menu-boxpointer, .menu-boxpointer { -arrow-rise: 0; -arrow-base: 0; -arrow-border-width: 0;
  -arrow-background-color: transparent; -arrow-border-color: transparent; }
#notification, .notification { background-color: rgba(248, 249, 253, 0.70); border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.60); box-shadow: none; }
.switcher-list { background-color: rgba(248, 249, 253, 0.58); border-radius: 20px;
  border: 1px solid rgba(255, 255, 255, 0.60); box-shadow: none; }
.osd-window, .info-osd { background-color: rgba(248, 249, 253, 0.64); border-radius: 18px; box-shadow: none; }
""",
}


# ------------------------------------------------------------------ temas
def gurim_glass_escuro():
    destino = os.path.join(TEMAS, "Gurim-Glass-Dark")
    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(os.path.join(BASE, "Space-transparency"), destino)
    for lixo in ("gnome-shell", "README.md", "Art"):
        p = os.path.join(destino, lixo)
        if os.path.isdir(p):
            shutil.rmtree(p)
    transformar_css(destino, destaque_gurim)
    for css in ("cinnamon.css", "cinnamon-dark.css"):
        p = os.path.join(destino, "cinnamon", css)
        if os.path.exists(p):
            gravar(p, ler(p) + VIDRO_CINNAMON["escuro"])
    index_theme(destino, "Gurim-Glass-Dark", "Gurim Glass escuro (fork da Space-transparency, GPL-3)",
                "Gurim-Glass-Dark", "WhiteSur-dark")
    return destino


def gurim_glass_claro(escuro):
    destino = os.path.join(TEMAS, "Gurim-Glass-Light")
    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(escuro, destino)
    # Apps que pedem o modo escuro continuam recebendo o CSS escuro
    for v in ("gtk-3.0", "gtk-4.0"):
        shutil.copy2(os.path.join(escuro, v, "gtk.css"), os.path.join(destino, v, "gtk-dark.css"))
    for v in ("gtk-3.0", "gtk-4.0"):
        p = os.path.join(destino, v, "gtk.css")
        gravar(p, mapear_cores(ler(p), claro))
    # Cinnamon: tira a camada escura e põe a clara antes de inverter o resto
    for css in ("cinnamon.css", "cinnamon-dark.css"):
        p = os.path.join(destino, "cinnamon", css)
        if os.path.exists(p):
            texto = ler(p).split("/* ===== Gurim Glass (escuro) ===== */")[0]
            gravar(p, mapear_cores(texto, claro) + VIDRO_CINNAMON["claro"])
    # Bordas de janela claras (as da Space são escuras)
    origem = os.path.join(TEMAS_SISTEMA, "WhiteSur-Light", "metacity-1")
    if os.path.isdir(origem):
        shutil.rmtree(os.path.join(destino, "metacity-1"), ignore_errors=True)
        shutil.copytree(origem, os.path.join(destino, "metacity-1"), symlinks=True)
    index_theme(destino, "Gurim-Glass-Light", "Gurim Glass claro (gerado do Gurim Glass escuro)",
                "Gurim-Glass-Light", "WhiteSur-light")


def variante_cdrg(nome, pasta_base, escuro):
    destino = os.path.join(TEMAS, nome)
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino)
    origem = os.path.join(BASE, pasta_base)
    for v in ("gtk-3.0", "gtk-4.0"):
        os.makedirs(os.path.join(destino, v))
        css = os.path.join(origem, v, "gtk.css")
        if os.path.exists(css):
            shutil.copy2(css, os.path.join(destino, v, "gtk.css"))
    # Painel, menus, bordas e GTK 2 do Gurim Glass (os CDRG só têm GTK 3/4 e GNOME Shell)
    for sub in ("cinnamon", "metacity-1", "gtk-2.0", "assets"):
        if os.path.isdir(os.path.join(escuro, sub)):
            shutil.copytree(os.path.join(escuro, sub), os.path.join(destino, sub), symlinks=True)
    index_theme(destino, nome, f"Apps no estilo {pasta_base}; painel e bordas do Gurim Glass",
                nome, "WhiteSur-dark")


def plank(variante, inicio, fim, interno):
    gravar(os.path.join(RAIZ, "usr/share/plank/themes", f"Gurim-Glass-{variante}", "dock.theme"), f"""[PlankTheme]
TopRoundness=22
BottomRoundness=22
LineWidth=1
OuterStrokeColor=0;;0;;0;;30
FillStartColor={inicio}
FillEndColor={fim}
InnerStrokeColor={interno}

[PlankDockTheme]
HorizPadding=2
TopPadding=3
BottomPadding=3
ItemPadding=4
IndicatorSize=4
IconShadowSize=0
UrgentBounceHeight=1.5
LaunchBounceHeight=0.6
FadeOpacity=1
ClickTime=300
UrgentBounceTime=600
LaunchBounceTime=600
ActiveTime=300
SlideTime=200
FadeTime=250
HideTime=200
GlowSize=0
GlowTime=0
GlowPulseTime=0
UrgentHueShift=150
ItemMoveTime=200
CascadeHide=true
BadgeColor=59;;111;;224;;255
""")


def kvantum_copiar(origem, nome_base, nome):
    destino = os.path.join(RAIZ, "usr/share/Kvantum", nome)
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino)
    for arq in os.listdir(origem):
        ext = os.path.splitext(arq)[1]
        alvo = nome + ext if arq.startswith(nome_base + ".") else arq
        shutil.copy2(os.path.join(origem, arq), os.path.join(destino, alvo))
    return os.path.join(destino, nome + ".kvconfig")


def kv_definir(texto, secao, chave, valor):
    bloco = re.search(rf"(?ms)^\[{re.escape(secao)}\]\n(.*?)(?=^\[|\Z)", texto)
    if not bloco:
        return texto.rstrip("\n") + f"\n\n[{secao}]\n{chave}={valor}\n"
    corpo = bloco.group(1)
    if re.search(rf"(?m)^{re.escape(chave)}=", corpo):
        novo = re.sub(rf"(?m)^{re.escape(chave)}=.*$", f"{chave}={valor}", corpo)
    else:
        novo = corpo + f"{chave}={valor}\n"
    return texto[:bloco.start(1)] + novo + texto[bloco.end(1):]


def kvantum(nome, origem, nome_base, opacidade, cores, menus="20"):
    kv = kvantum_copiar(origem, nome_base, nome)
    texto = ler(kv)
    # Opacidade calibrada para leitura: o desfoque do KWin (Better Blur DX) fica atrás, então o
    # fundo continua visível como vidro sem que o texto perca contraste.
    for chave, valor in (("translucent_windows", "true"), ("reduce_window_opacity", opacidade),
                         ("reduce_menu_opacity", menus),
                         ("blurring", "true"), ("popup_blurring", "true"), ("composite", "true")):
        texto = kv_definir(texto, "%General", chave, valor)
    texto = kv_definir(texto, "%General", "comment", f"{nome} — Gurim OS")
    for chave, valor in (("transparent_dolphin_view", "true"), ("blur_translucent", "true")):
        texto = kv_definir(texto, "Hacks", chave, valor)
    for chave, valor in cores.items():
        texto = kv_definir(texto, "GeneralColors", chave, valor)
    gravar(kv, texto)


# ------------------------------------------------------------------ execução
escuro = gurim_glass_escuro()
gurim_glass_claro(escuro)
for nome, pasta in (("Gurim-CyberDusk", "CDRG-RoundedGlass"), ("Gurim-Nord", "CDRG-Nord"),
                    ("Gurim-Square", "CDRG-Square")):
    if os.path.isdir(os.path.join(BASE, pasta)):
        variante_cdrg(nome, pasta, escuro)

plank("Dark", "24;;27;;38;;110", "24;;27;;38;;140", "255;;255;;255;;30")
plank("Light", "250;;250;;253;;120", "250;;250;;253;;150", "255;;255;;255;;170")

azul = "#%02x%02x%02x" % AZUL
kvantum("GurimSpectrum", os.path.join(BASE, "kvantum", "Spectrum-Dark-Kvantum"), "Spectrum-Dark-Kvantum",
        "14", {"highlight.color": azul, "highlight.text.color": "#ffffff", "link.color": "#7da2f2"})
kvantum("GurimGlassLight", os.path.join(KVANTUM_SISTEMA, "KvMojaveLight"), "KvMojaveLight",
        "10", {"highlight.color": azul, "highlight.text.color": "#ffffff", "link.color": "#1f3f8f"}, menus="15")

for t in sorted(os.listdir(TEMAS)):
    if t.startswith("Gurim-"):
        print("tema:", t)
print("kvantum: GurimSpectrum, GurimGlassLight; plank: Gurim-Glass-Dark, Gurim-Glass-Light")
