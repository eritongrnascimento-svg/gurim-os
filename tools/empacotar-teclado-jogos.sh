#!/usr/bin/env bash
# Os componentes compartilhados já vêm na instalação do Gurim OS.
# Uso: bash tools/empacotar-teclado-jogos.sh [pasta-de-saida]
set -euo pipefail
cd "$(dirname "$0")/.."
saida=${1:-testes/teclado-jogos}
mkdir -p "$saida"
tmp=$(mktemp -d "$saida/.pacotes.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
for app in teclado jogos; do
    nome=gurim-$app
    pacote=$tmp/$nome
    versao=$(sed -n 's/^VERSAO = "\([0-9.]*\)"$/\1/p' "sistema/usr/bin/$nome")
    dpkg --validate-version "$versao"
    mkdir -p "$pacote/DEBIAN"
    for caminho in "usr/bin/$nome" "usr/share/applications/$nome.desktop" "usr/share/icons/hicolor/scalable/apps/$nome.svg"; do
        modo=644
        [[ $caminho != usr/bin/* ]] || modo=755
        install -Dm"$modo" "sistema/$caminho" "$pacote/$caminho"
    done
    cat >"$pacote/DEBIAN/control" <<EOF
Package: $nome
Version: $versao
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, python3-cairo, gurim-comum (>= 1.0.6)
$([[ $app == teclado ]] && echo 'Recommends: gurim-teclado-virtual' || echo 'Recommends: gamemode')
Section: utils
Priority: optional
Description: Gurim ${app^} para instalações do Gurim OS
 Atualiza o aplicativo integrado ao Gurim OS e seu ícone.
 Usa o serviço do Gurim OS que já vem no sistema.
EOF
    if [[ $app == teclado ]]; then
        install -Dm644 sistema/usr/lib/gurim/gurim_teclado_virtual.py "$pacote/usr/lib/gurim/gurim_teclado_virtual.py"
        install -Dm644 sistema/usr/share/kglobalaccel/gurim-teclado.desktop "$pacote/usr/share/kglobalaccel/gurim-teclado.desktop"
        install -Dm755 sistema/usr/lib/gurim/gurim-teclado-led "$pacote/usr/lib/gurim/gurim-teclado-led"
        cat >"$pacote/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if [ "$1" = configure ] && [ -d /run/systemd/system ] &&
   ! systemd-detect-virt --chroot --quiet &&
   systemctl is-enabled --quiet gurim-teclado.service &&
   systemctl is-failed --quiet gurim-teclado.service; then
    systemctl reset-failed gurim-teclado.service || true
    systemctl start --no-block gurim-teclado.service || true
fi
POST
        chmod 755 "$pacote/DEBIAN/postinst"
    fi
    dpkg-deb --root-owner-group --build "$pacote" "$saida/${nome}_${versao}_all.deb"
done
