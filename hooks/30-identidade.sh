# Executado dentro do chroot. Troca toda a identidade visível do Mint pela do Gurim OS.
#
# Arquivos de pacotes do Mint que substituímos são "desviados" com dpkg-divert:
# o original vai para <arquivo>.mint-original e as atualizações do Mint passam a
# gravar lá, sem desfazer a marca do Gurim.
VERSAO=$(tr -d '\r\n' < /tmp/gurim/VERSION)
# Nome da build (beta/NOME, opcional): "Gurim OS Beta One Recovery"; o número continua em VERSION_ID
NOME_BUILD=$(tr -d '\r\n' < /tmp/gurim/NOME 2>/dev/null || true)
TITULO="Gurim OS ${NOME_BUILD:-$VERSAO}"
NOME_CURTO=${NOME_BUILD/"$VERSAO "/}   # sem o número, que já vem antes em VERSION
URL="https://github.com/eritongrnascimento-svg"

desviar() {   # desviar <arquivo>: guarda o original em .mint-original e assume o caminho
    local f=$1
    dpkg-divert --list "$f" | grep -q . && return 0
    [[ -e $f || -L $f ]] || return 0
    # cópia + --no-rename: o arquivo nunca some (vários são de pacotes Essential)
    cp -a "$f" "$f.mint-original"
    dpkg-divert --local --quiet --no-rename --add --divert "$f.mint-original" "$f"
}

# ------------------------------------------------------------ arquivos do Gurim
# Sem preservar modo/dono: a origem vem do NTFS (777, uid 1000) e não pode
# contaminar /usr. Arquivos novos ficam 644/root, diretórios existentes intactos.
rm -f /usr/share/glib-2.0/schemas/99_gurim.gschema.override   # nome antigo (perdia para o mint-artwork)
# --remove-destination: se a ISO base tem um link no lugar (ex.: sons do tema e o VirtualBox), o arquivo do
# Gurim troca o link; sem isso o cp escrevia através dele e estragava o arquivo de destino (0.5.2: o VirtualBox
# virou um lixo de 28 bytes e 16 sons do tema ficaram trocados).
# Desktop do Plasma: os atalhos ficam fora do que a Ilha ocupa (margens gurimMargem*, que ela informa).
# O desvio vem antes da cópia: o .mint-original tem de ser o arquivo do Plasma, não o do Gurim.
for f in /usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents/ui/main.qml \
         /usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents/config/main.xml; do
    desviar "$f"
done
# Arquivo que já veio em um pacote do Gurim (hook 20) não é trocado pela cópia de sistema/, que pode ser mais velha.
# Exceção: o Gurim Jogos, com o Perfil Gaming, ainda vai solto na imagem.
mkdir -p /tmp/gurim/de-pacote
dpkg-query -W -f='${db:Status-Status} ${Package}\n' | awk '$1=="installed" && $2 ~ /^(gurim-|ilha$|nexus-boot$)/ {print $2}' \
    | xargs -r dpkg-query -L | sort -u | while IFS= read -r f; do
    [[ $f != /usr/bin/gurim-jogos && -f /tmp/gurim/sistema$f && ! -L /tmp/gurim/sistema$f ]] || continue
    install -D "/tmp/gurim/sistema$f" "/tmp/gurim/de-pacote$f"; rm -f "/tmp/gurim/sistema$f"
done
echo "Arquivos que ficam com a versão do pacote: $(find /tmp/gurim/de-pacote -type f | wc -l)"
cp -r --no-preserve=all --remove-destination /tmp/gurim/sistema/. /
# A cópia tira o +x de tudo: devolve aos programas do Gurim (arquivos com "#!"). Sem isto a 0.5.4 de 18/12
# saiu sem a janela de senha (gurim-polkit-agente em 0644). Módulos .py e o gatilho do Kirigami não são programas.
while IFS= read -r -d '' f; do
    case $f in *.py|*/instalar-kirigami-corrigido) continue ;; esac
    if [[ $(head -c2 "$f" | tr -d '\0') == '#!' ]]; then chmod 755 "$f"; fi
