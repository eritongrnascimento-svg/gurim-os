#!/usr/bin/env bash
# Gera as versões claras dos papéis de parede (tema claro) em artwork/wallpapers/gerado/ e
# copia para sistema/usr/share/backgrounds/gurim/ como *-claro.jpg. Renderiza com o Firefox
# em modo headless (perfil temporário, não mexe no Firefox do usuário).
#   apresentacao-clara.html   -> gurim-apresentacao-claro.jpg
#   cenas.html?v=vidro-claro  -> gurim-vidro-claro.jpg
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
W=$P/artwork/wallpapers
D=$P/sistema/usr/share/backgrounds/gurim
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

render() {   # render <url> <png>
    firefox --headless --no-remote --profile "$TMP/perfil" --window-size 3840,2160 \
        --screenshot "$2" "$1" >/dev/null 2>&1
    [[ -s $2 ]] || { echo "ERRO: não renderizou $1"; exit 1; }
}
mkdir -p "$TMP/perfil" "$W/gerado"
render "file://$W/apresentacao-clara.html" "$W/gerado/gurim-apresentacao-claro.png"
render "file://$W/cenas.html?v=vidro-claro" "$W/gerado/gurim-vidro-claro.png"
for n in apresentacao-claro vidro-claro; do
    magick "$W/gerado/gurim-$n.png" -crop 3840x2160+0+0 +repage -quality 92 -sampling-factor 4:4:4 "$D/gurim-$n.jpg"
    echo "$D/gurim-$n.jpg"
done
