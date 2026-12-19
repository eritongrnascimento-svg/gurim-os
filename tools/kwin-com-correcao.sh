#!/usr/bin/env bash
# KWin 6.6.7 do Ubuntu com a correção do desfoque do Gurim (patch gurim-desfoque-reparo.patch, backport do
# commit d4afb544 do KWin, "compositor: move collectDamage to RenderView::paint", bugs KDE 529523/516011/
# 529656/514237): o reparo do buffer e as repinturas dos efeitos (janelas gelatinosas) passam a contar para
# o desfoque. Sem isso o vidro desfoca conteúdo velho: rastro transparente na tela e piscadas na captura (OBS).
#
# Compila SEM sudo e sem tocar no sistema: o rootfs da prévia (testes/rootfs-previa) fica
# intacto, por baixo de uma camada overlay (testes/kwin-correcao/ov), num namespace de usuário com as subuids
# (o dpkg precisa trocar donos de arquivos). Os .deb saem em testes/kwin-correcao/debs/.
# Uso: bash tools/kwin-com-correcao.sh deps|compilar|continuar|bbdx|gpupro|testar NOME [instalar]
#   testar: KWin virtual (por software, fora da tela) com a cena de testes/kwin-correcao/teste; "instalar"
#   põe antes os .deb corrigidos na camada overlay (o rootfs da prévia continua intacto)
set -uo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
R=${ROOTFS_PREVIA:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)/testes/rootfs-previa}
W=$P/testes/kwin-correcao
FONTE=$W/fonte/kwin-6.6.7
PATCHES=("$P/tools/patches-kwin/gurim-desfoque-reparo.patch" "$P/tools/patches-kwin/gurim-captura-nvidia.patch")
VERSAO=4:6.6.7-0ubuntu0.1gurim3
fase=${1:?fase: deps, compilar ou testar}
[[ -x $R/usr/bin/dpkg ]] || { echo "rootfs da prévia não encontrado em $R"; exit 1; }
[[ -d $FONTE/debian ]] || { echo "código do KWin não encontrado em $FONTE"; exit 1; }

if [[ ${DENTRO_DO_NS:-} != 1 ]]; then
    exec unshare --map-root-user --map-auto -m -p -f --kill-child env DENTRO_DO_NS=1 bash "$0" "$@"
fi

mkdir -p "$W/ov/up" "$W/ov/work" "$W/raiz"
mount -t overlay overlay -o "lowerdir=$R,upperdir=$W/ov/up,workdir=$W/ov/work,userxattr" "$W/raiz" \
    || { echo "overlay falhou"; exit 1; }
R=$W/raiz

mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/dev/dri"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
mkdir -p "$R/kwin" "$W/debs"
mount --bind "$W" "$R/kwin"
[[ -L $R/etc/resolv.conf || -e $R/etc/resolv.conf ]] && cp --remove-destination -L /etc/resolv.conf "$R/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"; chmod 755 "$R/usr/sbin/policy-rc.d"

dentro() { chroot "$R" /usr/bin/env -i HOME=/root LANG=C.UTF-8 LC_ALL=C.UTF-8 TERM=dumb \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive "$@"; }
APT=(apt-get -o APT::Sandbox::User=root -o Dpkg::Options::=--force-unsafe-io -y -q --no-install-recommends)

case "$fase" in
deps)
    # As dependências de compilação do kwin, pelo próprio debian/control (só no rootfs da prévia)
    dentro "${APT[@]}" update < /dev/null 2>&1 | tail -1
    # o rootfs da prévia pode ter ficado com uma atualização pela metade (dbus): termina antes
    dentro "${APT[@]}" -f install < /dev/null 2>&1 | tail -${LINHAS_F:-2}
    # (lista tirada do Build-Depends por um script, em testes/kwin-correcao/deps.txt)
    # shellcheck disable=SC2046
    dentro "${APT[@]}" install dpkg-dev fakeroot $(cat "$W/deps.txt") < /dev/null 2>&1 | tail -${LINHAS:-6}
    ;;
