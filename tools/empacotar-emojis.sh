#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Emojis (pacotes-prontos/gurim-emojis_<versão>_amd64.deb).
# Uso: bash tools/empacotar-emojis.sh      (sem sudo; versão = VERSAO do gurim-emojis)
# Compila o ajudante gurim-colar (C, libwayland-client + protocolo fake-input do KWin) e monta em
# $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões).
# O seletor de emojis do Plasma (plasma-emojier) perde o atalho Meta+. e sai do menu por dpkg-divert
# (o arquivo é do plasma-workspace); o postrm devolve o original.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
A=$P/apps/gurim-emojis
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$A/gurim-emojis")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-emojis" >&2; exit 1; }
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-emojis.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-emojis

wayland-scanner client-header "$A/protocolo/fake-input.xml" "$T/fake-input-client.h"
wayland-scanner private-code "$A/protocolo/fake-input.xml" "$T/fake-input.c"
gcc -O2 -Wall -Wextra -Werror -D_FORTIFY_SOURCE=2 -fstack-protector-strong -I"$T" \
    -o "$T/gurim-colar" "$A/gurim-colar.c" "$T/fake-input.c" $(pkg-config --cflags --libs wayland-client)
strip "$T/gurim-colar"

install -Dm755 "$A/gurim-emojis" "$R/usr/bin/gurim-emojis"
install -Dm644 "$A/gurim_emojis_dados.py" "$R/usr/lib/gurim/gurim_emojis_dados.py"
install -Dm755 "$T/gurim-colar" "$R/usr/libexec/gurim-colar"
install -Dm644 "$A/io.github.gurim.Emojis.desktop" "$R/usr/share/applications/io.github.gurim.Emojis.desktop"
install -Dm644 "$A/gurim-colar.desktop" "$R/usr/share/applications/gurim-colar.desktop"
install -Dm644 "$A/gurim-emojis.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-emojis.svg"
install -Dm644 "$A/90_gurim-emojis.gschema.override" "$R/usr/share/glib-2.0/schemas/90_gurim-emojis.gschema.override"
install -Dm644 "$A/protocolo/fake-input.xml" "$R/usr/share/doc/gurim-emojis/fake-input.xml"

mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-emojis
Version: $V
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, gir1.2-ibus-1.0,
 ibus-data, wl-clipboard, fonts-noto-color-emoji, libwayland-client0, libc6
Recommends: fonts-jetbrains-mono
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Emojis — painel de emojis que insere com um clique
 Meta+. abre o painel; um clique põe o emoji direto onde você está digitando, em qualquer app
 (navegador, Kate, terminal...). Busca em português sem acento, recentes, tons de pele e navegação
 pelo teclado. Ctrl+clique insere e deixa o painel aberto para pôr vários.
 A área de transferência volta ao que era depois de colar.
CTL

E=/usr/share/applications/org.kde.plasma.emojier.desktop
cat > "$R/DEBIAN/postinst" <<PI
#!/bin/sh
set -e
if [ "\$1" = configure ]; then
    # Seletor do Plasma: sem Meta+. e fora do menu (o Gurim Emojis assume o atalho)
    dpkg-divert --package gurim-emojis --rename --divert $E.gurim-original --add $E >/dev/null
    if [ -f $E.gurim-original ]; then
        sed -e '/^X-KDE-Shortcuts=/d' -e '/^NoDisplay=/d' $E.gurim-original \\
            | sed '0,/^\[Desktop Entry\]/s//[Desktop Entry]\nNoDisplay=true/' > $E
    fi
    command -v glib-compile-schemas >/dev/null && glib-compile-schemas /usr/share/glib-2.0/schemas || true
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
fi
PI
cat > "$R/DEBIAN/postrm" <<PR
#!/bin/sh
set -e
if [ "\$1" = remove ] || [ "\$1" = purge ]; then
    rm -f $E
    dpkg-divert --package gurim-emojis --rename --remove $E >/dev/null || true
    command -v glib-compile-schemas >/dev/null && glib-compile-schemas /usr/share/glib-2.0/schemas || true
fi
PR
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/postrm"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-emojis_${V}_amd64.deb" >/dev/null
echo "pacotes-prontos/gurim-emojis_${V}_amd64.deb"
