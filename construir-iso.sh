#!/usr/bin/env bash
# Gera a ISO do Gurim OS (com a Ilha):
#   rootfs em /var/lib/gurim-build; fontes externas definidas por ILHA_SRC/GPU_PRO_SRC; saída em dist/.
# Parte da ISO indicada por ISO_BASE (por padrão, dist/gurim-os-0.5.5-amd64.iso) e roda os hooks da release:
#   10 (tira pacotes: Spectacle, kmenuedit, Monitor do Plasma...), 20 (apps de pacotes-prontos), 30 (sistema/,
#   papéis de parede, Plymouth), 33 (Calamares), 50, 55 (temas, login), 60, 66 (Segurança), 70 (Ilha e
#   Gurim Effects), 75 (Recovery), 85 (Gurim Ícones claro e escuro) e 90 (limpeza).
# Uso:  sudo bash construir-iso.sh
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
SAIDA=${SAIDA:-$P/dist}
VERSAO=$(cat "$P/VERSION")
LOG=${BUILD_LOG:-$SAIDA/build-$VERSAO.log}
PACOTES_COMPILADOS_SAIDA=${PACOTES_COMPILADOS_SAIDA:-}
if [[ ${GURIM_SERVER_BUILD:-0} == 1 ]]; then
    : "${TRABALHO:?No servidor é obrigatório informar TRABALHO isolado por job}"
    : "${ISO_BASE:?No servidor é obrigatório informar a ISO-base do input readonly}"
    : "${GPU_PRO_SRC:?No servidor é obrigatório informar GPU_PRO_SRC do input readonly}"
    : "${ILHA_SRC:?No servidor é obrigatório informar ILHA_SRC do input readonly}"
    PACOTES_COMPILADOS_SAIDA=${PACOTES_COMPILADOS_SAIDA:-$SAIDA/pacotes-compilados}
    [[ $TRABALHO =~ ^/srv/gurim/build/jobs/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/work$ ]] || {
        echo "TRABALHO fora do workspace permitido" >&2; exit 1;
    }
    JOB_ID=$(basename "$(dirname "$TRABALHO")")
    [[ $SAIDA == "/srv/gurim/build/jobs/$JOB_ID/out" ]] || {
        echo "SAIDA deve apontar ao staging do mesmo job" >&2; exit 1;
    }
fi
PACOTES_COMPILADOS_SAIDA=${PACOTES_COMPILADOS_SAIDA:-$P/pacotes-compilados}
mkdir -p "$SAIDA" "$(dirname "$LOG")"
echo "Log: $LOG"
bash "$P/tools/verificar-scripts.sh" | tail -1
env SO_HOOKS="10 20 30 33 50 55 60 66 70 75 85 90" SEM_DUPLICADOS=1 \
    GPU_PRO_SRC="${GPU_PRO_SRC:-$P/GPU-PRO}" \
    ISO_BASE="${ISO_BASE:-$P/dist/gurim-os-0.5.5-amd64.iso}" \
    SAIDA="$SAIDA" TRABALHO="${TRABALHO:-/var/lib/gurim-build}" \
    ILHA_SRC="${ILHA_SRC:-$P/ilha-gurim}" GURIM_SERVER_BUILD="${GURIM_SERVER_BUILD:-0}" \
    PACOTES_COMPILADOS_SAIDA="$PACOTES_COMPILADOS_SAIDA" \
    bash "$P/build.sh" extrair chroot empacotar iso < /dev/null 2>&1 | tee "$LOG"
if [[ ${GURIM_SERVER_BUILD:-0} != 1 ]]; then
    chown -R "${SUDO_UID:-1000}:${SUDO_GID:-1000}" "$SAIDA" "${PACOTES_COMPILADOS_SAIDA:-$SAIDA/pacotes-compilados}" 2>/dev/null || true
fi
