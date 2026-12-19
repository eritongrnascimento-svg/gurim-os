#!/usr/bin/env bash
# Roda dentro do chroot da prévia (SESSAO=decoracao previa-ilha-sem-root.sh foto): o sway sem tela
# (desenho por software) com a página Decorações de janela das Configurações aberta, e fotografa em
# /saida/decoracao.png. TEMAS: pastas de temas Aurorae (no chroot) copiadas para ~/.local/share/aurorae/themes.
L=/saida
mkdir -p "$HOME/.local/share/aurorae/themes"
for t in ${TEMAS:-}; do cp -a "$t" "$HOME/.local/share/aurorae/themes/"; done
printf 'output HEADLESS-1 resolution 1600x1000 scale 1\noutput * bg #303030 solid_color\ndefault_border none\n' > /var/tmp/previa/sway.cfg
WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 \
    sway -c /var/tmp/previa/sway.cfg > $L/sway.log 2>&1 &
for _ in $(seq 60); do s=$(ls $XDG_RUNTIME_DIR/wayland-* 2>/dev/null | grep -v lock | head -1); [[ -n $s ]] && break; sleep 0.5; done
export WAYLAND_DISPLAY=$(basename "$s") QT_QPA_PLATFORM=wayland
kcmshell6 kcm_kwindecoration > $L/kcm.log 2>&1 &
sleep "${ESPERA_KCM:-25}"
grim $L/decoracao.png > $L/grim.log 2>&1
ls -la $L/decoracao.png
kill $(jobs -p) 2>/dev/null; wait 2>/dev/null
