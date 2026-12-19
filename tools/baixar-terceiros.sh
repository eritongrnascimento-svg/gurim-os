#!/usr/bin/env bash
# Baixa os temas, widgets e efeitos de terceiros usados no visual do Gurim OS.
# Ficam no ext4 do WSL (o tema de ícones tem nomes que só diferem em
# maiúsculas, o que o NTFS não aceita). As versões ficam fixas aqui.
set -euo pipefail
DEST=${TERCEIROS:-/var/lib/gurim-build/terceiros}
mkdir -p "$DEST"
cd "$DEST"

clonar() {   # clonar <nome> <url> <ref>
    local nome=$1 url=$2 ref=$3
    [[ -d $nome/.git ]] || git clone -q --filter=blob:none "$url" "$nome"
    git -C "$nome" cat-file -e "$ref^{commit}" 2>/dev/null || git -C "$nome" fetch -q origin
    git -C "$nome" checkout -q "$ref"
    echo "$nome: $(git -C "$nome" rev-parse --short HEAD)"
}

# Tema KDE estilo macOS Tahoe: Aurorae, Plasma style, cores (LGPL-3).
# O Gurim usa um fork renomeado e recolorido, sem a maçã.
clonar MacTahoe-kde        https://github.com/vinceliuice/MacTahoe-kde.git        "${MACTAHOE_KDE_REF:-cbf6a1f71b591d143184855d62f6272ce533e7c3}"
# Ícones estilo macOS Tahoe (GPL-3); a maçã vira o gaturamo
clonar MacTahoe-icon-theme https://github.com/vinceliuice/MacTahoe-icon-theme.git "${MACTAHOE_ICON_REF:-839848b9a8a38a92a6936e30c4abe35cc6f2546d}"
# Menu de aplicativos Andromeda Launcher, branch plasma6 (GPL-2)
clonar AndromedaLauncher   https://github.com/EliverLara/AndromedaLauncher.git    "${ANDROMEDA_REF:-6bd0ac49b60888dd502169b0eacf5ca5146b1ec1}"
# Gaveta de apps do Dock no layout Mac (Plasma Drawer v2.0.2, GPL-2)
clonar plasma-drawer       https://github.com/P-Connor/plasma-drawer.git          "${PLASMA_DRAWER_REF:-a1eec560875e9715ea3cf6e861b7a052abfd70f2}"
# Efeito Better Blur DX do KWin: vidro forçado nas janelas (GPL-3), v2.6.0
clonar kwin-effects-better-blur-dx https://github.com/xarblu/kwin-effects-better-blur-dx.git "${BBDX_REF:-811bce88af12b15be01d1b388dc5174451450362}"
# Cursor Bibata (GPL-3, commit de set/2026): base do cursor "Gurim" (tools/gerar-cursor.py, hook 55)
clonar Bibata_Cursor       https://github.com/ful1e5/Bibata_Cursor.git            "${BIBATA_REF:-ddb09273cde49faeb6a32282660ff4293f52d6e0}"

# Kirigami 6.24.0 (LGPL-2), mesma versão do Ubuntu 26.04: recompilado com a correção das
# janelas em branco do Plasma (tools/compilar-kirigami.sh, hook 25). Outra versão: o hook baixa.
KIRIGAMI=kirigami-6.24.0.tar.xz
KIRIGAMI_SHA256=7b3247dfe349867d44244335beb8d549ad4a8f6b3179d1736d231512dea5b0ce
if ! echo "$KIRIGAMI_SHA256  $KIRIGAMI" | sha256sum -c --quiet >/dev/null 2>&1; then
    # Cópia local (projeto/terceiros) ou espelho reserva quando download.kde.org cai (503 em 13/12/2026)
    LOCAL="$(dirname "$(readlink -f "$0")")/../terceiros/$KIRIGAMI"
    if [[ -f $LOCAL ]]; then cp "$LOCAL" "$KIRIGAMI"
    else
        curl -fsSL --retry 3 "https://download.kde.org/stable/frameworks/6.24/$KIRIGAMI" -o "$KIRIGAMI" \
            || curl -fsSL --retry 3 "https://mirrors.mit.edu/kde/stable/frameworks/6.24/$KIRIGAMI" -o "$KIRIGAMI"
    fi
    echo "$KIRIGAMI_SHA256  $KIRIGAMI" | sha256sum -c --quiet
fi
echo "$KIRIGAMI: ok"
