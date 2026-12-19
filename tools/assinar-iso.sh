#!/usr/bin/env bash
# Assina as somas da ISO: gera dist/SHA256SUMS (todas as ISOs da pasta) e dist/SHA256SUMS.asc,
# assinado com a chave pública de versões/ISO (distinta da chave de assinatura do APT).
# Rode como o seu usuário (a chave privada fica no seu ~/.gnupg), depois do build:
#   tools/assinar-iso.sh            # pede a senha da chave no pinentry
# Quem baixa confere com:
#   gpg --verify SHA256SUMS.asc SHA256SUMS && sha256sum -c SHA256SUMS --ignore-missing
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
CHAVE=${GURIM_CHAVE_ISO:-BEDC89D70A28B88968CE73AA39DDA0BDBBB64621}   # chave de versões (Ed25519)
PUBLICA=sistema/usr/share/gurim/ota/chave-ota.gpg
[[ $EUID -ne 0 ]] || { echo "rode como o seu usuário, não como root (a chave está no seu ~/.gnupg)" >&2; exit 1; }
gpg --list-secret-keys "$CHAVE" >/dev/null 2>&1 || { echo "a chave $CHAVE não está neste computador" >&2; exit 1; }
cd dist
shopt -s nullglob
isos=(gurim-os-*-amd64.iso)
(( ${#isos[@]} )) || { echo "nenhuma ISO em dist/" >&2; exit 1; }
sha256sum "${isos[@]}" > SHA256SUMS.novo
mv SHA256SUMS.novo SHA256SUMS
# GPG_PINENTRY_MODE=loopback: a senha é pedida no próprio terminal (o pinentry-gnome3 não aparece no KDE)
modo=(); [[ -n ${GPG_PINENTRY_MODE:-} ]] && modo=(--pinentry-mode "$GPG_PINENTRY_MODE")
gpg "${modo[@]}" --local-user "$CHAVE" --armor --detach-sign --yes --output SHA256SUMS.asc SHA256SUMS
# confere do jeito que o usuário vai conferir: só com a chave pública que vai na ISO
gpgv --keyring "../$PUBLICA" SHA256SUMS.asc SHA256SUMS
gpg --armor --export "$CHAVE" > chave-iso.asc
echo "Pronto: dist/SHA256SUMS, dist/SHA256SUMS.asc e dist/chave-iso.asc (publique os três junto da ISO)."
echo "Impressão digital para a página de download: $(gpg --with-colons --fingerprint "$CHAVE" | awk -F: '/^fpr/{print $10; exit}')"
