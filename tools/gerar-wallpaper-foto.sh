#!/usr/bin/env bash
# Wallpaper 3840x2160 a partir de uma foto pequena: o fundo é a própria foto
# ampliada e muito desfocada (vira bokeh); o assunto é ampliado com Lanczos,
# ganha nitidez e entra com borda suave, à direita, com leve contraluz.
# Uso: gerar-wallpaper-foto.sh <foto> <saida.png>
set -euo pipefail
FOTO=${1:?foto}; SAIDA=${2:?saida}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
W=3840; H=2160

# Fundo: só a faixa de cima da foto (bokeh puro, sem o pássaro — senão aparece um
# "fantasma" dele desfocado), ampliada para a tela inteira, desfoque forte
read -r FW FH < <(magick identify -format '%w %h\n' "$FOTO")
magick "$FOTO" -crop "${FW}x$((FH * 26 / 100))+0+0" +repage \
    -resize "${W}x${H}!" -blur 0x80 -modulate 90,115 "$T/fundo.png"

# Assunto: ampliado 3x (Lanczos), nitidez e contraste locais suaves
magick "$FOTO" -filter Lanczos -resize 300% -unsharp 0x1.6+0.9+0.02 \
    -modulate 100,108 -sigmoidal-contrast 3x50% "$T/assunto.png"
read -r AW AH < <(magick identify -format '%w %h
' "$T/assunto.png")

# Máscara: elipse em volta do pássaro, com borda bem suave (o resto vem do fundo)
magick -size "${AW}x${AH}" xc:black -fill white \
    -draw "ellipse $((AW * 50 / 100)),$((AH * 52 / 100)) $((AW * 46 / 100)),$((AH * 40 / 100)) 0,360" \
    -blur 0x90 "$T/mascara.png"
magick "$T/assunto.png" "$T/mascara.png" -alpha off -compose CopyOpacity -composite "$T/recorte.png"

# Vinheta: branco no centro (não escurece), cinza nos cantos; gradiente maior que a
# tela e recortado no centro, para não formar um círculo visível
magick -size "${W}x${W}" radial-gradient:white-gray55 -gravity center -background gray55 \
    -extent "${W}x${H}" "$T/vinheta.png"

# Composição: pássaro à direita do centro, depois a vinheta
X=$((W * 56 / 100 - AW / 2)); Y=$((H * 50 / 100 - AH / 2))
magick "$T/fundo.png" "$T/recorte.png" -geometry "+${X}+${Y}" -compose over -composite \
    "$T/vinheta.png" -compose multiply -composite -quality 95 "$SAIDA"
echo "gerado: $(basename "$SAIDA") ($(magick identify -format '%wx%h' "$SAIDA"))"