compilar)
    # Patches na série do Debian (debian/patches) e versão +gurimN no changelog
    for PATCH in "${PATCHES[@]}"; do
        cp "$PATCH" "$FONTE/debian/patches/"
        grep -qx "$(basename "$PATCH")" "$FONTE/debian/patches/series" || echo "$(basename "$PATCH")" >> "$FONTE/debian/patches/series"
    done
    if ! head -1 "$FONTE/debian/changelog" | grep -qF "$VERSAO"; then
        { echo "kwin (${VERSAO}) resolute; urgency=medium"; echo
          echo "  * Gurim OS: backport de d4afb544 (o reparo do buffer e as repinturas dos efeitos contam"
          echo "    para o desfoque): sem rastro com janelas gelatinosas e sem piscar na captura de tela."
          echo "  * Captura de tela sem quadros pela metade na NVIDIA (gurim-captura-nvidia.patch)."; echo
          echo " -- Gurim OS <gurim@gurimos.cloud>  $(date -R)"; echo; cat "$FONTE/debian/changelog"; } > "$W/changelog.novo"
        mv "$W/changelog.novo" "$FONTE/debian/changelog"
    fi
    # Compila fora da árvore do código (cópia limpa em /var/tmp do rootfs), sem testes
    dentro sh -c 'rm -rf /var/tmp/kwin-build && mkdir -p /var/tmp/kwin-build && cp -a /kwin/fonte/kwin-6.6.7 /var/tmp/kwin-build/ \
        && cd /var/tmp/kwin-build/kwin-6.6.7 && git status > /dev/null 2>&1; rm -rf .git \
        && DEB_BUILD_OPTIONS="nocheck parallel=4" nice -n 19 dpkg-buildpackage -b -uc -us -nc -d > /kwin/build.log 2>&1 \
        && cp ../*.deb /kwin/debs/' < /dev/null \
        && { echo "compilou:"; ls "$W/debs"; } || { echo "falhou:"; tail -40 "$W/build.log"; exit 1; }
    ;;
continuar)
    # Continua a compilação de onde parou (depois de corrigir um arquivo na cópia em /var/tmp/kwin-build)
    dentro sh -c 'cd /var/tmp/kwin-build/kwin-6.6.7 && DEB_BUILD_OPTIONS="nocheck parallel=4" nice -n 19 \
        dpkg-buildpackage -b -uc -us -nc -d >> /kwin/build.log 2>&1 && cp ../*.deb /kwin/debs/' < /dev/null \
        && { echo "compilou:"; ls "$W/debs"; } || { echo "falhou:"; tail -40 "$W/build.log"; exit 1; }
    ;;
