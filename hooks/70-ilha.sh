# Executado dentro do chroot. Cada build compila o checkout atual configurado em ILHA_SRC
# (copiado por build.sh para /tmp/gurim/apps/ilha) contra o
# Qt 6.10 / KDE Frameworks 6.24 desta base, empacota em .deb (pacote "ilha", em /usr) e instala.
# As ferramentas de compilação saem no fim, com a mesma conferência do hook 25.
# Idempotente: rodar de novo recompila e reinstala o pacote.
export DEBIAN_FRONTEND=noninteractive
ILHA_REVISAO=${ILHA_REVISAO:-gurim10}   # acima da última publicada no gurim-apt (gurim8)
I=/tmp/gurim/apps/ilha
B=/tmp/gurim/ilha-build
D=/tmp/gurim/ilha-deb
[[ -f $I/CMakeLists.txt ]] || { echo "ERRO: código da Ilha não encontrado em $I (ILHA_SRC no build.sh)"; exit 1; }

# Pacotes publicados: com a Ilha e o Effects em pacotes-prontos, a ISO leva os mesmos arquivos do gurim-apt (o hook 20 já
# os instalou). Recompilar daria outro conteúdo com o mesmo número de versão. GURIM_RECOMPILAR=1 volta a compilar.
prontos=1
for p in ilha gurim-effects; do
    f=(/tmp/gurim/pacotes-prontos/${p}_*.deb)
    [[ ${#f[@]} == 1 && -f ${f[0]} && $(dpkg-query -W -f='${db:Status-Status} ${Version}' "$p" 2>/dev/null) == "installed $(dpkg-deb -f "${f[0]}" Version)" ]] || prontos=0
done
if [[ $prontos == 1 && ${GURIM_RECOMPILAR:-0} != 1 ]]; then
    versao=$(dpkg-query -W -f='${Version}' ilha)
    echo "Ilha $versao e Effects $(dpkg-query -W -f='${Version}' gurim-effects): pacotes publicados, sem recompilar"
else
# A lista do instalar.sh da Ilha (família debian), só o que é preciso para compilar.
DEPS=(g++ make cmake pkg-config dpkg-dev extra-cmake-modules
      qt6-base-dev qt6-declarative-dev qt6-svg-dev qt6-multimedia-dev qt6-tools-dev qt6-l10n-tools
      liblayershellqtinterface-dev libkf6coreaddons-dev libkf6config-dev libkf6i18n-dev
      libkf6globalaccel-dev libkf6runner-dev kwayland-dev libkf6networkmanagerqt-dev libkf6bluezqt-dev libkf6pulseaudioqt-dev
      libkf6solid-dev libkf6calendarcore-dev libkf6holidays-dev libkf6guiaddons-dev
      libkf6windowsystem-dev libkf6kio-dev libpulse-dev libpipewire-0.3-dev libxcb1-dev)
# qt6-wayland-dev só existe em algumas versões (a biblioteca de cliente Wayland às vezes vem no base)
apt-cache show qt6-wayland-dev > /dev/null 2>&1 && DEPS+=(qt6-wayland-dev)

# A ISO base sai sem as listas do apt (hook 90): sem elas nada se instala.
apt-get update -q > /tmp/gurim/ilha-apt-update.log 2>&1 || { tail -20 /tmp/gurim/ilha-apt-update.log; exit 1; }
antes=$(dpkg-query -W -f='${binary:Package}\n' | sort)
apt-get install -y -q --no-remove --no-install-recommends "${DEPS[@]}" > /tmp/gurim/ilha-deps.log 2>&1 \
    || { tail -30 /tmp/gurim/ilha-deps.log; exit 1; }

# ------------------------------------------------------------ compilar
tarefas=$(nproc)
mem=$(awk '/^MemAvailable:/ { print int($2 / 1048576) }' /proc/meminfo 2>/dev/null) || mem=2
(( mem >= 1 )) || mem=1
(( tarefas <= mem )) || tarefas=$mem   # "make -j" sem limite esgota a memória (nota do instalar.sh)
rm -rf "$B" "$D"
{
    cmake -S "$I" -B "$B" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX=/usr
    cmake --build "$B" -j "$tarefas"
    DESTDIR="$D" cmake --install "$B"
} > /tmp/gurim/ilha.log 2>&1 || { tail -40 /tmp/gurim/ilha.log; exit 1; }

# A unidade do systemd do usuário vai para /usr/lib/systemd/user (onde o "systemctl --global" a acha)
mkdir -p "$D/usr/lib/systemd/user"
mv "$D/usr/share/systemd/user/ilha.service" "$D/usr/lib/systemd/user/ilha.service"
rmdir -p "$D/usr/share/systemd/user" 2>/dev/null || true
mkdir -p "$D/usr/share/doc/ilha"
cp "$I/LICENSE" "$I/README.md" "$D/usr/share/doc/ilha/"
cp "$I/src/desenho/fontes/LICENSE.txt" "$D/usr/share/doc/ilha/LICENSE-Inter.txt" 2>/dev/null || true

# ------------------------------------------------------------ .deb
versao=$(sed -nE 's/^project\(ilha VERSION ([0-9.]+).*/\1/p' "$I/CMakeLists.txt")
[[ -n $versao ]] || versao=0.1.0
commit=$(cat "$I/.commit" 2>/dev/null || true)
mkdir -p "$D/DEBIAN" "$B/debian"
# dpkg-shlibdeps tira as dependências das bibliotecas que o binário usa
echo "Source: ilha" > "$B/debian/control"
libs=$(cd "$B" && dpkg-shlibdeps -O "$D/usr/bin/ilha" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
[[ -n $libs ]] || { echo "ERRO: dpkg-shlibdeps não achou as dependências da Ilha"; exit 1; }
# Módulos QML que ela importa (QtQuick, Shapes, Templates, Effects, Dialogs, QtCore, Models) e o resto
# do que o instalar.sh pede para rodar (clima: geoclue; imagens: plugins de formato)
qml="qml6-module-qtquick, qml6-module-qtquick-shapes, qml6-module-qtquick-templates, qml6-module-qtquick-effects, qml6-module-qtquick-dialogs, qml6-module-qtcore, qml6-module-qtqml-models, qml6-module-qtqml-workerscript, qml6-module-qtquick-window"
extra="geoclue-2.0, qt6-image-formats-plugins, kdialog"
cat > "$D/DEBIAN/control" <<EOF
Package: ilha
Version: ${versao}~${ILHA_REVISAO}
Architecture: amd64
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: ${libs}, ${qml}, ${extra}
Recommends: kimageformat6-plugins, qml6-module-org-kde-desktop, kio-extras
Section: kde
Priority: optional
Homepage: https://gurimos.cloud
Description: Ilha: a Shell do Gurim OS (ilha no topo da tela e dock)
 Pílula no topo da tela com relógio, notificações, mídia, bandeja e central de
 controle, com o vidro do KWin e uma dock na borda de baixo. Plasma 6.6, Wayland.
EOF
# A linha do commit só quando ele é conhecido (linha vazia na descrição quebra o dpkg-deb)
[[ -z $commit ]] || echo " Código: branch gurim, commit ${commit}." >> "$D/DEBIAN/control"
saida=/tmp/gurim/compilados-ilha
rm -rf "$saida"; mkdir -p "$saida"
dpkg-deb --root-owner-group --build "$D" "$saida/ilha_${versao}~${ILHA_REVISAO}_amd64.deb" > /dev/null

# A Ilha e o Gurim Effects usam os mesmos cabeçalhos PipeWire.
# Este hook é comum à build completa e à incremental sobre a ISO anterior.
bash /tmp/gurim/apps/gurim-effects/empacotar.sh "$saida"

# ------------------------------------------------------------ tirar as ferramentas (mesma trava do hook 25)
novos=$(comm -13 <(echo "$antes") <(dpkg-query -W -f='${binary:Package}\n' | sort))
if [[ -n $novos ]]; then
    # shellcheck disable=SC2086
    apt-get purge -s -q $novos > /tmp/gurim/ilha-purge-sim.log 2>&1 \
        || { tail -30 /tmp/gurim/ilha-purge-sim.log; exit 1; }
    alem=$(LC_ALL=C comm -13 <(echo "$novos" | sed 's/:amd64$//' | LC_ALL=C sort -u) \
        <(awk '/^(Purg|Remv)/ {print $2}' /tmp/gurim/ilha-purge-sim.log | sed 's/:amd64$//' | LC_ALL=C sort -u))
    if [[ -n $alem ]]; then
        echo "ERRO: tirar as ferramentas de compilação da Ilha levaria junto: $(tr '\n' ' ' <<<"$alem")"
        exit 1
    fi
    # shellcheck disable=SC2086
    apt-get purge -y -q $novos > /tmp/gurim/ilha-purge.log 2>&1 \
        || { tail -30 /tmp/gurim/ilha-purge.log; exit 1; }
fi

apt-get install -y -q --no-remove --no-install-recommends "$saida"/*.deb > /tmp/gurim/ilha-instalar.log 2>&1 \
    || { tail -30 /tmp/gurim/ilha-instalar.log; exit 1; }

fi

bash /tmp/gurim/apps/gurim-effects/verificar-imagem.sh
# ------------------------------------------------------------ início com a sessão
# GURIM_ILHA_LIGADA=0 deixa a Ilha instalada mas desligada (o usuário liga com
# "systemctl --user enable --now ilha.service").
if [[ ${GURIM_ILHA_LIGADA:-1} == 1 ]]; then
    systemctl --global enable ilha.service
else
    systemctl --global disable ilha.service 2>/dev/null || true
fi
echo "Ilha ${versao} instalada; início com a sessão: ${GURIM_ILHA_LIGADA:-1}"
