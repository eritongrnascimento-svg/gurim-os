# Executado dentro do chroot. Visual do Gurim OS no KDE Plasma: ícones MacTahoe
# (sem a maçã), menu Andromeda, layouts (Gurim Mac, Mac com Plank, Gurim 11),
# Plank, Konsole, menus do Dolphin e apps padrão.
export DEBIAN_FRONTEND=noninteractive
T=/tmp/gurim/terceiros
LOGO=/usr/share/icons/hicolor/scalable/apps/gurim-logo.svg
LOGO_S=/usr/share/icons/hicolor/scalable/apps/gurim-logo-symbolic.svg

desviar() {
    local f=$1
    dpkg-divert --list "$f" | grep -q . && return 0
    [[ -e $f ]] || return 0
    cp -a "$f" "$f.mint-original"
    dpkg-divert --local --quiet --no-rename --add --divert "$f.mint-original" "$f"
}

# ------------------------------------------------------------ ícones MacTahoe (GPL-3)
rm -rf /usr/share/icons/MacTahoe /usr/share/icons/MacTahoe-dark /usr/share/icons/MacTahoe-light \
       /usr/share/icons/WhiteSur /usr/share/icons/WhiteSur-dark /usr/share/icons/WhiteSur-light
( cd "$T/MacTahoe-icon-theme" && SUDO_USER=root USER=root ./install.sh -d /usr/share/icons -t default ) \
    > /tmp/gurim/mactahoe-icons.log 2>&1 || { tail -30 /tmp/gurim/mactahoe-icons.log; exit 1; }
for _ in $(seq 180); do pgrep -f 'install.sh -d /usr/share/icons' >/dev/null || break; sleep 1; done
for t in MacTahoe MacTahoe-dark MacTahoe-light; do
    # o instalador do MacTahoe termina partes em segundo plano: espera até 2 min
    for _ in $(seq 120); do [[ -f /usr/share/icons/$t/index.theme ]] && break; sleep 1; done
    if [[ ! -f /usr/share/icons/$t/index.theme ]]; then
        echo "ERRO: ícones $t ausentes"; ls -la /usr/share/icons "/usr/share/icons/$t" 2>&1 | head -30
        tail -15 /tmp/gurim/mactahoe-icons.log; exit 1
    fi
done
# Nada de maçã: logo do sistema, "start-here" e afins viram o gaturamo
# (só logos de sistema; ícones de aparelhos como iPhone ficam como estão)
{ find /usr/share/icons/MacTahoe* \( -iname 'start-here*' -o -iname 'distributor-logo*' \
        -o -iname '*linuxmint*' -o -iname 'kde-start-here*' -o -iname 'apple-logo*' \
        -o -iname 'logo-apple*' \) \( -name '*.svg' -o -name '*.png' \) 2>/dev/null || true; } \
    | while read -r f; do
    if [[ $f == *symbolic* ]]; then ln -sfn "$LOGO_S" "${f%.*}.svg"; else ln -sfn "$LOGO" "${f%.*}.svg"; fi
    if [[ $f == *.png ]]; then rm -f "$f"; fi
done
# Dolphin: pasta do Gurim no lugar do rosto do Finder (org.kde.dolphin -> system-file-manager).
# No MacTahoe: contorno ciano e pasta azul-clara com sombra (o Gurim Ícones usa a pasta amarela)
for f in /usr/share/icons/MacTahoe*/apps/scalable/{org.kde.dolphin,system-file-manager}.svg; do
    [[ -e $f || -L $f ]] && ln -sfn /usr/share/gurim/logos/gurim-arquivos-mactahoe.svg "$f"
done
# Botão do menu (gaturamo) com fundo claro e Gurim Player no azul do tema "Céu" do player, só no MacTahoe
for d in /usr/share/icons/MacTahoe*/apps/scalable; do
    ln -sfn /usr/share/gurim/logos/gurim-menu-mactahoe.svg "$d/gurim-logo.svg"
    ln -sfn /usr/share/gurim/logos/gurim-player-mactahoe.svg "$d/gurim-player.svg"
done
for d in /usr/share/icons/MacTahoe*/; do gtk-update-icon-cache -q -f "$d" 2>/dev/null || true; done

# ------------------------------------------------------------ menu Andromeda Launcher (GPL-2)
A=/usr/share/plasma/plasmoids/AndromedaLauncher
rm -rf "$A"; mkdir -p "$A"
cp -r "$T/AndromedaLauncher/contents" "$T/AndromedaLauncher/metadata.json" "$T/AndromedaLauncher/LICENSE" "$A/"
# Ícone padrão do botão: o gaturamo
sed -i '/<entry name="icon"/,/<\/entry>/ s|<default>start-here-kde-symbolic</default>|<default>gurim-logo-symbolic</default>|' \
    "$A/contents/config/main.xml"
grep -q 'gurim-logo-symbolic' "$A/contents/config/main.xml" || { echo "ERRO: ícone do Andromeda não ajustado"; exit 1; }
find "$A" -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} +

