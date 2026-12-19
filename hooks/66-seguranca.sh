# Executado dentro do chroot. Segurança e monitoramento (recursos do FlowSetup no Gurim).
#
#  - Gurim Segurança (verificações, firewall, SMART, temperaturas) e seu auxiliar root.
#  - Firewall ligado por padrão: bloqueia conexões de entrada, libera as de saída.
#    KDE Connect e Steam (transmissão local / Remote Play) continuam funcionando.
#  - O monitor do sistema é o Gurim Monitor; o do Plasma e o antigo do Mint saem pela lista de
#    remoção (hook 10).
chmod 755 /usr/bin/gurim-seguranca /usr/libexec/gurim-seguranca-auxiliar /usr/libexec/gurim-seguranca-boot /usr/libexec/gurim-seguranca-boot-ler
chmod 644 /usr/lib/gurim/gurim_seguranca.py /usr/share/polkit-1/actions/io.github.gurim.seguranca.policy
# a página do Monitor do Plasma ficava aqui; ele saiu na 0.5.4 (o Gurim Monitor faz o papel)
rm -f /usr/share/plasma-systemmonitor/gurim.page /etc/xdg/systemmonitorrc
rmdir /usr/share/plasma-systemmonitor 2>/dev/null || true

if command -v ufw >/dev/null; then
    ufw --force default deny incoming >/dev/null
    ufw --force default allow outgoing >/dev/null
    # As regras são gravadas em /etc/ufw/user*.rules mesmo sem o kernel do chroot
    ufw allow 1714:1764/udp comment 'KDE Connect' >/dev/null 2>&1 || true
    ufw allow 1714:1764/tcp comment 'KDE Connect' >/dev/null 2>&1 || true
    ufw allow 47820/tcp comment 'Gurim Smart' >/dev/null 2>&1 || true
    ufw allow 47821/udp comment 'Gurim Smart' >/dev/null 2>&1 || true
    ufw allow 27031:27036/udp comment 'Steam Remote Play' >/dev/null 2>&1 || true
    ufw allow 27036:27037/tcp comment 'Steam Remote Play' >/dev/null 2>&1 || true
    sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf
    systemctl enable ufw.service >/dev/null 2>&1 || true
    grep -q '^ENABLED=yes' /etc/ufw/ufw.conf || { echo "ERRO: não consegui ligar o firewall"; exit 1; }
    echo "firewall: ligado (entrada bloqueada; KDE Connect, Gurim Smart e Steam liberados)"
fi

# Firewall (Gufw), digital (Fingwit) e idiomas (mintlocale) agora ficam na aba "Proteção e acesso" do
# Gurim Segurança: saem do menu (o programa continua instalado; o atalho original fica desviado).
for f in gufw.desktop fingwit.desktop mintlocale.desktop mintlocale-im.desktop; do
    d=/usr/share/applications/$f
    [[ -f $d ]] || continue
    if ! dpkg-divert --list "$d" | grep -q .; then
        cp -a "$d" "$d.mint-original"
        dpkg-divert --local --quiet --no-rename --add --divert "$d.mint-original" "$d"
    fi
    grep -q '^NoDisplay=true' "$d" || sed -i '/^\[Desktop Entry\]/a NoDisplay=true' "$d"
done

# Restos do monitor do Mint, se o pacote tiver saído sem levar o atalho
rm -f /usr/share/applications/org.x.superlight.desktop
echo "Gurim Segurança pronto (o Gurim Monitor faz o papel do Monitor do Plasma)"
