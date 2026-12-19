#!/usr/bin/env bash
# Roda dentro do chroot da prévia: o sway sem tela (desenho por software, pixman) só como
# compositor para fotografar a Ilha de verdade, sobre o wallpaper padrão do Gurim (Mata, escuro).
# O KWin virtual sem placa de vídeo não deixa fotografar; aqui falta só o desfoque do vidro.
L=/saida
FUNDO=/usr/share/wallpapers/Gurim-Mata/contents/images_dark/3840x2160.jpg
cat > /var/tmp/previa/sway.cfg <<CFG
output HEADLESS-1 resolution 1920x1080 scale 1
output * bg $FUNDO fill
default_border none
CFG
WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 \
    sway -c /var/tmp/previa/sway.cfg > $L/sway.log 2>&1 &
for _ in $(seq 60); do s=$(ls $XDG_RUNTIME_DIR/wayland-* 2>/dev/null | grep -v lock | head -1); [[ -n $s ]] && break; sleep 0.5; done
export WAYLAND_DISPLAY=$(basename "$s") QT_QPA_PLATFORM=wayland
sleep 2
ilha > $L/ilha.log 2>&1 &
sleep "${ESPERA_ILHA:-15}"
grim $L/${NOME:-tela}.png > $L/grim.log 2>&1
# CLIQUES="x,y x,y": cliques do mouse virtual, cada um seguido de uma foto (<nome>-1.png, -2...)
i=0
for c in ${CLIQUES:-}; do
    i=$((i + 1))
    # ponteiro virtual (wlr-virtual-pointer): vai ao canto 0,0 e anda até o ponto
    wlrctl pointer move -3000 -3000; sleep 0.3
    wlrctl pointer move "${c%,*}" "${c#*,}"; sleep 0.8
    wlrctl pointer click left
    sleep 3
    grim $L/${NOME:-tela}-$i.png >> $L/grim.log 2>&1
done
ls -la $L/${NOME:-tela}.png
kill $(jobs -p) 2>/dev/null; wait 2>/dev/null
