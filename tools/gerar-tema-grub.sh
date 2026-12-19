#!/usr/bin/env bash
# Gera fontes (.pf2) e peças gráficas do tema GRUB do Gurim OS.
# Uso: wsl -u root -- bash tools/gerar-tema-grub.sh
# Requer: grub-common (grub-mkfont), imagemagick, fonts-dejavu-core
set -euo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
TEMA=$PROJETO/iso-overlay/boot/grub/themes/gurim
FONTES=/usr/share/fonts/truetype/dejavu
mkdir -p "$TEMA"

# Fontes: o nome interno vira "DejaVu Sans Regular 20", "DejaVu Sans Bold 20" etc.
for t in 16 20; do
    grub-mkfont -s $t -o "$TEMA/dejavu-sans-$t.pf2"      "$FONTES/DejaVuSans.ttf"
    grub-mkfont -s $t -o "$TEMA/dejavu-sans-bold-$t.pf2" "$FONTES/DejaVuSans-Bold.ttf"
done
grub-mkfont -s 16 -o "$TEMA/dejavu-sans-mono-16.pf2" "$FONTES/DejaVuSansMono.ttf"

# Peças gráficas: sempre "PNG32:" (RGBA 8 bits). O leitor de PNG do GRUB não
# aceita PNG com paleta, que o ImageMagick escolhe sozinho para imagens simples.

# O GRUB só usa uma moldura ("styled box") se as 9 peças existirem:
# nw n ne / w c e / sw s se. Bordas e cantos que não queremos = 1x1 transparente.
bordas_vazias() {
    local p
    for p in nw n ne sw s se; do convert -size 1x1 xc:none "PNG32:$TEMA/${1}_$p.png"; done
}

# Item selecionado: pílula amarela (#F6B800) com 44 px de altura
A=44; R=$((A / 2)); COR='#F6B800'
convert -size ${R}x${A} xc:none -fill "$COR" -draw "circle $R,$R $R,0" "PNG32:$TEMA/select_w.png"
convert -size ${R}x${A} xc:none -fill "$COR" -draw "circle 0,$R 0,0"   "PNG32:$TEMA/select_e.png"
convert -size 8x${A}    xc:"$COR" "PNG32:$TEMA/select_c.png"
bordas_vazias select

# Barra de tempo restante (fundo azul-escuro, preenchimento amarelo)
for nome in barra:'#2A3550' barra_hl:'#F6B800'; do
    n=${nome%%:*}; c=${nome#*:}
    convert -size 3x6 xc:none -fill "$c" -draw "rectangle 0,0 2,5" "PNG32:$TEMA/${n}_w.png"
    convert -size 3x6 xc:none -fill "$c" -draw "rectangle 0,0 2,5" "PNG32:$TEMA/${n}_e.png"
    convert -size 8x6 xc:"$c" "PNG32:$TEMA/${n}_c.png"
    bordas_vazias "$n"
done

ls -la "$TEMA"