# ------------------------------------------------------------ gaveta de apps do Dock: Plasma Drawer
# ATENÇÃO: o repositório não declara licença (nov/2026). INCLUIR_PLASMA_DRAWER=0 tira da ISO;
# sem ele o layout Mac usa o "Painel de aplicativos" do próprio Plasma (kickerdash).
# O repositório só traz metadata.desktop; o Plasma 6 exige metadata.json (gerado aqui).
PD=/usr/share/plasma/plasmoids/p-connor.plasma-drawer
rm -rf "$PD"
if [[ ${INCLUIR_PLASMA_DRAWER:-1} == 1 && -d $T/plasma-drawer/contents ]]; then
mkdir -p "$PD"
cp -r "$T/plasma-drawer/contents" "$PD/"
cp "$T/plasma-drawer/LICENSE"* "$PD/" 2>/dev/null || true
python3 - "$T/plasma-drawer/metadata.desktop" "$PD/metadata.json" <<'PY'
import configparser, json, sys
c = configparser.ConfigParser(interpolation=None, strict=False)
c.optionxform = str
c.read(sys.argv[1], encoding="utf-8")
d = c["Desktop Entry"]
kp = {"Id": "p-connor.plasma-drawer", "Name": d.get("Name", "Plasma Drawer"),
      "Description": d.get("Comment", ""), "Icon": "gurim-logo",
      "Category": "Application Launchers", "Version": d.get("X-KDE-PluginInfo-Version", "2.0.2"),
      "License": d.get("X-KDE-PluginInfo-License", "NOASSERTION"),
      "Authors": [{"Name": d.get("X-KDE-PluginInfo-Author", "P-Connor")}],
      "Website": d.get("X-KDE-PluginInfo-Website", "https://github.com/P-Connor/plasma-drawer")}
for k, v in d.items():
    if k.startswith(("Name[", "Comment[")):
        kp[k.replace("Comment", "Description")] = v
json.dump({"KPackageStructure": "Plasma/Applet", "KPlugin": kp,
           "X-Plasma-API-Minimum-Version": "6.0",
           "X-Plasma-Provides": ["org.kde.plasma.launchermenu"]},
          open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PY
# Botão do Dock: o gaturamo colorido
sed -i '/<entry name="icon"/,/<\/entry>/ s|<default>[^<]*</default>|<default>gurim-logo</default>|' "$PD/contents/config/main.xml"
grep -q '<default>gurim-logo</default>' "$PD/contents/config/main.xml" || { echo "ERRO: ícone do Plasma Drawer não ajustado"; exit 1; }
# Botão do Dock do tamanho dos ícones dos apps (arredondamento do Kirigami, largura e margens do painel):
# ver /usr/lib/gurim/gurim-drawer-botao
python3 /tmp/gurim/sistema/usr/lib/gurim/gurim-drawer-botao "$PD"
find "$PD" -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} +
else
    echo "Plasma Drawer fora da ISO: o Dock usa o Painel de aplicativos do Plasma"
fi

# ------------------------------------------------------------ layouts da área de trabalho
# Primeiro login de cada usuário: o shell do Plasma monta o layout do Gurim
# (o tema global não traz layout, então o padrão do shell é o que vale).
M=/usr/share/plasma/shells/org.kde.plasma.desktop/contents/main.js
[[ -f $M ]] || { echo "ERRO: shell do Plasma sem $M"; exit 1; }
desviar "$M"
{ echo "// Gurim OS — layout padrão do primeiro login (cópia de org.gurim.desktop/contents/layout.js)"
  cat /usr/share/plasma/layout-templates/org.gurim.desktop/contents/layout.js; } > "$M"
cat >> "$M" <<'EOF'
var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    desktopsArray[j].wallpaperPlugin = "org.kde.image";
    desktopsArray[j].currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    desktopsArray[j].writeConfig("Image", "file:///usr/share/wallpapers/Gurim-Mata/");
}
try { var gurim = ConfigFile("gurimrc", "Layout"); gurim.writeEntry("Aplicado", "true"); } catch (e) {}
EOF
find /usr/share/plasma/layout-templates/org.gurim.desktop -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} +

# ------------------------------------------------------------ papel de parede dinâmico
# Vem ligado para conta nova (decisão de 27/12/2026). Quem já tem conta não muda: sem o arquivo
# de estado na pasta pessoal, o programa não faz nada.
[[ -x /usr/bin/gurim-papel-dinamico ]] || { echo "ERRO: falta o gurim-wallpapers em pacotes-prontos"; exit 1; }
install -d -m 755 /etc/skel/.config/gurim
echo '{"ligado": true, "ultima": "", "telas": [], "antes": []}' > /etc/skel/.config/gurim/papel-dinamico.json
chmod 644 /etc/skel/.config/gurim/papel-dinamico.json
systemctl --global enable gurim-papel-dinamico.timer
[[ -L /etc/systemd/user/timers.target.wants/gurim-papel-dinamico.timer ]] || { echo "ERRO: relógio do papel de parede dinâmico desligado"; exit 1; }

