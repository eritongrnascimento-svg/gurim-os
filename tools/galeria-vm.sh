#!/usr/bin/env bash
# Gurim OS — sobe a ISO numa VM (com 3D, para o vidro aparecer) e deixa rodando até Ctrl-C.
# As fotos são tiradas por tools/galeria-capturar.sh (sem root), pelo qemu-guest-agent:
# só a tela da VM, nunca a do PC.
#
# Uso: sudo bash tools/galeria-vm.sh [iso]
set -euo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ISO=${1:-$PROJETO/dist/gurim-os-$(cat "$PROJETO/VERSION")-amd64.iso}
TMP=$PROJETO/dist/testes/galeria-tmp          # tudo no disco D
rm -rf "$TMP"; mkdir -p "$TMP"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$TMP/vars.fd"

qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -machine q35 \
    -drive "file=$ISO,media=cdrom,readonly=on" -boot d \
    -device virtio-vga-gl,xres=1920,yres=1080 -display egl-headless,rendernode=/dev/dri/renderD128 \
    -device qemu-xhci -device usb-tablet -nic user,model=virtio-net-pci \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive "if=pflash,format=raw,file=$TMP/vars.fd" \
    -chardev "socket,path=$TMP/qga.sock,server=on,wait=off,id=qga0" \
    -device virtio-serial -device virtserialport,chardev=qga0,name=org.qemu.guest_agent.0 \
    -monitor "unix:$TMP/monitor.sock,server,nowait" &
PID=$!
trap 'kill $PID 2>/dev/null; sleep 1; rm -rf "$TMP"' EXIT
echo "VM rodando (Ctrl-C para desligar). Fotos: bash tools/galeria-capturar.sh"
wait $PID
