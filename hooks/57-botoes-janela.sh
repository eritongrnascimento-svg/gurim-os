# Executado dentro do chroot. Botões de fechar/minimizar/maximizar visíveis em todos os
# apps GTK que desenham a própria barra (CSD): apps do Gurim, GNOME, Mint, Flatpak...
#  - O window-decorations-gtk-module (kde-config-gtk-style) desenha os botões copiando a
#    decoração do KWin; com o tema Aurorae do Gurim sai vazio e os botões somem.
#    Ele é desviado (dpkg-divert, sobrevive a atualizações) e trocado por um módulo vazio.
#  - Os botões vêm do CSS do Gurim (cores da decoração: vermelho, amarelo, verde), copiado
#    para ~/.config/gtk-{3,4}.0 no login (autostart) e já no /etc/skel.
MOD=/usr/lib/x86_64-linux-gnu/gtk-3.0/modules/libwindow-decorations-gtk-module.so
if [[ -e $MOD || -e $MOD.kde ]]; then
    if ! dpkg-divert --list "$MOD" | grep -q "$MOD.kde"; then
        dpkg-divert --quiet --local --rename --divert "$MOD.kde" --add "$MOD"
    fi
    gcc -shared -fPIC -O2 -o "$MOD" /usr/lib/gurim/modulo-gtk/vazio.c \
        || { echo "ERRO: módulo GTK vazio não compilou"; exit 1; }
    strip "$MOD" 2>/dev/null || true
fi
chmod 755 /usr/lib/gurim/gurim-botoes-gtk
/usr/lib/gurim/gurim-botoes-gtk /etc/skel/.config
[[ -f /etc/skel/.config/gtk-3.0/gurim-botoes/botoes/close.svg ]] || { echo "ERRO: botões GTK fora do /etc/skel"; exit 1; }
# Apps abertos como administrador (pkexec: GParted, gufw, Timeshift, ferramentas do Mint) leem o
# /root e os padrões em /etc/gtk-*: os mesmos botões, tema Breeze e ordem padrão do Gurim (esquerda)
/usr/lib/gurim/gurim-botoes-gtk /root/.config
for v in 3.0 4.0; do
    f=/etc/gtk-$v/settings.ini
    mkdir -p "/etc/gtk-$v"
    grep -q '^\[Settings\]' "$f" 2>/dev/null || printf '[Settings]\n' >> "$f"
    sed -i '/^gtk-decoration-layout *=/d; /^gtk-theme-name *=/d; /^gtk-sound-theme-name *=/d' "$f"
    sed -i '/^\[Settings\]/a gtk-decoration-layout=close,minimize,maximize:\ngtk-theme-name=Breeze\ngtk-sound-theme-name=gurim' "$f"
done
dconf update   # /etc/dconf/db/gurim.d/20-janelas: a ordem dos botões no Wayland vem do dconf
echo "Botões das janelas GTK: módulo do KDE desviado ($(dpkg-divert --list "$MOD" | wc -l) desvio), CSS do Gurim no skel"

# VirtualBox pelo XWayland (no Wayland a janela trava e prende teclado/mouse): wrappers em
# /usr/local/bin, que vem antes de /usr/bin no PATH; valem também se for instalado depois
chmod 755 /usr/local/bin/VirtualBox
[[ -L /usr/local/bin/virtualbox && -L /usr/local/bin/VirtualBoxVM ]] || { echo "ERRO: atalhos do VirtualBox ausentes"; exit 1; }
echo "VirtualBox: abre pelo XWayland (QT_QPA_PLATFORM=xcb)"
