# Executado dentro do chroot. Instalador do Gurim OS: Calamares com a identidade Gurim.
#
#  - Configuração em sistema-live/etc/calamares (Btrfs @/@home zstd:1, sem swap — zram,
#    pt_BR, GRUB/shim assinados do pool da ISO) e branding em
#    sistema-live/usr/share/calamares/branding/gurim (vidro, cores oficiais).
#  - O ícone "Instalar o Gurim OS" (desktop live e boas-vindas) passa a abrir o Calamares.
#  - Tudo isso sai do sistema instalado (usr/lib/gurim/calamares/finalizar).
#  - O instalador do Mint (hook 32) continua na ISO como reserva.
set -e
VERSAO=$(tr -d '\r\n' < /tmp/gurim/VERSION)
L=/tmp/gurim/sistema-live

apt-get install -y -q --no-install-recommends calamares qml6-module-qtquick-effects \
    btrfs-progs cryptsetup kdialog > /tmp/gurim/calamares.log 2>&1 \
    || { tail -20 /tmp/gurim/calamares.log; echo "ERRO: não consegui instalar o Calamares"; exit 1; }

# Configuração, scripts e lançador
rm -rf /etc/calamares /usr/share/calamares/branding/gurim
# -T: com a pasta já existente (build sobre a ISO anterior) o cp -r criava uma subpasta e o antigo ficava
mkdir -p /usr/share/calamares/branding /usr/lib/gurim
cp -rT "$L/etc/calamares" /etc/calamares
cp -rT "$L/usr/share/calamares/branding/gurim" /usr/share/calamares/branding/gurim
rm -rf /usr/lib/gurim/calamares/calamares
cp -rT "$L/usr/lib/gurim/calamares" /usr/lib/gurim/calamares
install -m755 "$L/usr/bin/gurim-instalar" /usr/bin/gurim-instalar
# Resolução nativa na sessão live (rodado pelas boas-vindas; sai do sistema instalado no finalizar)
install -m755 "$L/usr/lib/gurim/gurim-live-tela" /usr/lib/gurim/gurim-live-tela
chmod 755 /usr/lib/gurim/calamares/*
install -m755 /usr/lib/gurim/calamares/efi /usr/lib/gurim/gurim-ota-efi

# Branding: versão e imagens tiradas do próprio sistema (sem duplicar arquivos no projeto)
B=/usr/share/calamares/branding/gurim
sed -i "s/@VERSAO@/$VERSAO/g" "$B/branding.desc"
cp /usr/share/icons/hicolor/256x256/apps/gurim-logo.png "$B/logo.png"
cp /usr/share/icons/hicolor/64x64/apps/gurim-logo.png "$B/icon.png"
cp /usr/share/gurim/logos/greeter-logo.png "$B/boas-vindas.png"
if [[ -f /usr/share/backgrounds/gurim/gaturamo.png ]]; then
    cp /usr/share/backgrounds/gurim/gaturamo.png "$B/fundo.png"
else
    cp "$(ls /usr/share/backgrounds/gurim/* | head -1)" "$B/fundo.png"
fi
for f in branding.desc show.qml stylesheet.qss calamares-sidebar.qml gurim-desktop.qml logo.png icon.png boas-vindas.png fundo.png; do
    [[ -s $B/$f ]] || { echo "ERRO: branding sem $f"; exit 1; }
done

# "Instalar o Gurim OS" no menu e na área de trabalho da live: quem fecha o botão animado precisa achar o instalador.
# O add-installer-launcher do Mint não serve: copia um .desktop do live-installer, que saiu, e sempre para ~/Desktop.
# No sistema instalado o "finalizar" tira os três arquivos.
cat > /usr/share/applications/gurim-instalar.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Install Gurim OS
Name[pt_BR]=Instalar o Gurim OS
Comment=Install Gurim OS on this computer
Comment[pt_BR]=Instala o Gurim OS neste computador
Exec=gurim-instalar
TryExec=gurim-instalar
Icon=gurim-logo
Terminal=false
Categories=System;
Keywords=instalar;instalador;install;gurim;
EOF
cat > /usr/lib/gurim/gurim-live-atalho <<'EOF'
#!/bin/sh
# Sessão ao vivo: põe o atalho do instalador na área de trabalho, na pasta que o idioma da sessão usa.
grep -qw boot=casper /proc/cmdline || exit 0
xdg-user-dirs-update 2>/dev/null
d=$(xdg-user-dir DESKTOP 2>/dev/null)
[ -n "$d" ] && [ "$d" != "$HOME" ] || d=$HOME/Desktop
mkdir -p "$d" && install -m755 /usr/share/applications/gurim-instalar.desktop "$d/gurim-instalar.desktop"
EOF
cat > /etc/xdg/autostart/gurim-live-atalho.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Atalho do instalador (live)
Exec=/usr/lib/gurim/gurim-live-atalho
NoDisplay=true
X-KDE-autostart-phase=1
EOF
chmod 644 /usr/share/applications/gurim-instalar.desktop /etc/xdg/autostart/gurim-live-atalho.desktop
chmod 755 /usr/lib/gurim/gurim-live-atalho
# Aviso ao desligar a live (o casper só tem o texto em inglês)
C=/usr/sbin/casper-stop
sed -i -e 's|^\( *MSG=\).*|\1"Retire o pendrive ou o DVD e aperte Enter."|' \
       -e 's|^\( *MSG_FALLBACK=\).*|\1"Retire o pendrive ou o DVD e reinicie."|' "$C"
grep -q 'MSG="Retire o pendrive' "$C" && sh -n "$C" || { echo "ERRO: não traduzi o aviso ao desligar a live"; exit 1; }
# O Calamares não aparece sozinho no menu (só pelo atalho do Gurim)
for d in /usr/share/applications/calamares.desktop; do
    [[ -f $d ]] && { grep -q '^NoDisplay=' "$d" || echo 'NoDisplay=true' >> "$d"; }
done

# Escolha da área de trabalho: as duas sessões precisam estar na imagem (o Gurim Desktop vem de pacotes-prontos, hook 20)
for s in gurim-desktop plasma; do
    [[ -f /usr/share/wayland-sessions/$s.desktop ]] || { echo "ERRO: falta a sessão $s; o instalador oferece as duas"; exit 1; }
done
[[ -x /usr/bin/gurim-login ]] || { echo "ERRO: falta o gurim-login"; exit 1; }
[[ -x /usr/lib/gurim/calamares/desktop ]] || { echo "ERRO: falta o roteiro da escolha"; exit 1; }
[[ -e /usr/bin/gurim-desktop-manager ]] || echo "AVISO: o instalador cita o Desktop Manager e ele não está na imagem"

# A live abre no Gurim Desktop: o 15autologin do casper escreve sempre "plasma.desktop" no /etc/sddm.conf
S=/usr/share/initramfs-tools/scripts/casper-bottom/48gurim_sessao
cat > "$S" <<'EOF'
#!/bin/sh
PREREQ=""
prereqs() { echo "$PREREQ"; }
case $1 in prereqs) prereqs; exit 0 ;; esac
[ ! -f /root/usr/share/wayland-sessions/gurim-desktop.desktop ] || [ ! -f /root/etc/sddm.conf ] \
    || sed -i 's/^Session=.*/Session=gurim-desktop.desktop/' /root/etc/sddm.conf
