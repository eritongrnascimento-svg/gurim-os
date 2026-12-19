#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Discos (pacotes-prontos/gurim-discos_<versão>_all.deb).
# Uso: bash tools/empacotar-pendrive.sh      (sem sudo; versão = VERSAO do apps/gurim-discos/gurim-discos)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). gurim_aparencia.py e gurim_motor.py
# ficam fora: já vêm em todo Gurim OS. Substitui o gnome-disk-utility (que só sai da ISO pelo pacotes-remover.txt).
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
A=$P/apps/gurim-discos
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$A/gurim-discos")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-discos" >&2; exit 1; }
python3 -m py_compile "$A/gurim-discos" "$A/gurim_discos_nucleo.py"; rm -rf "$A/__pycache__"
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-discos.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-discos
install -Dm755 "$A/gurim-discos" "$R/usr/bin/gurim-discos"
install -Dm644 "$A/gurim_discos_nucleo.py" "$R/usr/lib/gurim/gurim_discos_nucleo.py"
install -Dm644 "$A/io.github.gurim.Discos.desktop" "$R/usr/share/applications/io.github.gurim.Discos.desktop"
install -Dm644 "$A/gurim-discos.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-discos.svg"
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-discos
Version: $V
Section: admin
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, udisks2
Recommends: exfatprogs, dosfstools, ntfs-3g, e2fsprogs, btrfs-progs, smartmontools
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Discos — discos e partições
 Mapa do disco no estilo dos gerenciadores de partição: montar e desmontar, verificar e reparar
 o sistema de arquivos, renomear, criar, formatar, apagar e redimensionar partições, nova tabela
 GPT/MBR e saúde do disco (SMART, teste rápido). "Montar ao iniciar" grava no /etc/fstab sempre
 com nofail e tempo-limite: se o disco faltar, o computador liga do mesmo jeito. Partições em uso
 pelo sistema ficam protegidas. Tudo pelo UDisks2. Substitui o Gnome Disks.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-discos_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-discos_${V}_all.deb"