done < <(find /usr/lib/gurim /usr/bin /usr/sbin /usr/libexec -maxdepth 1 -type f \( -path '/usr/lib/gurim/*' -o -name 'gurim*' \) -print0)
chmod 755 /usr/bin/gurim-sobre
# contagem anônima de instalação (1ª inicialização do sistema instalado; ver gurimos.cloud/privacidade)
chmod 755 /usr/lib/gurim/gurim-contar-instalacao
rm -f /var/lib/gurim/instalacao-id /var/lib/gurim/instalacao-contada   # nunca leva um ID dentro da ISO
systemctl enable gurim-contar-instalacao.service > /dev/null 2>&1 \
    || { echo "ERRO: não consegui ativar gurim-contar-instalacao"; exit 1; }
find /usr/share/plymouth/themes/gurim /usr/share/plymouth/themes/gurim-text \
     /usr/share/gurim /usr/share/backgrounds/gurim -type f -exec chmod 644 {} +

# ------------------------------------------------------------ identidade do sistema
desviar /usr/lib/os-release
cat > /usr/lib/os-release <<EOF
NAME="Gurim OS"
VERSION="$VERSAO (${NOME_CURTO:-Gaturamo})"
ID=gurim
ID_LIKE="linuxmint ubuntu debian"
PRETTY_NAME="$TITULO"
VERSION_ID="${VERSAO%%-*}"
HOME_URL="$URL"
SUPPORT_URL="$URL"
BUG_REPORT_URL="$URL"
PRIVACY_POLICY_URL="$URL"
VERSION_CODENAME=adrien
UBUNTU_CODENAME=resolute
LOGO=gurim-logo
EOF
ln -sf ../usr/lib/os-release /etc/os-release

# lsb-release: DISTRIB_ID/RELEASE/CODENAME ficam como o Mint espera, porque as
# ferramentas de atualização e de repositórios dependem deles. Só o texto visível muda.
desviar /etc/lsb-release
cat > /etc/lsb-release <<EOF
DISTRIB_ID=LinuxMint
DISTRIB_RELEASE=27
DISTRIB_CODENAME=adrien
DISTRIB_DESCRIPTION="$TITULO"
EOF

# O Timeshift saiu do Gurim OS (config/pacotes-remover.txt, 12/12/2026): os pontos de restauração
# ficam com o Gurim Recovery. Limpa o que as versões antigas deixaram (desvios, invólucro, lsb-release).
mkdir -p /usr/share/gurim
for b in timeshift timeshift-gtk; do
    if dpkg-divert --list "/usr/bin/$b" | grep -q .; then
        [[ -L /usr/bin/$b ]] && rm -f "/usr/bin/$b"
        dpkg-divert --local --quiet --rename --remove "/usr/bin/$b" || true
    fi
done
rm -f /usr/lib/gurim/timeshift-gurim /usr/share/gurim/timeshift-lsb-release
chmod 755 /usr/lib/gurim/gurim-otimizador
# Otimizador de memória (Gurim Monitor): serviço de usuário ligado para todos
systemctl --global enable gurim-otimizador.service >/dev/null 2>&1 \
    || { mkdir -p /usr/lib/systemd/user/graphical-session.target.wants && ln -sf ../gurim-otimizador.service /usr/lib/systemd/user/graphical-session.target.wants/gurim-otimizador.service; }
# Gurim Smart (troca de arquivos com o app do celular): serviço de usuário ligado para todos
chmod 755 /usr/bin/gurim-smart /usr/bin/gurim-smart-ia
systemctl --global enable gurim-smart.service >/dev/null 2>&1 \
    || { mkdir -p /usr/lib/systemd/user/graphical-session.target.wants && ln -sf ../gurim-smart.service /usr/lib/systemd/user/graphical-session.target.wants/gurim-smart.service; }
