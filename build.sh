#!/usr/bin/env bash
# Gurim OS — gera a ISO do Gurim OS (com a Ilha, a Shell do Gurim) a partir da ISO anterior.
# Projeto unificado em 12/12/2026: a antiga "Gurim Shell/beta" voltou para cá (docs/LEIAME-BUILD-COM-ILHA.md).
#
# Uso: sudo bash build.sh [etapas]
# Etapas: extrair chroot empacotar iso   (padrão: todas, nessa ordem)
#
# Variáveis opcionais:
#   ISO_BASE    ISO usada como base: a do Mint ou uma ISO do Gurim já pronta (ex.: a 0.2-alfa)
#   TRABALHO    pasta de trabalho dentro do WSL (ext4; nunca em /mnt)
#   SAIDA       onde a ISO final é gravada
#   COMPRESSAO  compressão do squashfs (padrão: a mesma da ISO base; "zstd" = build de teste rápido)
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Execute como root: wsl -u root -- bash build.sh"; exit 1; }

PROJETO=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
ISO_BASE=${ISO_BASE:-$PROJETO/dist/gurim-os-0.5.5-amd64.iso}
TRABALHO=${TRABALHO:-/var/lib/gurim-build}
# Fontes publicadas separadamente. Defina ILHA_SRC e GPU_PRO_SRC para os checkouts locais.
ILHA_SRC=${ILHA_SRC:-$PROJETO/ilha-gurim}
SAIDA=${SAIDA:-$PROJETO/dist}
VERSAO=${VERSAO:-$(cat "$PROJETO/VERSION")}
COMPRESSAO=${COMPRESSAO:-}
PACOTES_COMPILADOS_SAIDA=${PACOTES_COMPILADOS_SAIDA:-$PROJETO/pacotes-compilados}

# No servidor, toda remoção fica confinada ao workspace descartável do job. A fonte
# entra por mount somente leitura; artefatos e pacotes saem para staging separado.
if [[ ${GURIM_SERVER_BUILD:-0} == 1 ]]; then
    [[ $TRABALHO =~ ^/srv/gurim/build/jobs/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/work$ ]] \
        || { echo "TRABALHO fora do workspace permitido: $TRABALHO" >&2; exit 1; }
    JOB_ID=$(basename "$(dirname "$TRABALHO")")
    [[ $SAIDA == "/srv/gurim/build/jobs/$JOB_ID/out" ]] \
        || { echo "SAIDA fora do staging deste job: $SAIDA" >&2; exit 1; }
    [[ $ISO_BASE == "/srv/gurim/build/input/$JOB_ID/base.iso" ]] \
        || { echo "ISO_BASE fora da entrada somente leitura deste job: $ISO_BASE" >&2; exit 1; }
    [[ ${GPU_PRO_SRC:-} == "/srv/gurim/build/input/$JOB_ID/gpu-pro" && ${ILHA_SRC:-} == "/srv/gurim/build/input/$JOB_ID/ilha" ]] \
        || { echo "Fontes da Ilha/GPU PRO fora da entrada somente leitura deste job" >&2; exit 1; }
    [[ $PACOTES_COMPILADOS_SAIDA == "$SAIDA/pacotes-compilados" ]] \
        || { echo "Saída de pacotes fora do staging deste job" >&2; exit 1; }
    for p in "$TRABALHO" "$SAIDA" "/srv/gurim/build/input/$JOB_ID"; do
        [[ $(realpath -m -- "$p") == "$p" ]] \
            || { echo "Caminho do job contém symlink ou não é canônico: $p" >&2; exit 1; }
    done
fi

ISO_DIR=$TRABALHO/iso
ROOTFS=$TRABALHO/rootfs
ORIGINAL=$TRABALHO/original   # cópias de referência (manifestos da ISO base)
NOME_ISO="gurim-os-${VERSAO}-amd64.iso"
ROTULO="Gurim OS ${VERSAO}"

log()  { printf '\n\e[1;33m==> %s\e[0m\n' "$*"; }
erro() { printf '\e[1;31mERRO: %s\e[0m\n' "$*" >&2; exit 1; }