bbdx)
    # Better Blur DX (testes/kwin-correcao/bbdx/fonte, com os patches de tools/patches) compilado contra o
    # KWin corrigido; gera kwin-better-blur-dx-gurim em testes/kwin-correcao/debs/, como o hook 25.
    BBV=${BBV:-2.6.0+gurim2}
    # shellcheck disable=SC2016
    dentro sh -c 'cd /kwin/debs && dpkg -i --force-depends $(ls kwin-*_*gurim*.deb libkwin6_*gurim*.deb | grep -v dbgsym) > /kwin/bbdx/instalar.log 2>&1
        apt-get -o APT::Sandbox::User=root -y -q --no-install-recommends install extra-cmake-modules qt6-tools-dev gettext             libkf6configwidgets-dev libkf6crash-dev libkf6globalaccel-dev libkf6kio-dev libkf6service-dev libkf6notifications-dev             libkf6kcmutils-dev libkdecorations3-dev libxcb-composite0-dev libxcb-randr0-dev libxcb-shm0-dev libxcb-res0-dev             libxcb-sync-dev libepoxy-dev libwayland-dev kwin-x11-dev >> /kwin/bbdx/instalar.log 2>&1
        dpkg -i --force-depends $(ls /kwin/debs/kwin-dev_*gurim*.deb) >> /kwin/bbdx/instalar.log 2>&1
        dpkg-query -W -f="\${Package} \${Version}\n" kwin-wayland kwin-dev kwin-x11 kwin-x11-dev' < /dev/null
    dentro env BBV="$BBV" sh -c 'set -e; B=/var/tmp/bbdx; rm -rf $B; mkdir -p $B; cp -a /kwin/bbdx/fonte $B/src; D=$B/deb
        for alvo in wayland x11; do
            op=; [ $alvo = x11 ] && op=-DBBDX_X11=ON
            cmake -S $B/src -B $B/obj-$alvo -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr $op > $B/$alvo.log 2>&1
            nice -n 15 cmake --build $B/obj-$alvo -j 4 >> $B/$alvo.log 2>&1
            DESTDIR=$D cmake --install $B/obj-$alvo >> $B/$alvo.log 2>&1
        done
        mkdir -p $D/usr/lib/gurim/betterblur $D/DEBIAN $D/usr/share/doc/kwin-better-blur-dx-gurim
        for p in kwin-wayland kwin-x11; do dpkg-query -W -f="\${Version}" $p > $D/usr/lib/gurim/betterblur/$p.versao; done
        cp $B/src/LICENSE $D/usr/share/doc/kwin-better-blur-dx-gurim/copyright
        printf "%s\n" "Package: kwin-better-blur-dx-gurim" "Version: $BBV" "Section: kde" "Priority: optional" "Architecture: amd64"             "Maintainer: Gurim OS <contato@gurimos.cloud>"             "Depends: kwin-wayland | kwin-x11" "Homepage: https://github.com/xarblu/kwin-effects-better-blur-dx"             "Description: Better Blur DX — vidro (desfoque) forçado nas janelas do KWin"             " Fork do efeito de desfoque do KWin com desfoque forçado por classe de janela, cantos"             " arredondados e refração. Gurim OS: sem rastro de desfoque com as janelas gelatinosas (GPL-3)." > $D/DEBIAN/control
        dpkg-deb --root-owner-group --build $D /kwin/debs/kwin-better-blur-dx-gurim_${BBV}_amd64.deb > /dev/null
        cat $D/usr/lib/gurim/betterblur/*.versao; echo' < /dev/null \
        && ls "$W/debs/"kwin-better-blur-dx-gurim_* || { echo "falhou:"; tail -30 "$W/bbdx/"*.log "$R/var/tmp/bbdx/"*.log 2>/dev/null; exit 1; }
    ;;
gpupro)
    # Gurim-GPU (GPU PRO com nome e logo do Gurim; cópia em testes/kwin-correcao/gpupro), pacote gurim-gpu
    GPV=${GPV:-1.0.0+gurim2}
    dentro env GPV="$GPV" bash -c 'set -e; apt-get -o APT::Sandbox::User=root -y -q --no-install-recommends install g++ make cmake \
            pkg-config dpkg-dev qt6-base-dev libx11-dev glslang-tools libgtk-3-dev libsqlite3-dev libarchive-dev libdrm-dev \
            libvulkan-dev > /kwin/gpupro-deps.log 2>&1
        G=/kwin/gpupro B=/var/tmp/gpupro-build
        cmake -S $G -B $B -DCMAKE_BUILD_TYPE=Release -DGPUPRO_GURIM=ON > /kwin/gpupro-build.log 2>&1
        nice -n 15 cmake --build $B -j 4 >> /kwin/gpupro-build.log 2>&1
        echo "== checks"; QT_QPA_PLATFORM=offscreen $B/core-checks 2>&1 | tail -4
        D=/var/tmp/gpupro-deb; rm -rf $D
        mkdir -p $D/usr/lib/gpu-pro/bin $D/usr/libexec/gpu-pro $D/usr/bin $D/usr/share/applications \
                 $D/usr/share/icons/hicolor/scalable/apps $D/usr/share/doc/gpu-pro $D/usr/share/pixmaps $D/DEBIAN
        for b in linux-gpu-control gpu-bench-worker gpu-video-worker gpu-diagnostics gpu-system-worker gpu-cpu-worker; do
            install -m755 $B/$b $D/usr/lib/gpu-pro/bin/; done
        install -m644 $B/libgpupro_fps.so $B/gpu-pro-fps.json $D/usr/lib/gpu-pro/bin/
        install -m755 $B/gpu-pro-fps $D/usr/lib/gpu-pro/bin/
        install -m755 $B/gpu-clock-helper $D/usr/libexec/gpu-pro/
        printf "#!/bin/sh\nexec /usr/lib/gpu-pro/bin/gpu-pro-fps \"\$@\"\n" > $D/usr/bin/gpu-pro-fps
        printf "#!/bin/sh\nexec /usr/lib/gpu-pro/bin/linux-gpu-control \"\$@\"\n" > $D/usr/bin/gpu-pro
        chmod 755 $D/usr/bin/gpu-pro $D/usr/bin/gpu-pro-fps
        cp $G/packaging/gurim-gpu.desktop $D/usr/share/applications/
        install -Dm644 $G/packaging/io.github.eritongrnascimento_svg.GPU-PRO.metainfo.xml $D/usr/share/metainfo/io.github.eritongrnascimento_svg.GPU-PRO.metainfo.xml
        sed -i "s|<name>GPU-PRO</name>|<name>Gurim-GPU</name>|; s|gpu-pro.desktop|gurim-gpu.desktop|g" $D/usr/share/metainfo/*.xml
        cp $G/packaging/gurim-gpu.svg $D/usr/share/icons/hicolor/scalable/apps/gurim-gpu.svg
        cp $G/assets/gurim-gpu.png $D/usr/share/pixmaps/gurim-gpu.png
        cp -R $G/docs $G/LICENSE $G/NOTICE $G/TRADEMARKS.md $G/README.md $D/usr/share/doc/gpu-pro/
        S=/var/tmp/gpupro-shlibs; mkdir -p $S/debian
        printf "Source: gpu-pro\nSection: utils\nPriority: optional\nMaintainer: Gurim OS <contato@gurimos.cloud>\nStandards-Version: 4.6.2\n\nPackage: gpu-pro\nArchitecture: amd64\nDescription: GPU-PRO\n" > $S/debian/control
        args=""; for b in $D/usr/lib/gpu-pro/bin/* $D/usr/libexec/gpu-pro/*; do case $b in *.json|*/gpu-pro-fps) continue;; esac; args="$args -e$b"; done
        dep=$(cd $S && dpkg-shlibdeps -O $args 2>/dev/null | sed -n "s/^shlibs:Depends=//p")
        [ -n "$dep" ]
        printf "%s\n" "Package: gurim-gpu" "Version: $GPV" "Provides: gpu-pro" "Replaces: gpu-pro" "Conflicts: gpu-pro" "Section: utils" "Priority: optional" "Architecture: amd64" \
            "Maintainer: Gurim OS <contato@gurimos.cloud>" "Depends: $dep" \
            "Recommends: ffmpeg, pkexec, x-terminal-emulator" "Homepage: https://github.com/eritongrnascimento-svg/GPU-PRO" \
            "Description: Gurim-GPU: monitor, overlay e testes da placa de vídeo" \
            " Interface Qt para NVIDIA, AMD e Intel, overlay e ferramentas de benchmark." " Compilado para o Gurim OS." > $D/DEBIAN/control
        dpkg-deb --root-owner-group --build $D /kwin/debs/gurim-gpu_${GPV}_amd64.deb > /dev/null' < /dev/null \
        && ls "$W/debs/"gurim-gpu_* || { echo "falhou:"; tail -30 "$W/gpupro-build.log" "$W/gpupro-deps.log"; exit 1; }
    ;;
