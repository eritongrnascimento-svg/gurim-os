#!/usr/bin/env bash
# Gurim Recovery completo para PCs amd64 UEFI. Passe o diretório gerado pelo hook 75.
# A versão do aplicativo embarcado e a família de kernel devem coincidir.
set -euo pipefail
umask 022
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-recovery")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-recovery.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-recovery
for f in usr/bin/gurim-recovery:755 usr/libexec/gurim-recovery-auxiliar:755 \
         usr/lib/gurim/recovery-depois-do-dpkg:755 \
         usr/lib/gurim/gurim_recovery_boot.py:644 usr/lib/gurim/gurim_recovery_disco.py:644 \
         usr/lib/gurim/gurim_recovery_fat.py:644 usr/lib/gurim/gurim_recovery_reparo.py:644 \
         usr/lib/gurim/gurim_recovery_ota.py:644 usr/lib/gurim/gurim_ota.py:644 \
         usr/share/polkit-1/actions/io.github.gurim.recovery.policy:644 \
         usr/share/applications/io.github.gurim.Recovery.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-recovery.svg:644 \
         usr/share/gurim/recovery/initramfs/initramfs.conf:644 \
         usr/share/gurim/recovery/initramfs/modules:644 \
         usr/share/gurim/recovery/initramfs/scripts/gurim-recovery:755 \
         etc/apt/apt.conf.d/99gurim-recovery:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
A=${1:-/usr/lib/gurim/recovery}
D=$R/usr/lib/gurim/recovery
mkdir -p "$D"
for f in vmlinuz initrd.img recovery.squashfs; do
    [[ -s $A/$f ]] || { echo "Falta $A/$f" >&2; exit 1; }
    install -m644 "$A/$f" "$D/$f"
done
k=$(LC_ALL=C file -b "$D/vmlinuz" | sed -n 's/.*version \([^ ]*\) .*/\1/p')
[[ -n $k && $k == *-generic ]] || { echo "Kernel genérico inválido"; exit 1; }
sbverify --list "$D/vmlinuz" > "$T/assinatura"
grep -q '^signature [0-9]' "$T/assinatura" || { echo "Kernel sem assinatura"; exit 1; }
lsinitramfs "$D/initrd.img" > "$T/initrd.lista"
grep -Fx "usr/lib/modules/$k" "$T/initrd.lista" >/dev/null
grep -Fx 'scripts/gurim-recovery' "$T/initrd.lista" >/dev/null
unsquashfs -l "$D/recovery.squashfs" > "$T/raiz.lista"
grep -Fx "squashfs-root/usr/lib/modules/$k" "$T/raiz.lista" >/dev/null
unsquashfs -cat "$D/recovery.squashfs" usr/bin/gurim-recovery | grep -Fx "VERSAO = \"$V\"" >/dev/null
(cd "$D" && sha256sum vmlinuz initrd.img recovery.squashfs > SHA256SUMS)
printf '{"kernel": "%s", "versao": "%s"}\n' "$k" "$V" > "$D/ambiente.json"
mkdir -p "$R/DEBIAN"
echo /etc/apt/apt.conf.d/99gurim-recovery > "$R/DEBIAN/conffiles"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-recovery
Version: $V
Section: admin
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-pango-1.0, pkexec | policykit-1, util-linux, mtools, dosfstools, gdisk, efibootmgr, shim-signed, grub-efi-amd64-signed
Recommends: btrfs-progs, gpgv, gir1.2-vte-2.91, network-manager, curl, gurim-update (>= 1.3.0)
Replaces: gurim-recovery (<< 0.3.0)
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Recovery — recuperação do boot do Gurim OS
 Partição de recuperação com espelho do boot (partição EFI, GRUB, kernel, tabela de
 partições e entradas da placa-mãe) e modo recuperação em tela cheia, 100% gráfico:
 recria a partição EFI e a do sistema apagadas (a do sistema sem formatar), devolve os
 arquivos de boot, reinstala GRUB e kernel e deixa o Gurim OS para a próxima
 inicialização. O terminal só existe como saída de emergência.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zzstd -z3 --build "$R" "$P/pacotes-prontos/gurim-recovery_${V}_amd64.deb" >/dev/null
echo "pacotes-prontos/gurim-recovery_${V}_amd64.deb"
