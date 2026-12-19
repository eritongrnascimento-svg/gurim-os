# Executado dentro do chroot. Compila os apps do Gurim que precisam ser
# construídos contra as bibliotecas desta base (Qt 6 do Ubuntu 26.04) e
# remove as ferramentas de compilação no fim.
export DEBIAN_FRONTEND=noninteractive
DEPS=(g++ make cmake pkg-config dpkg-dev qt6-base-dev libx11-dev glslang-tools
      libgtk-3-dev libsqlite3-dev libarchive-dev libdrm-dev libvulkan-dev)

antes=$(dpkg-query -W -f='${binary:Package}\n' | sort)
apt-get install -y -q --no-remove --no-install-recommends "${DEPS[@]}" > /tmp/gurim/build-deps.log 2>&1 \
    || { tail -30 /tmp/gurim/build-deps.log; exit 1; }
saida=/tmp/gurim/compilados
rm -rf "$saida"; mkdir -p "$saida"
find /tmp/gurim/apps -type f \( -name '*.sh' -o -name '*.cpp' -o -name '*.h' -o -name '*.txt' \
     -o -name '*.desktop' -o -name '*.js' -o -name '*.json' \) -exec sed -i 's/\r$//' {} +

# ProGamer: substituído pelo Gurim Jogos + serviço gurim-nucleos (0.3); o código fica em apps/progamer

# ------------------------------------------------------------ GPU-PRO
G=/tmp/gurim/apps/gpu-pro
B=/tmp/gurim/gpu-pro-build
versao=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$G/release.json")
{
    cmake -S "$G" -B "$B" -DCMAKE_BUILD_TYPE=Release -DGPUPRO_GURIM=ON
    cmake --build "$B" -j "$(nproc)"
} > /tmp/gurim/gpu-pro.log 2>&1 || { tail -40 /tmp/gurim/gpu-pro.log; exit 1; }

# Mesmo layout do tools/build-distribution.sh do GPU-PRO
D=/tmp/gurim/gpu-pro-deb
rm -rf "$D"
mkdir -p "$D/usr/lib/gpu-pro/bin" "$D/usr/libexec/gpu-pro" "$D/usr/bin" "$D/usr/share/applications" \
         "$D/usr/share/icons/hicolor/scalable/apps" "$D/usr/share/doc/gpu-pro" "$D/usr/share/pixmaps" "$D/DEBIAN"
for b in linux-gpu-control gpu-bench-worker gpu-video-worker gpu-diagnostics gpu-system-worker gpu-cpu-worker; do
    install -m755 "$B/$b" "$D/usr/lib/gpu-pro/bin/"
done
install -m644 "$B/libgpupro_fps.so" "$B/gpu-pro-fps.json" "$D/usr/lib/gpu-pro/bin/"
install -m755 "$B/gpu-pro-fps" "$D/usr/lib/gpu-pro/bin/"
install -m755 "$B/gpu-clock-helper" "$D/usr/libexec/gpu-pro/"
printf '#!/bin/sh\nexec /usr/lib/gpu-pro/bin/gpu-pro-fps "$@"\n' > "$D/usr/bin/gpu-pro-fps"
printf '#!/bin/sh\nexec /usr/lib/gpu-pro/bin/linux-gpu-control "$@"\n' > "$D/usr/bin/gpu-pro"
chmod 755 "$D/usr/bin/gpu-pro" "$D/usr/bin/gpu-pro-fps"
cp "$G/packaging/gurim-gpu.desktop" "$D/usr/share/applications/"
install -Dm644 "$G/packaging/io.github.eritongrnascimento_svg.GPU-PRO.metainfo.xml" \
    "$D/usr/share/metainfo/io.github.eritongrnascimento_svg.GPU-PRO.metainfo.xml"
