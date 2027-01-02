#!/usr/bin/env bash
# Gurim Recovery completo para PCs amd64 UEFI. Passe o diretório gerado pelo hook 75.
# Saem o pacote do aplicativo e cinco com a imagem em partes (o repositório não aceita arquivos de mais de 100 MB).
# Destino: SAIDA=pasta (padrão pacotes-prontos). Motor e conferência das versões: usr/lib/gurim-recovery.
# A versão do aplicativo embarcado e a família de kernel devem coincidir.
set -euo pipefail
umask 022
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
REV=${REV:-2}
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-recovery")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-recovery.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-recovery
for f in usr/bin/gurim-recovery:755 usr/libexec/gurim-recovery-auxiliar:755 \
         usr/lib/gurim/recovery-depois-do-dpkg:755 \
         usr/lib/gurim/gurim_recovery_boot.py:644 usr/lib/gurim/gurim_recovery_disco.py:644 \
         usr/lib/gurim/gurim_recovery_fat.py:644 usr/lib/gurim/gurim_recovery_reparo.py:644 \
         usr/lib/gurim/gurim_recovery_servidor.py:644 usr/lib/gurim/gurim_recovery_pendrive.py:644 \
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
(cd "$S" && find usr/lib/gurim-recovery -name __pycache__ -prune -o -type f -print) | while read -r f; do
    m=644; [[ $f != */sbin/* && $f != */libexec/* && $f != *gurim-ota-efi ]] || m=755
    install -Dm$m "$S/$f" "$R/$f"
done
[[ -s $R/usr/lib/gurim-recovery/share/bios/guarda.iso ]] || bash "$P/tools/recovery/arranque-bios.sh" "$R/usr/lib/gurim-recovery/share/bios"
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
# A imagem vai em cinco partes, cada uma num pacote; o postinst junta e confere
tam=$(stat -c %s "$D/recovery.squashfs"); parte=$(( (tam + 4) / 5 ))
mkdir -p "$T/partes"; split -b "$parte" -d -a 1 "$D/recovery.squashfs" "$T/partes/"; rm "$D/recovery.squashfs"
SAIDA=${SAIDA:-$P/pacotes-prontos}; mkdir -p "$SAIDA"
deps=""
for n in 0 1 2 3 4; do
    Q=$T/imagem-$n
    install -Dm644 "$T/partes/$n" "$Q/usr/lib/gurim/recovery/partes/$n"; mkdir -p "$Q/DEBIAN"
    cat > "$Q/DEBIAN/control" <<CTL
Package: gurim-recovery-imagem-$n
Version: $V-$REV
Section: admin
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Installed-Size: $(du -sk "$Q/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Recovery — imagem de recuperação, parte $((n + 1)) de 5
 Usada pelo pacote gurim-recovery. Não funciona sozinha.
CTL
    deps+=", gurim-recovery-imagem-$n (= $V-$REV)"
    dpkg-deb --root-owner-group -Znone --build "$Q" "$SAIDA/gurim-recovery-imagem-${n}_$V-${REV}_amd64.deb" >/dev/null
done
mkdir -p "$R/DEBIAN"
echo /etc/apt/apt.conf.d/99gurim-recovery > "$R/DEBIAN/conffiles"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-recovery
Version: $V-$REV
Section: admin
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-pango-1.0, pkexec | policykit-1, mtools, dosfstools, gdisk, efibootmgr, e2fsprogs, gpgv, shim-signed, grub-efi-amd64-signed$deps
Recommends: btrfs-progs, gir1.2-vte-2.91, network-manager, curl, gurim-update (>= 1.3.0)
Replaces: gurim-recovery (<< 0.3.0)
Installed-Size: $(( $(du -sk "$R/usr" | cut -f1) + tam / 1024 ))
Homepage: https://gurimos.cloud
Description: Gurim Recovery — recuperação do Gurim OS
 Partição de recuperação com cópia da inicialização (partição EFI, GRUB, kernel, tabela
 de partições e entradas da placa-mãe) e modo recuperação em tela cheia: conserta a
 inicialização, recupera a versão estável ou atualiza para a mais recente pela internet,
 sem pendrive e mantendo pastas, contas e programas. Também cria o pendrive do Gurim,
 que conserta o computador e instala o Gurim OS.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
(
    cd /usr/lib/gurim/recovery
    if [ ! -f recovery.squashfs ] || ! sha256sum -c SHA256SUMS >/dev/null 2>&1; then
        arquivo=$(mktemp .recovery.XXXXXXXX)
        trap 'rm -f "$arquivo"' EXIT
        cat partes/0 partes/1 partes/2 partes/3 partes/4 > "$arquivo"
        hash=$(awk '$2=="recovery.squashfs"{print $1}' SHA256SUMS)
        printf '%s  %s\n' "$hash" "$arquivo" | sha256sum -c -
        chmod 644 "$arquivo"
        mv -f "$arquivo" recovery.squashfs
    fi
    sha256sum -c SHA256SUMS
)
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
cat > "$R/DEBIAN/postrm" <<'PR'
#!/bin/sh
set -e
case "$1" in
    remove|purge) rm -f /usr/lib/gurim/recovery/recovery.squashfs ;;
esac
PR
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/postrm"
(cd "$R" && find etc usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zzstd -z3 --build "$R" "$SAIDA/gurim-recovery_$V-${REV}_amd64.deb" >/dev/null
# licença, histórico, dependência do gurim-comum e somas, como nos outros pacotes
mkdir -p "$T/fim"
for d in "$SAIDA"/gurim-recovery*_"$V-$REV"_amd64.deb; do
    bash "$P/tools/pacotes/acabar.sh" "$d" "$T/fim" >/dev/null
    mv -f "$T/fim/${d##*/}" "$d"
    (( $(stat -c %s "$d") < 100000000 )) || { echo "Passou de 100 MB: $d" >&2; exit 1; }
done
ls "$SAIDA"/gurim-recovery*_"$V-$REV"_amd64.deb
