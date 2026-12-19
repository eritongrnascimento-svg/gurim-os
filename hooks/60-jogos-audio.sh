# Executado dentro do chroot. Jogos, zram e Gurim Effects.
export DEBIAN_FRONTEND=noninteractive

chmod 755 /usr/bin/gurim-gpu /usr/bin/gurim-jogos /usr/bin/gurim-proton-ntfs \
          /usr/lib/gurim/gurim-nucleos
chmod 644 /usr/lib/gurim/gurim_proton_ntfs.py
systemctl enable gurim-nucleos.service gurim-gpu-primeiro-boot.service gurim-gpu-energia.service > /dev/null 2>&1 \
    || { echo "ERRO: não consegui ativar os serviços do Gurim"; exit 1; }
# zram no lugar de swap em disco (o swapfile do instalador fica com prioridade menor)
systemctl enable systemd-zram-setup@zram0.service > /dev/null 2>&1 || true

# Limpa somente a imagem, inclusive quando a base já veio com os dois Flatpaks.
flatpak config --system --set languages "pt;en" > /dev/null
export FLATPAK_GL_DRIVERS=default
instalados=$(flatpak list --system --app --columns=application)
for app in com.github.wwmm.easyeffects me.timschneeberger.jdsp4linux; do
    if grep -Fxq "$app" <<<"$instalados"; then
        flatpak uninstall --system -y --noninteractive "$app"
    fi
    rm -rf -- "/etc/skel/.var/app/$app"
done
rm -f /etc/xdg/autostart/gurim-audio-efeitos.desktop /usr/libexec/gurim-audio-efeitos
# O próprio Gurim Effects oferece o início automático opcional.
flatpak list --system --runtime --columns=application | grep -E '^org\.freedesktop\.Platform\.(GL|GL32|VAAPI)\.nvidia' \
    | xargs -r flatpak uninstall --system -y --noninteractive > /dev/null 2>&1 || true
# ------------------------------------------------------------ Kvantum só em Flatpak (beta)
# O Kvantum nativo sai: os apps nativos ficam no Breeze (até o estilo próprio do Gurim). Os apps
# Flatpak usam a extensão org.kde.KStyle.Kvantum, uma por versão do runtime KDE instalado, com o
# QT_STYLE_OVERRIDE=kvantum de todos os Flatpak e leitura de ~/.config/Kvantum (onde o gurim-tema
# copia os temas do Gurim; o Flatpak não enxerga /usr/share/Kvantum).
apt-get purge -y -q qt6-style-kvantum qt5-style-kvantum qt-style-kvantum qt-style-kvantum-l10n \
    < /dev/null > /tmp/gurim/kvantum-purge.log 2>&1 || true
dpkg -l qt6-style-kvantum 2>/dev/null | grep -q '^ii' && { echo "ERRO: Kvantum nativo ainda instalado"; exit 1; }
for ramo in $(flatpak list --system --runtime --columns=application,branch | awk '$1 == "org.kde.Platform" {print $2}' | sort -u); do
    if ! flatpak info --system "org.kde.KStyle.Kvantum//$ramo" > /dev/null 2>&1; then
        flatpak install --system -y --noninteractive flathub "org.kde.KStyle.Kvantum//$ramo" \
            > "/tmp/gurim/flatpak-kvantum-$ramo.log" 2>&1 \
            || echo "aviso: sem org.kde.KStyle.Kvantum//$ramo no Flathub"
    fi
done
flatpak override --system --env=QT_STYLE_OVERRIDE=kvantum --filesystem=xdg-config/Kvantum:ro
S=/etc/skel/.config/Kvantum
mkdir -p "$S"
for d in Gurim GurimDark; do
    [[ -d /usr/share/Kvantum/$d ]] || { echo "ERRO: tema Kvantum $d ausente (hook 55)"; exit 1; }
    cp -rT "/usr/share/Kvantum/$d" "$S/$d"
done
printf '[General]\ntheme=GurimDark\n' > "$S/kvantum.kvconfig"

# Dock (Plank): Gurim Jogos no lugar do ProGamer
L=/etc/skel/.config/plank/dock1/launchers
if [[ -d $L ]]; then
    rm -f "$L/progamer.dockitem"
    printf '[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/gurim-jogos.desktop\n' > "$L/gurim-jogos.dockitem"
fi
update-desktop-database -q /usr/share/applications 2>/dev/null || true
echo "Jogos e áudio: gurim-nucleos, gurim-gpu (primeiro boot), zram e Gurim Effects."
