#!/usr/bin/env bash
# Gurim OS — recompila a libKirigamiTemplates e a libKirigamiControls com a correção das
# janelas em branco do Plasma (configuração de widgets, "Obter novos...", Configurações).
#
# Por quê: com o Qt 6.10 o handler `onActiveValueChanged` do DrawerHandle.qml/HandleButton.qml
# é recusado ("not available due to component versioning") e a partir do Kirigami 6.24 o Qt
# carrega a cópia desses arquivos embutida (comprimida) na biblioteca, não a do disco: corrigir
# o disco (corrigir-kirigami) não basta. Aqui o código-fonte da MESMA versão instalada é
# corrigido pelo corrigir-kirigami --fonte e só essas duas bibliotecas são compiladas.
#
# Roda dentro do chroot do build (hook 25) ou em qualquer sistema com as dependências.
# Uso: compilar-kirigami.sh <kirigami-X.Y.Z.tar.xz> <pasta de saída> [corrigir-kirigami]
# Saída: <pasta>/libKirigamiTemplates.so.X.Y.Z, libKirigamiControls.so.X.Y.Z, versao
set -euo pipefail
TAR=$1
SAIDA=$2
CORRIGIR=${3:-/usr/lib/gurim/corrigir-kirigami}
ver=$(dpkg-query -W -f='${Version}' libkirigami6 | sed 's/-[^-]*$//')
[[ -n $ver ]] || { echo "ERRO: libkirigami6 não instalada"; exit 1; }
[[ $(basename "$TAR") == "kirigami-$ver.tar.xz" ]] \
    || { echo "ERRO: o código precisa ser da versão instalada (kirigami-$ver.tar.xz), veio $(basename "$TAR")"; exit 1; }

W=$(mktemp -d /tmp/gurim-kirigami.XXXXXX)
trap 'rm -rf "$W"' EXIT
tar xf "$TAR" -C "$W"
F=$W/kirigami-$ver
python3 "$CORRIGIR" --fonte "$F"
# só as duas bibliotecas: as traduções já vêm do pacote do Ubuntu (e pediriam o Qt Linguist)
sed -i 's/^ecm_install_po_files_as_qm(poqm)/# &  (Gurim: traduções vêm do pacote)/' "$F/CMakeLists.txt"

cmake -S "$F" -B "$W/build" -G "Unix Makefiles" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
    -DKDE_INSTALL_LIBDIR=lib/x86_64-linux-gnu -DKDE_INSTALL_QMLDIR=lib/x86_64-linux-gnu/qt6/qml \
    -DBUILD_TESTING=OFF -DBUILD_EXAMPLES=OFF -DBUILD_QCH=OFF > "$W/cmake.log" 2>&1 \
    || { tail -40 "$W/cmake.log"; exit 1; }
cmake --build "$W/build" -j "$(nproc)" --target KirigamiTemplates KirigamiControls > "$W/make.log" 2>&1 \
    || { tail -40 "$W/make.log"; exit 1; }

mkdir -p "$SAIDA"
for lib in libKirigamiTemplates libKirigamiControls; do
    arq=$(find "$W/build" -name "$lib.so.$ver" -type f | head -1)
    [[ -n $arq ]] || { echo "ERRO: $lib.so.$ver não gerada"; exit 1; }
    soname=$(objdump -p "$arq" | awk '/SONAME/ {print $2}')
    [[ $soname == "$lib.so.6" ]] || { echo "ERRO: $lib com SONAME inesperado: $soname"; exit 1; }
    install -m644 "$arq" "$SAIDA/$lib.so.$ver"
    strip --strip-unneeded "$SAIDA/$lib.so.$ver"
done
echo "$ver" > "$SAIDA/versao"
echo "Kirigami $ver corrigido: $(ls "$SAIDA" | tr '\n' ' ')"
