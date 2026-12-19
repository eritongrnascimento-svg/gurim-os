# Executado dentro do chroot, depois do hook 20 (Plasma já instalado).
# Tira o Cinnamon, o LightDM e os apps que o Plasma substitui, e liga o SDDM
# com a sessão Plasma Wayland como padrão (a X11 continua disponível no login).
export DEBIAN_FRONTEND=noninteractive

# ------------------------------------------------------------ remover o Cinnamon
PADROES=(mint-meta-cinnamon 'cinnamon*' 'libcinnamon*' 'gir1.2-cinnamon*' 'muffin*' 'libmuffin*'
         'gir1.2-meta-muffin*' cjs 'libcjs[0-9]*' 'gir1.2-cmenu*' 'libcscreensaver*'
         nemo 'nemo-*' 'libnemo*' 'gir1.2-nemo*'
         lightdm lightdm-settings slick-greeter 'lightdm-*'
         blueman network-manager-gnome touchegg mate-polkit 'mate-polkit-*'
         gnome-screenshot gnome-system-monitor)
ESSENCIAIS=(plasma-desktop plasma-workspace kwin-wayland kwin-x11 sddm dolphin konsole
            live-installer casper network-manager pipewire wireplumber
            mintsources xserver-xorg-core xwayland)

instalados=$(dpkg-query -W -f='${db:Status-Abbrev} ${binary:Package}\n' \
    | awk '$1 ~ /^.i/ {print $2}' | sed 's/:amd64$//' | sort -u)
alvo=()
for padrao in "${PADROES[@]}"; do
    re="^${padrao//\*/.*}\$"
    while read -r p; do [[ -n $p ]] && alvo+=("$p"); done < <(grep -E "$re" <<<"$instalados" || true)
