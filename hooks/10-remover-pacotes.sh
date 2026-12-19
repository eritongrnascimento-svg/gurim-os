# Executado dentro do chroot. Remove os pacotes de config/pacotes-remover.txt
# sem derrubar o desktop junto. (O Cinnamon sai depois, no hook 22,
# quando o Plasma já está instalado.)

LISTA=/tmp/gurim/config/pacotes-remover.txt
ESSENCIAIS=(live-installer casper
            network-manager xserver-xorg-core pipewire wireplumber
            xserver-xorg-video-amdgpu
            xserver-xorg-video-fbdev xserver-xorg-video-vesa xserver-xorg-video-nouveau)

instalados=$(dpkg-query -W -f='${db:Status-Abbrev} ${binary:Package}\n' \
    | awk '$1 ~ /^.i/ {print $2}' | sed 's/:amd64$//' | sort -u)

alvo=()
while read -r padrao; do
    padrao=${padrao%%#*}; padrao=${padrao//[[:space:]]/}
    [[ -z $padrao ]] && continue
    re="^${padrao//\*/.*}\$"
    while read -r p; do [[ -n $p ]] && alvo+=("$p"); done < <(grep -E "$re" <<<"$instalados" || true)
done < "$LISTA"
if (( ${#alvo[@]} )); then
    mapfile -t alvo < <(printf '%s\n' "${alvo[@]}" | sort -u)
fi
echo "Pacotes a remover: ${#alvo[@]}"
if (( ${#alvo[@]} == 0 )); then
    echo "Nada a remover (lista já aplicada)."
    exit 0
fi

# Protege o desktop: as dependências dos metapacotes do Mint viram "manuais",
# assim o autoremove não leva o Cinnamon junto quando um metapacote cai.
for meta in mint-meta-cinnamon mint-meta-core mint-meta-codecs; do
    dpkg -s "$meta" >/dev/null 2>&1 || continue
    apt-cache depends --installed --no-suggests --no-conflicts --no-breaks \
        --no-replaces --no-enhances "$meta" \
        | awk '/(Pre)?Depends:|Recommends:/ {print $2}' | tr -d '<>' \
        | grep -vxF -f <(printf '%s\n' "${alvo[@]}") \
        | xargs -r apt-mark manual >/dev/null
done

# O Phonon do KDE precisa de um backend: sem o do VLC, o null entra na mesma transação; sem ele o apt
# levaria o phonon4qt6 e os apps do KDE que dependem dele.
extra=()
if printf '%s\n' "${alvo[@]}" | grep -qx 'phonon4qt6-backend-vlc' && dpkg -s phonon4qt6 >/dev/null 2>&1; then
    extra=(phonon4qt6-backend-null+)
    # A ISO base sai sem as listas do apt (hook 90): sem elas o backend null não é achado.
    apt-get update -q < /dev/null > /tmp/gurim/purge-update.log 2>&1 || { tail -20 /tmp/gurim/purge-update.log; exit 1; }
fi
apt-get purge -y -q "${alvo[@]}" "${extra[@]}" < /dev/null > /tmp/gurim/purge.log 2>&1 \
    || { tail -40 /tmp/gurim/purge.log; exit 1; }
apt-get autoremove --purge -y -q > /tmp/gurim/autoremove.log 2>&1 \
    || { tail -40 /tmp/gurim/autoremove.log; exit 1; }

echo "Removidos pelo autoremove:"
{ grep -oP '^Removing \K\S+' /tmp/gurim/autoremove.log || echo "(nenhum)"; } | sort -u | tr '\n' ' '; echo

faltando=()
for p in "${ESSENCIAIS[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || faltando+=("$p"); done
if (( ${#faltando[@]} )); then
    echo "ERRO: pacotes essenciais sumiram: ${faltando[*]}"; exit 1
fi
echo "Essenciais intactos."