# Avisos do Gurim Update: timer de usuário leve (a cada 6 h) no lugar do antigo autostart do login
chmod 755 /usr/libexec/gurim-update-avisar /usr/libexec/gurim-update-inicializacao
# limpeza automática de kernels: o timer só é ligado pelo Gurim Update (Kernels), se você quiser
rm -f /etc/xdg/autostart/gurim-update.desktop
# Vigia que descarregava o desfoque na captura de tela: saiu (o KWin do Gurim corrige a piscada na origem)
rm -f /etc/xdg/autostart/gurim-vidro-captura.desktop /usr/lib/gurim/gurim-vidro-captura
systemctl --global enable gurim-update-avisar.timer >/dev/null 2>&1 \
    || { mkdir -p /usr/lib/systemd/user/timers.target.wants && ln -sf ../gurim-update-avisar.timer /usr/lib/systemd/user/timers.target.wants/gurim-update-avisar.timer; }
# Novidades do repositório (o Gurim voando com o balão; desliga no sino do Gurim Update).
chmod 755 /usr/libexec/gurim-update-novidades
systemctl --global enable gurim-update-novidades.timer >/dev/null 2>&1 \
    || { mkdir -p /usr/lib/systemd/user/timers.target.wants && ln -sf ../gurim-update-novidades.timer /usr/lib/systemd/user/timers.target.wants/gurim-update-novidades.timer; }
chmod 755 /etc/grub.d/00_gurim-tpm   # sem medições do GRUB no TPM (aviso "EFI stub" no boot)

desviar /etc/issue;     printf 'Gurim OS %s \\n \\l\n\n' "$VERSAO" > /etc/issue
desviar /etc/issue.net; printf 'Gurim OS %s\n' "$VERSAO" > /etc/issue.net

# /etc/linuxmint/info: lido pelo instalador, pelo título do GRUB e pelo mintupdate
desviar /etc/linuxmint/info
cat > /etc/linuxmint/info <<EOF
RELEASE=27
CODENAME=adrien
EDITION="KDE Plasma"
DESCRIPTION="Gurim OS $VERSAO"
DESKTOP=KDE
TOOLKIT=QT
NEW_FEATURES_URL=$URL
RELEASE_NOTES_URL=$URL
USER_GUIDE_URL=$URL
GRUB_TITLE=Gurim OS
EOF

# ------------------------------------------------------------ idioma e teclado
# Sessão live em português do Brasil com teclado ABNT2 (o instalador pergunta
# de novo e grava a escolha no sistema instalado).
sed -i 's/^# *\(pt_BR.UTF-8 UTF-8\)/\1/' /etc/locale.gen
grep -q '^pt_BR.UTF-8 UTF-8' /etc/locale.gen || echo 'pt_BR.UTF-8 UTF-8' >> /etc/locale.gen
locale-gen > /dev/null
printf 'LANG=pt_BR.UTF-8\nLANGUAGE=pt_BR:pt:en\n' > /etc/default/locale
cat > /etc/default/keyboard <<'EOF'
XKBMODEL="abnt2"
XKBLAYOUT="br"
XKBVARIANT=""
XKBOPTIONS=""
BACKSPACE="guess"
EOF

# ------------------------------------------------------------ animação de boot
update-alternatives --quiet --install /usr/share/plymouth/themes/default.plymouth \
    default.plymouth /usr/share/plymouth/themes/gurim/gurim.plymouth 300
update-alternatives --quiet --set default.plymouth /usr/share/plymouth/themes/gurim/gurim.plymouth
update-alternatives --quiet --install /usr/share/plymouth/themes/text.plymouth \
    text.plymouth /usr/share/plymouth/themes/gurim-text/gurim-text.plymouth 300
update-alternatives --quiet --set text.plymouth /usr/share/plymouth/themes/gurim-text/gurim-text.plymouth

