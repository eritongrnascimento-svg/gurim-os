#!/usr/bin/env bash
# Gurim OS — monta o .deb do Gurim Monitor + otimizador de memória para o gurim-apt
# (pacotes-prontos/gurim-monitor_<versão>_all.deb).
# Uso: bash tools/empacotar-monitor.sh      (sem sudo; versão = VERSAO do gurim-monitor)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). As bibliotecas comuns
# gurim_aparencia.py e gurim_motor.py ficam fora do pacote: já vêm em todo Gurim OS e são usadas por
# outros apps. O serviço gurim-otimizador.service (systemd --user) vem ligado para todos os usuários
# pelo link em /usr/lib/systemd/user/graphical-session.target.wants/ e começa no próximo login.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-monitor")
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-monitor.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-monitor
for f in usr/bin/gurim-monitor:755 usr/lib/gurim/gurim-otimizador:755 \
         usr/lib/gurim/gurim_otimizador.py:644 usr/lib/gurim/gurim_otimizador_sinais.py:644 \
         usr/lib/gurim/gurim_monitor_dados.py:644 usr/lib/gurim/gurim_monitor_graficos.py:644 \
         usr/lib/gurim/gurim_monitor_otimizador.py:644 usr/lib/gurim/gurim_monitor_ui.py:644 \
         usr/lib/gurim/gurim_monitor_servicos.py:644 \
         usr/lib/systemd/user/gurim-otimizador.service:644 \
         usr/share/applications/io.github.gurim.Monitor.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-monitor.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
install -d -m755 "$R/usr/lib/systemd/user/graphical-session.target.wants"
ln -s ../gurim-otimizador.service "$R/usr/lib/systemd/user/graphical-session.target.wants/gurim-otimizador.service"
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-monitor
Version: $V
Section: admin
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, python3-psutil, systemd
Recommends: pulseaudio-utils, lm-sensors, fonts-jetbrains-mono
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Monitor — monitor do sistema e otimizador de memória do Gurim OS
 Visão geral do processador (por núcleo), memória e swap, discos, rede, placa de vídeo
 (NVIDIA, AMD e Intel) e temperaturas, com histórico; aplicativos agrupados pelo escopo
 systemd, com memória, CPU, encerrar e recuperar memória; processos em árvore, com busca,
 prioridade e sinais; serviços do systemd (do usuário e do sistema), criar serviço e
 início automático.
 .
 O otimizador (serviço do usuário gurim-otimizador) limpa o que os apps deixam em segundo
 plano: quando um app é fechado, encerra o que sobrou dele, e nos perfis Rigoroso,
 Recomendado e Completo encerra o que fica em segundo plano sem precisar. Processos
 essenciais e as exceções escolhidas pelo usuário nunca são tocados.
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-monitor_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-monitor_${V}_all.deb"