# ------------------------------------------------------------ monitores do painel (gráfico de pizza)
# O número em cima da pizza tem um brilho na cor de fundo do tema: no tema claro vira uma mancha
# branca sobre a barra. Sem o brilho o número fica nítido nos dois temas (o anel é fino).
U=/usr/share/ksysguard/sensorfaces/org.kde.ksysguard.piechart/contents/ui/UsedTotalDisplay.qml
if [[ -f $U ]]; then
    desviar "$U"
    sed -i 's/^\(\s*\)layer\.enabled: root\.constrained/\1layer.enabled: false   \/\/ Gurim OS: sem o brilho atrás do número/' "$U"
    grep -q 'layer.enabled: false   // Gurim' "$U" || echo "aviso: brilho dos monitores não desligado (QML mudou)"
fi

# ------------------------------------------------------------ Plank (layout "Gurim Mac com Plank", X11)
L=/etc/skel/.config/plank/dock1/launchers
rm -rf "$L"; mkdir -p "$L"
for app in io.github.gurim.Files lume-store io.github.gurim.Terminal gurim-gpu gurim-jogos io.github.gurim.Captura systemsettings; do
    [[ -f /usr/share/applications/$app.desktop ]] \
        || { echo "aviso: $app.desktop não existe, fica fora do Dock"; continue; }
    printf '[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/%s.desktop\n' "$app" > "$L/$app.dockitem"
done
printf '[PlankDockItemPreferences]\nLauncher=docklet://trash\n' > "$L/trash.dockitem"
# Plank visível na sessão X11 e escondido na Wayland: o atalho do sistema fica com um NoDisplay=false só
# (antes tinha true e false juntos) e /etc/xdg/plasma-workspace/env/gurim-plank.sh esconde na Wayland.
[[ -f /usr/share/applications/plank.desktop ]] && { desviar /usr/share/applications/plank.desktop; \
    sed -i '/^NoDisplay=/d; /^\[Desktop Entry\]/a NoDisplay=false' /usr/share/applications/plank.desktop; }
dconf update

# ------------------------------------------------------------ atualizações: um lugar só (Gurim Update)
# O Gerenciador de atualizações do Mint sai da ISO (config/pacotes-remover.txt): o Gurim Update faz esse
# papel. Sobras de quando ele ficava escondido: o original guardado em /etc/xdg/autostart
# (mintupdate.desktop.mint-original) era lido pelo systemd e abria o atualizador no login mesmo assim.
if ! dpkg -s mintupdate >/dev/null 2>&1; then
    for f in /usr/share/applications/mintupdate.desktop /usr/share/applications/mintupdate-kde.desktop \
             /etc/xdg/autostart/mintupdate.desktop; do
        dpkg-divert --list "$f" | grep -q . && dpkg-divert --local --quiet --no-rename --remove "$f"
        rm -f "$f" "$f.mint-original"
    done
    rm -f /etc/systemd/system/mintupdate-automation-*.{timer,service}   # máscaras antigas
fi

# Versão nova do sistema (ISO, sem formatar) só pelo Gurim Update: o atalho separado duplicava a ferramenta
rm -f /usr/share/applications/gurim-atualizar-sistema.desktop
chmod 755 /usr/sbin/gurim-atualizar-sistema

# ------------------------------------------------------------ apps padrão e nomes
rm -rf /usr/bin/__pycache__ /usr/lib/gurim/__pycache__
chmod 755 /usr/bin/gurim-* /usr/libexec/gurim-update-instalar /usr/libexec/gurim-welcome-instalar \
          /usr/lib/gurim/betterblur-guarda /usr/lib/gurim/corrigir-kirigami
# Janelas em branco do Plasma (config. de widgets, "Obter novos"): Kirigami x Qt 6.10
/usr/lib/gurim/corrigir-kirigami
chmod 755 /usr/share/kio/servicemenus/gurim-*.desktop
renomear() {   # renomear <arquivo.desktop> <nome> [comentário]
    local f=/usr/share/applications/$1
    [[ -f $f ]] || { echo "aviso: $1 não encontrado"; return; }
    sed -i -e '/^Name\[/d' -e "s/^Name=.*/Name=$2/" "$f"
    if [[ -n ${3:-} ]]; then sed -i -e '/^Comment/d' -e "/^Name=/a Comment=$3" "$f"; fi
}
# Gurim Store: nome e ícone G por dpkg-divert, reaplicados pelo gatilho do APT (99gurim-loja) a cada
# instalação/atualização do lume-store (o mesmo script roda no PC pelo aplicar-no-meu-sistema)
chmod 755 /usr/lib/gurim/gurim-store-identidade
/usr/lib/gurim/gurim-store-identidade
grep -q '^Name=Gurim Store' /usr/share/applications/lume-store.desktop \
    || { echo "ERRO: a loja não ficou com o nome Gurim Store"; exit 1; }
# Atalhos que só faziam sentido no Cinnamon
for f in /usr/share/applications/cinnamon-*.desktop /usr/share/applications/nemo*.desktop; do
    if [[ -e $f ]]; then rm -f "$f"; fi
done

glib-compile-schemas /usr/share/glib-2.0/schemas
update-desktop-database -q /usr/share/applications 2>/dev/null || true
echo "Visual aplicado: ícones MacTahoe (gaturamo), menu Andromeda, layout Gurim Mac de fábrica."