done
if (( ${#alvo[@]} )); then
    mapfile -t alvo < <(printf '%s\n' "${alvo[@]}" | sort -u)
    # O que o metapacote do Cinnamon puxava e o Gurim usa (Firefox, Xorg, áudio...)
    # vira "manual" para o autoremove não levar junto
    if dpkg -s mint-meta-cinnamon >/dev/null 2>&1; then
        apt-cache depends --installed --no-suggests --no-conflicts --no-breaks \
            --no-replaces --no-enhances mint-meta-cinnamon \
            | awk '/(Pre)?Depends:|Recommends:/ {print $2}' | tr -d '<>' \
            | grep -vxF -f <(printf '%s\n' "${alvo[@]}") \
            | xargs -r apt-mark manual >/dev/null
    fi
    echo "Saem com o Cinnamon: ${#alvo[@]} pacote(s)"
    # Simula antes: se a remoção levaria junto algo essencial, para aqui
    apt-get purge -s -q "${alvo[@]}" > /tmp/gurim/purge-cinnamon-sim.log 2>&1 \
        || { tail -20 /tmp/gurim/purge-cinnamon-sim.log; exit 1; }
    levaria=$(awk '/^Purg|^Remv/ {print $2}' /tmp/gurim/purge-cinnamon-sim.log | sed 's/:amd64$//' \
        | grep -xF -f <(printf '%s\n' "${ESSENCIAIS[@]}" dolphin-plugins ffmpeg kate okular gwenview plasma-nm) || true)
    if [[ -n $levaria ]]; then
        echo "ERRO: remover o Cinnamon levaria junto: $(tr '\n' ' ' <<<"$levaria")"
        grep -E '^(Purg|Remv)' /tmp/gurim/purge-cinnamon-sim.log | head -60
        exit 1
    fi
    apt-get purge -y -q "${alvo[@]}" > /tmp/gurim/purge-cinnamon.log 2>&1 \
        || { tail -40 /tmp/gurim/purge-cinnamon.log; exit 1; }
    apt-get autoremove --purge -y -q > /tmp/gurim/autoremove-cinnamon.log 2>&1 \
        || { tail -40 /tmp/gurim/autoremove-cinnamon.log; exit 1; }
    echo "Removidos pelo autoremove:"
    { grep -oP '^Removing \K\S+' /tmp/gurim/autoremove-cinnamon.log || echo "(nenhum)"; } | sort -u | tr '\n' ' '; echo
else
    echo "Cinnamon já removido."
fi
rm -rf /usr/share/cinnamon /etc/skel/.config/cinnamon /etc/skel/.cinnamon
# Restos de configuração do Cinnamon/Plank da 0.1 (dconf do sistema)
rm -f /etc/dconf/db/gurim.d/20-captura

faltando=()
for p in "${ESSENCIAIS[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || faltando+=("$p"); done
if (( ${#faltando[@]} )); then
    echo "ERRO: pacotes essenciais sumiram: ${faltando[*]}"; exit 1
fi

# ------------------------------------------------------------ SDDM como tela de login
echo /usr/bin/sddm > /etc/X11/default-display-manager   # o sddm.service confere exatamente este caminho
echo "sddm shared/default-x-display-manager select sddm" | debconf-set-selections
systemctl enable --force sddm.service > /dev/null 2>&1 \
    || ln -sf /usr/lib/systemd/system/sddm.service /etc/systemd/system/display-manager.service
[[ $(readlink -f /etc/systemd/system/display-manager.service) == */sddm.service ]] \
    || { echo "ERRO: display-manager.service não aponta para o SDDM"; exit 1; }

# Sessão padrão de quem nunca entrou: Plasma Wayland (o SDDM lembra a última escolhida)
[[ -f /usr/share/wayland-sessions/plasma.desktop ]] || { echo "ERRO: sessão Plasma Wayland ausente"; exit 1; }
[[ -f /usr/share/xsessions/plasmax11.desktop ]] || echo "aviso: sessão Plasma X11 ausente (o layout com Plank não vai funcionar)"
mkdir -p /var/lib/sddm
printf '[Last]\nSession=/usr/share/wayland-sessions/plasma.desktop\n' > /var/lib/sddm/state.conf
chown -R sddm:sddm /var/lib/sddm 2>/dev/null || true

# ------------------------------------------------------------ sessão live
# O casper já faz o autologin do SDDM na sessão Plasma (Wayland). Aqui só desliga,
# na sessão live, o que atrapalha: bloqueio de tela, indexação e a carteira.
S=/usr/share/initramfs-tools/scripts/casper-bottom/47gurim_live
cat > "$S" <<'EOF'
#!/bin/sh
PREREQ=""
prereqs() { echo "$PREREQ"; }
case $1 in prereqs) prereqs; exit 0 ;; esac
. /scripts/casper-functions
log_begin_msg "Gurim OS: ajustes da sessão live"
printf '\n[Daemon]\nAutolock=false\nLockOnResume=false\n' >> /root/etc/xdg/kscreenlockerrc
printf '\n[Basic Settings]\nIndexing-Enabled=false\n' >> /root/etc/xdg/baloofilerc
printf '\n[Wallet]\nEnabled=false\nFirst Use=false\n' >> /root/etc/xdg/kwalletrc
# Boot da live mais rápido: nada de indexar, atualizar firmware/pacotes, esperar a rede
# ou procurar impressoras numa sessão que some ao desligar
for u in plocate-updatedb.timer plocate-updatedb.service fwupd.service fwupd-refresh.timer \
         apt-daily.timer apt-daily-upgrade.timer man-db.timer e2scrub_all.timer e2scrub_reap.service \
         NetworkManager-wait-online.service systemd-networkd-wait-online.service cups-browsed.service \
         mintsysadm-kernel-cleanup.service gurim-gpu-primeiro-boot.service; do
    ln -sf /dev/null "/root/etc/systemd/system/$u"
done
log_end_msg
EOF
chmod 755 "$S"
echo "Desktop trocado: Plasma $(dpkg-query -W -f='${Version}' plasma-workspace), login pelo SDDM."
