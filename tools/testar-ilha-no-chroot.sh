#!/usr/bin/env bash
# Teste seguro da Ilha, sem tocar na sessão do PC: tudo dentro do rootfs da build beta
# (/var/lib/gurim-build, extraído da ISO base), nada instalado no sistema do host.
#   1. extrai a 0.3.3 (se ainda não extraída) e roda só o hook 70 pelo build.sh (o hook de verdade:
#      compila, empacota o .deb, tira as ferramentas e instala);
#   2. compila de novo COM os testes e roda a suíte da Ilha (fora da tela, D-Bus privado), como
#      usuário sem privilégios (nobody), e salva as imagens desenhadas pelos testes;
#   3. marca o rootfs como "de teste": o build.sh da beta recusa a etapa chroot até um novo "extrair".
# Saída: testes/ilha/ (relatório, logs, .deb e imagens).
# Uso:  sudo bash tools/testar-ilha-no-chroot.sh
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Rode com sudo: sudo bash $0"; exit 1; }
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
TRABALHO=${TRABALHO:-/var/lib/gurim-build}
RF=$TRABALHO/rootfs
OUT=$P/testes/ilha
mkdir -p "$OUT"
exec > >(tee "$OUT/teste.log") 2>&1
echo "== $(date '+%d/%m/%Y %H:%M') teste da Ilha no chroot ($RF)"

# ---------------------------------------------------------------- 1. o hook de verdade
if [[ ! -x $RF/usr/bin/dpkg || -e $TRABALHO/rootfs-de-teste ]]; then
    TRABALHO=$TRABALHO bash "$P/build.sh" extrair || { echo "FALHA: extrair"; exit 1; }
fi
TRABALHO=$TRABALHO TESTE_ILHA=1 SO_HOOKS="70" bash "$P/build.sh" chroot || { echo "FALHA: hook 70"; exit 1; }
touch "$TRABALHO/rootfs-de-teste"
chroot "$RF" dpkg -s ilha | sed -n '1,/^Description/p'
cp "$P"/pacotes-compilados/ilha_*.deb "$OUT/" 2>/dev/null || true
ls "$RF/etc/systemd/user/graphical-session.target.wants/ilha.service" && echo "início com a sessão: ligado"
chroot "$RF" ldd /usr/bin/ilha | grep "not found" && echo "FALHA: biblioteca faltando"

# ---------------------------------------------------------------- 2. a suíte de testes
MONT=()
desmontar() { local i; for ((i = ${#MONT[@]} - 1; i >= 0; i--)); do umount -l "${MONT[i]}" 2>/dev/null; done; }
trap desmontar EXIT
mount --bind /dev "$RF/dev"; MONT+=("$RF/dev")
mount --bind /dev/pts "$RF/dev/pts"; MONT+=("$RF/dev/pts")
mount -t proc proc "$RF/proc"; MONT+=("$RF/proc")
mount -t sysfs sysfs "$RF/sys"; MONT+=("$RF/sys")
mount -t tmpfs tmpfs "$RF/run"; MONT+=("$RF/run")
[[ -e $RF/etc/resolv.conf.teste ]] || mv "$RF/etc/resolv.conf" "$RF/etc/resolv.conf.teste"
cp -L /etc/resolv.conf "$RF/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$RF/usr/sbin/policy-rc.d"; chmod 755 "$RF/usr/sbin/policy-rc.d"

T=/tmp/ilha-testes
rm -rf "$RF$T"; mkdir -p "$RF$T/home" "$RF$T/imagens"
rsync -a --exclude .git --exclude build --exclude .claude --exclude graphify-out --exclude .scratch \
    --exclude __pycache__ "$P/../../Gurim Shell/ilha-gurim/" "$RF$T/codigo/"
no_chroot() { chroot "$RF" /usr/bin/env -i HOME=/root LANG=C.UTF-8 PATH=/usr/sbin:/usr/bin:/sbin:/bin \
    DEBIAN_FRONTEND=noninteractive "$@" < /dev/null; }
DEPS="g++ make cmake pkg-config extra-cmake-modules qt6-base-dev qt6-declarative-dev qt6-svg-dev
 qt6-multimedia-dev qt6-tools-dev qt6-l10n-tools liblayershellqtinterface-dev libkf6coreaddons-dev
 libkf6config-dev libkf6i18n-dev libkf6globalaccel-dev libkf6runner-dev kwayland-dev libkf6networkmanagerqt-dev libkf6bluezqt-dev
 libkf6pulseaudioqt-dev libkf6solid-dev libkf6calendarcore-dev libkf6holidays-dev libkf6guiaddons-dev
 libkf6windowsystem-dev libkf6kio-dev libpulse-dev libpipewire-0.3-dev qml6-module-qtquick-controls
 qml6-module-qtquick-layouts qml6-module-qttest qml6-module-org-kde-desktop kimageformat6-plugins
 python3 dbus-daemon fonts-dejavu-core"
echo "== dependências dos testes"
# shellcheck disable=SC2086
no_chroot apt-get install -y -q --no-remove --no-install-recommends $DEPS > "$OUT/deps.log" 2>&1 \
    || { tail -20 "$OUT/deps.log"; echo "FALHA: dependências"; }
chown -R 65534:65534 "$RF$T"
como_nobody() { chroot --userspec=65534:65534 "$RF" /usr/bin/env -i HOME=$T/home LANG=C.UTF-8 \
    PATH=/usr/bin:/bin "$@" < /dev/null; }
echo "== compilando com os testes"
tarefas=$(nproc); mem=$(awk '/^MemAvailable:/ { print int($2 / 1048576) }' /proc/meminfo)
(( mem >= 1 )) || mem=1; (( tarefas <= mem )) || tarefas=$mem
como_nobody sh -c "cmake -S $T/codigo -B $T/build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
    && cmake --build $T/build -j $tarefas" > "$OUT/compilar.log" 2>&1 \
    || { tail -30 "$OUT/compilar.log"; echo "FALHA: compilar com os testes"; exit 1; }
echo "== rodando a suíte (ctest)"
como_nobody sh -c "cd $T/build && ctest --output-on-failure -j $tarefas" > "$OUT/ctest.log" 2>&1
tail -6 "$OUT/ctest.log"

echo "== imagens"
B=$T/build/tests/imagem
como_nobody sh -c "cd $B && export QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
    XDG_CONFIG_HOME=$T/cfg XDG_DATA_HOME=$T/dados XDG_CACHE_HOME=$T/cache;
    ILHA_SALVAR_IMAGEM=$T/imagens/pilula.png ./teste_imagem;
    ILHA_SALVAR_IMAGEM=$T/imagens/configuracoes.png ./teste_configuracoes;
    mkdir -p $T/imagens/aparencia; ILHA_SALVAR_IMAGEM=$T/imagens/aparencia ./teste_aparencia_imagem;
    ILHA_SALVAR_IMAGEM=$T/imagens/central ./teste_central_sistema_imagem" > "$OUT/imagens.log" 2>&1
rm -rf "$OUT/imagens"; cp -r "$RF$T/imagens" "$OUT/imagens"
ls -R "$OUT/imagens" | head -40

rm -f "$RF/usr/sbin/policy-rc.d" "$RF/etc/resolv.conf"
mv "$RF/etc/resolv.conf.teste" "$RF/etc/resolv.conf"
chown -R "${SUDO_UID:-1000}:${SUDO_GID:-1000}" "$OUT"
echo "== fim. Relatório em $OUT. O rootfs ficou marcado como de teste: a build beta começa por 'extrair'."
