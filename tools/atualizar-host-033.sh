#!/usr/bin/env bash
# Gurim OS — leva TUDO da 0.3.3 que ainda está só no projeto para este computador, de uma vez.
# Uso: sudo bash tools/atualizar-host-033.sh        (seguro para rodar mais de uma vez)
#   1. correcoes-033-no-meu-sistema.sh: menus suspensos, firewall com todos os programas, widget da GPU
#      NVIDIA, GurimZap protegido, aba Boot do Gurim Segurança, boot sem o aviso do TPM, boas-vindas novas (passo Aparência), e o resto
#      da 0.3.3 que já estava aplicado (é só copiado de novo)
#   2. apps-novos-no-meu-sistema.sh: Gurim Calculadora 1.0.1 (compacta), mimeapps do sistema
#   3. Gurim Monitor 1.0.0 + otimizador de memória (serviço de usuário, perfil Recomendado; vale no login)
#   4. Centro de informações só em Sistema (some de Ajuda)
#   5. archive-no-meu-sistema.sh: Gurim Archive no lugar do Ark (Ark e Unfold removidos)
# Depois: saia e entre na sessão (otimizador, monitores, script do KWin) e reinicie uma vez (boot/TPM).
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
ok() { printf '\e[1;32m✓\e[0m %s\n' "$*"; }
av() { printf '\e[1;33m!\e[0m %s\n' "$*"; }
titulo() { printf '\n\e[1;36m== %s\e[0m\n' "$*"; }
ultimo() { ls "$P"/pacotes-prontos/$1 2>/dev/null | sort -V | tail -1; }
export DEBIAN_FRONTEND=noninteractive
falhas=()

titulo "1/5 Correções da 0.3.3"
bash "$P/tools/correcoes-033-no-meu-sistema.sh" || falhas+=("correções")

titulo "2/5 Apps novos (Calculadora 1.0.1)"
bash "$P/tools/apps-novos-no-meu-sistema.sh" || falhas+=("apps novos")

titulo "3/5 Gurim Monitor e otimizador de memória"
mon=$(ultimo 'gurim-monitor_*_all.deb')
if [[ -n $mon ]] && apt-get install -y -q "$mon" lm-sensors pulseaudio-utils </dev/null >/dev/null; then
    systemctl --global enable gurim-otimizador.service >/dev/null 2>&1 || true
    ok "Gurim Monitor $(dpkg-query -W -f='${Version}' gurim-monitor) e otimizador (perfil Recomendado; começa no próximo login)"
else
    av "Falhou instalar o Gurim Monitor ($mon)"; falhas+=("monitor")
fi

titulo "4/5 Centro de informações só em Sistema"
D=/usr/share/applications/org.kde.kinfocenter.desktop
if [[ -f $D ]]; then
    if ! dpkg-divert --list "$D" | grep -q .; then
        cp -a "$D" "$D.mint-original"
        dpkg-divert --local --quiet --no-rename --add --divert "$D.mint-original" "$D"
    fi
    sed -i -E '/^Categories=/s/Documentation;?//' "$D"
    ok "Centro de informações saiu de Ajuda"
fi

titulo "5/5 Gurim Archive"
bash "$P/tools/archive-no-meu-sistema.sh" || falhas+=("archive")

update-desktop-database -q /usr/share/applications 2>/dev/null || true
gtk-update-icon-cache -qf /usr/share/icons/hicolor 2>/dev/null || true
echo
if (( ${#falhas[@]} )); then
    av "Terminou com falha em: ${falhas[*]} (rode de novo e veja a mensagem dessa parte)"
    exit 1
fi
ok "Tudo da 0.3.3 aplicado. Saia e entre na sessão; reinicie uma vez para conferir o boot sem o aviso."
