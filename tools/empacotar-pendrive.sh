#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Pendrive (pacotes-prontos/gurim-pendrive_<versão>_all.deb).
# Uso: bash tools/empacotar-pendrive.sh      (sem sudo; versão = VERSAO do apps/gurim-pendrive/gurim-pendrive)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). gurim_aparencia.py e gurim_motor.py
# ficam fora: já vêm em todo Gurim OS. Substitui o mintstick (que só sai da ISO pelo pacotes-remover.txt).
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
A=$P/apps/gurim-pendrive
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$A/gurim-pendrive")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-pendrive" >&2; exit 1; }
python3 -m py_compile "$A/gurim-pendrive" "$A/gurim_pendrive_nucleo.py"; rm -rf "$A/__pycache__"
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-pendrive.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-pendrive
install -Dm755 "$A/gurim-pendrive" "$R/usr/bin/gurim-pendrive"
install -Dm644 "$A/gurim_pendrive_nucleo.py" "$R/usr/lib/gurim/gurim_pendrive_nucleo.py"
install -Dm644 "$A/io.github.gurim.Pendrive.desktop" "$R/usr/share/applications/io.github.gurim.Pendrive.desktop"
install -Dm755 "$A/gurim-pendrive-servico.desktop" "$R/usr/share/kio/servicemenus/gurim-pendrive.desktop"
install -Dm644 "$A/gurim-pendrive-formatar.desktop" "$R/usr/share/solid/actions/gurim-pendrive-formatar.desktop"
install -Dm644 "$A/gurim-pendrive.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-pendrive.svg"
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-pendrive
Version: $V
Section: admin
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-pango-1.0, udisks2, xz-utils
Recommends: zstd, exfatprogs, dosfstools, ntfs-3g, e2fsprogs
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Pendrive — grava imagens e formata pendrives
 Grava ISO e IMG (também compactadas em .xz, .gz, .bz2 e .zst) em pendrives e cartões de memória,
 confere o SHA-256 publicado ao lado da imagem e lê o pendrive de volta para comparar (pega pendrive
 com defeito ou falsificado). Formata em FAT32, exFAT, NTFS ou ext4, com opção de apagar tudo com
 zeros. Discos internos nunca aparecem. Tudo pelo UDisks2: o app não roda como root.
 Item "Gravar no pendrive" no menu do Dolphin. Substitui o mintstick.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-pendrive_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-pendrive_${V}_all.deb"
