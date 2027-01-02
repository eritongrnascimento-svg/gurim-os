# Executado dentro do chroot. Último hook: tira resíduos do build.
# Driver NVIDIA nunca vai instalado na imagem: ele fica só no pool da ISO (hook 34) e o instalador ou o
# gurim-gpu o instalam quando o lspci acha uma placa NVIDIA. Sem isto, um PC AMD/Intel recebia o driver
# e o nvidia-utils pela ISO ou pela atualização OTA (que copia a imagem inteira).
mapfile -t nv < <(dpkg-query -W -f='${db:Status-Status} ${Package}\n' 2>/dev/null | awk '$1=="installed"{print $2}' \
    | grep -E '^(nvidia-(driver|utils|dkms|kernel-common|kernel-source|compute-utils|firmware|fabricmanager)-[0-9]|libnvidia-|linux-modules-nvidia-|linux-objects-nvidia-|linux-signatures-nvidia-|xserver-xorg-video-nvidia-)' || true)
if (( ${#nv[@]} )); then
    echo "NVIDIA instalado na imagem, removendo: ${nv[*]}"
    DEBIAN_FRONTEND=noninteractive apt-get purge -y -q "${nv[@]}" < /dev/null > /tmp/gurim/nvidia-purge.log 2>&1 \
        || { tail -20 /tmp/gurim/nvidia-purge.log; exit 1; }
fi
if dpkg-query -W -f='${db:Status-Status} ${Package}\n' 2>/dev/null | awk '$1=="installed"{print $2}' \
        | grep -qE '^(nvidia-(driver|utils)-[0-9]|libnvidia-gl-|linux-modules-nvidia-)'; then
    echo "ERRO: driver NVIDIA continua instalado na imagem"; exit 1
fi
dpkg --print-foreign-architectures | grep -qx i386 || { echo "ERRO: a arquitetura i386 não ficou ligada"; exit 1; }
apt-get clean
# Índices do apt saem; o catálogo AppStream (dep11: nomes, descrições, ícones)
# fica, para a Gurim Store já abrir com os apps na sessão live.
find /var/lib/apt/lists -maxdepth 1 -type f -name '*_*' ! -name '*_dep11_*' -delete
rm -f /var/cache/apt/*.bin
# a trava do gurim-apt é só da build (hook 20): no sistema instalado o Update atualiza normalmente
rm -f /etc/apt/preferences.d/99gurim-build
rm -f /var/cache/debconf/*-old /var/lib/dpkg/*-old
find /var/log -type f \( -name '*.gz' -o -name '*.[0-9]' \) -delete
find /var/log -type f -exec truncate -s 0 {} +
rm -f /root/.bash_history
# Trava: programa chamado por serviço, início automático, atalho ou polkit tem de ser executável
sem_x=$( { grep -rhoE '^(ExecStart|ExecStartPre|ExecStartPost|ExecStop|ExecStopPost|Exec|TryExec)=[-+!@]*"?/[^ "]+' \
               /etc/systemd /usr/lib/systemd /etc/xdg/autostart /usr/share/applications 2>/dev/null | sed -E 's/^[^=]*=[-+!@]*"?//' || true
           grep -rhoE 'policykit.exec.path">[^<]+' /usr/share/polkit-1/actions 2>/dev/null | sed 's/.*>//' || true; } \
         | sort -u | while read -r p; do if [[ -f $p && ! -x $p ]]; then echo "$p"; fi; done )
if [[ -n $sem_x ]]; then echo "ERRO: programas sem permissão de execução:"; echo "$sem_x"; exit 1; fi
# Files e Terminal são os padrões desde a 0.5.7; Dolphin e Konsole não voltam por dependência
for p in gurim-files gurim-terminal gurim-notepad gurim-notes gurim-safe gurim-desktop gurim-login gurim-pin gurim-familia gurim-compartilhar gurim-teclado-virtual gurim-leitor-tela gurim-voz gurim-voz-faber gammastep ddcutil; do dpkg -s "$p" >/dev/null 2>&1 || { echo "ERRO: falta $p na imagem"; exit 1; }; done
for f in /usr/share/applications/plank.desktop /usr/bin/gurim-dock /etc/xdg/autostart/gurim-dock.desktop /etc/skel/.config/plank /etc/dconf/db/gurim.d/10-plank; do
    [[ ! -e $f ]] || { echo "ERRO: resto do Plank na imagem: $f" >&2; exit 1; }
done
# Sem ela, a carteira de quem atualiza não abre na entrada e os Flatpaks travam pedindo a chave
dpkg-query -W -f='${Status}' libpam-kwallet5 2>/dev/null | grep -q ' installed$' && grep -q pam_kwallet5 /etc/pam.d/sddm \
    || { echo "ERRO: a carteira de senhas não abriria na entrada (libpam-kwallet5)"; exit 1; }
[[ ! -e /etc/xdg/kwalletrc ]] || ! grep -qi 'Enabled=false' /etc/xdg/kwalletrc || { echo "ERRO: a carteira de senhas está desligada para todos"; exit 1; }
for p in dolphin konsole kwalletmanager gurim-bloco okular gwenview plank gparted live-installer onboard orca; do
    if dpkg-query -W -f='${db:Status-Abbrev}' "$p" 2>/dev/null | grep -q '^ii'; then echo "ERRO: $p voltou para a imagem"; exit 1; fi
done
# Os arquivos dos pacotes do Gurim têm de ser os publicados
dif=$(for p in $(dpkg-query -W -f='${db:Status-Status} ${Package}\n' | awk '$1=="installed" && $2 ~ /^(gurim-|ilha$|nexus-boot$)/ {print $2}'); do
    dpkg -V "$p" 2>/dev/null | grep -v ' c ' | sed "s/^/$p: /" || true; done || true)
if [[ -n $dif ]]; then echo "ERRO: arquivos de pacotes do Gurim alterados na imagem:"; echo "$dif"; exit 1; fi
# Tela de carregamento e de entrada do Gurim Desktop (gurim-login, a partir da 2.9). Instalar não liga nada: "ativar" liga
# a entrada, troca o tema do Plymouth e refaz o initramfs. O tema "gurim" fica: é para ele que se volta ao remover.
v=$(dpkg-query -W -f='${Version}' gurim-login)
if dpkg --compare-versions "$v" ge 0.1.0~beta2.9; then
    gurim-login ativar
    for u in gurim-login.socket gurim-login-prova.service gurim-login-confirma.service gurim-pin.socket; do
        [[ $(systemctl is-enabled "$u" 2>/dev/null) == enabled ]] || { echo "ERRO: $u não ficou ligado na imagem"; exit 1; }
    done
    [[ $(readlink -f /usr/share/plymouth/themes/default.plymouth) == /usr/share/plymouth/themes/gurim-voo/* ]] \
        || { echo "ERRO: a tela de carregamento nova não é a padrão"; exit 1; }
    [[ -d /usr/share/plymouth/themes/gurim ]] || { echo "ERRO: falta o tema de carregamento de reserva"; exit 1; }
    update-initramfs -u -k all > /tmp/gurim/initramfs-final.log 2>&1 || { tail -20 /tmp/gurim/initramfs-final.log; exit 1; }
    lsinitramfs "$(readlink -f /boot/initrd.img)" > /tmp/gurim/initrd.lista
    grep -q 'plymouth/themes/gurim-voo/' /tmp/gurim/initrd.lista || { echo "ERRO: a tela de carregamento nova não entrou no initrd da ISO"; exit 1; }
    grep -q 'casper-bottom/48gurim_sessao' /tmp/gurim/initrd.lista || { echo "ERRO: a live abriria no Plasma"; exit 1; }
    gurim-login estado
elif [[ -n ${GURIM_ENSAIO:-} ]]; then
    echo "aviso: gurim-login $v não tem a tela de carregamento nova (só ensaio)"
else
    echo "ERRO: a 0.5.7 precisa do gurim-login 0.1.0~beta2.9 ou mais novo (achei $v)"; exit 1
fi
# O instalador deixa só a área de trabalho escolhida: a retirada de qualquer uma não pode levar app do Gurim nem a Ilha.
for alvo in "plasma-desktop plasma-workspace kwin-wayland kwin-x11 systemsettings kscreen plasma-pa plasma-nm powerdevil" gurim-desktop; do
    # shellcheck disable=SC2086
    leva=$(apt-get -s purge --autoremove $alvo < /dev/null | awk '/^Purg/{print $2}' | grep -E '^(gurim-|ilha$|lume-)' | grep -vxE 'gurim-desktop' || true)
    [[ -z $leva ]] || { echo "ERRO: retirar $alvo levaria: $leva"; exit 1; }
done
if grep -rqE 'org\.kde|plasma' /usr/share/sddm/themes/gurim; then echo "ERRO: a tela de entrada reserva depende do Plasma"; exit 1; fi
# Originais de /etc desta versão: na próxima troca, o Gurim Update sabe o que a pessoa mudou
python3 -I /usr/lib/gurim/gurim_preservar.py base / /usr/share/gurim/update/originais-desta-versao.gz
# Sem estas marcas o systemd acha que /usr acabou de ser atualizado e refaz o índice de bibliotecas em toda partida
# da sessão ao vivo (25 s a mais numa VM). Tem de ser o último passo: a data é a de /usr.
ldconfig
for m in /etc/.updated /var/.updated; do touch -r /usr "$m"; done
[[ -s /etc/ld.so.cache && ! /usr -nt /etc/.updated && ! /usr -nt /var/.updated ]] || { echo "ERRO: a live refaria o índice de bibliotecas ao ligar"; exit 1; }
echo "Limpeza concluída."
