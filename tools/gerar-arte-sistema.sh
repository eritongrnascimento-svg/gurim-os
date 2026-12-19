#!/usr/bin/env bash
# Monta as artes do sistema em sistema/ a partir de artwork/ (rode depois de gerar-arte-sistema.ps1).
# Uso: wsl -u root -- bash tools/gerar-arte-sistema.sh      Requer: imagemagick
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
G=$P/artwork/sistema/gerado
S=$P/sistema
PNG() { convert "$@"; }

# --- logos e ícones
mkdir -p "$S/usr/share/gurim/logos" "$S/usr/share/icons/hicolor/scalable/apps" "$S/usr/share/backgrounds/gurim"
cp "$P/artwork/gurim-logo.svg" "$S/usr/share/icons/hicolor/scalable/apps/gurim-logo.svg"
cp "$P/artwork/gurim-logo.svg" "$S/usr/share/gurim/logos/scalable.svg"
for t in 16 22 24 32 48 64 128 256; do
    mkdir -p "$S/usr/share/icons/hicolor/${t}x${t}/apps"
    PNG "$G/logo-512.png" -resize ${t}x${t} "PNG32:$S/usr/share/icons/hicolor/${t}x${t}/apps/gurim-logo.png"
done
for t in 16 22 24 32 48; do cp "$S/usr/share/icons/hicolor/${t}x${t}/apps/gurim-logo.png" "$S/usr/share/gurim/logos/$t.png"; done
cp "$G/greeter-logo.png" "$S/usr/share/gurim/logos/greeter-logo.png"
cp "$P/artwork/gurim-wallpaper.png" "$S/usr/share/backgrounds/gurim/gaturamo.png"

# --- animação de boot (Plymouth, módulo two-step)
T=$S/usr/share/plymouth/themes/gurim
rm -rf "$T"; mkdir -p "$T"
PNG "$G/plymouth-marca.png" "PNG32:$T/watermark.png"
cp "$T/watermark.png" "$T/bgrt-fallback.png"
# Anel girando: arco amarelo sobre trilho azul-escuro, 36 quadros
for i in $(seq 0 35); do
    a=$((i * 10)); n=$(printf '%04d' $((i + 1)))
    PNG -size 56x56 xc:none \
        -stroke '#1c2a4f' -strokewidth 5 -fill none -draw "circle 28,28 28,6" \
        -stroke '#f6b800' -strokewidth 5 -fill none -draw "arc 6,6 50,50 $a,$((a + 90))" \
        "PNG32:$T/throbber-$n.png"
    cp "$T/throbber-$n.png" "$T/animation-$n.png"
done
# Peças da caixa de senha (disco criptografado): formas neutras
PNG -size 300x36 xc:none -fill '#1c2a4f' -draw "roundrectangle 0,0 299,35 8,8" "PNG32:$T/entry.png"
PNG -size 10x10 xc:none -fill '#f2f5fb' -draw "circle 5,5 5,1" "PNG32:$T/bullet.png"
PNG -size 24x28 xc:none -fill '#f6b800' -draw "roundrectangle 2,11 21,27 3,3" \
    -stroke '#f6b800' -strokewidth 3 -fill none -draw "arc 5,1 18,20 180,360" "PNG32:$T/lock.png"
PNG -size 1x1 xc:none "PNG32:$T/keyboard.png"; cp "$T/keyboard.png" "$T/keymap-render.png"
PNG -size 1x1 xc:none "PNG32:$T/capslock.png"

cat > "$T/gurim.plymouth" <<'EOF'
[Plymouth Theme]
Name=Gurim OS
Description=Animação de boot do Gurim OS
ModuleName=two-step

[two-step]
Font=Ubuntu 12
TitleFont=Ubuntu Light 28
ImageDir=/usr/share/plymouth/themes/gurim
DialogHorizontalAlignment=.5
DialogVerticalAlignment=.72
TitleHorizontalAlignment=.5
TitleVerticalAlignment=.382
HorizontalAlignment=.5
VerticalAlignment=.70
WatermarkHorizontalAlignment=.5
WatermarkVerticalAlignment=.44
Transition=none
TransitionDuration=0.0
BackgroundStartColor=0x060c1c
BackgroundEndColor=0x060c1c
ProgressBarBackgroundColor=0x1c2a4f
ProgressBarForegroundColor=0xf6b800
MessageBelowAnimation=true

[boot-up]
UseEndAnimation=false

[shutdown]
UseEndAnimation=false

[reboot]
UseEndAnimation=false

[updates]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Instalando atualizações...
SubTitle=Não desligue o computador

[system-upgrade]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Atualizando o sistema...
SubTitle=Não desligue o computador

[firmware-upgrade]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Atualizando o firmware...
SubTitle=Não desligue o computador
EOF

mkdir -p "$S/usr/share/plymouth/themes/gurim-text"
cat > "$S/usr/share/plymouth/themes/gurim-text/gurim-text.plymouth" <<'EOF'
[Plymouth Theme]
Name=Gurim OS (texto)
Description=Modo texto do Gurim OS
ModuleName=details
EOF
echo "Artes do sistema prontas em $S"
