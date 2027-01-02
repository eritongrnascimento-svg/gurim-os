#!/usr/bin/env bash
# arranque-bios.sh PASTA : boot.img e core.img do pendrive do Gurim para computadores sem UEFI (precisa do grub-pc-bin)
# e guarda.iso, a partição de 1 MiB que faz os instaladores tratarem o pendrive como mídia e não como disco (xorriso).
set -euo pipefail
d=${1:?pasta}; f=/usr/lib/grub/i386-pc; t=$(mktemp); g=$(mktemp -d); trap 'rm -rf "$t" "$g"' EXIT
[[ -s $f/boot.img ]] || { echo "falta o grub-pc-bin" >&2; exit 1; }
cat >"$t" <<'G'
search --no-floppy --label --set=root GURIMPEND
configfile ($root)/EFI/BOOT/grub.cfg
G
mkdir -p "$d"
grub-mkimage -O i386-pc -d "$f" -c "$t" -p /gurim -o "$d/core.img" biosdisk part_gpt part_msdos fat ext2 iso9660 loopback \
    search search_label search_fs_uuid search_fs_file normal configfile linux echo test sleep loadenv reboot halt minicmd ls cat \
    all_video vbe vga video video_fb font gfxterm gfxterm_background regexp true gzio zstd
install -m644 "$f/boot.img" "$d/boot.img"; chmod 644 "$d/core.img"
printf 'Este é o pendrive do Gurim: conserta o computador e instala o Gurim OS.\r\nPara usar, ligue o computador por ele.\r\n' >"$g/LEIA.TXT"
xorriso -as mkisofs -quiet -V GURIM-LEIA -J -r -no-pad -o "$d/guarda.iso" "$g"
chmod 644 "$d/guarda.iso"; [[ $(stat -c %s "$d/guarda.iso") -le 1048576 ]] || { echo "guarda.iso grande demais" >&2; exit 1; }
ls -l "$d"