# ------------------------------------------------------------ ícones e logos
# Os ícones linuxmint-logo-* aparecem no menu, nas atualizações e em diálogos:
# todos passam a apontar para o gaturamo.
for f in /usr/share/icons/hicolor/scalable/apps/linuxmint-logo*.svg; do
    [[ -e $f || -L $f ]] || continue
    [[ $f == *.mint-original ]] && continue
    desviar "$f"
    if [[ $f == *symbolic* ]]; then
        ln -sf gurim-logo-symbolic.svg "$f"
    else
        ln -sf gurim-logo.svg "$f"
    fi
done
# distributor-logo / start-here: aplicado pelo próprio mintsystem (regra 99-gurim)
python3 /usr/lib/linuxmint/mintsystem/mint-adjust.py >/dev/null 2>&1 || true
gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true

# ------------------------------------------------------------ wallpapers e padrões
# Papéis de parede do Gurim como pacotes do Plasma (aparecem em Configurar papel de parede)
# Quem tem versão clara (<nome>-claro.jpg) vira papel de parede dinâmico: o Plasma usa images/
# no tema claro e images_dark/ no escuro (opção "com base no estilo do Plasma", a padrão).
# <nome>-retrato.jpg entra no mesmo pacote (o Plasma escolhe pela proporção da tela: monitor em pé).
# Nome na lista: nomes.txt (sem ele, o nome do arquivo). Gurim-Dinamico vem pronto de sistema/.
# Peça da luz noturna do Gurim Desktop: funciona por baixo, sem ícone no menu
for D in /usr/share/applications/gammastep.desktop /usr/share/applications/gammastep-indicator.desktop; do
    [[ ! -f $D ]] || grep -q '^NoDisplay=true' "$D" || sed -i '/^\[Desktop Entry\]/a NoDisplay=true' "$D"
done
# O Plank saiu na 0.5.7: a base 0.5.6 ainda traz os arquivos que o Gurim punha em volta dele
if ! dpkg-query -W -f='${db:Status-Abbrev}' plank 2>/dev/null | grep -q '^ii'; then
    orig=$(dpkg-divert --truename /usr/share/applications/plank.desktop)
    [[ $orig == /usr/share/applications/plank.desktop ]] || dpkg-divert --local --no-rename --remove /usr/share/applications/plank.desktop
    rm -f /usr/share/applications/plank.desktop "$orig" /usr/bin/gurim-dock /etc/xdg/autostart/gurim-dock.desktop \
          /etc/xdg/plasma-workspace/env/gurim-plank.sh /etc/dconf/db/gurim.d/10-plank
    rm -rf /usr/share/plank /etc/skel/.config/plank
    dconf update
fi
rm -rf /usr/share/wallpapers/Gurim-Logo /usr/share/plasma/wallpapers/org.gurim.dinamico   # saíram na 0.5.4
# a build parte da ISO anterior: o que saiu do acervo não pode sobrar dela
rm -f /usr/share/backgrounds/gurim/gurim-logo.jpg /usr/share/backgrounds/gurim/gurim-logo-claro.jpg \
      /usr/share/wallpapers/Gurim-Dinamico/contents/images/0[123]-gurim-*.jpg
