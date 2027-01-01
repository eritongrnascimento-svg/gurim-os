# Executado dentro do chroot. Instala os pacotes de config/pacotes-instalar.txt
# e os apps do Gurim que vêm prontos em pacotes-prontos/*.deb.
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)

# Restos de uma tentativa anterior que falhou no meio (estado "reinstalação necessária")
for p in $(dpkg-query -W -f='${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /R/ {print $2}'); do
    dpkg --remove --force-remove-reinstreq "$p" > /dev/null
done
dpkg --configure -a > /dev/null

# Pacotes do Gurim entram só por pacotes-prontos (uma versão de cada). Durante a build, o repositório
# gurim-apt só instala o que o sistema ainda não tem: nunca atualiza nada (o "upgrade" abaixo trocava o
# Recovery 0.3.3 de pacotes-prontos pelo 0.3.3-1 publicado, com 392 MB de partes). O hook 90 tira a trava.
cat > /etc/apt/preferences.d/99gurim-build <<'PIN'
Package: *
Pin: origin eritongrnascimento-svg.github.io
Pin-Priority: 1
PIN
# 32 bits ligado de fábrica: a Steam do Ubuntu e o Wine precisam. Só a arquitetura; nenhum pacote i386 vai na imagem
dpkg --add-architecture i386
apt-get update -q > /tmp/gurim/apt-update.log 2>&1 \
    || { tail -20 /tmp/gurim/apt-update.log; exit 1; }
# Atualiza a base primeiro (sem remover nada): pacotes -dev instalados depois puxavam só parte
# do Mesa/libdrm novos e o apt resolvia removendo o resto.
# O kernel fica na versão da ISO: o initrd/vmlinuz da sessão live e os módulos NVIDIA
# pré-compilados do pool (hook 34) precisam bater com ele.
kernel_meta=$(dpkg-query -W -f='${binary:Package}\n' 'linux-generic*' 'linux-image-generic*' 'linux-headers-generic*' 2>/dev/null)
[[ -n $kernel_meta ]] && apt-mark hold $kernel_meta > /dev/null
"${APT[@]}" upgrade --with-new-pkgs > /tmp/gurim/upgrade.log 2>&1 \
    || { tail -40 /tmp/gurim/upgrade.log; exit 1; }
[[ -n $kernel_meta ]] && apt-mark unhold $kernel_meta > /dev/null
echo "Base atualizada: $(grep -c '^Setting up\|^Configurando' /tmp/gurim/upgrade.log || true) pacote(s)"

mapfile -t lista < <(sed 's/#.*//; s/[[:space:]]//g; /^$/d' /tmp/gurim/config/pacotes-instalar.txt)
echo "Pacotes do sistema: ${#lista[@]}"
"${APT[@]}" install --no-install-recommends "${lista[@]}" > /tmp/gurim/instalar.log 2>&1 \
    || { tail -40 /tmp/gurim/instalar.log; exit 1; }

# KWin com as correções do Gurim (pacotes-prontos/kwin-gurim, de Codex/Gurim OS/tools/kwin-com-correcao.sh) e a
# trava que o mantém (o hook 30 também copia sistema/etc/apt/preferences.d/gurim-kwin). Antes dos apps: o
# Better Blur DX gurim2 foi compilado para este KWin.
kw=(/tmp/gurim/pacotes-prontos/kwin-gurim/{kwin-common,kwin-data,kwin-wayland,libkwin6}_*.deb)
if [[ -e ${kw[0]} ]]; then
    install -Dm644 /tmp/gurim/sistema/etc/apt/preferences.d/gurim-kwin /etc/apt/preferences.d/gurim-kwin
    "${APT[@]}" install --allow-downgrades --no-install-recommends "${kw[@]}" > /tmp/gurim/kwin.log 2>&1 \
        || { tail -40 /tmp/gurim/kwin.log; exit 1; }
    echo "KWin do Gurim: $(dpkg-query -W -f='${Version}' kwin-wayland)"
fi

