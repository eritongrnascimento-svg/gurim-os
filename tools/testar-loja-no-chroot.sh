#!/usr/bin/env bash
# Testa o gurim-store-identidade no rootfs do build: reinstala o deb ORIGINAL da loja pelo apt dentro do
# chroot e confere se o gatilho do APT deixa nome e ícone como Gurim Store/G sozinho.
# Uso:  sudo bash tools/testar-loja-no-chroot.sh
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
RF=${ROOTFS:-/var/lib/gurim-build/rootfs}
[[ -x $RF/usr/bin/dpkg ]] || { echo "rootfs não encontrado em $RF"; exit 1; }
DEB=$(ls "$P"/pacotes-prontos/gurim-store_*_all.deb | sort -V | tail -1)
MONT=()
desmontar() { local i; for ((i = ${#MONT[@]} - 1; i >= 0; i--)); do umount -l "${MONT[i]}" 2>/dev/null; done; }
trap desmontar EXIT
for d in proc dev; do
    mountpoint -q "$RF/$d" && continue
    if [[ $d == proc ]]; then mount -t proc proc "$RF/proc"; else mount --bind /dev "$RF/dev"; fi
    MONT+=("$RF/$d")
done
install -Dm755 "$P/sistema/usr/lib/gurim/gurim-store-identidade" "$RF/usr/lib/gurim/gurim-store-identidade"
install -Dm644 "$P/sistema/etc/apt/apt.conf.d/99gurim-loja" "$RF/etc/apt/apt.conf.d/99gurim-loja"
for f in gurim-store-256.png gurim-store.svg; do
    install -Dm644 "$P/sistema/usr/share/gurim/logos/$f" "$RF/usr/share/gurim/logos/$f"
done
cp "$DEB" "$RF/tmp/"
echo "== instalando $(basename "$DEB") (original, Name=Lume Store e ícone L) no chroot pelo apt"
chroot "$RF" env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --reinstall --allow-downgrades \
    "/tmp/$(basename "$DEB")" < /dev/null 2>&1 | tail -3
rm -f "$RF/tmp/$(basename "$DEB")"
falhas=0
grep '^Name=Gurim Store' "$RF/usr/share/applications/lume-store.desktop" || { echo "FALHA: nome"; falhas=1; }
for png in "$RF"/usr/share/icons/hicolor/*/apps/io.github.eritongrnascimento_svg.LumeStore.png; do
    cmp -s "$png" "$P/sistema/usr/share/gurim/logos/gurim-store-256.png" && echo "ícone G: ${png#$RF}" \
        || { echo "FALHA: ícone ${png#$RF}"; falhas=1; }
done
cmp -s "$RF/usr/share/icons/hicolor/scalable/apps/io.github.eritongrnascimento_svg.LumeStore.svg" \
       "$P/sistema/usr/share/gurim/logos/gurim-store.svg" && echo "SVG G ok" || { echo "FALHA: SVG"; falhas=1; }
chroot "$RF" env LC_ALL=C dpkg-divert --list | grep lume-store-original
((falhas)) && echo "== chroot: FALHOU" || echo "== chroot: OK (nome e ícone voltaram sozinhos)"
exit $falhas
