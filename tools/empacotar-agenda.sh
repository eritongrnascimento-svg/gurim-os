#!/usr/bin/env bash
# Gurim OS — monta o .deb da Gurim Agenda para o gurim-apt (pacotes-prontos/gurim-agenda_<versão>_all.deb).
# Uso: bash tools/empacotar-agenda.sh      (sem sudo; versão = VERSAO do gurim-agenda)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). gurim_aparencia.py e gurim_motor.py
# ficam fora do pacote: já vêm em todo Gurim OS e são usadas por outros apps.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-agenda")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-agenda" >&2; exit 1; }
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-agenda.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-agenda
for f in usr/bin/gurim-agenda:755 \
         usr/lib/gurim/gurim_agenda_dados.py:644 usr/lib/gurim/gurim_agenda_servico.py:644 \
         usr/lib/gurim/gurim_agenda_ui.py:644 usr/lib/gurim/gurim_agenda_calendario.py:644 \
         usr/lib/gurim/gurim_agenda_paginas.py:644 usr/lib/gurim/gurim_agenda_google.py:644 \
         usr/lib/systemd/user/gurim-agenda.service:644 \
         usr/share/applications/io.github.gurim.Agenda.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-agenda.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-agenda
Version: $V
Section: utils
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, python3-dateutil, tzdata, ca-certificates
Recommends: pipewire-bin | pulseaudio-utils, sound-theme-freedesktop, fonts-jetbrains-mono
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Agenda — calendário, alarmes e relógios do Gurim OS
 Calendário com visões de dia, semana, mês e ano, eventos com cores por categoria,
 repetição (diária, semanal em dias escolhidos, mensal, anual), aviso antes, busca e
 feriados nacionais e estaduais. Alarmes com dias da semana, toque, volume gradual e
 soneca; relógio mundial com comparação de horários; cronômetro comum com voltas;
 vários temporizadores ao mesmo tempo; lembretes com prioridade e
 repetição; datas especiais com contagem regressiva. Mostra os eventos do Google Agenda,
 só para leitura, para quem conectar. Importa e exporta .ics e faz backup.
 Alarmes, temporizadores e lembretes tocam com a janela fechada (serviço systemd --user
 gurim-agenda.service) e o que passou com o computador desligado vira aviso de perdido.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
systemctl --global enable gurim-agenda.service >/dev/null 2>&1 || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
cat > "$R/DEBIAN/prerm" <<'PR'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
    systemctl --global disable gurim-agenda.service >/dev/null 2>&1 || true
fi
PR
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/prerm"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-agenda_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-agenda_${V}_all.deb"