# Apps do Gurim (GPU-PRO, Nexus Boot, Gurim Store, Gurim Player). O apt resolve as dependências.
debs=()
for f in /tmp/gurim/pacotes-prontos/*.deb; do
    [[ -e $f ]] || continue
    # Já instalado na mesma versão ou mais nova (a ISO base trouxe, ou a "Base atualizada" o subiu pelo
    # repositório do Gurim): pula. Remontado, o mesmo pacote vira "downgrade" para o apt e o -y recusa.
    nome=$(dpkg-deb -f "$f" Package); versao=$(dpkg-deb -f "$f" Version)
    instalada=$(dpkg-query -W -f='${Status} ${Version}' "$nome" 2>/dev/null | awk '$3=="installed"{print $4}' || true)
    if [[ -n $instalada ]] && dpkg --compare-versions "$instalada" ge "$versao"; then
        # A base pode trazer uma cópia solta por cima do arquivo do pacote: volta a do pacote
        if [[ $instalada == "$versao" ]] && dpkg -V "$nome" 2>/dev/null | grep -qv ' c '; then
            dpkg --force-confold -i "$f" > /tmp/gurim/refeito.log 2>&1 || { tail -20 /tmp/gurim/refeito.log; exit 1; }
            echo "Refeito (a base o trazia alterado): $nome $instalada"
            continue
        fi
        echo "Já instalado: $nome $instalada"
        continue
    fi
    debs+=("$f")
done
if (( ${#debs[@]} )); then
    # Remonta cada pacote com o dpkg-deb: pacotes gerados à mão sem as entradas
    # de diretório (ex.: /usr/share/aliandeb) falham no dpkg.
    mkdir -p /tmp/gurim/remontados
    for i in "${!debs[@]}"; do
        d=/tmp/gurim/remontar
        rm -rf "$d"
        dpkg-deb -R "${debs[$i]}" "$d"
        # Gurim Store (nome e ícone G): não mexe no pacote; o hook 50 e o gatilho do APT
        # (gurim-store-identidade, por dpkg-divert) cuidam disso, igual no PC instalado
        dpkg-deb --root-owner-group --build "$d" "/tmp/gurim/remontados/$(basename "${debs[$i]}")" > /dev/null
        debs[$i]=/tmp/gurim/remontados/$(basename "${debs[$i]}")
    done
    echo "Apps do Gurim: $(basename -a "${debs[@]}" | tr '\n' ' ')"
    "${APT[@]}" install --no-install-recommends "${debs[@]}" > /tmp/gurim/apps.log 2>&1 \
        || { tail -40 /tmp/gurim/apps.log; exit 1; }
fi
# GurimDeb (aliandeb) saiu na 0.3.3: a Gurim Store instala e converte .deb/.rpm (alien, fakeroot e rpm
# ficam pela lista de pacotes). A ISO anterior o trazia instalado.
if dpkg -s aliandeb >/dev/null 2>&1; then
    "${APT[@]}" purge aliandeb >/dev/null 2>&1 && echo "GurimDeb removido (a loja faz o papel dele)"
fi
# Calculadora: a Gurim Calculadora (pacotes-prontos) substitui a do GNOME, que vinha da base do Mint
# (nada depende dela)
if dpkg -s gnome-calculator >/dev/null 2>&1 && dpkg -s gurim-calculadora >/dev/null 2>&1; then
    "${APT[@]}" purge gnome-calculator >/dev/null 2>&1 && echo "Calculadora do GNOME removida (entra a Gurim Calculadora)"
fi

# Compactador: o Gurim Archive (pacotes-prontos) substitui o Ark e o Unfold (nada depende deles).
# Desfaz antes o desvio antigo do gurim-archive-identidade (Ark renomeado), se houver.
if dpkg -s gurim-archive >/dev/null 2>&1; then
    for f in /usr/share/applications/org.kde.ark.desktop /usr/share/applications/org.x.unfold.desktop; do
        if dpkg-divert --list "$f" | grep -q .; then
            rm -f "$f"
            dpkg-divert --quiet --local --rename --remove "$f"
        fi
    done
    for p in ark unfold; do
        dpkg -s "$p" >/dev/null 2>&1 && "${APT[@]}" purge "$p" >/dev/null 2>&1 && echo "$p removido (entra o Gurim Archive)"
    done
fi

# Flathub ativado de fábrica, com o catálogo já baixado (Gurim Store)
flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak update --system --appstream --noninteractive flathub > /tmp/gurim/flathub.log 2>&1 \
    || echo "aviso: catálogo do Flathub não baixado (a loja baixa depois)"

for p in "${lista[@]}"; do
    dpkg -s "$p" >/dev/null 2>&1 || { echo "ERRO: $p não ficou instalado"; exit 1; }
done
echo "Pacotes instalados."
