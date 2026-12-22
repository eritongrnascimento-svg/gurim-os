#!/bin/bash
# Dentro da VM descartável (sessão live da 0.5.5): prepara o disco de trabalho e roda a build. Ver construir-em-vm.sh.
set -Eeuo pipefail
trap 'rc=$?; echo "$rc" > /run/gurim-build.fim; echo "[$(date +%T)] FIM_BUILD $rc"; exit $rc' EXIT
exec > >(tee /dev/ttyS0) 2>&1
[[ $(systemd-detect-virt) == kvm && -e /cdrom/casper ]] || { echo "ERRO: isto só roda na VM da build"; exit 1; }
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
echo "[$(date +%T)] discos"
mkdir -p /entrada /work /saida; mount -L ENTRADA -o ro /entrada; mount -L SAIDA /saida
[[ $(lsblk -ndo SIZE -b /dev/vdb) == $((90 << 30)) && -z $(blkid /dev/vdb) ]] || { echo "ERRO: disco de trabalho inesperado"; exit 1; }
mkfs.ext4 -q -L TRABALHO /dev/vdb; mount /dev/vdb /work
echo "[$(date +%T)] ferramentas"
apt-get update -q >/work/apt.log 2>&1; apt-get install -y -q --no-install-recommends rsync git curl squashfs-tools xorriso isolinux grub-common grub-efi-amd64-bin mtools dosfstools apt-utils python3 >>/work/apt.log 2>&1 || { tail -20 /work/apt.log; exit 1; }
dpkg-query -W squashfs-tools xorriso rsync git
[[ ${1:-build} != ensaio ]] || { ls /entrada /entrada/os; df -h /work; exit 0; }
# "rapida" = ensaio da build inteira com zstd, para achar erros cedo; nunca é a ISO publicada
[[ ${1:-build} != rapida ]] || export COMPRESSAO=zstd
echo "[$(date +%T)] copiando as fontes"
cp -a /entrada/os /work/os; cp -a /entrada/ilha /entrada/gpu-pro /work/; mkdir -p /work/base /work/os/dist; chown -R root:root /work/os /work/ilha /work/gpu-pro
base=$(ls /entrada/BASE); dd if=/dev/sr0 of="/work/base/$base" bs=4M status=none; truncate -s "$(cut -d' ' -f2 "/entrada/BASE/$base")" "/work/base/$base"
echo "$(cut -d' ' -f1 "/entrada/BASE/$base")  /work/base/$base" | sha256sum -c -
echo "[$(date +%T)] build"
cd /work/os
env ISO_BASE="/work/base/$base" TRABALHO=/work/t SAIDA=/work/os/dist ILHA_SRC=/work/ilha GPU_PRO_SRC=/work/gpu-pro DESEMPENHO=1 bash construir-iso.sh
v=$(<VERSION); iso=dist/gurim-os-$v-amd64.iso; [[ -s $iso ]]
echo "[$(date +%T)] conferindo"
R=/work/t/rootfs
{ echo "# versões: pacotes-prontos x imagem"; for d in pacotes-prontos/*.deb; do n=$(dpkg-deb -f "$d" Package); a=$(dpkg-deb -f "$d" Version); b=$(chroot "$R" dpkg-query -W -f='${Version}' "$n" 2>/dev/null || echo ausente); [[ $a == "$b" ]] && echo "ok $n $a" || echo "DIFERENTE $n pronto=$a imagem=$b"; done
  echo "# arquivos de pacotes do Gurim alterados na imagem"; for n in $(chroot "$R" dpkg-query -W -f='${Package}\n' | grep -E '^(gurim-|ilha$|nexus-boot)'); do chroot "$R" dpkg -V "$n" 2>/dev/null | sed "s/^/$n: /" || true; done; } > /saida/conferencia.txt
[[ -z ${COMPRESSAO:-} ]] || touch /saida/ENSAIO-NAO-PUBLICAR
cp "$iso" /saida/; cp dist/*.log /saida/ 2>/dev/null || true; cp /work/t/iso/casper/filesystem.manifest "/saida/gurim-os-$v.manifest"; cp /entrada/ENTRADA.sha256 /work/os/FONTES.txt /saida/
cd /saida; sha256sum $(ls | grep -v lost+found | grep -v SAIDA.sha256) > SAIDA.sha256; cat SAIDA.sha256; grep -c '^ok' conferencia.txt; grep DIFERENTE conferencia.txt || true
