#!/bin/bash
# Uso: bash empacotar.sh DIRETORIO_DE_SAIDA
set -euo pipefail
umask 022
saida=$(realpath -e "${1:?informe a pasta de saída}")
cd "$(dirname "$(realpath "$0")")"
[[ $(dpkg --print-architecture) == amd64 ]] || exit 1
versao=$(python3 -B -c 'from identidade import VERSAO; print(VERSAO)')
sha256sum -c ladspa/SHA256SUMS
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp Makefile *.inc *.c "$tmp/"
make -B -C "$tmp" all
r=$tmp/pacote
d=$r/usr/lib/gurim-effects
mkdir -p "$d/ladspa" "$d/assets" "$r/usr/bin" "$r/DEBIAN"
install -m644 auto_mute.py efeitos.py grafo.py identidade.py integracao_desktop.py painel.py regras.py saida_direta.py sessao.py trava.py "$d/"
install -m755 gurim-effects gurim-effects.sh "$tmp/gurim-pipewire" "$d/"
install -m644 "$tmp/libgurim.so" "$d/"
strip --strip-unneeded "$d/gurim-pipewire" "$d/libgurim.so"
install -m644 ladspa/librnnoise.so ladspa/lib{rnnoise,deep_filter}_ladspa.so "$d/ladspa/"
ln -s ../lib/gurim-effects/gurim-effects.sh "$r/usr/bin/gurim-effects"
install -Dm644 io.github.gurim.Effects.desktop "$r/usr/share/applications/io.github.gurim.Effects.desktop"
install -Dm644 assets/gurim-effects.png "$r/usr/share/icons/hicolor/256x256/apps/io.github.gurim.Effects.png"
install -Dm644 assets/gurim-effects.svg "$r/usr/share/icons/hicolor/scalable/apps/gurim-effects.svg"
ln -s ../../../share/icons/hicolor/256x256/apps/io.github.gurim.Effects.png "$d/assets/gurim-effects.png"
install -Dm644 README.md "$r/usr/share/doc/gurim-effects/README.md"
cat > "$r/DEBIAN/control" <<CONTROL
Package: gurim-effects
Version: $versao-1
Architecture: amd64
Section: sound
Priority: optional
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, pipewire, pipewire-bin, pipewire-pulse, wireplumber, libpipewire-0.3-modules, libspa-0.2-modules, pulseaudio-utils, alsa-utils, libatomic1, libstdc++6, libc6, libgcc-s1
Description: Gurim Effects — processamento de voz e equalização do sistema
 Redução de ruído por inteligência artificial, equalizador e microfone
 virtual para chamadas e gravações, tudo neste computador.
CONTROL
dpkg-deb --root-owner-group -Zzstd --build "$r" "$saida/"
