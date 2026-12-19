#!/usr/bin/env bash
# Roda dentro do chroot da prévia (chamado por previa-ilha-sem-root.sh foto): sessão Plasma virtual,
# sem tela física, e fotografa o resultado em /saida.
L=/saida
LARG=${LARG:-1920}; ALT=${ALT:-1080}
KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 KWIN_WAYLAND_NO_PERMISSION_CHECKS=1 \
    kwin_wayland --virtual --no-lockscreen --width "$LARG" --height "$ALT" --socket wayland-previa \
    > $L/kwin.log 2>&1 &
for _ in $(seq 60); do [[ -S $XDG_RUNTIME_DIR/wayland-previa ]] && break; sleep 0.5; done
export WAYLAND_DISPLAY=wayland-previa QT_QPA_PLATFORM=wayland
/usr/lib/x86_64-linux-gnu/libexec/kactivitymanagerd > $L/kamd.log 2>&1 &
kded6 > $L/kded.log 2>&1 &
sleep 3
plasmashell > $L/plasmashell.log 2>&1 &
sleep "${ESPERA_PLASMA:-20}"
ilha > $L/ilha.log 2>&1 &
sleep "${ESPERA_ILHA:-15}"
python3 /var/tmp/previa/captura.py $L/tela.png > $L/captura.log 2>&1
sleep 2
ls -la $L/tela.png 2>&1
kill $(jobs -p) 2>/dev/null
wait 2>/dev/null
