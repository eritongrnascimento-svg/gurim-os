#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim PDF para o gurim-apt (pacotes-prontos/gurim-pdf_<versão>_all.deb).
# Uso: bash tools/empacotar-pdf.sh      (sem sudo; versão = VERSAO do gurim-pdf)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). As bibliotecas comuns
# gurim_aparencia.py e gurim_motor.py ficam fora do pacote: já vêm em todo Gurim OS e são usadas por
# outros apps.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-pdf")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-pdf.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-pdf
for f in usr/bin/gurim-pdf:755 usr/lib/gurim/gurim_pdf_doc.py:644 usr/lib/gurim/gurim_pdf_vista.py:644 \
         usr/share/applications/io.github.gurim.PDF.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-pdf.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-pdf
Version: $V
Section: graphics
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, gir1.2-poppler-0.18, gir1.2-pango-1.0, python3-pikepdf, python3-pil, ghostscript
Recommends: tesseract-ocr, tesseract-ocr-por, tesseract-ocr-eng, fonts-jetbrains-mono
Suggests: ocrmypdf
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim PDF — leitor e editor de PDF do Gurim OS
 Leitor e editor de PDF do Gurim OS, no lugar do Okular: abas, miniaturas, sumário, busca,
 apresentação, modo noturno e impressão. Anotações (realce, sublinhado, tachado, nota, texto,
 desenho, formas e setas), formulários, assinatura desenhada ou por imagem, texto e imagem na
 página; reordenar, girar, excluir, extrair e inserir páginas; juntar, dividir, comprimir
 (Ghostscript), OCR (Tesseract), marca d'água, numeração e metadados, com desfazer e refazer.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-pdf_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-pdf_${V}_all.deb"
