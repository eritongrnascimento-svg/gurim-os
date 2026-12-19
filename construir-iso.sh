#!/usr/bin/env bash
# Gera a ISO do Gurim OS (com a Ilha):
#   rootfs em /var/lib/gurim-build; fontes externas definidas por ILHA_SRC/GPU_PRO_SRC; saída em dist/.
# Parte da ISO indicada por ISO_BASE (por padrão, dist/gurim-os-0.5.4-amd64.iso) e roda os hooks da release:
#   10 (tira pacotes: Spectacle, kmenuedit, Monitor do Plasma...), 20 (apps de pacotes-prontos), 30 (sistema/,
#   papéis de parede, Plymouth), 33 (Calamares), 50, 55 (temas, login), 60, 66 (Segurança), 70 (Ilha e
#   Gurim Effects), 75 (Recovery), 85 (Gurim Ícones claro e escuro) e 90 (limpeza).
# Uso:  sudo bash construir-iso.sh
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
mkdir -p "$P/dist"
LOG="$P/dist/build-$(cat "$P/VERSION").log"
echo "Log: $LOG"
bash "$P/tools/verificar-scripts.sh" | tail -1
env SO_HOOKS="10 20 30 33 50 55 60 66 70 75 85 90" SEM_DUPLICADOS=1 \
    ISO_BASE="${ISO_BASE:-$P/dist/gurim-os-0.5.4-amd64.iso}" \
    bash "$P/build.sh" extrair chroot empacotar iso < /dev/null 2>&1 | tee "$LOG"
chown -R "${SUDO_UID:-1000}:${SUDO_GID:-1000}" "$P/dist" "$P/pacotes-compilados" 2>/dev/null || true
