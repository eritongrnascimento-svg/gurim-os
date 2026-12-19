#!/usr/bin/env bash
# Volta o KWin original do Ubuntu (desfaz o KWin com a correção do desfoque do Gurim).
# Funciona também num terminal de texto (Ctrl+Alt+F3, entrar com usuário e senha), se a sessão não abrir.
# Uso: sudo bash tools/kwin-voltar-original.sh
# Depois: sair e entrar de novo na sessão (ou reiniciar).
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
V=4:6.6.7-0ubuntu0.1
rm -f /etc/apt/preferences.d/gurim-kwin
apt-get install -y --allow-downgrades "kwin-common=$V" "kwin-data=$V" "kwin-wayland=$V" "libkwin6=$V" < /dev/null
rm -f /etc/apt/preferences.d/gurim-kwin
[[ -d /usr/lib/gurim/betterblur ]] && echo "$V" > /usr/lib/gurim/betterblur/kwin-wayland.versao
[[ -x /usr/lib/gurim/betterblur-guarda ]] && /usr/lib/gurim/betterblur-guarda || true
echo "✓ KWin original de volta ($V). Saia e entre de novo na sessão."
