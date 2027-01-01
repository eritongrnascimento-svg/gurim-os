#!/usr/bin/env bash
# Monta o gurim-gpu a partir dos binários compilados (build) e da fonte. Uso: empacotar-gpu.sh FONTE BUILD SAIDA
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")" && pwd); F=$(realpath "$1"); B=$(realpath "$2"); O=$(realpath "$3")
V=$(sed -nE '1s/^gurim-gpu \(([^)]+)\).*/\1/p' "$P/gurim-gpu.changelog"); [[ -n $V ]]
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT; R=$T/r; D=$R/usr/lib/gpu-pro/bin
install -d "$D" "$R/usr/bin" "$R/DEBIAN" "$T/debian"
for x in gpu-bench-worker gpu-cpu-worker gpu-diagnostics gpu-pro-fps gpu-system-worker gpu-video-worker linux-gpu-control; do install -m755 "$B/$x" "$D/$x"; done
install -m644 "$B/libgpupro_fps.so" "$B/gpu-pro-fps.json" "$D/"
install -Dm755 "$B/gpu-clock-helper" "$R/usr/libexec/gpu-pro/gpu-clock-helper"
ant=$T/antigo; dpkg-deb -x "$4" "$ant"                       # lançadores idênticos aos da versão publicada
install -m755 "$ant/usr/bin/gpu-pro" "$ant/usr/bin/gpu-pro-fps" "$R/usr/bin/"
install -Dm644 "$F/packaging/gurim-gpu.desktop" "$R/usr/share/applications/gurim-gpu.desktop"
install -Dm644 "$F/packaging/gurim-gpu.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-gpu.svg"
install -Dm644 "$F/assets/gurim-gpu.png" "$R/usr/share/pixmaps/gurim-gpu.png"
install -Dm644 "$F/packaging/io.github.eritongrnascimento_svg.GPU-PRO.metainfo.xml" -t "$R/usr/share/metainfo"
install -Dm644 "$F/NOTICE" "$F/README.md" "$F/TRADEMARKS.md" "$F/docs/AVISO-DE-RESPONSABILIDADE.md" -t "$R/usr/share/doc/gurim-gpu"
cp -r "$F/docs/licenses" "$R/usr/share/doc/gurim-gpu/licenses"
while IFS= read -r -d '' f; do file -b "$f" | grep -q '^ELF' && strip --strip-unneeded "$f"; done < <(find "$R" -type f -print0) || true
find "$R" -type d -exec chmod 755 {} +; find "$R/usr/share" -type f -exec chmod 644 {} +
sed -e "s/^Version:.*/Version: $V/" -e "s/^Maintainer:.*/Maintainer: Gurim OS <contato@gurimos.cloud>/" <(dpkg-deb -f "$4") | sed -e '/^Installed-Size/d' -e '/^Depends:/{/libkf6windowsystem6/!s/libpango-1/libkf6windowsystem6 (>= 6.0.0), libpango-1/;}' -e 's/^Description:.*/Description: painel da placa de vídeo do Gurim OS/' > "$R/DEBIAN/control"
dpkg-deb --root-owner-group -Zxz --build "$R" "$O/gurim-gpu_${V}_amd64.deb" >/dev/null; echo "$O/gurim-gpu_${V}_amd64.deb"