# etapa_extrair apaga ISO_DIR, ROOTFS e ORIGINAL. Recuse caminhos que possam
# apontar para o projeto, para a raiz do sistema ou para pastas-pai de trabalho.
[[ $TRABALHO == /* ]] || erro "TRABALHO deve ser um caminho absoluto."
TRABALHO_REAL=$(realpath -m -- "$TRABALHO")
PROJETO_REAL=$(realpath -m -- "$PROJETO")
case "$TRABALHO_REAL" in
    /|/var|/var/lib|"$PROJETO_REAL"|"$PROJETO_REAL"/*)
        erro "TRABALHO aponta para uma pasta protegida: $TRABALHO_REAL" ;;
esac
TRABALHO=$TRABALHO_REAL

# ---------------------------------------------------------------- chroot
montar_chroot() {
    mount --bind /dev "$ROOTFS/dev"
    mount --bind /dev/pts "$ROOTFS/dev/pts"
    mount -t proc proc "$ROOTFS/proc"
    mount -t sysfs sysfs "$ROOTFS/sys"
    mount -t tmpfs tmpfs "$ROOTFS/run"
}

desmontar_chroot() {
    local m
    for m in run sys proc dev/pts dev; do
        mountpoint -q "$ROOTFS/$m" 2>/dev/null && umount -lf "$ROOTFS/$m"
    done
    return 0
}
# Desmonta ao sair, preservando o código de erro (senão uma falha parece sucesso)
trap 'rc=$?; desmontar_chroot; exit $rc' EXIT

no_chroot() {
    chroot "$ROOTFS" /usr/bin/env -i \
        HOME=/root USER=root LOGNAME=root LANG=C.UTF-8 TERM=dumb DEBIAN_FRONTEND=noninteractive \
        INCLUIR_PLASMA_DRAWER="${INCLUIR_PLASMA_DRAWER:-1}" \
        GURIM_ILHA_LIGADA="${GURIM_ILHA_LIGADA:-1}" \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        "$@" < /dev/null
    # stdin fora do terminal: com "sudo ... | tee", o apt/dpkg que tocava no terminal
    # era congelado pelo sistema (SIGTTOU/SIGTTIN) e o build parava sem erro.
}

# ---------------------------------------------------------------- etapas
etapa_extrair() {
    log "Extraindo $ISO_BASE"
    [[ -f $ISO_BASE ]] || erro "ISO base não encontrada: $ISO_BASE"
    [[ $(basename "$ISO_BASE") != "gurim-os-$VERSAO-amd64.iso" ]] || erro "a ISO nova teria o mesmo nome da base ($VERSAO): troque VERSION e NOME antes"
    desmontar_chroot
    # Nunca apagar o rootfs com algo montado dentro (um /dev do host montado ali seria apagado junto)
    if findmnt -rn -o TARGET | grep -q "^$ROOTFS/"; then
        erro "Ainda há pontos montados em $ROOTFS; desmonte antes de recomeçar."
    fi
    rm -rf "$ISO_DIR" "$ROOTFS" "$ORIGINAL"
    rm -f "$TRABALHO/rootfs-de-teste"
    mkdir -p "$ISO_DIR" "$ORIGINAL"

    xorriso -osirrox on -indev "$ISO_BASE" -extract / "$ISO_DIR" >/dev/null 2>&1
    chmod -R u+w "$ISO_DIR"
    cp "$ISO_DIR"/casper/filesystem.manifest* "$ISO_DIR/boot/grub/grub.cfg" "$ORIGINAL/"
    unsquashfs -s "$ISO_DIR/casper/filesystem.squashfs" > "$ORIGINAL/squashfs-info.txt"

    log "Descompactando o sistema (squashfs)"
    unsquashfs -q -f -d "$ROOTFS" "$ISO_DIR/casper/filesystem.squashfs"
    rm "$ISO_DIR/casper/filesystem.squashfs"
    echo "Sistema extraído em $ROOTFS ($(du -sh "$ROOTFS" | cut -f1))"
}

etapa_chroot() {
    log "Aplicando hooks no sistema"
    [[ -d $ROOTFS/etc ]] || erro "Rode a etapa 'extrair' primeiro."
    # O teste da Ilha (tools/testar-ilha-no-chroot.sh) deixa ferramentas e testes no rootfs
    [[ ! -e $TRABALHO/rootfs-de-teste || -n ${TESTE_ILHA:-} ]] \
        || erro "O rootfs foi usado pelo teste da Ilha: rode a etapa 'extrair' antes."
    montar_chroot

    # DNS dentro do chroot (restaurado no fim)
    # (se um build anterior abortou, o original já está guardado em .gurim)
    if [[ ! -e $ROOTFS/etc/resolv.conf.gurim && ! -L $ROOTFS/etc/resolv.conf.gurim ]]; then
        mv "$ROOTFS/etc/resolv.conf" "$ROOTFS/etc/resolv.conf.gurim"
    fi
    rm -f "$ROOTFS/etc/resolv.conf"
    cp -L /etc/resolv.conf "$ROOTFS/etc/resolv.conf"

    # Impede que pacotes iniciem serviços durante o build
    printf '#!/bin/sh\nexit 101\n' > "$ROOTFS/usr/sbin/policy-rc.d"
    chmod 755 "$ROOTFS/usr/sbin/policy-rc.d"

    # Hooks, listas e arquivos do projeto ficam em /tmp/gurim dentro do chroot
    rm -rf "$ROOTFS/tmp/gurim"
    mkdir -p "$ROOTFS/tmp/gurim"
    cp -r "$PROJETO/hooks" "$PROJETO/config" "$PROJETO/iso-overlay" \
          "$PROJETO/sistema" "$PROJETO/sistema-live" "$PROJETO/VERSION" "$PROJETO/tools" "$ROOTFS/tmp/gurim/"
    # NOME (opcional): nome da build ("Beta One Recovery"), visível no sistema e no menu da ISO
    [[ -f $PROJETO/NOME ]] && cp "$PROJETO/NOME" "$ROOTFS/tmp/gurim/"
    # Temas base (TailyaGTK) do tema Gurim Glass — fora do git, em temas/base
    [[ -d $PROJETO/temas ]] && cp -r "$PROJETO/temas" "$ROOTFS/tmp/gurim/"
    chown -R root:root "$ROOTFS/tmp/gurim"
    [[ -d $PROJETO/pacotes-prontos ]] && cp -r "$PROJETO/pacotes-prontos" "$ROOTFS/tmp/gurim/"
    [[ -d $PROJETO/apps ]] && cp -r "$PROJETO/apps" "$ROOTFS/tmp/gurim/"
    # Código do GPU-PRO: compilado contra o Qt desta base (o .deb do Ubuntu 24.04 não instala)
    GPU_PRO_SRC=${GPU_PRO_SRC:-$PROJETO/GPU-PRO}
    [[ -f $GPU_PRO_SRC/CMakeLists.txt ]] || erro "código do GPU-PRO não encontrado em $GPU_PRO_SRC"
    rsync -a --exclude .git --exclude build --exclude dist --exclude 'HISTORICO*' \
        "$GPU_PRO_SRC/" "$ROOTFS/tmp/gurim/apps/gpu-pro/"
    # Ilha: só o código (sem build/ de 9,6 GB, .git, .claude, graphify-out, .scratch)
    [[ -f $ILHA_SRC/CMakeLists.txt ]] || erro "código da Ilha não encontrado em $ILHA_SRC"
    rsync -a --delete --exclude .git --exclude build --exclude .claude --exclude graphify-out \
        --exclude .scratch --exclude __pycache__ --exclude '*.zip' \
        "$ILHA_SRC/" "$ROOTFS/tmp/gurim/apps/ilha/"
    { git -c safe.directory="*" -C "$ILHA_SRC" rev-parse --short HEAD | tr -d '\n'
      [[ -z $(git -c safe.directory="*" -C "$ILHA_SRC" status --porcelain 2>/dev/null) ]] || printf ' + mudanças sem commit'
    } > "$ROOTFS/tmp/gurim/apps/ilha/.commit" 2>/dev/null || true
    TERCEIROS=$TRABALHO/terceiros bash "$PROJETO/tools/baixar-terceiros.sh"
    mkdir -p "$ROOTFS/tmp/gurim/terceiros"
    rsync -a --exclude .git "$TRABALHO/terceiros/" "$ROOTFS/tmp/gurim/terceiros/"
    chown -R root:root "$ROOTFS/tmp/gurim"
    find "$ROOTFS/tmp/gurim" -type f -name '*.sh' -exec sed -i 's/\r$//' {} +
    find "$ROOTFS/tmp/gurim/config" -type f -exec sed -i 's/\r$//' {} +

    local hook
    for hook in "$ROOTFS"/tmp/gurim/hooks/[0-9]*.sh; do
        # SO_HOOKS="50 25" roda só esses (útil para testar um hook sem refazer tudo)
        if [[ -n ${SO_HOOKS:-} && " $SO_HOOKS " != *" $(basename "$hook" | cut -c1-2) "* ]]; then
            continue
        fi
        log "Hook $(basename "$hook")"
        # Em caso de falha, diz a linha e o comando (set -e sozinho sai calado)
        no_chroot bash -Eeuo pipefail -c \
            'trap '\''echo "ERRO em $(basename "$0") linha $LINENO: $BASH_COMMAND" >&2'\'' ERR; source "$0"' \
            "/tmp/gurim/hooks/$(basename "$hook")"
    done

    # Os .deb compilados na build (a Ilha) ficam à mão, para conferir e publicar no gurim-apt
    if compgen -G "$ROOTFS/tmp/gurim/compilados-ilha/*.deb" > /dev/null; then
        mkdir -p "$PACOTES_COMPILADOS_SAIDA"
        cp "$ROOTFS"/tmp/gurim/compilados-ilha/*.deb "$PACOTES_COMPILADOS_SAIDA/"
        if [[ ${GURIM_SERVER_BUILD:-0} != 1 && -n ${SUDO_UID:-} && -n ${SUDO_GID:-} ]]; then
            chown -R "$SUDO_UID:$SUDO_GID" "$PACOTES_COMPILADOS_SAIDA"
        fi
    fi
    rm -rf "$ROOTFS/tmp/gurim" "$ROOTFS/usr/sbin/policy-rc.d"
    rm -f "$ROOTFS/etc/resolv.conf"
    mv "$ROOTFS/etc/resolv.conf.gurim" "$ROOTFS/etc/resolv.conf" 2>/dev/null || true
    desmontar_chroot
}

etapa_empacotar() {
    # Trava: nunca gerar uma ISO sem o desktop (a 0.3-alfa saiu sem o Plasma e o build "passou")
    local p faltam=()
    for p in plasma-desktop plasma-workspace kwin-wayland sddm dolphin konsole systemsettings \
             gurim-captura plasma-nm plasma-pa xdg-desktop-portal-kde calamares gstreamer1.0-gtk3; do
        chroot "$ROOTFS" dpkg -s "$p" > /dev/null 2>&1 || faltam+=("$p")
    done
    (( ${#faltam[@]} == 0 )) || erro "Faltam pacotes essenciais no sistema: ${faltam[*]}"

    # Também vale para empacotamento separado e builds com SO_HOOKS.
    local verificar_audio
    verificar_audio=$(cat "$PROJETO/apps/gurim-effects/verificar-imagem.sh")
    desmontar_chroot
    montar_chroot
    no_chroot /bin/bash -c "$verificar_audio" \
        || erro "Integração do Gurim Effects incompleta"

    desmontar_chroot

    # Driver NVIDIA baixado pelo hook 34: sai do sistema e vai para o pool da ISO
    local nv=$ROOTFS/var/cache/gurim/nvidia-pool
    if [[ -d $nv ]]; then
        rm -rf "$ISO_DIR/pool/non-free/n/nvidia-gurim"
        mkdir -p "$ISO_DIR/pool/non-free/n/nvidia-gurim"
        mv "$nv"/*.deb "$ISO_DIR/pool/non-free/n/nvidia-gurim/"
        cp "$nv/SERIE" "$ISO_DIR/pool/non-free/n/nvidia-gurim/SERIE"
        rm -rf "$nv"
        echo "Driver NVIDIA no pool da ISO: $(du -sh "$ISO_DIR/pool/non-free/n/nvidia-gurim" | cut -f1)"
    fi

    log "Gerando manifestos"
    [[ -d $ROOTFS/etc ]] || erro "Sistema não extraído."
    desmontar_chroot

    chroot "$ROOTFS" dpkg-query -W --showformat='${Package}\t${Version}\n' \
        > "$ISO_DIR/casper/filesystem.manifest"
    # manifest-remove: pacotes que o instalador remove após instalar (só os que ainda existem)
    cut -f1 "$ISO_DIR/casper/filesystem.manifest" | sed 's/:amd64$//' | sort -u > "$TRABALHO/instalados.txt"
    awk -F'\t' 'NR==FNR{ok[$1]=1; next} {n=$1; sub(/:amd64$/,"",n)} ok[n]' \
        "$TRABALHO/instalados.txt" "$ORIGINAL/filesystem.manifest-remove" \
        > "$ISO_DIR/casper/filesystem.manifest-remove"
    du -sx --block-size=1 "$ROOTFS" | cut -f1 > "$ISO_DIR/casper/filesystem.size"

    # Kernel e initrd da sessão live = os do sistema (o initrd traz a animação de boot)
    cp -L "$ROOTFS/boot/vmlinuz" "$ISO_DIR/casper/vmlinuz"
    cp -L "$ROOTFS/boot/initrd.img" "$ISO_DIR/casper/initrd.lz"
    echo "initrd da ISO: $(du -h "$ISO_DIR/casper/initrd.lz" | cut -f1)"

    log "Limpando o pool de pacotes do instalador"
    limpar_pool

    local comp=$COMPRESSAO
    [[ -n $comp ]] || comp=$(awk '/^Compression/{print $2}' "$ORIGINAL/squashfs-info.txt")
    log "Compactando o sistema (squashfs, $comp) — esta é a parte demorada"
    # todos os núcleos e mais memória para a fila do mksquashfs (DESEMPENHO=1 vem do build-maximo.sh)
    local opcoes=(-noappend -comp "$comp" -b 1M -quiet -progress -processors "$(nproc)")
    [[ -n ${DESEMPENHO:-} ]] && opcoes+=(-mem 4G)
    [[ $comp == xz ]] && opcoes+=(-Xbcj x86)
    [[ $comp == zstd ]] && opcoes+=(-Xcompression-level 6)
    # SEM_DUPLICADOS=1: sem a busca por arquivos repetidos (na 0.3-alfa o mksquashfs 4.7.5 com xz
    # quebrou nela, "xz uncompress failed with error code 9", em pontos diferentes a cada vez)
    [[ -n ${SEM_DUPLICADOS:-} ]] && opcoes+=(-no-duplicates)
    mksquashfs "$ROOTFS" "$ISO_DIR/casper/filesystem.squashfs" "${opcoes[@]}"
}

# Remove do pool do instalador pacotes cujos apps foram retirados do sistema
# (ex.: thunderbird-locale-* sem o thunderbird) e regenera os índices.
limpar_pool() {
    local lista=$PROJETO/config/pool-remover.txt padrao removidos=0
    [[ -f $lista ]] || return 0
    while read -r padrao; do
        padrao=${padrao%%#*}; padrao=${padrao//[[:space:]]/}
        [[ -z $padrao ]] && continue
        while IFS= read -r -d '' deb; do
            rm -f "$deb"; removidos=$((removidos + 1))
        done < <(find "$ISO_DIR/pool" -type f -name "${padrao}_*.deb" -print0)
    done < <(sed 's/\r$//' "$lista")
    find "$ISO_DIR/pool" -type d -empty -delete
    echo "$removidos pacote(s) removido(s) do pool"

    local codinome comp
    codinome=$(basename "$(dirname "$(find "$ISO_DIR/dists" -name Release | head -1)")")
    ( cd "$ISO_DIR"
      for comp in main contrib non-free; do
          [[ -d pool/$comp ]] && mkdir -p "dists/$codinome/$comp/binary-amd64"
          [[ -d dists/$codinome/$comp/binary-amd64 ]] || continue
          if [[ -d pool/$comp ]]; then
              apt-ftparchive packages "pool/$comp" > "dists/$codinome/$comp/binary-amd64/Packages" 2>/dev/null
          else
              : > "dists/$codinome/$comp/binary-amd64/Packages"
          fi
          gzip -9nkf "dists/$codinome/$comp/binary-amd64/Packages"
      done
      apt-ftparchive \
          -o APT::FTPArchive::Release::Origin=Debian \
          -o APT::FTPArchive::Release::Label=Debian \
          -o APT::FTPArchive::Release::Suite="$codinome" \
          -o APT::FTPArchive::Release::Codename="$codinome" \
          -o APT::FTPArchive::Release::Architectures=amd64 \
          -o "APT::FTPArchive::Release::Components=main contrib non-free" \
          release "dists/$codinome" > "$TRABALHO/Release"
      mv "$TRABALHO/Release" "dists/$codinome/Release" )
}

# Copia iso-overlay/ (menus de boot, tema GRUB, splash do isolinux) por cima da ISO.
# @UUID@ = uuid do casper da ISO base (precisa bater com o initrd); @VERSAO@ = VERSION.
aplicar_overlay() {
    log "Aplicando identidade de boot (iso-overlay)"
    if [[ ! -f $ORIGINAL/grub.cfg ]]; then
        xorriso -osirrox on -indev "$ISO_BASE" -extract /boot/grub/grub.cfg "$ORIGINAL/grub.cfg" >/dev/null 2>&1
    fi
    local uuid
    uuid=$(grep -oPm1 'uuid=\K[0-9a-f-]{36}' "$ORIGINAL/grub.cfg") || erro "uuid do casper não encontrado"
    rsync -r --no-perms --no-owner --no-group "$PROJETO/iso-overlay/" "$ISO_DIR/"
    local titulo=$VERSAO
    [[ -s $PROJETO/NOME ]] && titulo=$(tr -d '\r\n' < "$PROJETO/NOME")
    sed -i "s/@UUID@/$uuid/g; s/@VERSAO@/$titulo/g" \
        "$ISO_DIR/boot/grub/grub.cfg" "$ISO_DIR/isolinux/live.cfg"
    sed -i 's/\r$//' "$ISO_DIR/boot/grub/grub.cfg" "$ISO_DIR/isolinux/live.cfg" \
        "$ISO_DIR/boot/grub/themes/gurim/theme.txt"
    echo "uuid do casper: $uuid"
}

etapa_iso() {
    log "Gerando a ISO $NOME_ISO"
    [[ -f $ISO_DIR/casper/filesystem.squashfs ]] || erro "Rode a etapa 'empacotar' primeiro."
    mkdir -p "$SAIDA"
    aplicar_overlay

    ( cd "$ISO_DIR"
      find . -type f ! -name md5sum.txt ! -path './isolinux/*' ! -path './boot/grub/efi.img' -print0 \
          | sort -z | xargs -0 md5sum > md5sum.txt )

    # Mesma estrutura de boot da ISO do Mint (BIOS via isolinux, UEFI via efi.img)
    # -iso-level 3: o filesystem.squashfs pode passar de 4 GiB (a 0.5.4 tem 4,2 GiB); o kernel lê arquivos
    # em várias partes (multi-extent) e o GRUB só abre o vmlinuz e o initrd
    xorriso -as mkisofs \
        -iso-level 3 \
        -V "$ROTULO" \
        -isohybrid-mbr "--interval:local_fs:0s-15s:zero_mbrpt,zero_gpt,zero_apm:$ISO_BASE" \
        -partition_cyl_align off -partition_offset 16 --mbr-force-bootable \
        -apm-block-size 2048 -iso_mbr_part_type 0x00 \
        -c /isolinux/boot.cat -b /isolinux/isolinux.bin \
        -no-emul-boot -boot-load-size 4 -boot-info-table \
        -eltorito-alt-boot -e /boot/grub/efi.img -no-emul-boot \
        -isohybrid-gpt-basdat -isohybrid-apm-hfsplus \
        -o "$SAIDA/$NOME_ISO" "$ISO_DIR" 2>&1 | grep -E 'Written|ERRO|FAILURE|SORRY' || true

    ( cd "$SAIDA" && sha256sum "$(basename "$NOME_ISO")" > "$(basename "$NOME_ISO").sha256" )
    log "Pronto: $SAIDA/$NOME_ISO ($(du -h "$SAIDA/$NOME_ISO" | cut -f1))"
    log "Assine as somas antes de publicar (como o seu usuário, fora do sudo): tools/assinar-iso.sh"
}

# ---------------------------------------------------------------- main
ETAPAS=("$@")
[[ ${#ETAPAS[@]} -gt 0 ]] || ETAPAS=(extrair chroot empacotar iso)
# Ferramentas do host (num Gurim recém-instalado faltavam xorriso e git, e o build parava calado)
faltam=()
for c in xorriso unsquashfs mksquashfs rsync git; do command -v "$c" >/dev/null || faltam+=("$c"); done
((${#faltam[@]} == 0)) || erro "Faltam no sistema: ${faltam[*]}. Instale: sudo apt install xorriso squashfs-tools rsync git"
mkdir -p "$TRABALHO"
for e in "${ETAPAS[@]}"; do
    declare -F "etapa_$e" >/dev/null || erro "Etapa desconhecida: $e"
    SECONDS=0
    "etapa_$e"
    echo "(etapa $e: ${SECONDS}s)"
done
