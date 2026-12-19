#!/usr/bin/env bash
# Depuração: dá boot na ISO, abre o Konsole e roda cada linha de um arquivo de
# comandos, fotografando a tela depois de cada uma.
# Uso: wsl -u root -- bash tools/depurar-live.sh <iso> <comandos.txt> [espera_desktop_s]
# Capturas: dist/testes/live-dep-NN.png
set -euo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ISO=${1:?informe a ISO}
CMDS=${2:?informe o arquivo de comandos}
ESPERA=${3:-170}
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

sleep 9
tecla ret
sleep "$ESPERA"; foto dep-00-desktop
tecla ctrl-alt-t; sleep 10; tecla spc; tecla backspace
n=1
while IFS= read -r linha || [[ -n $linha ]]; do
    [[ -z $linha || $linha == \#* ]] && continue
    comando "clear; $linha"; sleep 8
    foto "dep-$(printf %02d $n)"; n=$((n + 1))
done < <(sed 's/\r$//' "$CMDS")
