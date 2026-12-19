#!/usr/bin/env python3
"""Gurim OS — cursor "Gurim", feito do Bibata Modern (GPL-3.0, github.com/ful1e5/Bibata_Cursor)
com as cores do Gurim: corpo azul do gaturamo, borda branca e relógio amarelo.

Uso: gerar-cursor.py <código-fonte do Bibata> <pasta de saída do tema>
Lê os SVG de svg/modern e as definições de configs/normal/x.build.toml (pontos de clique,
nomes, atalhos), desenha cada tamanho direto do vetor e grava no formato Xcursor
(sem depender do clickgen).
"""
import os
import re
import struct
import sys
import tomllib

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

CORES = {"#00FF00": "#1D3C86",   # corpo
         "#0000FF": "#FFFFFF",   # borda
         "#FF0000": "#F6B800"}   # fundo do relógio (espera)
TAMANHOS = [24, 28, 32, 40, 48, 56, 64, 72, 96]
NOME = "Gurim"


def svg_colorido(caminho):
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()
    for de, para in CORES.items():
        texto = re.sub(re.escape(de), para, texto, flags=re.I)
    return texto.encode("utf-8")


def desenhar(dados, tam):
    """ARGB pré-multiplicado (uint32 little-endian), como o Xcursor quer."""
    ld = GdkPixbuf.PixbufLoader.new_with_type("svg")
    ld.set_size(tam, tam)
    ld.write(dados)
    ld.close()
    pb = ld.get_pixbuf()
    if not pb.get_has_alpha():
        pb = pb.add_alpha(False, 0, 0, 0)
    w, h, rs = pb.get_width(), pb.get_height(), pb.get_rowstride()
    px = pb.get_pixels()
    saida = bytearray()
    for y in range(h):
        linha = px[y * rs: y * rs + w * 4]
        for x in range(0, w * 4, 4):
            r, g, b, a = linha[x], linha[x + 1], linha[x + 2], linha[x + 3]
            r, g, b = (r * a + 127) // 255, (g * a + 127) // 255, (b * a + 127) // 255
            saida += struct.pack("<I", (a << 24) | (r << 16) | (g << 8) | b)
    return w, h, bytes(saida)


def xcursor(quadros):
    """quadros: lista de (tamanho, w, h, xhot, yhot, atraso, pixels)."""
    n = len(quadros)
    cab = struct.pack("<4sIII", b"Xcur", 16, 0x10000, n)
    pos = 16 + n * 12
    toc, corpo = b"", b""
    for tam, w, h, xh, yh, atraso, pix in quadros:
        toc += struct.pack("<III", 0xFFFD0002, tam, pos)
        bloco = struct.pack("<IIIIIIIII", 36, 0xFFFD0002, tam, 1, w, h, xh, yh, atraso) + pix
        corpo += bloco
        pos += len(bloco)
    return cab + toc + corpo


def main(fonte, destino):
    with open(os.path.join(fonte, "configs/normal/x.build.toml"), "rb") as f:
        cfg = tomllib.load(f)["cursors"]
    padrao = cfg.pop("fallback_settings")
    svgdir = os.path.join(fonte, "svg/modern")
    cur = os.path.join(destino, "cursors")
    os.makedirs(cur, exist_ok=True)
    feitos = 0
    for chave, c in cfg.items():
        nome = c.get("x11_name", chave)
        base = c["png"].replace(".png", "")
        if "*" in base:   # animado: pasta com quadros nome-01.svg, nome-02.svg...
            pasta = os.path.join(svgdir, base.split("-*")[0])
            arquivos = sorted(os.path.join(pasta, a) for a in os.listdir(pasta) if a.endswith(".svg"))
        else:
            arquivos = [os.path.join(svgdir, base + ".svg")]
        arquivos = [a for a in arquivos if os.path.exists(a)]
        if not arquivos:
            print(f"aviso: sem SVG para {nome}")
            continue
        xh = c.get("x_hotspot", padrao["x_hotspot"])
        yh = c.get("y_hotspot", padrao["y_hotspot"])
        atraso = c.get("x11_delay", padrao["x11_delay"]) if len(arquivos) > 1 else 0
        svgs = [svg_colorido(a) for a in arquivos]
        quadros = []
        for tam in TAMANHOS:
            for dados in svgs:
                w, h, pix = desenhar(dados, tam)
                quadros.append((tam, w, h, min(w - 1, round(xh * w / 256)),
                                min(h - 1, round(yh * h / 256)), atraso, pix))
        with open(os.path.join(cur, nome), "wb") as f:
            f.write(xcursor(quadros))
        for atalho in c.get("x11_symlinks", []):
            alvo = os.path.join(cur, atalho)
            if os.path.lexists(alvo):
                os.remove(alvo)
            os.symlink(nome, alvo)
        feitos += 1
    with open(os.path.join(destino, "index.theme"), "w", encoding="utf-8") as f:
        f.write(f"[Icon Theme]\nName={NOME}\nComment=Cursor do Gurim OS, feito do Bibata Modern\n"
                "Inherits=Bibata-Modern-Classic\n")
    with open(os.path.join(destino, "cursor.theme"), "w", encoding="utf-8") as f:
        f.write(f"[Icon Theme]\nName={NOME}\nInherits={NOME}\n")
    print(f"cursor {NOME}: {feitos} cursores, tamanhos {TAMANHOS}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
