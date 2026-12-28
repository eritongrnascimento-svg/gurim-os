#!/usr/bin/env bash
# Gera o .deb da Ilha (Gurim Shell) para o gurim-apt, igual ao do hook 70, a partir de
# ../../Gurim Shell/ilha-gurim. Assim a Ilha se atualiza pelo Gurim Update (que lê o apt).
# Uso: bash tools/empacotar-ilha.sh [diretório-de-saída]
# → ilha_<versão>~<REV>_amd64.deb (REV=gurim13 por padrão para o próximo lançamento da Shell)
# Compila no host: precisa das mesmas dependências de compilação do hook 70.
set -euo pipefail
P=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
I=$(realpath "$P/../../Gurim Shell/ilha-gurim")
S=${1:-$P/testes/ilha-deb}
mkdir -p "$P/testes"
TMP=$(mktemp -d "$P/testes/empacotar-ilha.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
B=$TMP/build
D=$TMP/raiz
mkdir -p "$S"
tarefas=$(nproc); mem=$(awk '/^MemAvailable:/ { print int($2 / 1048576) }' /proc/meminfo); (( mem >= 1 )) || mem=1
(( tarefas <= mem )) || tarefas=$mem
cmake -S "$I" -B "$B" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX=/usr > "$S/cmake.log"
cmake --build "$B" -j "$tarefas" >> "$S/cmake.log" 2>&1 || { tail -40 "$S/cmake.log"; exit 1; }
DESTDIR="$D" cmake --install "$B" >> "$S/cmake.log"

mkdir -p "$D/usr/lib/systemd/user"
mv "$D/usr/share/systemd/user/ilha.service" "$D/usr/lib/systemd/user/ilha.service"
rmdir -p "$D/usr/share/systemd/user" 2>/dev/null || true
mkdir -p "$D/usr/share/doc/ilha"
cp "$I/LICENSE" "$I/README.md" "$D/usr/share/doc/ilha/"
cp "$I/src/desenho/fontes/LICENSE.txt" "$D/usr/share/doc/ilha/LICENSE-Inter.txt"
cp "$I/src/icones/fluent/LICENSE" "$D/usr/share/doc/ilha/LICENSE-Fluent.txt"

REV=${REV:-gurim13}
versao=$(sed -nE 's/^project\(ilha VERSION ([0-9.]+).*/\1/p' "$I/CMakeLists.txt")
mkdir -p "$D/DEBIAN" "$B/debian"
cat > "$D/usr/share/doc/ilha/changelog" <<EOF
ilha (${versao}~${REV}) stable; urgency=medium

  * Textos legíveis em todos os estilos: pretos no claro e brancos no escuro,
    na janela de Configurações, nos painéis, na barra e na pílula.
  * O fundo dos painéis tem um mínimo de opacidade para o texto se ler sobre
    qualquer janela ou papel de parede.
  * Textos secundários, avisos coloridos e botões de destaque com mais contraste.
  * Opção nova em Aparência: "Textos na cor de destaque".

 -- Gurim OS <contato@gurimos.cloud>  $(date -R -d "@${SOURCE_DATE_EPOCH:-$(date +%s)}")
EOF
gzip -n -9 "$D/usr/share/doc/ilha/changelog"
cat > "$D/usr/share/doc/ilha/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Ilha
Source: https://github.com/eritongrnascimento-svg/gurim-shell

Files: *
Copyright: 2026 Heber Freitas
           2026 Ériton Nascimento and Gurim OS contributors
Comment: Gurim Shell is a fork of "Ilha para KDE Plasma" by Heber Freitas, which
 adapts to Plasma the Windhawk mod "Mac Island & Dock" by caliberda (that mod
 credits m417z for the code derived from "Taskbar tray auto-hide").
 https://windhawk.net/mods/mac-island-dock
License: GPL-3
 This program is free software under the GNU General Public License, version 3,
 the license of the original work. The complete license is in
 /usr/share/doc/ilha/LICENSE and /usr/share/common-licenses/GPL-3.

Files: src/icones/fluent/*
Copyright: 2020 Microsoft Corporation
License: MIT
 The complete license is in /usr/share/doc/ilha/LICENSE-Fluent.txt and
 /usr/share/common-licenses/MIT.

Files: src/desenho/fontes/*
Copyright: 2016 The Inter Project Authors
License: OFL-1.1
 The complete license is in /usr/share/doc/ilha/LICENSE-Inter.txt.
EOF
cat > "$D/DEBIAN/conffiles" <<'EOF'
/etc/xdg/autostart/gurim-instalar-live.desktop
EOF
mkdir -p "$D/usr/share/lintian/overrides"
cat > "$D/usr/share/lintian/overrides/ilha" <<'EOF'
# O desvio local do desktopcontainment é deliberado e é revertido no postrm.
ilha: package-uses-local-diversion
EOF

# Desktop do Plasma que deixa os atalhos fora da Ilha e da Dock (margens gurimMargem*). Vai numa pasta da
# Ilha e o postinst o põe no lugar por dpkg-divert (o original fica em .mint-original, como no hook 30),
# só se o original for o mesmo em que a mudança foi feita (Plasma 6.6): outro Plasma fica intacto.
DC=$D/usr/share/gurim/ilha/desktopcontainment
install -Dm644 "$P/sistema/usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents/ui/main.qml" "$DC/ui/main.qml"
install -Dm644 "$P/sistema/usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents/config/main.xml" "$DC/config/main.xml"
qml_orig=$(sha256sum < "$P/testes/ilha-reserva/original/main.qml" | cut -d' ' -f1)
xml_orig=$(sha256sum < "$P/testes/ilha-reserva/original/main.xml" | cut -d' ' -f1)
cat > "$D/DEBIAN/postinst" <<FIM
#!/bin/sh
set -e
[ "\$1" = configure ] || exit 0
B=/usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents
G=/usr/share/gurim/ilha/desktopcontainment
for par in "ui/main.qml $qml_orig" "config/main.xml $xml_orig"; do
    rel=\${par% *}; esperado=\${par#* }
    f=\$B/\$rel
    [ -e "\$f" ] || continue
    destino=\$(dpkg-divert --truename "\$f")
    if [ "\$destino" = "\$f" ]; then
        original=\$f
    elif [ "\$destino" = "\$f.mint-original" ]; then
        original=\$f.mint-original
    else
        echo "ilha: \$f já desviado para \$destino; desktop do Plasma intacto." >&2; continue
    fi
    if [ "\$(sha256sum < "\$original" | cut -d' ' -f1)" != "\$esperado" ]; then
        echo "ilha: \$f é de outra versão do Plasma; desktop do Plasma intacto." >&2; continue
    fi
    if [ "\$destino" = "\$f" ]; then
        cp -a "\$f" "\$f.mint-original"
        dpkg-divert --local --quiet --no-rename --add --divert "\$f.mint-original" "\$f"
    fi
    cp "\$G/\$rel" "\$f.gurim-novo" && chmod 644 "\$f.gurim-novo" && mv -f "\$f.gurim-novo" "\$f"
done
FIM
cat > "$D/DEBIAN/postrm" <<'FIM'
#!/bin/sh
set -e
case "$1" in remove|purge) ;; *) exit 0 ;; esac
B=/usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents
for rel in ui/main.qml config/main.xml; do
    f=$B/$rel
    if [ "$(dpkg-divert --truename "$f")" = "$f.mint-original" ] && [ -e "$f.mint-original" ]; then
        cp -a "$f.mint-original" "$f"
        dpkg-divert --local --quiet --no-rename --remove "$f"
        rm -f "$f.mint-original"
    fi
done
FIM
chmod 755 "$D/DEBIAN/postinst" "$D/DEBIAN/postrm"
echo "Source: ilha" > "$B/debian/control"
libs=$(cd "$B" && dpkg-shlibdeps -O "$D/usr/bin/ilha" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
[[ -n $libs ]] || { echo "ERRO: dpkg-shlibdeps não achou as dependências da Ilha"; exit 1; }
qml="qml6-module-qtquick, qml6-module-qtquick-shapes, qml6-module-qtquick-templates, qml6-module-qtquick-effects, qml6-module-qtquick-dialogs, qml6-module-qtcore, qml6-module-qtqml-models, qml6-module-qtqml-workerscript, qml6-module-qtquick-window"
cat > "$D/DEBIAN/control" <<EOF
Package: ilha
Version: ${versao}~${REV}
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: ${libs}, ${qml}, geoclue-2.0, qt6-image-formats-plugins, kdialog
Recommends: kimageformat6-plugins, qml6-module-org-kde-desktop, kio-extras
Section: kde
Priority: optional
Homepage: https://gurimos.cloud
Description: Shell e dock do Gurim OS para KDE Plasma
 Pílula no topo da tela com relógio, notificações, mídia e bandeja.
 Inclui central de controle e uma dock na borda inferior no Plasma 6.6.
EOF
# Remove símbolos de depuração e normaliza permissões do payload.
while IFS= read -r -d '' f; do
    if file -b "$f" | grep -q '^ELF '; then strip --strip-unneeded "$f"; fi
done < <(find "$D" -type f -print0)
find "$D" -type d -exec chmod 755 {} +
find "$D" -type f -exec chmod go-w {} +
deb="$S/ilha_${versao}~${REV}_amd64.deb"
rm -f "$deb"
dpkg-deb --root-owner-group -Zxz --build "$D" "$deb" > /dev/null
echo "$deb ($(du -h "$deb" | cut -f1))"
