#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Leitor (pacotes-prontos/gurim-leitor_<versão>_all.deb) e, se existir
# apps/gurim-leitor/biblia/*.json, o da Bíblia (gurim-leitor-biblia_<versão>_all.deb, licença à parte).
# Uso: bash tools/empacotar-leitor.sh     (sem sudo). Substitui o xepub.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
A=$P/apps/gurim-leitor
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$A/gurim-leitor")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-leitor" >&2; exit 1; }
python3 -m py_compile "$A/gurim-leitor" "$A/gurim_leitor_nucleo.py"; rm -rf "$A/__pycache__"
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-leitor.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-leitor
install -Dm755 "$A/gurim-leitor" "$R/usr/bin/gurim-leitor"
install -Dm644 "$A/gurim_leitor_nucleo.py" "$R/usr/lib/gurim/gurim_leitor_nucleo.py"
install -Dm644 "$A/biblia-abertura.html" "$R/usr/share/gurim-leitor/biblia-abertura.html"
install -Dm644 "$A/abertura-piano.ogg" "$R/usr/share/gurim-leitor/abertura-piano.ogg"
install -Dm644 "$A/io.github.gurim.Leitor.desktop" "$R/usr/share/applications/io.github.gurim.Leitor.desktop"
install -Dm644 "$A/gurim-leitor-versiculo.desktop" "$R/etc/xdg/autostart/gurim-leitor-versiculo.desktop"
install -Dm644 "$A/gurim-leitor.svg" "$R/usr/share/icons/hicolor/scalable/apps/gurim-leitor.svg"
mkdir -p "$R/DEBIAN"
echo /etc/xdg/autostart/gurim-leitor-versiculo.desktop > "$R/DEBIAN/conffiles"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-leitor
Version: $V
Section: text
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-gdkpixbuf-2.0, gir1.2-webkit2-4.1, gir1.2-gstreamer-1.0, gstreamer1.0-plugins-base
Recommends: gurim-leitor-biblia
Replaces: xepub
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Leitor — livros e a Bíblia
 Lê EPUB, FB2, TXT e quadrinhos CBZ com estante de capas, onde parou em cada livro, sumário, busca,
 temas claro/sépia/escuro, letra e largura ajustáveis e tela cheia. A Bíblia tem abertura animada,
 navegação por livro e capítulo, busca em tudo e o versículo do dia, que pode ficar na área de trabalho.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-leitor_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-leitor_${V}_all.deb"

shopt -s nullglob
JSONS=("$A"/biblia/*.json)
if (( ${#JSONS[@]} )); then
  RB=$T/biblia
  for j in "${JSONS[@]}"; do install -Dm644 "$j" "$RB/usr/share/gurim/biblia/$(basename "$j")"; done
  LIC=$(python3 -c 'import json,sys; b=json.load(open(sys.argv[1])); print(b["nome"]+": "+b["licenca"])' "${JSONS[0]}")
  mkdir -p "$RB/DEBIAN"
  cat > "$RB/DEBIAN/control" <<CTL
Package: gurim-leitor-biblia
Version: $V
Section: text
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Enhances: gurim-leitor
Installed-Size: $(du -sk "$RB/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Bíblia em português para o Gurim Leitor
 $LIC
CTL
  dpkg-deb --root-owner-group -Zxz --build "$RB" "$P/pacotes-prontos/gurim-leitor-biblia_${V}_all.deb" >/dev/null
  echo "pacotes-prontos/gurim-leitor-biblia_${V}_all.deb"
fi
