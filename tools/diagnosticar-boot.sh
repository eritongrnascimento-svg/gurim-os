#!/usr/bin/env bash
# Gurim OS — diagnóstico (só leitura) da mensagem "Failure/Failed" antes do sistema subir.
# Uso: sudo bash tools/diagnosticar-boot.sh   → grava testes/boot/diagnostico.txt
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
saida=$P/testes/boot/diagnostico.txt
mkdir -p "$(dirname "$saida")"
{
echo "== mokutil"; mokutil --sb-state 2>&1; mokutil --list-new 2>&1 | head -5; mokutil --list-delete 2>&1 | head -5
echo "== efivars Mok/Shim"; ls /sys/firmware/efi/efivars/ | grep -i -E "mok|shim|sbat|ssp" 
echo "== ESP"; find /boot/efi/EFI -maxdepth 3 -printf '%p %s\n' 2>&1
echo "== BOOTX64.CSV"; for f in /boot/efi/EFI/*/BOOTX64.CSV; do echo "$f"; iconv -f UTF-16 -t UTF-8 "$f" 2>/dev/null || cat "$f"; done
echo "== grub.cfg do ESP"; cat /boot/efi/EFI/ubuntu/grub.cfg 2>&1
echo "== efibootmgr"; efibootmgr 2>&1 | head -12
echo "== /var/lib/shim-signed"; find /var/lib/shim-signed -maxdepth 2 2>&1
echo "== kernel (lockdown/sb)"; journalctl -k -b --no-pager 2>/dev/null | grep -i -E "secure ?boot|lockdown|shim|mok|efi:.*fail|fail" | head -20
} > "$saida" 2>&1
chown --reference="$P" "$saida" 2>/dev/null
echo "Pronto: $saida"