# Sem bloqueio, sem apagar a tela e sem suspender: a conta da live não tem senha conhecida e a suspensão
# pararia a instalação no meio. Fica só na pasta pessoal da live; o sistema instalado não recebe nada disto.
c=/root/home/gurim/.config
if [ -d /root/home/gurim ]; then
    mkdir -p "$c"
    printf '[Daemon]\nAutolock=false\nLockOnResume=false\n' > "$c/kscreenlockerrc"
    for p in AC Battery LowBattery; do
        printf '[%s][Display]\nTurnOffDisplayWhenIdle=false\n\n[%s][SuspendAndShutdown]\nAutoSuspendAction=0\n\n' $p $p
    done > "$c/powerdevilrc"
    chroot /root chown gurim:gurim /home/gurim/.config /home/gurim/.config/kscreenlockerrc /home/gurim/.config/powerdevilrc
fi
exit 0
EOF
chmod 755 "$S"

# Confere a sequência: todo módulo de exec precisa existir nesta versão do Calamares
M=/usr/lib/x86_64-linux-gnu/calamares/modules
for mod in $(sed -n '/^- exec:/,/^- show:/p' /etc/calamares/settings.conf | sed -n 's/^  - \([a-z]*\).*/\1/p'); do
    [[ -d $M/$mod ]] || { echo "ERRO: módulo $mod do Calamares não existe"; exit 1; }
done
echo "Instalador Calamares (Gurim $VERSAO) pronto"