sed -i 's|<name>GPU-PRO</name>|<name>Gurim-GPU</name>|; s|gpu-pro.desktop|gurim-gpu.desktop|g' "$D"/usr/share/metainfo/*.xml
cp "$G/packaging/gurim-gpu.svg" "$D/usr/share/icons/hicolor/scalable/apps/gurim-gpu.svg"
cp "$G/assets/gurim-gpu.png" "$D/usr/share/pixmaps/gurim-gpu.png"
cp -R "$G/docs" "$G/LICENSE" "$G/NOTICE" "$G/TRADEMARKS.md" "$G/README.md" "$D/usr/share/doc/gpu-pro/"
S=/tmp/gurim/gpu-pro-shlibs
mkdir -p "$S/debian"
printf 'Source: gpu-pro\nSection: utils\nPriority: optional\nMaintainer: Gurim OS <contato@gurimos.cloud>\nStandards-Version: 4.6.2\n\nPackage: gpu-pro\nArchitecture: amd64\nDescription: GPU-PRO\n' > "$S/debian/control"
args=()
for b in "$D"/usr/lib/gpu-pro/bin/* "$D"/usr/libexec/gpu-pro/*; do
    case $b in *.json|*/gpu-pro-fps) continue ;; esac
    args+=("-e$b")
