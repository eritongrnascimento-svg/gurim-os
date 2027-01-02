#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Player para o gurim-apt (pacotes-prontos/gurim-player_<versão>_all.deb).
# Uso: bash tools/empacotar-player.sh      (sem sudo; versão = VERSAO do gurim-player)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). A biblioteca comum
# gurim_aparencia.py fica fora do pacote: já vem em todo Gurim OS e é usada por outros apps.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-player")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-player.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-player
for f in usr/bin/gurim-player:755 usr/lib/gurim/gurim_player_servicos.py:644 usr/lib/gurim/gurim_player_midia.py:644 \
         usr/lib/gurim/gurim_player_comparar.py:644 usr/lib/gurim/gurim_player_fps.py:644 \
         usr/share/applications/io.github.gurim.Player.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-player.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-player
Version: $V
Section: sound
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-gstreamer-1.0, gir1.2-gst-plugins-base-1.0, gstreamer1.0-gtk3, gstreamer1.0-gl, gstreamer1.0-plugins-good
Recommends: gstreamer1.0-plugins-bad, gstreamer1.0-plugins-ugly, gstreamer1.0-libav
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Player — músicas, vídeos e rádios do Gurim OS
 Player de música e de vídeo do Gurim OS: biblioteca, playlists, rádios, letras sincronizadas,
 equalizador e visualizadores. Vídeo decodificado e desenhado pela placa (NVDEC/VA-API + OpenGL),
 legenda, tela cheia, várias janelas e comparação de dois vídeos com o FPS real de cada um.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-player_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-player_${V}_all.deb"
