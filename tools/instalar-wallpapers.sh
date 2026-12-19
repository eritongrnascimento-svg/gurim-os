#!/usr/bin/env bash
# Copia os wallpapers gerados (artwork/wallpapers/gerado) para o sistema, em JPG
# de alta qualidade (os PNG em 4K têm ~7 MB cada).
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
D=$P/sistema/usr/share/backgrounds/gurim
mkdir -p "$D"
for n in entardecer vidro foto; do
    magick "$P/artwork/wallpapers/gerado/gurim-$n.png" -quality 92 -sampling-factor 4:4:4 "$D/gurim-$n.jpg"
    echo "$(basename "$D/gurim-$n.jpg"): $(du -h "$D/gurim-$n.jpg" | cut -f1)"
done
