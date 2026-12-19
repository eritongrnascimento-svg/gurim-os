#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Archive para o gurim-apt (pacotes-prontos/gurim-archive_<versão>_all.deb).
# Uso: bash tools/empacotar-archive.sh      (sem sudo; versão = VERSAO do gurim-archive)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). As bibliotecas comuns
# gurim_aparencia.py e gurim_motor.py ficam fora do pacote: já vêm em todo Gurim OS e são usadas por
# outros apps.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-archive")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-archive.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-archive
for f in usr/bin/gurim-archive:755 usr/lib/gurim/gurim_archive_formatos.py:644 \
         usr/lib/gurim/gurim_archive_motor.py:644 usr/lib/gurim/gurim_archive_dialogos.py:644 \
         usr/share/applications/io.github.gurim.Archive.desktop:644 \
         usr/share/kio/servicemenus/gurim-archive.desktop:644 \
         usr/share/kio/servicemenus/gurim-archive-compactar.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-archive.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
for i in "$S"/usr/share/gurim/archive/icones/*.svg; do
    install -Dm644 "$i" "$R/usr/share/gurim/archive/icones/$(basename "$i")"
done
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-archive
Version: $V
Section: utils
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3 (>= 3.14), python3-gi, gir1.2-gtk-3.0, gir1.2-pango-1.0, gir1.2-gdkpixbuf-2.0, 7zip
Recommends: 7zip-rar | unrar | libarchive-tools, lz4, xz-utils, fonts-jetbrains-mono, librsvg2-common
Suggests: unrar-free
Provides: archive-manager
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Archive — compactador de arquivos do Gurim OS
 O compactador do Gurim OS, no lugar do Ark: abre, navega e extrai zip, 7z, rar, tar
 (gz, bz2, xz, zst, lz4), gz/xz/bz2/zst/lz4 soltos, iso, cab, cpio, deb e rpm; cria zip,
 7z, tar.gz, tar.xz e tar.zst com nível, senha (AES-256, nomes cifrados no 7z), volumes
 e comentário. Ver sem extrair, arrastar e soltar, adicionar, excluir e renomear dentro
 do arquivo, testar, localizar; extração em segundo plano com cancelar e proteção contra
 caminhos e links que saem da pasta (zip slip). Menus "Extrair" e "Compactar" no Dolphin.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-archive_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-archive_${V}_all.deb"
