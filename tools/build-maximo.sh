#!/usr/bin/env bash
# Build da ISO em desempenho máximo: CPU em "performance" (governador e EPP), prioridade alta de CPU e
# disco, mksquashfs com todos os núcleos. No fim (ou se parar) devolve a CPU como estava.
#   sudo bash tools/build-maximo.sh            build completa (construir-iso.sh)
#   sudo bash tools/build-maximo.sh retomar    só empacotar + iso, sobre o rootfs que já passou dos hooks
#                                              (confere antes se a queda de energia estragou arquivos)
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0 ${1:-}"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ROOTFS=/var/lib/gurim-build/rootfs
modo=${1:-completa}

# ---- CPU no máximo (e de volta no fim)
declare -A gov epp
for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq; do
    gov[$c]=$(cat "$c/scaling_governor"); echo performance > "$c/scaling_governor" 2>/dev/null || true
    if [[ -w $c/energy_performance_preference ]]; then
        epp[$c]=$(cat "$c/energy_performance_preference"); echo performance > "$c/energy_performance_preference" 2>/dev/null || true
    fi
done
perfil=$(powerprofilesctl get 2>/dev/null || true)
powerprofilesctl set performance 2>/dev/null || true
devolver() {
    for c in "${!gov[@]}"; do echo "${gov[$c]}" > "$c/scaling_governor" 2>/dev/null || true; done
    for c in "${!epp[@]}"; do echo "${epp[$c]}" > "$c/energy_performance_preference" 2>/dev/null || true; done
    [[ -n $perfil ]] && powerprofilesctl set "$perfil" 2>/dev/null || true
    echo "CPU devolvida ao modo de antes."
}
trap devolver EXIT
echo "CPU: governador performance em $(nproc) núcleos; prioridade alta para a build."
renice -n -10 $$ >/dev/null; ionice -c2 -n0 -p $$

export DESEMPENHO=1
if [[ $modo == retomar ]]; then
    [[ -d $ROOTFS/etc ]] || { echo "Não há rootfs para retomar: rode sem 'retomar'."; exit 1; }
    echo "Conferindo o rootfs (arquivos de pacote que ficaram vazios com a queda de energia)..."
    ruins=$(chroot "$ROOTFS" dpkg --verify 2>/dev/null | awk '$1 ~ /5/ && $2 != "c" {print $NF}' \
            | while read -r f; do [[ -f $ROOTFS$f && ! -s $ROOTFS$f ]] && echo "$f"; done || true)
    if [[ -n $ruins ]]; then
        echo "ARQUIVOS ESTRAGADOS no rootfs (vazios):"; echo "$ruins" | head -20
        echo "Rode a build completa: sudo bash tools/build-maximo.sh"; exit 1
    fi
    echo "rootfs inteiro."
    LOG="$P/dist/build-$(cat "$P/VERSION")-retomada.log"
    echo "Log: $LOG"
    env SEM_DUPLICADOS=1 ISO_BASE="$P/dist/gurim-os-0.5.5-amd64.iso" \
        bash "$P/build.sh" empacotar iso < /dev/null 2>&1 | tee "$LOG"
    chown -R "${SUDO_UID:-1000}:${SUDO_GID:-1000}" "$P/dist" 2>/dev/null || true
else
    bash "$P/construir-iso.sh"
fi
