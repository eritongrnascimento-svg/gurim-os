#!/usr/bin/env bash
# Prévia da Ilha SEM sudo e sem tocar na sessão do PC: um chroot do rootfs da 0.3.3 (extraído no disco D,
# em testes/rootfs-previa) dentro de um namespace de usuário (unshare -r). Lá dentro:
#   fase "deps":     instala as ferramentas de compilação (apt, só no rootfs da prévia)
#   fase "compilar": compila a Ilha em /usr do rootfs da prévia
#   fase "foto":     abre um KWin virtual (fora da tela), o plasmashell do Gurim e a Ilha, e fotografa
#                    a tela virtual com o spectacle -> testes/previa/
# Uso: bash tools/previa-ilha-sem-root.sh deps|compilar|foto [ilharc]
set -uo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
R=$P/testes/rootfs-previa
OUT=$P/testes/previa
mkdir -p "$OUT"
[[ -x $R/usr/bin/dpkg ]] || { echo "rootfs da prévia não encontrado em $R"; exit 1; }
fase=${1:?fase: deps, compilar ou foto}

if [[ ${DENTRO_DO_NS:-} != 1 ]]; then
    exec unshare -r -m -p -f --kill-child env DENTRO_DO_NS=1 bash "$0" "$@"
fi

# ---------------------------------------------------------------- dentro do namespace (root falso)
mount --rbind /dev "$R/dev"
# Sem a placa de vídeo: o KWin virtual desenha por software (llvmpipe), nada passa pela GPU do PC
mount -t tmpfs tmpfs "$R/dev/dri"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
mkdir -p "$R/codigo-ilha" "$R/saida"
# ILHA_CODIGO: a pasta do código (padrão: ilha-gurim, o branch gurim da reformulação)
mount --bind "${ILHA_CODIGO:-$P/../../Gurim Shell/ilha-gurim}" "$R/codigo-ilha"
mount --bind "$OUT" "$R/saida"
cp -L /etc/resolv.conf "$R/run/resolv.conf.previa" 2>/dev/null
[[ -L $R/etc/resolv.conf || -e $R/etc/resolv.conf ]] && cp --remove-destination -L /etc/resolv.conf "$R/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"; chmod 755 "$R/usr/sbin/policy-rc.d"

dentro() { chroot "$R" /usr/bin/env -i HOME=/root LANG=pt_BR.UTF-8 LC_ALL=C.UTF-8 TERM=dumb \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive "$@"; }
APT=(apt-get -o APT::Sandbox::User=root -o Dpkg::Options::=--force-unsafe-io -y -q --no-install-recommends)

case "$fase" in
deps)
    dentro "${APT[@]}" update < /dev/null 2>&1 | tail -2
    deps=$(awk '/^DEPS=\(/,/\)$/' "$P/hooks/70-ilha.sh" | sed 's/^DEPS=(//; s/)$//')
    # shellcheck disable=SC2086
    dentro "${APT[@]}" install $deps qt6-wayland-dev < /dev/null 2>&1 | tail -5
    ;;
traducoes)
    # Acrescenta aos .ts os textos novos (alvo atualizar_traducoes da Ilha), na pasta de testes.
    dentro sh -c 'cmake --build /var/tmp/ilha-testes --target atualizar_traducoes > /var/tmp/ilha-ts.log 2>&1' < /dev/null \
        && echo "traduções atualizadas" || { tail -20 "$R/var/tmp/ilha-ts.log"; exit 1; }
    ;;
host)
    # Compila para o ~/.local do usuário (mesmo Qt/KF do host) e instala em /saida/host-instalacao
    # (testes/previa/host-instalacao), para copiar depois para o ~/.local de verdade.
    dentro sh -c "cmake -S /codigo-ilha -B /var/tmp/ilha-host -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
        -DCMAKE_INSTALL_PREFIX=${PREFIXO_HOST:?} > /var/tmp/ilha-host-cmake.log 2>&1 \
        && nice -n 19 cmake --build /var/tmp/ilha-host -j 4 > /var/tmp/ilha-host-build.log 2>&1 \
        && rm -rf /saida/host-instalacao && DESTDIR=/saida/host-instalacao cmake --install /var/tmp/ilha-host \
        > /var/tmp/ilha-host-install.log 2>&1" < /dev/null \
        && echo "compilou para o host" || { tail -30 "$R/var/tmp/ilha-host-build.log" "$R/var/tmp/ilha-host-cmake.log"; exit 1; }
    ;;
voo)
    # O botão de instalar da live (gurim-instalar-live, já compilado pela fase "compilar"): fotos do voo
    # fora da tela em testes/previa/voo/.
    rm -rf "$OUT/voo"; mkdir -p "$OUT/voo"
    dentro env QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software GURIM_INSTALAR_FOTOS=/saida/voo \
        /usr/bin/gurim-instalar-live > "$OUT/voo/voo.log" 2>&1 < /dev/null
    ls "$OUT/voo"
    ;;
