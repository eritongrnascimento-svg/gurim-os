#!/bin/bash
# Compila o gurim-tradutor (motor de tradução da Gurim Captura) a partir do código fixado abaixo. Sem root.
# Uso: compilar.sh SAIDA   Precisa de git, g++, cmake, ninja, libpcre2-dev e zlib1g-dev.
# FERRAMENTAS=<pasta/usr> usa cmake, ninja e pcre2 de uma pasta em vez dos do sistema.
set -euo pipefail
AQUI=$(cd "$(dirname "$(readlink -f "$0")")" && pwd); SAIDA=$(readlink -m "$1")
REPO=https://github.com/browsermt/bergamot-translator.git; COMMIT=9271618ebbdc5d21ac4dc4df9e72beb7ce644774
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cd "$T"
F=${FERRAMENTAS:-/usr}; L=$F/lib/$(gcc -print-multiarch)
[[ $F == /usr ]] || export PATH=$F/bin:$PATH LD_LIBRARY_PATH=$L CPATH=$F/include

git init -q fonte; cd fonte
git fetch -q --depth 1 "$REPO" "$COMMIT"; git checkout -q FETCH_HEAD
[[ $(git rev-parse HEAD) == "$COMMIT" ]]
git submodule update -q --init --recursive --depth 1        # os submódulos são fixados pelo próprio commit
cd ..

# mudanças no código original: o nosso programa e o que o GCC 15 passou a exigir
M=fonte/3rd_party/marian-dev
cp "$AQUI/gurim-tradutor.cpp" fonte/app/
printf 'add_executable(gurim-tradutor gurim-tradutor.cpp)\ntarget_link_libraries(gurim-tradutor PRIVATE bergamot-translator)\n' >> fonte/app/CMakeLists.txt
sed -i '0,/^#include/s//#include <cstdint>\n#include/' $M/src/microsoft/quicksand.h
# a zlib do sistema, que recebe correções, no lugar da cópia 1.2.11 embutida
sed -i '/TARGET_OBJECTS:zlib/d' $M/src/CMakeLists.txt
sed -i '/subdirectory(.\/zlib)/d; /include_directories(.\/zlib)/d' $M/src/3rd_party/CMakeLists.txt; rm -rf $M/src/3rd_party/zlib
grep -rlE '3rd_party/zlib/zlib.h' $M/src fonte/src | xargs sed -i -E 's#["<]3rd_party/zlib/zlib.h[">]#<zlib.h>#'
sed -i 's/-Werror\b//g' $M/CMakeLists.txt
sed -i 's/^project(bergamot_translator CXX C)/&\nadd_compile_options(-ffile-prefix-map=${CMAKE_SOURCE_DIR}=. -ffile-prefix-map=${CMAKE_BINARY_DIR}=. -fstack-protector-strong -D_FORTIFY_SOURCE=2)\nadd_link_options(-Wl,-z,relro,-z,now)/' fonte/CMakeLists.txt

cmake -S fonte -B obra -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_ARCH=x86-64-v2 -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DGIT_SUBMODULE=OFF -DUSE_MKL=OFF -DUSE_RUY=ON -DUSE_RUY_SGEMM=ON -DCOMPILE_CUDA=OFF -DUSE_STATIC_LIBS=ON -DUSE_DOXYGEN=OFF \
  -DCMAKE_PREFIX_PATH="$F" -DPCRE2_INCLUDE_DIR="$F/include" -DPCRE2_INCLUDE_DIRS="$F/include" \
  -DPCRE2_LIBRARIES="$L/libpcre2-8.a" -DPCRE2_LIBRARY="$L/libpcre2-8.a" -DCMAKE_CXX_FLAGS="-I$F/include" -DCMAKE_EXE_LINKER_FLAGS="-L$L -Wl,--as-needed" -DCMAKE_CXX_STANDARD_LIBRARIES=-lz > cmake.log 2>&1 || { tail -30 cmake.log; exit 1; }
# sem os caminhos da máquina dentro do programa
find obra -name build_info.cpp -exec sed -i "s#$F#/usr#g; s#$T#.#g" {} +
nice ninja -C obra -j "${NUCLEOS:-$(nproc)}" gurim-tradutor > ninja.log 2>&1 || { grep -m5 -E 'error: |undefined' ninja.log || tail -20 ninja.log; exit 1; }
mkdir -p "$SAIDA"; strip -o "$SAIDA/gurim-tradutor" obra/app/gurim-tradutor; chmod 755 "$SAIDA/gurim-tradutor"
if strings "$SAIDA/gurim-tradutor" | grep -qF "$T"; then echo "caminho da máquina dentro do programa"; exit 1; fi
sha256sum "$SAIDA/gurim-tradutor" | cut -c1-64
