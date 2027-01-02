# Executado dentro do chroot. Temas Gurim Escuro e Gurim Claro para o KDE Plasma
# (vidro: Plasma style translúcido, Kvantum translúcido, Better Blur DX no KWin),
# temas do Plank e tela de login (SDDM). A troca dia/noite é a automática do Plasma.
T=/tmp/gurim/terceiros
LOGO=/usr/share/icons/hicolor/scalable/apps/gurim-logo.svg
# fundo das prévias e da tela de login antiga
FUNDO=/usr/share/plymouth/themes/gurim/background.png
[[ -f $FUNDO ]] || FUNDO=/usr/share/backgrounds/gurim/gurim-vidro.jpg
[[ -f $FUNDO ]] || FUNDO=/usr/share/backgrounds/gurim/gaturamo.png

for b in Space-transparency kvantum/Spectrum-Dark-Kvantum; do
    [[ -d /tmp/gurim/temas/base/$b ]] || { echo "ERRO: tema base ausente em temas/base: $b"; exit 1; }
done
[[ -d $T/MacTahoe-kde ]] || { echo "ERRO: MacTahoe-kde ausente em terceiros/"; exit 1; }

# ------------------------------------------------------------ Kvantum e Plank (gerador da 0.1)
G=/tmp/gurim/glass
rm -rf "$G" /usr/share/Kvantum/Gurim* /usr/share/plank/themes/Gurim-Glass-* /usr/share/themes/Gurim-*
mkdir -p "$G/themes" "$G/kvantum"
cp -r /usr/share/Kvantum/KvMojaveLight "$G/kvantum/" 2>/dev/null \
    || { echo "ERRO: KvMojaveLight (qt-style-kvantum-themes) ausente"; exit 1; }
python3 /tmp/gurim/tools/gerar-tema-glass.py /tmp/gurim/temas/base "$G/themes" "$G/kvantum" "$G/raiz" \
    > /tmp/gurim/tema-glass.log 2>&1 || { tail -20 /tmp/gurim/tema-glass.log; exit 1; }

# ------------------------------------------------------------ fork do MacTahoe-kde
M=/tmp/gurim/mactahoe
rm -rf "$M"; mkdir -p "$M"
( cd "$T/MacTahoe-kde" && ./install.sh -d "$M" ) > /tmp/gurim/mactahoe.log 2>&1 \
    || { tail -20 /tmp/gurim/mactahoe.log; exit 1; }
# o instalador do MacTahoe grava modelos de layout em /usr direto: não queremos
rm -rf /usr/share/plasma/layout-templates/org.github.desktop.MacOS*
rm -rf /usr/share/aurorae/themes/Gurim-* /usr/share/plasma/desktoptheme/gurim-* \
       /usr/share/plasma/look-and-feel/org.gurim.* /usr/share/color-schemes/Gurim*.colors /usr/share/sddm/themes/gurim
python3 /tmp/gurim/tools/gerar-tema-plasma.py "$M/share" "$G/raiz/usr/share/Kvantum" / "$LOGO" "$FUNDO" \
    > /tmp/gurim/tema-plasma.log 2>&1 || { tail -30 /tmp/gurim/tema-plasma.log; exit 1; }
tail -1 /tmp/gurim/tema-plasma.log
# Temas globais ligados ao layout do Gurim: os de aparência voltam ao layout do Gurim quando aplicados
# com "Layout da área de trabalho"; os layouts (Gurim Mac/Plank/11) entram como temas globais
python3 /tmp/gurim/tools/gerar-temas-layout.py / || { echo "ERRO: temas globais de layout"; exit 1; }
# Abertura do Plasma com o voo do Gurim, o mesmo de ligar, entrar e desligar. As imagens são as do gurim-login.
VOO=/usr/share/sddm/themes/gurim-login/animacao
PAPEL=/usr/share/wallpapers/Gurim-LencoisMaranhenses/contents/images/3840x2160.png
for f in "$VOO/ave.png" "$VOO/halo.png" "$PAPEL"; do [[ -f $f ]] || { echo "ERRO: abertura do Plasma sem $f"; exit 1; }; done
for d in /usr/share/plasma/look-and-feel/org.gurim.*/contents/splash; do
    rm -rf "$d"; install -d -m 755 "$d/images"
    install -m 644 /tmp/gurim/tools/abertura-plasma/Splash.qml "$d/Splash.qml"
    install -m 644 "$VOO/ave.png" "$VOO/halo.png" "$d/images/"
    # a miniatura nas Configurações mostra a mesma abertura (ave.png: 16 poses de 320 px lado a lado)
    magick -size 600x338 'xc:#060C1C' \( "$VOO/halo.png" -resize 300x300 \) -gravity center -composite \
        \( "$VOO/ave.png" -gravity NorthWest -crop 320x320+0+0 +repage -resize 162x162 \) -gravity center -composite "${d%/splash}/previews/splash.png"
