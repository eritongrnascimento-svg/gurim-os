#!/usr/bin/env bash
# Gera o .deb do Gurim Certificados (A1, A3 e cadeia ICP-Brasil nos navegadores) para o gurim-apt.
# Usa o motor visual do Gurim OS (gurim_motor), que já vem na imagem do sistema.
# Uso: bash tools/empacotar-certificados.sh [pasta-de-saida]
set -euo pipefail
cd "$(dirname "$0")/.."
saida=${1:-testes/certificados-deb}
mkdir -p "$saida"
tmp=$(mktemp -d "$saida/.pacote.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
nome=gurim-certificados
versao=$(sed -n 's/^VERSAO = "\([0-9.]*\)"$/\1/p' "sistema/usr/bin/$nome")
dpkg --validate-version "$versao"
p=$tmp/$nome
mkdir -p "$p/DEBIAN"
for caminho in usr/bin/gurim-certificados usr/libexec/gurim-certificados-ajudante \
               usr/lib/gurim/gurim_certificados.py \
               usr/share/polkit-1/actions/io.github.gurim.certificados.policy \
               usr/share/applications/gurim-certificados.desktop \
               usr/share/icons/hicolor/scalable/apps/gurim-certificados.svg; do
    modo=644
    [[ $caminho != usr/bin/* && $caminho != usr/libexec/* ]] || modo=755
    install -Dm"$modo" "sistema/$caminho" "$p/$caminho"
done
doc="$p/usr/share/doc/$nome"
mkdir -p "$doc"
cat >"$doc/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Gurim Certificados
Source: https://gurimos.cloud

Files: *
Copyright: 2026 Gurim OS
License: GPL-3+
 This program is free software: you can redistribute it and/or modify it under
 the terms of the GNU General Public License as published by the Free Software
 Foundation, either version 3 of the License, or (at your option) any later
 version.
 .
 On Debian systems, the complete text of the GNU General Public License version
 3 can be found in /usr/share/common-licenses/GPL-3.
EOF
cat >"$tmp/changelog" <<EOF
$nome ($versao) stable; urgency=medium

  * Adds Linux PKCS#11 paths documented by PJeOffice Pro.
  * Keeps A1 NSS setup and A3 manufacturer module support.

 -- Gurim OS <contato@gurimos.cloud>  $(date -R)
EOF
gzip -n -9 -c "$tmp/changelog" >"$doc/changelog.gz"
chmod 0755 "$p/usr" "$p/usr/share" "$p/usr/share/doc" "$doc"
chmod 0644 "$doc/copyright" "$doc/changelog.gz"
cat >"$p/DEBIAN/control" <<EOF
Package: $nome
Version: $versao
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, python3-cryptography, pkexec | policykit-1
Suggests: libnss3-tools, opensc, opensc-pkcs11, pcscd, libccid
Section: utils
Priority: optional
Homepage: https://gurimos.cloud
Description: Gurim Certificados: certificado digital no Gurim OS
 Instala o certificado A1 (.pfx/.p12) no Firefox, no Chrome e nos outros
 navegadores, ativa o token ou cartão A3 (PKCS#11) e baixa a cadeia da
 ICP-Brasil do ITI conferindo o SHA-512. As ferramentas do NSS e do OpenSC
 são instaladas pelo próprio app quando faltam.
 Requer os componentes do Gurim OS incluídos na imagem do sistema.
EOF
deb="$saida/${nome}_${versao}_all.deb"
dpkg-deb --root-owner-group --build "$p" "$deb" > /dev/null
echo "$deb"
