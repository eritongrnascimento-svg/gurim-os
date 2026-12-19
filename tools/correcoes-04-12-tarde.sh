#!/usr/bin/env bash
# Gurim OS — correções de 04/12 (tarde), só elas, neste computador (o aplicar-no-meu-sistema.sh também chama).
# Uso:  sudo bash tools/correcoes-04-12-tarde.sh
# Seguro para rodar mais de uma vez. Não reinicia serviços (nem PipeWire nem udisks).
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
ok()  { printf '\e[1;32m✓\e[0m %s\n' "$*"; }
av()  { printf '\e[1;33m!\e[0m %s\n' "$*"; }
copiar() { install -Dm"${2:-644}" "$S/$1" "/$1"; }
export DEBIAN_FRONTEND=noninteractive
apt-get() { command apt-get "$@" </dev/null; }

# --- Gurim Update único: a versão nova do sistema (ISO) roda dentro dele, com barra e aba Registro
copiar usr/bin/gurim-update 755
copiar usr/sbin/gurim-atualizar-sistema 755
rm -f /usr/share/applications/gurim-atualizar-sistema.desktop
ok "Gurim Update: versão nova do sistema pelo menu \"Versão do sistema\" (sem terminal)"

# --- Gurim Store 0.6.5: lista de atualizações na loja, Verificar, simulação e checagem do Plasma
loja=$(ls "$P"/pacotes-prontos/lume-store_*_all.deb 2>/dev/null | sort -V | tail -1)
if [[ -n $loja ]]; then
    apt-get install -y -q --allow-downgrades "$loja" >/dev/null && ok "Gurim Store $(basename "$loja")"
fi

# --- ícones no MacTahoe: menu com fundo claro, Player no azul do tema Céu, Dolphin com contorno ciano
for f in gurim-menu-mactahoe.svg gurim-player-mactahoe.svg gurim-arquivos-mactahoe.svg; do
    copiar "usr/share/gurim/logos/$f"
done
for f in /usr/share/icons/MacTahoe*/apps/scalable/{org.kde.dolphin,system-file-manager}.svg; do
    [[ -e $f || -L $f ]] && ln -sfn /usr/share/gurim/logos/gurim-arquivos-mactahoe.svg "$f"
done
for d in /usr/share/icons/MacTahoe*/apps/scalable; do
    ln -sfn /usr/share/gurim/logos/gurim-menu-mactahoe.svg "$d/gurim-logo.svg"
    ln -sfn /usr/share/gurim/logos/gurim-player-mactahoe.svg "$d/gurim-player.svg"
done
for d in /usr/share/icons/MacTahoe*/; do gtk-update-icon-cache -q -f "$d" 2>/dev/null; touch "$d"; done
ok "ícones do menu, do Player e do Dolphin no MacTahoe"
# botão do menu no Dock do tamanho dos ícones dos apps (largura, altura inteira e folga das tarefas)
copiar usr/lib/gurim/gurim-drawer-botao 755
/usr/lib/gurim/gurim-drawer-botao
ok "botão do menu no Dock do tamanho dos outros (vale no próximo login)"

# --- barra de cima com fundo (o MacTahoe deixava o painel do alto 100% transparente)
python3 "$P/tools/gerar-tema-plasma.py" --barra-superior /usr/share/plasma/desktoptheme/gurim-* | tail -2
ok "painel de cima com o mesmo vidro do Dock (vale ao reiniciar o Plasma ou no próximo login)"
# --- fosco com desfoque (vidro jateado); só o opaco fica sem desfoque
copiar usr/bin/gurim-tema 755
copiar usr/bin/gurim-desempenho 755
for k in /usr/share/Kvantum/GurimFosco*/GurimFosco*.kvconfig; do
    [[ -f $k ]] && sed -i -e 's/^blurring=.*/blurring=true/' -e 's/^popup_blurring=.*/popup_blurring=true/' \
                          -e 's/^blur_translucent=.*/blur_translucent=true/' "$k"
done
ok "acabamento fosco com desfoque (rode \"gurim-tema fosco\" sem sudo para valer agora)"

# --- Gurim Segurança: correções direto pelo app (reparar pacotes, reinstalar programas alterados)
copiar usr/bin/gurim-seguranca 755
copiar usr/lib/gurim/gurim_seguranca.py
copiar usr/libexec/gurim-seguranca-auxiliar 755
ok "Gurim Segurança com botões de correção"

# --- Layouts: ajustes de cada layout guardados em tempo real, restaurar e "Salvar meu layout"
copiar usr/bin/gurim-layout 755
copiar usr/lib/gurim/gurim_layout.py
copiar etc/xdg/autostart/gurim-layout-vigia.desktop
ok "Layout: guarda sozinho, \"Restaurar configuração do usuário\" e \"Salvar meu layout\" (vigia inicia no login)"

# --- Gurim Store: nome e ícone G de vez (dpkg-divert + gatilho do APT a cada instalação/atualização)
copiar usr/share/gurim/logos/gurim-store-256.png
copiar usr/share/gurim/logos/gurim-store.svg
copiar usr/lib/gurim/gurim-store-identidade 755
copiar etc/apt/apt.conf.d/99gurim-loja
/usr/lib/gurim/gurim-store-identidade
if grep -q '^Name=Gurim Store' /usr/share/applications/lume-store.desktop \
   && cmp -s /usr/share/icons/hicolor/256x256/apps/io.github.eritongrnascimento_svg.LumeStore.png \
             /usr/share/gurim/logos/gurim-store-256.png; then
    ok "Gurim Store: nome e ícone G (continua assim depois de cada atualização do pacote)"
else
    av "Gurim Store: nome/ícone não conferem; veja /usr/share/applications/lume-store.desktop"
fi

# --- desfoque não sumir à toa: o vigia de captura só desliga com fluxo de vídeo transmitindo de verdade
copiar usr/lib/gurim/gurim-vidro-captura 755
ok "desfoque só sai durante captura de verdade (vale no próximo login)"
