#!/usr/bin/env bash
# Testa o boot de uma ISO no QEMU (sem janela) e tira capturas de tela.
#
# Uso: wsl -u root -- bash tools/testar-iso.sh <iso> [uefi|bios|secureboot] [segundos]
# As capturas vão para dist/testes/<modo>-<segundos>s.png
set -euo pipefail

PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ISO=${1:?informe a ISO}
MODO=${2:-uefi}
DURACAO=${3:-180}
SAIDA=$PROJETO/dist/testes
TMP=$(mktemp -d /var/tmp/gurim-qemu.XXXX)
SOCK=$TMP/monitor.sock
mkdir -p "$SAIDA"

# Copia a ISO para o ext4 do WSL: ler 3 GB por /mnt/d deixa o boot live muito lento
cp "$ISO" "$TMP/teste.iso"

args=(-enable-kvm -cpu host -smp 2 -m 4096 -machine q35
      -cdrom "$TMP/teste.iso" -boot d
      -vga virtio -display none
      -device qemu-xhci -device usb-tablet
      -monitor "unix:$SOCK,server,nowait")

case $MODO in
  uefi)
    cp /usr/share/OVMF/OVMF_VARS_4M.fd "$TMP/vars.fd"
    args+=(-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd
           -drive "if=pflash,format=raw,file=$TMP/vars.fd") ;;
  secureboot)
    cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$TMP/vars.fd"
    args+=(-global driver=cfi.pflash01,property=secure,value=on
           -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
           -drive "if=pflash,format=raw,file=$TMP/vars.fd") ;;
  bios) ;;
  *) echo "modo inválido: $MODO"; exit 1 ;;
esac

qemu-system-x86_64 "${args[@]}" &
PID=$!
trap 'kill $PID 2>/dev/null; rm -rf "$TMP"' EXIT

# O monitor do QEMU separa argumentos por espaço: grava em $TMP (sem espaços) e copia
captura() {
    echo "screendump $TMP/cap.png -f png" | socat - "UNIX-CONNECT:$SOCK" >/dev/null
    sleep 1
    mv "$TMP/cap.png" "$SAIDA/$MODO-$1s.png"
}

inicio=$SECONDS
# Captura o menu de boot e escolhe a primeira entrada apertando Enter
sleep 7
captura menu
echo "captura: $SAIDA/$MODO-menus.png"
echo "sendkey ret" | socat - "UNIX-CONNECT:$SOCK" >/dev/null

for t in 15 45 90 $DURACAO; do
    (( t > DURACAO )) && continue
    while (( SECONDS - inicio < t )); do
        kill -0 $PID 2>/dev/null || { echo "QEMU encerrou antes de ${t}s"; exit 1; }
        sleep 1
    done
    captura "$t"; echo "captura: $SAIDA/$MODO-${t}s.png"
done