done
dependencias=$(cd "$S" && dpkg-shlibdeps -O "${args[@]}" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
[[ -n $dependencias ]] || { echo "ERRO: dpkg-shlibdeps não calculou as dependências do GPU-PRO"; exit 1; }
cat > "$D/DEBIAN/control" <<EOF
Package: gurim-gpu
Version: $versao+gurim2
Provides: gpu-pro
Replaces: gpu-pro
Conflicts: gpu-pro
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: $dependencias
Recommends: ffmpeg, pkexec, x-terminal-emulator
Homepage: https://github.com/eritongrnascimento-svg/GPU-PRO
Description: Gurim-GPU: monitor, overlay e testes da placa de vídeo
 Interface Qt para NVIDIA, AMD e Intel, overlay e ferramentas de benchmark.
 Compilado para o Gurim OS.
EOF
dpkg-deb --root-owner-group --build "$D" "$saida/gurim-gpu_${versao}+gurim2_amd64.deb" > /dev/null

# ------------------------------------------------------------ Better Blur DX (vidro nas janelas)
# Efeito do KWin compilado contra a versão exata do KWin desta base: uma build
# para a sessão Wayland e outra para a X11. Se o KWin for atualizado, a guarda
# /usr/lib/gurim/betterblur-guarda desliga o efeito e religa o desfoque nativo.
BB=/tmp/gurim/terceiros/kwin-effects-better-blur-dx
BD=/tmp/gurim/bbdx-deb
rm -rf "$BD"
BBDX_DEPS=(extra-cmake-modules qt6-tools-dev gettext libkf6configwidgets-dev libkf6crash-dev
           libkf6globalaccel-dev libkf6kio-dev libkf6service-dev libkf6notifications-dev
           libkf6kcmutils-dev libkdecorations3-dev libxcb-composite0-dev libxcb-randr0-dev
           libxcb-shm0-dev libxcb-res0-dev libxcb-sync-dev libepoxy-dev libwayland-dev)
compilar_bbdx() {   # compilar_bbdx <pacote-dev> <rótulo> [opção cmake]
    apt-get install -y -q --no-remove --no-install-recommends "${BBDX_DEPS[@]}" "$1" >> /tmp/gurim/bbdx.log 2>&1 || return 1
    rm -rf "/tmp/gurim/bbdx-$2"
    cmake -S "$BB" -B "/tmp/gurim/bbdx-$2" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr ${3:+"$3"} >> /tmp/gurim/bbdx.log 2>&1 &&
    cmake --build "/tmp/gurim/bbdx-$2" -j "$(nproc)" >> /tmp/gurim/bbdx.log 2>&1 &&
    DESTDIR=$BD cmake --install "/tmp/gurim/bbdx-$2" >> /tmp/gurim/bbdx.log 2>&1
}
if [[ -d $BB ]]; then
    # Patches do Gurim (idempotente: pula o que já está aplicado)
    for p in /tmp/gurim/tools/patches/better-blur-dx-*.patch; do
        [[ -f $p ]] || continue
        patch -d "$BB" -p1 -R --dry-run -s -f < "$p" >/dev/null 2>&1 && continue
        patch -d "$BB" -p1 -N -s < "$p" || { echo "ERRO: patch $(basename "$p") não aplicou"; exit 1; }
    done
    kdev=kwin-dev
    for d in /tmp/gurim/pacotes-prontos/kwin-gurim/kwin-dev_*.deb; do [[ -f $d ]] && kdev=$d; done
    compilar_bbdx "$kdev" wayland || { tail -40 /tmp/gurim/bbdx.log; exit 1; }
    compilar_bbdx kwin-x11-dev x11 -DBBDX_X11=ON || { tail -40 /tmp/gurim/bbdx.log; exit 1; }
    find "$BD" -name 'better_blur_dx*.so' | sed "s|^$BD||"
    [[ -n $(find "$BD" -path '*kwin/effects/plugins/better_blur_dx.so') ]] \
        || { echo "ERRO: Better Blur DX (Wayland) não gerado"; exit 1; }
    mkdir -p "$BD/usr/lib/gurim/betterblur" "$BD/DEBIAN" "$BD/usr/share/doc/kwin-better-blur-dx-gurim"
    for p in kwin-wayland kwin-x11; do
        dpkg-query -W -f='${Version}' "$p" > "$BD/usr/lib/gurim/betterblur/$p.versao"
    done
    cp "$BB/LICENSE" "$BD/usr/share/doc/kwin-better-blur-dx-gurim/copyright" 2>/dev/null || true
    cat > "$BD/DEBIAN/control" <<EOF
Package: kwin-better-blur-dx-gurim
Version: 2.6.0+gurim2
Section: kde
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: kwin-wayland | kwin-x11
Homepage: https://github.com/xarblu/kwin-effects-better-blur-dx
Description: Better Blur DX — vidro (desfoque) forçado nas janelas do KWin
 Fork do efeito de desfoque do KWin com desfoque forçado por classe de janela,
 cantos arredondados e refração. Compilado para o KWin $(dpkg-query -W -f='${Version}' kwin-wayland)
 do Gurim OS (GPL-3).
EOF
    dpkg-deb --root-owner-group --build "$BD" "$saida/kwin-better-blur-dx-gurim_2.6.0+gurim2_amd64.deb" > /dev/null
else
    echo "aviso: Better Blur DX ausente em terceiros/; só o desfoque nativo do KWin"
fi

# ------------------------------------------------------------ nvidia-settings atual (item 11)
# O nvidia-settings do Ubuntu é o 510 (2022): no Wayland quase não mostra nada. Da série 560
# em diante ele lê GPU, clocks, PowerMizer, energia e temperatura pela NVML também no Wayland.
# Compila a versão igual à do driver que o gurim-gpu instala (ou a tag mais recente).
NS_DEPS=(libxxf86vm-dev libxrandr-dev libxv-dev libvdpau-dev libjansson-dev libdbus-1-dev m4
         libxext-dev libgl-dev libegl-dev)
apt-get install -y -q --no-remove --no-install-recommends "${NS_DEPS[@]}" >> /tmp/gurim/nvidia-settings.log 2>&1 \
    || { tail -20 /tmp/gurim/nvidia-settings.log; exit 1; }
serie=$(apt-cache search --names-only '^nvidia-driver-[0-9]+-open$' | awk '{print $1}' | grep -oP '[0-9]+' | sort -n | tail -1)
ns_versao=$(apt-cache policy "nvidia-utils-$serie" 2>/dev/null | awk '/Candidat|Candidate/ {print $2}' | grep -oP '^[0-9]+\.[0-9]+(\.[0-9]+)?' || true)
ns_url="https://github.com/NVIDIA/nvidia-settings/archive/refs/tags/${ns_versao}.tar.gz"
if [[ -z $ns_versao ]] || ! curl -fsIL "$ns_url" >/dev/null 2>&1; then
    ns_versao=$(curl -fsSL "https://api.github.com/repos/NVIDIA/nvidia-settings/tags?per_page=1" | grep -oP '"name":\s*"\K[0-9.]+' | head -1)
    ns_url="https://github.com/NVIDIA/nvidia-settings/archive/refs/tags/${ns_versao}.tar.gz"
fi
NS=/tmp/gurim/nvidia-settings
rm -rf "$NS" /tmp/gurim/ns-deb; mkdir -p "$NS"
curl -fsSL "$ns_url" | tar -xz -C "$NS" --strip-components=1 \
    || { echo "ERRO: não baixei o nvidia-settings $ns_versao"; exit 1; }
make -C "$NS" -j "$(nproc)" >> /tmp/gurim/nvidia-settings.log 2>&1 \
    || { tail -40 /tmp/gurim/nvidia-settings.log; exit 1; }
make -C "$NS" install PREFIX=/usr DESTDIR=/tmp/gurim/ns-deb >> /tmp/gurim/nvidia-settings.log 2>&1 \
    || { tail -20 /tmp/gurim/nvidia-settings.log; exit 1; }
install -Dm644 "$NS/doc/nvidia-settings.desktop" /tmp/gurim/ns-deb/usr/share/applications/nvidia-settings.desktop
sed -i 's|__UTILS_PATH__|/usr/bin|; s|__PIXMAP_PATH__|/usr/share/pixmaps|' /tmp/gurim/ns-deb/usr/share/applications/nvidia-settings.desktop
install -Dm644 "$NS/doc/nvidia-settings.png" /tmp/gurim/ns-deb/usr/share/pixmaps/nvidia-settings.png
mkdir -p /tmp/gurim/ns-deb/DEBIAN
ns_deps=$(cd "$S" && dpkg-shlibdeps -O -e/tmp/gurim/ns-deb/usr/bin/nvidia-settings 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
cat > /tmp/gurim/ns-deb/DEBIAN/control <<EOF
Package: nvidia-settings
Version: ${ns_versao}-0gurim1
Section: x11
Priority: optional
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: ${ns_deps:-libgtk-3-0t64}
Provides: nvidia-settings-gurim
Homepage: https://github.com/NVIDIA/nvidia-settings
Description: Painel de controle da NVIDIA (${ns_versao}, compilado para o Gurim OS)
 Versão alinhada ao driver da NVIDIA instalado pelo Gurim OS, com informações de GPU,
 clocks, energia e temperatura também na sessão Wayland (via NVML).
EOF
dpkg-deb --root-owner-group --build /tmp/gurim/ns-deb "$saida/nvidia-settings_${ns_versao}-0gurim1_amd64.deb" > /dev/null
echo "nvidia-settings $ns_versao compilado"

# ------------------------------------------------------------ Kirigami corrigido (itens 6 e 9)
# Janelas em branco do Plasma (configuração de widgets, "Obter novos..."): no Kirigami 6.24
# o Qt usa a cópia embutida do DrawerHandle.qml, então as duas bibliotecas são recompiladas
# com a correção (tools/compilar-kirigami.sh) e instaladas no fim por dpkg-divert.
K_DEPS=(extra-cmake-modules qt6-base-private-dev qt6-declarative-dev qt6-declarative-private-dev
        qt6-svg-dev qt6-shadertools-dev libgl-dev)
apt-get install -y -q --no-remove --no-install-recommends "${K_DEPS[@]}" > /tmp/gurim/kirigami-deps.log 2>&1 \
    || { tail -20 /tmp/gurim/kirigami-deps.log; exit 1; }
k_ver=$(dpkg-query -W -f='${Version}' libkirigami6 | sed 's/-[^-]*$//')
k_tar=/tmp/gurim/terceiros/kirigami-$k_ver.tar.xz
if [[ ! -f $k_tar ]]; then
    # versão nova do Kirigami vinda do upgrade: baixa a mesma versão e confere o SHA-256 do KDE
    k_url="https://download.kde.org/stable/frameworks/${k_ver%.*}/kirigami-$k_ver.tar.xz"
    curl -fsSL "$k_url" -o "$k_tar" && curl -fsSL "$k_url.sha256" -o "$k_tar.sha256" \
        || { echo "ERRO: não baixei o Kirigami $k_ver"; exit 1; }
    ( cd "$(dirname "$k_tar")" && sha256sum -c --quiet "$(basename "$k_tar").sha256" ) \
        || { echo "ERRO: SHA-256 do Kirigami $k_ver não confere"; exit 1; }
fi
# Hook 25 roda antes do 30 copiar sistema/ para /: os dois scripts vêm direto do projeto
install -Dm755 /tmp/gurim/sistema/usr/lib/gurim/corrigir-kirigami /usr/lib/gurim/corrigir-kirigami
install -Dm755 /tmp/gurim/sistema/usr/lib/gurim/instalar-kirigami-corrigido /usr/lib/gurim/instalar-kirigami-corrigido
rm -rf /usr/lib/gurim/kirigami
bash /tmp/gurim/tools/compilar-kirigami.sh "$k_tar" /usr/lib/gurim/kirigami /usr/lib/gurim/corrigir-kirigami \
    || { echo "ERRO: Kirigami corrigido não compilou"; exit 1; }

# ------------------------------------------------------------ fim
# Ferramentas de compilação saem antes de instalar o resultado
novos=$(comm -13 <(echo "$antes") <(dpkg-query -W -f='${binary:Package}\n' | sort))
# Antes de apagar, confere: só pode sair o que este hook instalou. (Na 0.3-alfa a compilação
# levou o Plasma inteiro junto; --no-remove nas instalações e esta conferência impedem isso.)
# shellcheck disable=SC2086
apt-get purge -s -q $novos > /tmp/gurim/build-deps-purge-sim.log 2>&1 \
    || { tail -30 /tmp/gurim/build-deps-purge-sim.log; exit 1; }
# (Os dois lados sem ":amd64": pacotes Multi-Arch: same vêm como "nome:amd64" no dpkg-query.)
alem=$(LC_ALL=C comm -13 <(echo "$novos" | sed 's/:amd64$//' | LC_ALL=C sort -u) \
    <(awk '/^(Purg|Remv)/ {print $2}' /tmp/gurim/build-deps-purge-sim.log | sed 's/:amd64$//' | LC_ALL=C sort -u))
if [[ -n $alem ]]; then
    echo "ERRO: tirar as ferramentas de compilação levaria junto: $(tr '\n' ' ' <<<"$alem")"
    exit 1
fi
# shellcheck disable=SC2086
apt-get purge -y -q $novos > /tmp/gurim/build-deps-purge.log 2>&1 \
    || { tail -30 /tmp/gurim/build-deps-purge.log; exit 1; }
apt-get install -y -q --no-remove --no-install-recommends "$saida"/*.deb > /tmp/gurim/compilados.log 2>&1 \
    || { tail -30 /tmp/gurim/compilados.log; exit 1; }
cp "$saida"/*.deb /tmp/gurim/   # ficam à mão para conferência
/usr/lib/gurim/instalar-kirigami-corrigido /usr/lib/gurim/kirigami \
    || { echo "ERRO: Kirigami corrigido não instalou"; exit 1; }
echo "Compilados e instalados: $(basename -a "$saida"/*.deb | tr '\n' ' ')"
