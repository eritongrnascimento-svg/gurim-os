#!/bin/bash
# No servidor, sem root: gera os .deb da rodada em partes paralelas. A fonte já foi conferida por hash.
B=$HOME/pacotes-2212; P=$B/Codex/os; K=$P/tools/pacotes; export XDG_RUNTIME_DIR=$B/tmp TMPDIR=$B/tmp LC_ALL=C.UTF-8 SOURCE_DATE_EPOCH=1797915600
mkdir -p $B/{bruto,final,tmp,log,bin}; mkdir -p $P/pacotes-prontos; umask 022
R=$HOME/ilha/raiz; [[ $1 == gpu ]] && R=$HOME/gurim-gpu/raiz; L=$R/usr/lib/x86_64-linux-gnu
export PKG_CONFIG_LIBDIR=$L/pkgconfig:$R/usr/share/pkgconfig:/usr/lib/x86_64-linux-gnu/pkgconfig:/usr/share/pkgconfig PKG_CONFIG_SYSROOT_DIR=$R
fim() { for d in "$@"; do bash $K/acabar.sh "$d" $B/final || echo "FALHOU $d"; done; }
case $1 in
python)
  cd $P; for a in agenda calculadora certificados player fotos leitor pendrive; do bash tools/empacotar-$a.sh >$B/log/$a.log 2>&1 || { echo "FALHOU $a"; tail -5 $B/log/$a.log; }; done
  bash tools/empacotar-comum.sh; find . -name 'gurim-*.deb' -newer $K/acabar.sh -not -name 'gurim-gpu*' -exec cp {} $B/bruto/ \;
  fim $B/bruto/gurim-{comum,agenda,calculadora,certificados,player,fotos,leitor,pendrive}_*.deb ;;
colab)
  cd $P/apps-colaborador; bash empacotar.sh gurim-bloco gurim-captura >$B/log/colab.log 2>&1 || tail $B/log/colab.log; fim pacotes/*.deb ;;
nativos)
  cat > $B/bin/pkg-config <<C
#!/bin/bash
LD_LIBRARY_PATH=$L exec $R/usr/bin/pkgconf "\$@"
C
  printf '#!/bin/bash\nLD_LIBRARY_PATH=%s exec %s/usr/bin/wayland-scanner "$@"\n' $L $R > $B/bin/wayland-scanner; chmod +x $B/bin/*
  export PATH=$B/bin:$PATH LIBRARY_PATH=$L
  cd $P; bash apps/gurim-effects/empacotar.sh $B/bruto >$B/log/effects.log 2>&1 || tail $B/log/effects.log
  bash tools/empacotar-emojis.sh >$B/log/emojis.log 2>&1 || tail $B/log/emojis.log; cp $(find pacotes-prontos -name 'gurim-emojis*') $B/bruto/
  fim $B/bruto/gurim-{effects,emojis}_*.deb ;;
icones)
  cp -r $P/apps/gurim-icones $B/tmp/gurim-icones-1.0.3; cd $B/tmp/gurim-icones-1.0.3; chmod 755 debian/rules; dpkg-buildpackage -us -uc >$B/log/icones.log 2>&1 || tail $B/log/icones.log; cp ../gurim-icones_1.0.3_all.deb $B/final/ ;;
update)
  cd $P/testes/publicacao/gurim-update-1.6.0/fonte; bash empacotar.sh >$B/log/update.log 2>&1; tail -3 $B/log/update.log; cp dist/gurim-update_1.6.0_all.deb $B/final/ ;;
ilha)
  mkdir -p $B/bi; cat > $B/bi/cmake <<C
#!/bin/bash
export PATH=$R/usr/bin:$R/usr/lib/qt6/bin:\$PATH LD_LIBRARY_PATH=$L:$L/pulseaudio CMAKE_ROOT=$(ls -d $R/usr/share/cmake-*|head -1)
m=(); [[ \$1 == -S ]] && m=(-G Ninja -DCMAKE_PREFIX_PATH=$R/usr -DCMAKE_FIND_ROOT_PATH=$R -DCMAKE_LIBRARY_PATH=$L -DCMAKE_INCLUDE_PATH=$R/usr/include "-DCMAKE_CXX_FLAGS=-isystem $R/usr/include -isystem $R/usr/include/x86_64-linux-gnu -ffile-prefix-map=$B=." "-DCMAKE_EXE_LINKER_FLAGS=-L$L -Wl,-rpath-link,$L -Wl,-rpath-link,$L/pulseaudio")
exec nice $R/usr/bin/cmake "\$@" "\${m[@]}"
C
  # as dependências são as da gurim7; a conferência compara as bibliotecas e os símbolos usados
  printf '#!/bin/bash\necho "shlibs:Depends=%s"\n' "$(sed 's/, qml6-module-qtquick,.*//' $B/ilha7.depends)" > $B/bi/dpkg-shlibdeps; chmod +x $B/bi/*
  cd $P; PATH=$B/bi:$PATH bash tools/empacotar-ilha.sh $B/bruto > $B/log/ilha.log 2>&1 || tail -20 $B/log/ilha.log; cp $B/bruto/ilha_*.deb $B/final/ ;;
gpu)
  # o Qt grava esta data dentro do programa (ícones embutidos): tem de ser a do changelog, como no acabar.sh
  export SOURCE_DATE_EPOCH=$(date -d "$(sed -n 's/^ -- .*>  //p' $K/gurim-gpu.changelog | head -1)" +%s)
  cd $B; export PATH=$R/usr/bin:$R/usr/lib/qt6/bin:$PATH
  LD_LIBRARY_PATH=$L CMAKE_ROOT=$(ls -d $R/usr/share/cmake-*|head -1) bash -c 'cmake -G Ninja -S gpu -B gb -DCMAKE_BUILD_TYPE=Release -DGPUPRO_GURIM=ON -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_SKIP_RPATH=ON -DCMAKE_PREFIX_PATH='$R'/usr -DCMAKE_FIND_ROOT_PATH='$R' -DCMAKE_LIBRARY_PATH='$L' -DCMAKE_INCLUDE_PATH='$R'/usr/include -DVulkan_INCLUDE_DIR='$R'/usr/include -DVulkan_LIBRARY='$L'/libvulkan.so "-DCMAKE_CXX_FLAGS=-isystem '$R'/usr/include -isystem '$R'/usr/include/x86_64-linux-gnu -ffile-prefix-map='$B'=." "-DCMAKE_EXE_LINKER_FLAGS=-L'$L' -Wl,-rpath-link,'$L'" && nice ninja -C gb -j 6' > log/gpu.log 2>&1 || tail log/gpu.log
  /bin/bash $K/empacotar-gpu.sh gpu gb bruto $P/pacotes-prontos/gurim-gpu_1.0.0+gurim3_amd64.deb; fim bruto/gurim-gpu_*.deb ;;
esac
echo "FIM $1"