NOMES=/usr/share/backgrounds/gurim/nomes.txt
for img in /usr/share/backgrounds/gurim/*.jpg /usr/share/backgrounds/gurim/gaturamo.png /usr/share/backgrounds/gurim/gurim-apresentacao.png; do
    [[ -f $img && $img != *-claro.* && $img != *-retrato.* ]] || continue
    base=$(basename "${img%.*}")
    chave=${base#gurim-}
    id=$(sed 's/-\(.\)/\u\1/g; s/.*/\u&/' <<<"$chave")       # noite-do-gurim → NoiteDoGurim
    nome=$(sed -n "s/^$chave=//p" "$NOMES" 2>/dev/null | head -1)
    [[ -n $nome ]] || nome=${chave^}
    d=/usr/share/wallpapers/Gurim-$id
    rm -rf "$d"; mkdir -p "$d/contents/images"
    tam=$(magick identify -format '%wx%h' "$img" 2>/dev/null || echo 3840x2160)
    claro=/usr/share/backgrounds/gurim/$base-claro.jpg
    if [[ -f $claro ]]; then
        mkdir -p "$d/contents/images_dark"
        ln -s "$claro" "$d/contents/images/$(magick identify -format '%wx%h' "$claro" 2>/dev/null || echo 3840x2160).jpg"
        ln -s "$img" "$d/contents/images_dark/$tam.${img##*.}"
    else
        ln -s "$img" "$d/contents/images/$tam.${img##*.}"
    fi
    retrato=/usr/share/backgrounds/gurim/$base-retrato.jpg
    [[ -f $retrato ]] && ln -s "$retrato" "$d/contents/images/$(magick identify -format '%wx%h' "$retrato" 2>/dev/null || echo 1080x1920).jpg"
    printf '{\n  "KPlugin": {\n    "Id": "Gurim-%s",\n    "Name": "Gurim — %s",\n    "License": "CC-BY-SA-4.0",\n    "Authors": [{"Name": "Gurim OS"}]\n  }\n}\n' \
        "$id" "$nome" > "$d/metadata.json"
done
glib-compile-schemas /usr/share/glib-2.0/schemas

# Firefox: remove a página inicial e os favoritos do Mint
for f in $(grep -rlI 'linuxmint' /usr/lib/firefox/distribution /usr/lib/firefox/defaults/pref 2>/dev/null || true); do
    [[ $f == *.mint-original ]] || desviar "$f"
done

# ------------------------------------------------------------ sessão live e instalador
# (live-installer e mint-live-session são removidos após a instalação: edição direta)
L=/usr/share/live-installer
if [[ -d $L ]]; then
    cp /tmp/gurim/sistema-live$L/welcome.svg "$L/welcome.svg"
    cp /usr/share/icons/hicolor/scalable/apps/gurim-logo.svg "$L/logo.svg"
    rm -rf "$L/slideshow"; mkdir -p "$L/slideshow"
    cp /tmp/gurim/sistema-live$L/slideshow/index.html "$L/slideshow/index.html"
    cp /usr/share/icons/hicolor/scalable/apps/gurim-logo.svg /usr/share/icons/hicolor/scalable/apps/live-installer.svg
    # Depois de instalar, o instalador confere se o GRUB tem uma entrada "Linux Mint"
    sed -i 's/"Linux Mint" in line or "LMDE" in line/"Linux Mint" in line or "LMDE" in line or "Gurim" in line/' \
        /usr/lib/live-installer/installer.py
    grep -q '"Gurim" in line' /usr/lib/live-installer/installer.py \
        || { echo "ERRO: não consegui ajustar a verificação do GRUB no instalador"; exit 1; }
    # Login automático escolhido no instalador: o Gurim usa o SDDM, não o LightDM
    python3 - /usr/lib/live-installer/installer.py <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
velho = '''self.do_run_in_chroot(r"sed -i -r 's/^#?(autologin-user)\\s*=.*/\\1={user}/' /etc/lightdm/lightdm.conf".format(user=self.setup.username))'''
novo = '''self.do_run_in_chroot(r"mkdir -p /etc/sddm.conf.d && printf '[Autologin]\\nUser={user}\\nSession=plasma\\n' > /etc/sddm.conf.d/20-autologin.conf".format(user=self.setup.username))'''
oculto = '''self.do_run_in_chroot(r"sed -i -r 's/^#?(greeter-hide-users)\\s*=.*/\\1=false/' /etc/lightdm/lightdm.conf")'''
if velho in s:
    s = s.replace(velho, novo)
s = s.replace(oculto, "pass  # Gurim OS: o SDDM já mostra a lista de usuários")
open(p, "w", encoding="utf-8").write(s)
if "20-autologin.conf" not in s:
    sys.exit("ERRO: não consegui ajustar o login automático do instalador para o SDDM")
