#!/usr/bin/env bash
# Teste do Liquid Glass com aceleração 3D real (virgl pela GPU do host).
# Com 3D o QEMU não fotografa a tela, então as fotos são tiradas DENTRO do
# sistema live e gravadas num disco extra, lido aqui no fim.
#
# Uso: wsl -u root -- bash tools/inspecionar-glass-gpu.sh <iso> [espera_desktop_s]
# Saída: dist/testes/gpu/*.png e diag.txt
set -euo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ISO=${1:?informe a ISO}
ESPERA=${2:-120}
SAIDA=$PROJETO/dist/testes/gpu
TMP=$(mktemp -d /var/tmp/gurim-qemu.XXXX)
SOCK=$TMP/monitor.sock
rm -rf "$SAIDA"; mkdir -p "$SAIDA"
cp "$ISO" "$TMP/teste.iso"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$TMP/vars.fd"
truncate -s 64M "$TMP/fotos.img"

# Roteiro executado na sessão live (fora do terminal, que é fechado antes)
cat > "$TMP/roteiro.sh" <<'EOF'
cap() { python3 -c "import gi,sys
gi.require_version('Gdk','3.0')
from gi.repository import Gdk
w=Gdk.get_default_root_window()
Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height()).savev(sys.argv[1],'png',[],[])" /tmp/f/$1.png; }
mkdir -p /tmp/f ~/.config/gurim
touch ~/.config/gurim/forcar-efeitos
gurim-desempenho
sleep 10
{ glxinfo -B | grep -i renderer; gsettings get org.cinnamon enabled-extensions
  gsettings get org.cinnamon.theme name; grep -i -m20 'blur' ~/.xsession-errors; } > /tmp/f/diag.txt 2>&1
cap desktop
dolphin >/dev/null 2>&1 & sleep 14; cap dolphin-escuro
gurim-tema claro > /tmp/f/tema-claro.txt 2>&1
pkill dolphin; sleep 6
dolphin >/dev/null 2>&1 & sleep 14; cap dolphin-claro
{ gsettings get org.cinnamon.theme name; kreadconfig6 --file kdeglobals --group KDE --key widgetStyle; } >> /tmp/f/tema-claro.txt
gurim-tema escuro >/dev/null 2>&1; pkill dolphin; sleep 6
lume-store >/dev/null 2>&1 & sleep 22; cap loja
grep -i -m30 'blur\|liquid glass' ~/.xsession-errors > /tmp/f/erros.txt 2>&1
sync; sudo tar cf /dev/vdb -C /tmp/f .; sync
EOF
B64=$(base64 -w0 "$TMP/roteiro.sh")

qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -machine q35 \
    -cdrom "$TMP/teste.iso" -boot d \
    -device virtio-vga-gl -display egl-headless,rendernode=/dev/dri/renderD128 \
    -drive "file=$TMP/fotos.img,format=raw,if=virtio" \
    -device qemu-xhci -device usb-tablet -nic user,model=virtio-net-pci \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive "if=pflash,format=raw,file=$TMP/vars.fd" \
    -monitor "unix:$SOCK,server,nowait" &
PID=$!
trap 'kill $PID 2>/dev/null; rm -rf "$TMP"' EXIT

mon() { echo "$1" | socat - "UNIX-CONNECT:$SOCK" >/dev/null; }
tecla() { mon "sendkey $1"; sleep 0.06; }
# Só o necessário para base64 e comandos simples, no teclado ABNT2
digitar() {
    local s=$1 i c k
    for ((i = 0; i < ${#s}; i++)); do
        c=${s:i:1}
        case $c in
            [a-z0-9]) k=$c ;;
            [A-Z]) k="shift-${c,,}" ;;
            ' ') k=spc ;; '-') k=minus ;; '.') k=dot ;; '/') k=ro ;;
            '=') k=equal ;; '+') k=shift-equal ;; '|') k=shift-less ;;
            '>') k=shift-dot ;; ';') k=slash ;; '&') k=shift-7 ;;
            *) echo "caractere sem mapa: $c" >&2; continue ;;
        esac
        tecla "$k"
    done
}

sleep 9; tecla ret
sleep "$ESPERA"
tecla ctrl-alt-t; sleep 8
digitar "echo $B64 | base64 -d > /tmp/t.sh; setsid -f bash /tmp/t.sh; exit"; tecla ret
echo "roteiro enviado; aguardando as fotos..."
sleep 200
tar xf "$TMP/fotos.img" -C "$SAIDA" 2>/dev/null || echo "disco de fotos vazio"
ls "$SAIDA"
