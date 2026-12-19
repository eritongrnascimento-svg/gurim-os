#!/usr/bin/env bash
# Dá boot na ISO (UEFI), abre programas na sessão live e fotografa a tela.
# Serve para conferir o sistema "por dentro" sem VM manual.
#
# Uso: wsl -u root -- bash tools/inspecionar-live.sh <iso> [espera_desktop_s]
# Capturas: dist/testes/live-*.png
set -euo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ISO=${1:?informe a ISO}
ESPERA=${2:-110}
SAIDA=$PROJETO/dist/testes
TMP=$(mktemp -d /var/tmp/gurim-qemu.XXXX)
SOCK=$TMP/monitor.sock
mkdir -p "$SAIDA"
cp "$ISO" "$TMP/teste.iso"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$TMP/vars.fd"

# GPU=1: vídeo com 3D (virgl pela GPU do host) — testa o Liquid Glass de verdade
if [[ ${GPU:-0} == 1 ]]; then
    VIDEO=(-device virtio-vga-gl -display egl-headless,rendernode=/dev/dri/renderD128)
else
    VIDEO=(-vga virtio -display none)
fi
qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -machine q35 \
    -cdrom "$TMP/teste.iso" -boot d "${VIDEO[@]}" \
    -device qemu-xhci -device usb-tablet -nic user,model=virtio-net-pci \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive "if=pflash,format=raw,file=$TMP/vars.fd" \
    -monitor "unix:$SOCK,server,nowait" &
PID=$!
trap 'kill $PID 2>/dev/null; rm -rf "$TMP"' EXIT

mon() { echo "$1" | socat - "UNIX-CONNECT:$SOCK" >/dev/null; }
tecla() { mon "sendkey $1"; sleep 0.12; }
foto() {   # com 3D (virgl) a captura pode demorar: tenta algumas vezes
    local i
    for i in 1 2 3 4 5 6; do
        mon "screendump $TMP/cap.png -f png"; sleep 2
        [[ -s $TMP/cap.png ]] && break
    done
    if [[ -s $TMP/cap.png ]]; then
        mv "$TMP/cap.png" "$SAIDA/live-$1.png"; echo "captura: live-$1.png"
    else
        echo "sem captura: $1"
    fi
}

# Digita texto com teclado ABNT2 (layout da sessão live: keyboard-layouts=br).
# Nomes de tecla do QEMU são posições físicas do teclado US; o mapa abaixo dá
# o caractere que cada posição produz no ABNT2.
digitar() {
    local s=$1 i c k
    for ((i = 0; i < ${#s}; i++)); do
        c=${s:i:1}
        case $c in
            [a-z0-9]) k=$c ;;
            [A-Z]) k="shift-${c,,}" ;;
            ' ') k=spc ;;   '-') k=minus ;;  '_') k=shift-minus ;;
            '.') k=dot ;;   '/') k=ro ;;     ',') k=comma ;;
            ';') k=slash ;; ':') k=shift-slash ;;
            '|') k=shift-less ;;             '=') k=equal ;;
            '&') k=shift-7 ;; '>') k=shift-dot ;; '*') k=shift-8 ;;
            '"') k=shift-grave_accent ;;     "'") k=grave_accent ;;
            '$') k=shift-4 ;; '(') k=shift-9 ;; ')') k=shift-0 ;;
            '~') tecla apostrophe; k=spc ;;  # til é tecla morta no ABNT2
            *) continue ;;
        esac
        tecla "$k"
    done
}
comando() { digitar "$1"; tecla ret; }

sleep 9; foto grub
tecla ret                              # menu de boot: primeira entrada
sleep 0.4; foto carregando-0
sleep 1; foto carregando-1
sleep "$ESPERA"; foto desktop

tecla meta_l; sleep 4; foto menu; tecla esc; sleep 1

tecla ctrl-alt-t; sleep 10
comando "clear; whoami; grep PRETTY /etc/os-release; printenv XDG_SESSION_TYPE; plasmashell --version; glxinfo -B | grep renderer; kreadconfig6 --file gurimrc --group Layout --key Atual; tesseract --list-langs | tail -3; dpkg -l progamer lume-store gpu-pro nexus-boot aliandeb kwin-better-blur-dx-gurim | tail -6"
sleep 5; foto terminal
comando "clear; fastfetch"; sleep 5; foto fastfetch

# Vidro: o QEMU não tem 3D e o gurim-desempenho desliga os efeitos; aqui eles são forçados
comando "mkdir -p ~/.config/gurim; touch ~/.config/gurim/forcar-efeitos; gurim-desempenho; clear"; sleep 8
comando "clear; qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.loadedEffects | grep -i -E 'blur|contrast'; kreadconfig6 --file kwinrc --group Plugins --key better_blur_dxEnabled; ls /usr/lib/x86_64-linux-gnu/qt6/plugins/kwin/effects/plugins/"; sleep 4; foto diagnostico
comando "clear; dolphin 2>/dev/null &"; sleep 12; foto dolphin-escuro
# menu de contexto de uma pasta (tecla Menu com o primeiro item selecionado)
tecla right; sleep 1; tecla menu; sleep 3; foto dolphin-menu-contexto; tecla esc; sleep 1
tecla ctrl-q; sleep 3                  # fecha o Dolphin: o foco volta ao terminal
tecla meta_l; sleep 3; foto menu-vidro; tecla esc; sleep 1
tecla print; sleep 8; foto spectacle; tecla esc; sleep 3

# Layouts e botões das janelas
comando "clear; gurim-layout 11"; sleep 8; foto layout-11
comando "clear; gurim-layout botoes direita"; sleep 4; foto botoes-direita
comando "clear; gurim-layout plank"; sleep 4; foto layout-plank-wayland
comando "clear; gurim-layout botoes esquerda; gurim-layout mac"; sleep 8; foto layout-mac
comando "gurim-layout &"; sleep 8; foto configurador-layout
tecla alt-f4; sleep 2

# Temas
comando "clear; gurim-tema claro; kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage"; sleep 10; foto tema-claro
comando "dolphin 2>/dev/null &"; sleep 12; foto dolphin-claro
tecla ctrl-q; sleep 3
tecla meta_l; sleep 3; foto menu-claro; tecla esc; sleep 1
comando "clear; gurim-tema escuro"; sleep 8

comando "gurim-welcome &"; sleep 12; foto welcome
tecla alt-f4; sleep 2
comando "lume-store &"; sleep 25; foto loja
tecla alt-f4; sleep 2
comando "gurim-update &"; sleep 15; foto update
tecla alt-f4; sleep 2
comando "progamer &"; sleep 6; foto progamer
tecla alt-f4; sleep 2
comando "gpu-pro &"; sleep 10; foto gpu-pro
