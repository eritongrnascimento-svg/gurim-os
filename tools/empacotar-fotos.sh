#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Fotos (pacotes-prontos/gurim-fotos_<versão>_all.deb).
# Uso: bash tools/empacotar-fotos.sh      (sem sudo; versão = VERSAO do apps/gurim-fotos/gurim-fotos)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). gurim_aparencia.py e gurim_motor.py
# ficam fora: já vêm em todo Gurim OS. O Gwenview continua instalado (só sai do menu, pelo hook 30).
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
A=$P/apps/gurim-fotos
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$A/gurim-fotos")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-fotos" >&2; exit 1; }
python3 -m py_compile "$A/gurim-fotos" "$A/gurim_fotos_nucleo.py"; rm -rf "$A/__pycache__"
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-fotos.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-fotos
install -Dm755 "$A/gurim-fotos" "$R/usr/bin/gurim-fotos"
install -Dm644 "$A/gurim_fotos_nucleo.py" "$R/usr/lib/gurim/gurim_fotos_nucleo.py"
install -Dm644 "$A/gurim_fotos_editor.py" "$R/usr/lib/gurim/gurim_fotos_editor.py"
install -Dm644 "$A/gurim_fotos_importar.py" "$R/usr/lib/gurim/gurim_fotos_importar.py"
install -Dm644 "$A/gurim-fotos-importar-camera.desktop" "$R/usr/share/solid/actions/gurim-fotos-importar-camera.desktop"
install -Dm644 "$A/gurim-fotos-importar-disco.desktop" "$R/usr/share/solid/actions/gurim-fotos-importar-disco.desktop"
install -Dm644 "$A/io.github.gurim.Fotos.desktop" "$R/usr/share/applications/io.github.gurim.Fotos.desktop"
install -Dm644 "$A/gurim-fotos.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-fotos.svg"
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-fotos
Version: $V
Section: graphics
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-gdkpixbuf-2.0, python3-pil
Recommends: libimage-exiftool-perl, gvfs-backends, webp-pixbuf-loader, heif-gdk-pixbuf, glycin-loaders
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Fotos — visualizador e editor de imagens
 Abre a foto e anda pela pasta (setas, faixa de miniaturas, grade da pasta), zoom com a roda ou pinça,
 tela cheia, apresentação, abertas recentemente e impressão. Edita: cortar (livre ou 1:1, 4:3, 16:9…),
 girar, espelhar, tamanho, brilho/contraste/saturação e olhos vermelhos; salva em JPEG/PNG/WebP com
 os dados da câmera e manda a versão anterior para a lixeira. Gira JPEG/HEIC sem perder qualidade,
 mostra os dados da foto (câmera, exposição, GPS) e importa fotos e vídeos de câmera, celular ou
 cartão para Imagens, separados por data, sem apagar nada do aparelho.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-fotos_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-fotos_${V}_all.deb"
