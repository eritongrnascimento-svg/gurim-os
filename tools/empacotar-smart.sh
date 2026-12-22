#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Smart (lado do PC) para o gurim-apt
# (pacotes-prontos/gurim-smart_<versão>_all.deb).
# Uso: bash tools/empacotar-smart.sh      (sem sudo; versão = VERSAO do gurim_smart_servico.py)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). gurim_motor.py e gurim_aparencia.py
# ficam fora: já vêm em todo Gurim OS. O serviço gurim-smart.service (systemd --user) vem ligado para
# todos pelo link em graphical-session.target.wants e começa no próximo login. O postinst libera as
# portas 47820/tcp e 47821/udp se o ufw estiver ligado (o app do celular não vai neste pacote).
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/lib/gurim/gurim_smart_servico.py")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-smart.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-smart
for f in usr/bin/gurim-smart:755 usr/lib/gurim/gurim_smart_servico.py:644 \
         usr/bin/gurim-smart-ia:755 \
         usr/lib/gurim/gurim_smart_comandos.py:644 \
         usr/lib/gurim/gurim_smart_ia.py:644 \
         usr/lib/gurim/gurim_smart_webcam.py:644 \
         usr/lib/gurim/gurim_smart_abas.py:644 \
         usr/lib/gurim/gurim_smart_dispositivos.py:644 \
         etc/xdg/autostart/gurim-smart-preferencias.desktop:644 \
         usr/lib/systemd/user/gurim-smart.service:644 \
         usr/share/applications/io.github.gurim.Smart.desktop:644 \
         usr/share/kio/servicemenus/gurim-smart.desktop:755 \
         etc/ufw/applications.d/gurim-smart:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-smart.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
install -d -m755 "$R/usr/lib/systemd/user/graphical-session.target.wants"
ln -s ../gurim-smart.service "$R/usr/lib/systemd/user/graphical-session.target.wants/gurim-smart.service"
mkdir -p "$R/DEBIAN"
printf '%s\n' /etc/ufw/applications.d/gurim-smart /etc/xdg/autostart/gurim-smart-preferencias.desktop > "$R/DEBIAN/conffiles"
install -d -m755 "$R/usr/share/doc/gurim-smart"
gzip -9nc > "$R/usr/share/doc/gurim-smart/changelog.gz" <<'CHG'
gurim-smart (1.4.5) stable; urgency=high

  * Remote commands from the phone are off by default and must be enabled
    for each paired device in Gurim Smart on the computer.
  * The phone no longer installs updates: it only opens Gurim Update on the
    computer, which asks for the administrator password.

 -- Gurim OS <contato@gurimos.cloud>  Mon, 21 Dec 2026 23:10:00 -0300
CHG
chmod 644 "$R/usr/share/doc/gurim-smart/changelog.gz"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-smart
Version: $V
Section: net
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, gir1.2-gtk-3.0, openssl, systemd, python3-cairo, python3-cups, cups, cups-client, sane-utils, system-config-printer, skanpage, qdbus-qt6, kscreen, pulseaudio-utils, polkitd, pkexec, plasma-pa
Recommends: libnotify-bin, ipp-usb, sane-airscan, wl-clipboard
Installed-Size: $(du -sck "$R/usr" "$R/etc" | tail -1 | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Smart — celular, telas, áudio, impressão e drivers
 Lado do PC do app Gurim Smart: pareamento por código, troca de arquivos nos dois sentidos
 pela rede local (HTTPS com certificado próprio na porta 47820, descoberta UDP na 47821) e
 "Enviar para o celular" no menu do Dolphin. Funciona como serviço do usuário
 (gurim-smart.service), sem internet e sem conta.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
if [ "$1" = configure ] && command -v ufw >/dev/null && ufw status 2>/dev/null | grep -qE 'Status: active|Estado: ativo'; then
    ufw allow 47820/tcp comment 'Gurim Smart' >/dev/null 2>&1 || true
    ufw allow 47821/udp comment 'Gurim Smart' >/dev/null 2>&1 || true
fi
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-smart_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-smart_${V}_all.deb"
