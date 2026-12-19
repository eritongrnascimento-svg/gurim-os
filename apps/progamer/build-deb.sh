#!/usr/bin/env bash
# Compila o ProGamer (edição Gurim OS: KWin ou X11/Cinnamon) e gera o .deb.
# Uso: build-deb.sh <pasta_saida>
set -euo pipefail
cd -- "$(dirname -- "$0")"
SAIDA=${1:-$PWD}
VERSAO=0.2.0-gurim1
mkdir -p build
moc=$(pkg-config --variable=libexecdir Qt6Core)/moc
[[ -x $moc ]] || moc=/usr/lib/qt6/libexec/moc
"$moc" main.cpp -o build/main.moc
# shellcheck disable=SC2046
g++ -std=c++20 -fPIC -Wall -Wextra -O2 $(pkg-config --cflags Qt6Widgets Qt6DBus x11) -Ibuild \
    main.cpp x11janelas.cpp -o build/progamer $(pkg-config --libs Qt6Widgets Qt6DBus x11)

raiz=build/deb
rm -rf "$raiz"
mkdir -p "$raiz/DEBIAN" "$raiz/usr/bin" "$raiz/usr/share/progamer" \
         "$raiz/usr/share/applications" "$raiz/usr/share/doc/progamer"
install -m755 build/progamer "$raiz/usr/bin/progamer"
install -m644 kwin-native.js "$raiz/usr/share/progamer/"
install -m644 README.md "$raiz/usr/share/doc/progamer/"
cat > "$raiz/usr/share/applications/progamer.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=ProGamer
Comment=Modo de jogo: pede o perfil de desempenho enquanto um jogo roda
Exec=/usr/bin/progamer
Icon=applications-games
Terminal=false
Categories=Game;Settings;
Keywords=jogo;desempenho;game;performance;
EOF
qt=$(pkg-config --modversion Qt6Core)
cat > "$raiz/DEBIAN/control" <<EOF
Package: progamer
Version: $VERSAO
Section: games
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: libc6, libstdc++6, libx11-6, libqt6core6t64 (>= $qt), libqt6gui6 (>= $qt), libqt6widgets6 (>= $qt), libqt6dbus6 (>= $qt), power-profiles-daemon
Description: Modo de jogo do Gurim OS
 Pede o perfil de energia "desempenho" enquanto um jogo reconhecido roda.
 Funciona no KDE Plasma (KWin) e no Cinnamon/X11.
EOF
dpkg-deb --root-owner-group --build "$raiz" "$SAIDA/progamer_${VERSAO}_amd64.deb"
