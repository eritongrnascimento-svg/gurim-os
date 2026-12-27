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
# Originais de /etc desta versão: na próxima troca, o Gurim Update sabe o que a pessoa mudou
python3 -I /usr/lib/gurim/gurim_preservar.py base / /usr/share/gurim/update/originais-desta-versao.gz
echo "Limpeza concluída."
