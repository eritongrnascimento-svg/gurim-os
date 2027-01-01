#!/usr/bin/env python3
"""Gurim OS: liga os temas globais do Plasma ao layout do Gurim.

1. Temas de aparência (org.gurim.escuro/claro e os -opaco): ganham contents/layouts com o layout
   do Gurim. Se alguém aplicar o tema pelas Configurações do Plasma marcando "Layout da área de
   trabalho", os painéis voltam ao layout escolhido no gurim-layout (e não ao painel do Breeze).
   A troca de tema pelo gurim-tema, pela troca automática dia/noite e pelo plasma-apply-lookandfeel
   continua sem mexer nos painéis (o layout só roda quando pedido).
2. Temas de layout (org.gurim.layout-mac / -plank / -11): os layouts do gurim-layout na lista de
   Temas globais. O script grava a escolha no ~/.config/gurimrc e monta os painéis; depois o
   gurim-tema-vigia termina o serviço (Plank, botões das janelas) e devolve a aparência Gurim que
   estava antes (o pacote de layout não traz cores próprias).

Uso: gerar-temas-layout.py <raiz>   (raiz = / no sistema; no build, o hook 55 depois dos temas)
"""
import json
import os
import re
import sys

import cairo
import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import GdkPixbuf  # noqa: E402

RAIZ = sys.argv[1] if len(sys.argv) > 1 else "/"
LNF = os.path.join(RAIZ, "usr/share/plasma/look-and-feel")
MODELO = os.path.join(RAIZ, "usr/share/plasma/layout-templates/org.gurim.desktop/contents/layout.js")
FUNDO = os.path.join(RAIZ, "usr/share/backgrounds/gurim/gurim-mata.jpg")
sys.path.insert(0, os.path.join(RAIZ, "usr/lib/gurim"))
import gurim_layout as GL  # noqa: E402

APARENCIA = ["org.gurim.escuro", "org.gurim.claro", "org.gurim.escuro-opaco", "org.gurim.claro-opaco"]
ARQ_LAYOUT = "contents/layouts/org.kde.plasma.desktop-layout.js"

# Depois do layout: área de trabalho com papel de parede de imagem (o Plasma recria as áreas de
# trabalho ao aplicar um layout de tema global; sem imagem, fica o fundo do Gurim).
FIM = """
// Gurim: áreas de trabalho recriadas pelo Plasma ficam com o fundo do Gurim
tentar(function () {
    var areas = desktopsForActivity(currentActivity());
    for (var i = 0; i < areas.length; i++) {
        var a = areas[i];
        a.wallpaperPlugin = "org.kde.image";
        a.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
        if (!a.readConfig("Image", "")) a.writeConfig("Image", "file:///usr/share/wallpapers/Gurim-LencoisMaranhenses/");
    }
}, "fundo");
"""


def gravar(caminho, texto, modo="w"):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, modo, encoding=None if "b" in modo else "utf-8") as f:
        f.write(texto)


def script(layout=None):
    with open(MODELO, encoding="utf-8") as f:
        corpo = f.read()
    topo = "// Gerado por tools/gerar-temas-layout.py a partir do modelo org.gurim.desktop: não editar aqui.\n"
    if layout:
        topo += (f'var GURIM_LAYOUT_FIXO = "{layout}";\n'
                 f'try {{ ConfigFile("gurimrc", "Layout").writeEntry("Atual", "{layout}"); }} catch (e) {{}}\n')
    return topo + corpo + FIM


def previa(caminho, tipo, w, h, jpeg=False):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24 if jpeg else cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(s)
    if jpeg:   # JPEG não tem transparência: cantos no azul do Gurim
        cr.set_source_rgb(0.04, 0.08, 0.19)
        cr.paint()
    fundo = None
    if os.path.exists(FUNDO):
        fundo = GdkPixbuf.Pixbuf.new_from_file_at_scale(FUNDO, w, h, False)
    GL.desenhar_previa(cr, w, h, tipo, GL.LADO_PADRAO[tipo], fundo)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    if not jpeg:
        s.write_to_png(caminho)
        return
    tmp = caminho + ".png"
    s.write_to_png(tmp)
    GdkPixbuf.Pixbuf.new_from_file(tmp).savev(caminho, "jpeg", ["quality"], ["88"])
    os.unlink(tmp)


def metadata(id_, nome, descricao):
    return json.dumps({"KPlugin": {"Authors": [{"Name": "Gurim OS"}], "Description": descricao, "Id": id_,
                                   "License": "GPL-3.0-or-later", "Name": nome, "Version": "0.3.3",
                                   "Website": "https://gurimos.cloud"},
                       "KPackageStructure": "Plasma/LookAndFeel"}, ensure_ascii=False, indent=4) + "\n"


def main():
    feitos = []
    for id_ in APARENCIA:
        pasta = os.path.join(LNF, id_)
        if not os.path.isdir(pasta):
            continue
        gravar(os.path.join(pasta, ARQ_LAYOUT), script())
        meta = os.path.join(pasta, "metadata.json")
        with open(meta, encoding="utf-8") as f:
            texto = f.read()
        texto = re.sub(r"Não altera o layout dos painéis\.",
                       "Com “Layout da área de trabalho” marcado, volta ao layout do Gurim.", texto)
        gravar(meta, texto)
        feitos.append(id_)
    for tipo, (nome, desc) in GL.LAYOUTS.items():
        id_ = f"org.gurim.layout-{tipo}"
        pasta = os.path.join(LNF, id_)
        gravar(os.path.join(pasta, ARQ_LAYOUT), script(tipo))
        # defaults próprio (senão o Plasma usaria o do Breeze): sem cores, a aparência fica a do Gurim
        gravar(os.path.join(pasta, "contents/defaults"),
               "# Layout do Gurim: só os painéis. A aparência continua a do tema Gurim em uso\n"
               "# (o gurim-tema-vigia devolve o tema de antes logo depois).\n")
        previa(os.path.join(pasta, "contents/previews/preview.png"), tipo, 600, 338)
        previa(os.path.join(pasta, "contents/previews/fullscreenpreview.jpg"), tipo, 1280, 720, jpeg=True)
        gravar(os.path.join(pasta, "metadata.json"),
               metadata(id_, f"Layout {nome}", f"{desc}. Só monta os painéis; as cores continuam as do tema "
                                                "do Gurim em uso. Marque “Layout da área de trabalho”."))
        feitos.append(id_)
    print("Temas globais com layout do Gurim:", ", ".join(feitos))


if __name__ == "__main__":
    main()