compilar)
    dentro sh -c 'cmake -S /codigo-ilha -B /var/tmp/ilha-build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
        -DCMAKE_INSTALL_PREFIX=/usr > /var/tmp/ilha-cmake.log 2>&1 \
        && nice -n 19 cmake --build /var/tmp/ilha-build -j 2 > /var/tmp/ilha-build.log 2>&1 \
        && cmake --install /var/tmp/ilha-build > /var/tmp/ilha-install.log 2>&1' < /dev/null \
        && echo "compilou" || { tail -30 "$R/var/tmp/ilha-build.log" "$R/var/tmp/ilha-cmake.log"; exit 1; }
    ;;
um-teste)
    # Um teste só da suíte (já configurada pela fase testes): um-teste <alvo> [função] [arquivo.png]
    # Com o arquivo, ILHA_SALVAR_IMAGEM grava a foto em /saida e ILHA_FOTO_GURIM liga o visual Gurim.
    alvo=$2; funcao=${3:-}; foto=${4:-}
    dentro sh -c "nice -n 19 cmake --build /var/tmp/ilha-testes --target $alvo -j 4 > /var/tmp/ilha-um-teste-build.log 2>&1 \
        && cd /var/tmp/ilha-testes && bin=\$(find . -name $alvo -type f -perm -u+x | head -1) \
        && ILHA_FOTO_GURIM=1 ${ILHA_FUNDO:+ILHA_FUNDO=$ILHA_FUNDO} ${foto:+ILHA_SALVAR_IMAGEM=/saida/$foto} QT_QPA_PLATFORM=offscreen \$bin $funcao > /saida/um-teste.log 2>&1" < /dev/null
    tail -15 "$OUT/um-teste.log" 2>/dev/null || tail -20 "$R/var/tmp/ilha-um-teste-build.log"
    ;;
ctest)
    # Um teste pelo ctest (os de barramento D-Bus privado precisam dele): ctest <alvo>
    alvo=$2
    dentro sh -c "nice -n 19 cmake --build /var/tmp/ilha-testes --target $alvo -j 4 > /var/tmp/ilha-um-teste-build.log 2>&1 \
        && cd /var/tmp/ilha-testes && ctest -R '^$alvo\$' --output-on-failure > /saida/um-teste.log 2>&1" < /dev/null
    tail -25 "$OUT/um-teste.log" 2>/dev/null || tail -20 "$R/var/tmp/ilha-um-teste-build.log"
    ;;
testes)
    # A suíte da Ilha (fora da tela). Aqui o "root" é falso (namespace): o teste do instalar.sh, que
    # recusa root, falha por isso e não conta.
    dentro "${APT[@]}" install qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qttest \
        qml6-module-org-kde-desktop kimageformat6-plugins dbus-daemon < /dev/null > /dev/null 2>&1
    dentro sh -c 'cmake -S /codigo-ilha -B /var/tmp/ilha-testes -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
        > /var/tmp/ilha-testes-cmake.log 2>&1 \
        && nice -n 19 cmake --build /var/tmp/ilha-testes -j 4 > /var/tmp/ilha-testes-build.log 2>&1 \
        && cd /var/tmp/ilha-testes && nice -n 19 ctest -j 4 --output-on-failure > /saida/ctest.log 2>&1' < /dev/null
    tail -25 "$OUT/ctest.log" 2>/dev/null || tail -30 "$R/var/tmp/ilha-testes-build.log"
    ;;
foto)
    ilharc=${2:-}
    rm -rf "$R/var/tmp/previa"; mkdir -p "$R/var/tmp/previa/run" "$R/var/tmp/previa/home/.config"
    chmod 700 "$R/var/tmp/previa/run"
    cp -a "$R/etc/skel/." "$R/var/tmp/previa/home/" 2>/dev/null
    [[ -n $ilharc ]] && cp "$ilharc" "$R/var/tmp/previa/home/.config/ilharc"
    cp "$P/tools/previa-sessao.sh" "$R/var/tmp/previa/sessao.sh"
    cp "$P/tools/previa-captura.py" "$R/var/tmp/previa/captura.py"
    cp "$P/tools/previa-sway.sh" "$R/var/tmp/previa/sway.sh"
    cp "$P/tools/previa-decoracao.sh" "$R/var/tmp/previa/decoracao.sh"
    chroot "$R" /usr/bin/env -i HOME=/var/tmp/previa/home XDG_RUNTIME_DIR=/var/tmp/previa/run \
        LANG=pt_BR.UTF-8 PATH=/usr/bin:/bin XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=KDE \
        KDE_FULL_SESSION=true XDG_SESSION_DESKTOP=KDE LIBGL_ALWAYS_SOFTWARE=1 \
        TEMAS="${TEMAS:-}" ESPERA_KCM="${ESPERA_KCM:-25}" NOME="${NOME:-tela}" CLIQUES="${CLIQUES:-}" ESPERA_ILHA="${ESPERA_ILHA:-15}" \
        dbus-run-session bash "/var/tmp/previa/${SESSAO:-sway}.sh" < /dev/null
    ;;
esac
rm -f "$R/usr/sbin/policy-rc.d"
