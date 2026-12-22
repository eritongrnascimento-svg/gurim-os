#!/usr/bin/env bash
# Gera a ISO dentro de uma VM descartável, no servidor, com um usuário sem root (precisa só de /dev/kvm).
# ISO_BASE= caminho da ISO base publicada (ISO_BASE_SHA256= troca a soma esperada).
# Os hooks têm root apenas dentro da VM: não alcançam o servidor, a pasta publicada nem as chaves.
#   (antes: montar-entrada.sh cria PASTA/entrada)
#   construir-em-vm.sh preparar PASTA   confere as entradas e monta os discos
#   construir-em-vm.sh ligar PASTA      inicia a VM (a ISO base entra somente leitura)
#   construir-em-vm.sh construir PASTA  roda a build e retorna; andamento em PASTA/serial.log
#   construir-em-vm.sh estado PASTA     mostra o andamento
#   construir-em-vm.sh retirar PASTA    desliga a VM, tira a ISO do disco de saída e confere o SHA-256
# PASTA/entrada: os/ ilha/ gpu-pro/ e ENTRADA.sha256 (lista de todos os arquivos). Nada é assinado nem publicado aqui.
set -euo pipefail
acao=${1:?ação}; J=$(realpath -m -- "${2:?pasta do trabalho}"); AQUI=$(dirname "$(readlink -f "$0")")
[[ $J == "$HOME"/build-iso/?* ]] || { echo "a pasta precisa ficar em ~/build-iso/" >&2; exit 1; }
[[ $(id -u) != 0 ]] || { echo "não rode como root" >&2; exit 1; }
BASE=${ISO_BASE:-}; [[ $acao != preparar && $acao != ligar || -f $BASE ]] || { echo "informe em ISO_BASE o caminho da ISO base" >&2; exit 1; }
BASE_SHA=${ISO_BASE_SHA256:-c37eb74281f0bb48d70bf8e69048c2719a604198c335f5fd3a17490d2eb02c60}
NUCLEOS=${NUCLEOS:-8}; MEMORIA=${MEMORIA:-12288}
g() { timeout "$(( ${2:-60} + 30 ))" python3 "$J/qga.py" exec "$1" "${2:-60}"; }
ligada() { [[ -f $J/vm.pid ]] && kill -0 "$(<"$J/vm.pid")" 2>/dev/null && grep -qa qemu "/proc/$(<"$J/vm.pid")/cmdline"; }
case $acao in
preparar)
    [[ ! -e $J/trabalho.qcow2 ]] || { echo "$J já foi preparada: use uma pasta nova" >&2; exit 1; }
    for d in os ilha gpu-pro; do [[ -d $J/entrada/$d ]] || { echo "falta entrada/$d" >&2; exit 1; }; done
    (cd "$J/entrada" && sha256sum -c --quiet ENTRADA.sha256 &&
        diff <(find . -type f ! -name ENTRADA.sha256 | LC_ALL=C sort) <(cut -c67- ENTRADA.sha256 | LC_ALL=C sort)) \
        || { echo "as entradas não conferem com a lista" >&2; exit 1; }
    echo "$BASE_SHA  $BASE" | sha256sum -c -
    cp "$AQUI/hospede.sh" "$J/entrada-hospede.sh"; cp "$AQUI/qga.py" "$J/"
    mkdir "$J/entrada/BASE"; echo "$BASE_SHA $(stat -c %s "$BASE")" > "$J/entrada/BASE/$(basename "$BASE")"
    tam=$(( $(du -sm "$J/entrada" | cut -f1) * 13 / 10 + 300 ))
    mke2fs -q -t ext4 -L ENTRADA -d "$J/entrada" "$J/entrada.img" "${tam}M"
    mke2fs -q -t ext4 -L SAIDA "$J/saida.img" 14G
    qemu-img create -q -f qcow2 "$J/trabalho.qcow2" 90G
    xorriso -osirrox on -indev "$BASE" -extract /casper/vmlinuz "$J/vmlinuz" -extract /casper/initrd.lz "$J/initrd" >/dev/null 2>&1
    chmod u+w "$J/vmlinuz" "$J/initrd"; echo "entradas conferidas e discos prontos";;
ligar)
    ! ligada || { echo "já está ligada"; exit 1; }
    ! pgrep -u "$(id -u)" -f '^qemu-system' >/dev/null || { echo "há outra VM ligada: uma por vez" >&2; exit 1; }
    cp /usr/share/OVMF/OVMF_VARS_4M.fd "$J/vars.fd"; cd "$J"; rm -f mon.sock qga.sock
    setsid nice -n 5 qemu-system-x86_64 -accel kvm -cpu host -smp "$NUCLEOS" -m "$MEMORIA" -machine q35 -display none -vga std \
        -monitor unix:mon.sock,server=on,wait=off -pidfile vm.pid -serial file:serial.log \
        -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file=vars.fd \
        -chardev socket,path=qga.sock,server=on,wait=off,id=q -device virtio-serial -device virtserialport,chardev=q,name=org.qemu.guest_agent.0 \
        -nic user,model=virtio-net-pci -object rng-random,id=r,filename=/dev/urandom -device virtio-rng-pci,rng=r \
        -drive "file=$BASE,format=raw,media=cdrom,readonly=on" \
        -drive file=entrada.img,format=raw,if=virtio,readonly=on -drive file=trabalho.qcow2,format=qcow2,if=virtio,discard=unmap \
        -drive file=saida.img,format=raw,if=virtio \
        -kernel vmlinuz -initrd initrd -append "boot=casper username=gurim hostname=gurim console=ttyS0 systemd.unit=multi-user.target" \
        >qemu.log 2>&1 </dev/null &
    for _ in $(seq 60); do sleep 3; timeout 10 python3 "$J/qga.py" ping >/dev/null 2>&1 && { echo "VM no ar"; exit 0; }; done
    cat "$J/qemu.log"; echo "a VM não respondeu" >&2; exit 1;;
construir)
    ligada || { echo "a VM está desligada" >&2; exit 1; }
    (cd "$J" && python3 qga.py put entrada-hospede.sh /root/hospede.sh)
    g "setsid bash /root/hospede.sh ${MODO:-build} >/root/build.log 2>&1 </dev/null & sleep 1" 20; echo "build iniciada";;
estado)
    ligada && echo "VM ligada" || echo "VM desligada"
    g 'cat /run/gurim-build.fim 2>/dev/null; grep -aE "^==>|ERRO|^\[" /root/build.log | tail -8; tail -c 400 /root/build.log | tr "\r" "\n" | tail -2; df -h /work | tail -1' 20;;
retirar)
    if ligada; then g 'test "$(cat /run/gurim-build.fim)" = 0' 20 || { echo "a build não terminou bem" >&2; exit 1; }
        g 'sync; umount /saida; systemctl poweroff' 60 || true; for _ in $(seq 40); do sleep 2; ligada || break; done; fi
    ! ligada || { echo "a VM não desligou" >&2; exit 1; }
    mkdir "$J/saida"; for f in $(debugfs -R "ls -p /" "$J/saida.img" 2>/dev/null | awk -F/ '$6!="" && $6!~/^\.|lost/ {print $6}'); do
        [[ $f =~ ^[A-Za-z0-9._+~-]+$ ]] && debugfs -R "dump /$f $J/saida/$f" "$J/saida.img" 2>/dev/null; done
    (cd "$J/saida" && sha256sum -c SAIDA.sha256); ls -la "$J/saida";;
*) sed -n 2,13p "$0"; exit 64;;
esac