done
# Login (SDDM) com o mesmo fundo do boot (Plymouth), da tela de abertura e da tela de bloqueio: o Release
APRESENTACAO=/usr/share/backgrounds/gurim/gurim-release.jpg
[[ -f $APRESENTACAO ]] || APRESENTACAO=/usr/share/backgrounds/gurim/gurim-mata.jpg
if [[ -f $APRESENTACAO && -d /usr/share/sddm/themes/gurim ]]; then
    magick "$APRESENTACAO" -filter Lanczos -resize '2560x1440^' -gravity center -extent 2560x1440 -quality 90 \
        /usr/share/sddm/themes/gurim/fundo-gurim.jpg
fi

# Tela de entrada reserva (quando a do Gurim Desktop não abre): só QtQuick, sem nada do Plasma, que pode não estar instalado
R=/usr/share/sddm/themes/gurim
[[ -f $R/fundo-gurim.jpg ]] || { echo "ERRO: tela de entrada reserva sem fundo"; exit 1; }
find "$R" -mindepth 1 -not -name fundo-gurim.jpg -delete
install -m 644 /tmp/gurim/tools/login-reserva/* "$R/"

for f in /usr/share/plasma/look-and-feel/org.gurim.escuro/contents/defaults \
         /usr/share/plasma/look-and-feel/org.gurim.claro/contents/splash/Splash.qml \
         /usr/share/plasma/desktoptheme/gurim-escuro/metadata.json \
         /usr/share/aurorae/themes/Gurim-Escuro/Gurim-Escurorc /usr/share/aurorae/themes/Gurim-Claro/Gurim-Clarorc \
         /usr/share/color-schemes/GurimEscuro.colors /usr/share/color-schemes/GurimClaro.colors \
         /usr/share/Kvantum/Gurim/Gurim.kvconfig /usr/share/Kvantum/Gurim/GurimDark.kvconfig \
         /usr/share/Kvantum/GurimOpaco/GurimOpaco.kvconfig /usr/share/Kvantum/GurimFosco/GurimFosco.kvconfig \
         /usr/share/plasma/desktoptheme/gurim-escuro/translucent/widgets/panel-background.svgz \
         /usr/share/plasma/desktoptheme/gurim-escuro-opaco/metadata.json \
         /usr/share/plasma/look-and-feel/org.gurim.escuro-opaco/contents/defaults \
         /usr/share/plasma/look-and-feel/org.gurim.claro-opaco/metadata.json \
         /usr/share/plasma/look-and-feel/org.gurim.escuro/contents/layouts/org.kde.plasma.desktop-layout.js \
         /usr/share/plasma/look-and-feel/org.gurim.layout-11/metadata.json; do
    [[ -f $f ]] || { echo "ERRO: tema incompleto, falta $f"; exit 1; }
done
# Nenhuma maçã nos temas gerados
if grep -rliE 'apple|macos' /usr/share/plasma/look-and-feel/org.gurim.* --include=*.qml --include=*.json 2>/dev/null; then
    echo "aviso: referência a Apple/macOS nos temas acima"
fi
find /usr/share/aurorae/themes/Gurim-* /usr/share/plasma/desktoptheme/gurim-* /usr/share/plasma/look-and-feel/org.gurim.* \
     /usr/share/Kvantum/Gurim* /usr/share/sddm/themes/gurim \
     -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} + 2>/dev/null || true

# ------------------------------------------------------------ cursor Gurim (Bibata Modern recolorido)
[[ -d $T/Bibata_Cursor/svg/modern ]] || { echo "ERRO: Bibata_Cursor ausente em terceiros/"; exit 1; }
rm -rf /usr/share/icons/Gurim
python3 /tmp/gurim/tools/gerar-cursor.py "$T/Bibata_Cursor" /usr/share/icons/Gurim \
    || { echo "ERRO: cursor Gurim não gerado"; exit 1; }
cp "$T/Bibata_Cursor/LICENSE" /usr/share/icons/Gurim/LICENSE
[[ -f /usr/share/icons/Gurim/cursors/left_ptr && -L /usr/share/icons/Gurim/cursors/default ]] \
    || { echo "ERRO: cursor Gurim incompleto"; exit 1; }
find /usr/share/icons/Gurim -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} +
# Cursor padrão do sistema (apps X11 e quem não lê a configuração do KDE)
update-alternatives --install /usr/share/icons/default/index.theme x-cursor-theme \
    /usr/share/icons/Gurim/cursor.theme 200 >/dev/null
update-alternatives --set x-cursor-theme /usr/share/icons/Gurim/cursor.theme >/dev/null

# ------------------------------------------------------------ padrões do usuário (live e novos)
mkdir -p /etc/skel/.config/gurim
echo automatico > /etc/skel/.config/gurim/tema
chmod 755 /usr/bin/gurim-* /usr/libexec/gurim-* /usr/lib/gurim/betterblur-guarda
# Better Blur DX: confere se casa com o KWin instalado e acerta o padrão do desfoque
/usr/lib/gurim/betterblur-guarda
echo "desfoque nativo do KWin (padrão do sistema): $(kreadconfig6 --file /etc/xdg/kwinrc --group Plugins --key blurEnabled)"
dconf update
echo "Gurim Escuro e Gurim Claro instalados; troca automática dia/noite ligada."