gpupro-previa)
    # Fotos da página Atualizações do GPU PRO (modo prévia, sem acessar a GPU) em testes/kwin-correcao/gpupro-previa/
    mkdir -p "$W/gpupro-previa"
    dentro bash -c 'mkdir -p /var/tmp/gpp/run; chmod 700 /var/tmp/gpp/run
        for extra in "" "--preview-scroll-bottom"; do n=topo; [ -n "$extra" ] && n=fim
            HOME=/var/tmp/gpp XDG_RUNTIME_DIR=/var/tmp/gpp/run QT_QPA_PLATFORM=offscreen timeout 60 \
              /var/tmp/gpupro-build/linux-gpu-control --preview-offline --ui-smoke --preview-page ${PAG:-0} $extra \
              --screenshot /kwin/gpupro-previa/gurim-$n.png > /kwin/gpupro-previa/$n.log 2>&1; echo "$n: $?"
        done' < /dev/null
    ;;
testar)
    nome=${2:-teste}
    if [[ ${3:-} == instalar ]]; then
        # shellcheck disable=SC2016
        dentro sh -c 'cd /kwin/debs && dpkg -i --force-depends $(ls *.deb | grep -v -e dbgsym -e "\-dev_" ) > /kwin/teste/instalar.log 2>&1; \
            dpkg-query -W -f="\${Version}\n" kwin-wayland' < /dev/null
    fi
    rm -rf "$R/var/tmp/kwin-teste"; mkdir -p "$R/var/tmp/kwin-teste/run" "$R/var/tmp/kwin-teste/home"; chmod 700 "$R/var/tmp/kwin-teste/run"
    chroot "$R" /usr/bin/env -i HOME=/var/tmp/kwin-teste/home XDG_RUNTIME_DIR=/var/tmp/kwin-teste/run \
        LANG=C.UTF-8 PATH=/usr/bin:/bin XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=KDE LIBGL_ALWAYS_SOFTWARE=1 \
        NOME="$nome" dbus-run-session bash /kwin/teste/sessao.sh < /dev/null
    ls "$W/teste/$nome"-*.png 2>/dev/null
    ;;
esac