PY
fi

D=/usr/share/applications/debian-installer-launcher.desktop
if [[ -f $D ]]; then
    sed -i -e '/^Name\[/d' -e '/^Comment/d' -e '/^GenericName/d' \
        -e 's/^Name=.*/Name=Instalar o Gurim OS/' -e 's/^Icon=.*/Icon=gurim-logo/' "$D"
    sed -i '/^Name=/a Name[pt_BR]=Instalar o Gurim OS\nName[en]=Install Gurim OS\nComment=Instala o Gurim OS neste computador' "$D"
fi
# Usuário da sessão live passa a ser "gurim" (ver username= nos menus de boot)
sed -i 's|/home/mint/|/home/gurim/|g' /usr/bin/add-installer-launcher

# Fontes de software ficam no Gurim Update (aba Fontes): o mintsources sai da ISO (pacotes-remover.txt);
# se ainda existir (sistema antigo), só sai do menu. Desviado, para a atualização não trazer o atalho de volta.
# Utilitários que ficam instalados mas não são apps do dia a dia: xterm/uxterm (o xorg depende), vim e o "display" do ImageMagick (o gurim-converter usa o magick).
# Preferências do IBus: viraram a página Digitação do Gurim Segurança (o ibus continua instalado).
# O mintdrivers sai da ISO (config/pacotes-remover.txt): a aba Drivers faz o papel dele.
for D in /usr/share/applications/{mintsources,debian-xterm,debian-uxterm,vim,display-im7.q16,org.freedesktop.IBus.Setup}.desktop; do
    [[ -f $D ]] || continue
    desviar "$D"
    grep -q '^NoDisplay=true' "$D" || sed -i '/^\[Desktop Entry\]/a NoDisplay=true' "$D"
done

# "Download Photos with Gwenview" ao conectar câmera/celular/pendrive: quem importa é o Gurim Fotos (ações
# gurim-fotos-importar-* no pacote dele). Desvio com --rename: o arquivo do gwenview some de vez.
for S in /usr/share/solid/actions/gwenview_importer{,_camera}.desktop; do
    [[ -f $S ]] || continue
    dpkg-divert --list "$S" | grep -q . || dpkg-divert --local --quiet --rename --add --divert "$S.mint-original" "$S"
done

# Atalho órfão do Mint ("Install Multimedia Codecs" → apt://mint-meta-codecs traria o VLC de volta)
rm -f /usr/share/applications/mint-meta-codecs.desktop

# Pacotes que o Gurim retira de propósito: a atualização por ISO (gurim-atualizar-sistema) não os
# reinstala como "pacotes seus" (antes o Ark, o mintdrivers ou o GurimDeb podiam voltar)
{ sed 's/#.*//; s/[[:space:]]//g; /^$/d' /tmp/gurim/config/pacotes-remover.txt
  printf '%s\n' aliandeb gnome-calculator ark unfold lume-store timeshift; } | sort -u > /usr/share/gurim/pacotes-retirados

# O Informações do sistema do Gurim (gurim-sobre) ocupa o lugar do Centro de informações, que sai em
# config/pacotes-remover.txt. Se algum pacote o trouxer de volta, ele não aparece no menu.
D=/usr/share/applications/org.kde.kinfocenter.desktop
if [[ -f $D ]]; then
    desviar "$D"
    sed -i '/^NoDisplay=/d; 0,/^\[Desktop Entry\]/s//[Desktop Entry]\nNoDisplay=true/' "$D"
fi

# Boas-vindas do Mint fora; o Gurim Welcome entra na fase 7
rm -f /etc/xdg/autostart/mintwelcome.desktop

# ------------------------------------------------------------ initramfs (traz a animação nova)
update-initramfs -u -k all > /tmp/gurim/initramfs.log 2>&1 \
    || { tail -20 /tmp/gurim/initramfs.log; exit 1; }

echo "Identidade Gurim OS $VERSAO aplicada."
