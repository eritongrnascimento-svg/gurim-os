#!/usr/bin/env bash
# Gurim OS — pacote gurim-comum: aparência dos aplicativos, Layout e Informações do sistema.
# Esses arquivos vinham soltos na imagem, sem pacote dono, e por isso nunca se atualizavam pelo APT.
# Uso: bash tools/empacotar-comum.sh [pasta-de-saída]
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd); S=$P/sistema; O=${1:-$P/pacotes-prontos}
V=$(sed -nE '1s/^gurim-comum \(([^)]+)\).*/\1/p' "$P/tools/pacotes/gurim-comum.changelog"); [[ -n $V ]]
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-comum.XXXX"); trap 'rm -rf "${T:?}"' EXIT
R=$T/r
for f in usr/bin/gurim-layout:755 usr/bin/gurim-sobre:755 usr/lib/gurim/gurim-tema-vigia:755 \
         usr/lib/gurim/gurim_motor.py:644 usr/lib/gurim/gurim_aparencia.py:644 usr/lib/gurim/gurim_desfoque.py:644 \
         usr/lib/gurim/gurim_layout.py:644 usr/lib/gurim/gurim_sobre_dados.py:644 \
         usr/lib/gurim/gurim-ilha-por-desktop:755 usr/lib/gurim/gurim-nucleos:755 usr/lib/gurim/gurim_gaming.py:644 usr/lib/gurim/gurim_proton_ntfs.py:644 \
         usr/share/applications/gurim-layout.desktop:644 usr/share/applications/gurim-sobre.desktop:644 \
         usr/share/applications/gurim-comum.desktop:644 usr/share/icons/hicolor/scalable/apps/gurim-comum.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
install -d "$R/usr/lib/sysctl.d" "$R/DEBIAN"
cat > "$R/usr/lib/sysctl.d/60-gurim-comum.conf" <<'C'
# A Ilha avisa do uso da câmera por eventos; com as vagas esgotadas ela teria de varrer os processos.
fs.inotify.max_user_instances = 1024
C
cat > "$R/DEBIAN/control" <<C
Package: gurim-comum
Version: $V
Section: utils
Priority: optional
Architecture: all
Protected: yes
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, pciutils
Recommends: gurim-icones, usbutils, mesa-utils, vulkan-tools, pulseaudio-utils
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: aparência comum dos aplicativos do Gurim OS
 Moldura, cores e desfoque usados por todos os aplicativos do Gurim, o
 aplicativo de Layout da área de trabalho e o Informações do sistema.
C
cat > "$R/DEBIAN/postinst" <<'C'
#!/bin/sh
set -e
if [ "$1" = configure ] && [ -d /run/systemd/system ]; then
    # só aumenta: não baixa um limite maior que a pessoa tenha posto
    agora=$(cat /proc/sys/fs/inotify/max_user_instances 2>/dev/null || echo 1024)
    [ "$agora" -ge 1024 ] || sysctl -q -w fs.inotify.max_user_instances=1024 || true
fi
C
chmod 755 "$R/DEBIAN/postinst"
dpkg-deb --root-owner-group -Zxz --build "$R" "$O/gurim-comum_${V}_all.deb" >/dev/null
echo "$O/gurim-comum_${V}_all.deb"
