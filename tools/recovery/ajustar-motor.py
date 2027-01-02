#!/usr/bin/python3
"""Ajusta uma cópia do gurim-atualizar-sistema (Gurim Update 1.6.4) para trabalhar dentro do Gurim Recovery.

  ajustar-motor.py ARQUIVO     (muda o arquivo; para com erro se o original não for o esperado)
"""
import sys
p=sys.argv[1]; t=open(p).read()
def tr(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:70]); t=t.replace(a,b)
tr('''ao_vivo() { grep -qw 'boot=casper' /proc/cmdline; }
''','''# No Gurim Recovery o sistema instalado também está parado, como no pendrive
ao_vivo() { [[ ${GURIM_RECOVERY:-} == 1 ]] || grep -qw 'boot=casper' /proc/cmdline; }
andamento() { ((INTERFACE)) && echo "@@$*" >&8 2>/dev/null || true; }
''')
tr('''        --iso) ISO=''','''        --baixado) BAIXADO=${2:?}; shift ;;          # Gurim Recovery: já baixado e conferido por ele
        --iso-baixada) ISO=$(readlink -f "${2:?}"); ISO_CONFERIDA=1; shift ;;
        --concluir-troca) ACAO=concluir ;;
        --iso) ISO=''')
tr('''PONTO="" SEM_CONFERIR=0
''','''PONTO="" SEM_CONFERIR=0 BAIXADO="" ISO_CONFERIDA=0
''')
tr('''case $ACAO in
    resgatar)''','''# ------------------------------------------------------------------ pelo Gurim Recovery (Btrfs e EXT4, sistema parado)
# Tudo é preparado ao lado (@novo ou /.gurim-ext4) e só no fim os dois trocam de lugar, por renomeação. A marca
# .gurim-troca, no disco, diz que a troca começou: se faltar energia, o Recovery abre (BootNext) e termina sozinho.
# Tudo o que esta parte apaga está escrito por extenso, dentro de /run/gurim-atualizar: nunca por variável.
# Enquanto a troca não termina, a placa-mãe abre sempre o Recovery, mesmo com vários cortes de energia seguidos.
# A ordem de antes fica ao lado da marca e volta no fim.
recovery_primeiro() {
    local n o f=${1%/*}/.gurim-troca-ordem
    [[ -d /sys/firmware/efi ]] || return 0
    n=$(efibootmgr 2>/dev/null | sed -n 's/^BootCurrent: *//p'); o=$(efibootmgr 2>/dev/null | sed -n 's/^BootOrder: *//p')
    [[ $n =~ ^[0-9A-Fa-f]{4}$ ]] || return 0
    [[ -s $f || -z $o ]] || { echo "$o" >"$f"; sync -f "$f"; }
    efibootmgr -q -n "$n" 2>/dev/null || aviso "a placa-mãe não aceitou o Recovery como próximo boot"
    efibootmgr -q -o "$n$(tr , '\n' <<<"$o" | { grep -vix "$n" || true; } | sed '/^$/d; s/^/,/' | tr -d '\n')" 2>/dev/null || true
}
ordem_de_antes() {
    local f o
    for f in "$TOPO/.gurim-troca-ordem" "$RAIZ/.gurim-troca-ordem"; do
        [[ -f $f && ! -L $f ]] || continue
        o=$(head -c 2000 "$f")
        [[ ! $o =~ ^[0-9A-Fa-f]{4}(,[0-9A-Fa-f]{4})*$ ]] || efibootmgr -q -o "$o" 2>/dev/null || true
    done
    rm -f /run/gurim-atualizar/topo/.gurim-troca-ordem /run/gurim-atualizar/raiz/.gurim-troca-ordem
}
# A troca parou antes de mexer no sistema, e ele foi usado depois disso: a cópia nova ficou velha
troca_vencida() {
    local m=$1 v d
    if [[ $FS == btrfs ]]; then
        v=$TOPO/@; [[ -d $v && -d $TOPO/@novo && ! -e $TOPO/$(cat "$m") ]] || return 1
    else
        v=$RAIZ; for d in $EXT4_DIRS; do [[ -f $RAIZ/.gurim-ext4/$d/.gurim-novo && ! -e $RAIZ/$d/.gurim-novo ]] || return 1; done
    fi
    [[ -n $(find "$v/var/lib/systemd" "$v/var/log" -maxdepth 2 -newer "$m" -print -quit 2>/dev/null) ]]
}
desktops_de() {  # desktops_de RAIZ -> gde, plasma ou os dois
    local p
    for p in gurim-desktop:gde plasma-desktop:plasma; do
        ! dpkg-query --admindir="$1/var/lib/dpkg" -W -f='${Status}' "${p%:*}" 2>/dev/null | grep -q 'ok installed' || echo "${p#*:}"
    done
}
# Quem tinha só uma área de trabalho continua só com ela. Sem a escolha do instalador (0.5.6 e anteriores), ficam as
# duas da imagem e a sessão que a pessoa já usava.
manter_desktop() {  # manter_desktop VELHO NOVO
    local tinha programa=$2/usr/lib/gurim/calamares/desktop
    tinha=$(desktops_de "$1")
    [[ -f $1/etc/gurim/desktop.conf && ( $tinha == gde || $tinha == plasma ) ]] || return 0
    [[ -f $SQ/usr/lib/gurim/calamares/desktop ]] && programa=$SQ/usr/lib/gurim/calamares/desktop
    [[ -f $programa && $(desktops_de "$2" | wc -l) == 2 ]] || return 0
    passo "Mantendo a área de trabalho que você usava"
    bash "$programa" "$2" "$tinha" || aviso "não consegui retirar a outra área de trabalho"
}
motor_do_antigo() {  # motor_do_antigo VELHO NOVO: o Gurim Update e o Recovery da pessoa, se forem mais novos que os da imagem
    local v=$1 n=$2 app meu dele p arqs
    for app in gurim-update gurim-recovery; do
        meu=$(dpkg-query --admindir="$v/var/lib/dpkg" -W -f='${Version}' $app 2>/dev/null || true)
        dele=$(dpkg-query --admindir="$n/var/lib/dpkg" -W -f='${Version}' $app 2>/dev/null || true)
        [[ -n $meu ]] && { [[ -z $dele ]] || dpkg --compare-versions "$dele" lt "$meu"; } || continue
        mkdir -p "$n/var/tmp/gurim-motor"
        for p in $(dpkg-query --admindir="$v/var/lib/dpkg" -W -f='${db:Status-Status} ${Package}\\n' "$app" "$app-imagem-*" 2>/dev/null | sed -n 's/^installed //p'); do
            (cd "$n/var/tmp/gurim-motor" && dpkg-repack --deb-option=-Znone --root="$v" "$p") >/dev/null 2>&1 || true
        done
        mapfile -t arqs < <(cd "$n" && ls -d var/tmp/gurim-motor/*.deb 2>/dev/null | sed 's|^|/|')
        if ((${#arqs[@]})) && chroot "$n" apt-get install -y -q --no-remove "${arqs[@]}" </dev/null >/dev/null 2>&1; then
            ok "$app $meu levado para o sistema novo"
        else aviso "não consegui levar o $app $meu (ele chega pelas atualizações)"; fi
        rm -rf -- /run/gurim-atualizar/novo/var/tmp/gurim-motor
    done
}
# O gatilho do APT do Recovery não pode rodar dentro do sistema em preparo: sem a partição EFI à vista, ele trocaria a
# cópia boa do boot por uma incompleta e o ambiente de recuperação pelo da imagem
calar_copia() { [[ ! -f $1/usr/lib/gurim/recovery-depois-do-dpkg ]] || chmod 644 "$1/usr/lib/gurim/recovery-depois-do-dpkg"; }
falar_copia() {  # só se o Recovery do sistema novo não for mais velho que este
    local dele meu
    meu=$(sed -n 's/^VERSAO = "\\([0-9.]*\\)".*/\\1/p' /usr/bin/gurim-recovery 2>/dev/null | head -1)
    dele=$(dpkg-query --admindir="$1/var/lib/dpkg" -W -f='${Version}' gurim-recovery 2>/dev/null || true)
    [[ -f $1/usr/lib/gurim/recovery-depois-do-dpkg && -n $dele ]] || return 0
    if [[ -n $meu ]] && dpkg --compare-versions "$dele" lt "$meu"; then
        aviso "o Recovery do sistema novo ($dele) é mais antigo que este ($meu): a partição de recuperação fica como está até ele se atualizar"
    else chmod 755 "$1/usr/lib/gurim/recovery-depois-do-dpkg"; fi
}
grub_final() {  # grub_final RAIZ (montada, com a partição EFI de verdade)
    local r=$1
    passo "Instalando o GRUB do sistema"
    if [[ -d /sys/firmware/efi ]]; then
        mountpoint -q "$r/boot/efi" || { aviso "a partição EFI não está montada"; return 1; }
        chroot "$r" grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=ubuntu --uefi-secure-boot \\
            --no-nvram </dev/null || return 1
    else
        chroot "$r" grub-install --target=i386-pc "$(disco_bios "$DEV")" </dev/null || return 1
    fi
    chroot "$r" update-grub </dev/null || return 1
    # sem isto o menu mostra "Ubuntu" até o primeiro início
    [[ ! -x $r/usr/share/ubuntu-system-adjustments/systemd/adjust-grub-title ]] ||
        chroot "$r" /usr/share/ubuntu-system-adjustments/systemd/adjust-grub-title </dev/null || true
    grub-script-check "$r/boot/grub/grub.cfg"
}
montar_final() {
    if [[ $FS == btrfs ]]; then montar -o subvol=@ "$DEV" "$BASE/final"; else montar --bind "$RAIZ" "$BASE/final"; fi
    montar_sistema "$BASE/final"
}
disco_aberto() { if [[ $FS == btrfs ]]; then montar -o subvolid=5 "$DEV" "$TOPO"; else montar "$DEV" "$RAIZ"; fi; }
tirar_marca() { rm -f /run/gurim-atualizar/topo/.gurim-troca /run/gurim-atualizar/raiz/.gurim-troca; sync; }

# Pode ser chamada de novo de qualquer ponto em que tenha parado
trocar_lugares() {
    local t d n p
    if [[ $FS == btrfs ]]; then
        t=$(cat "$TOPO/.gurim-troca")
        [[ $t =~ ^@antes-[A-Za-z0-9.+~_?-]+$ ]] || erro "marca da troca inválida"
        if [[ ! -e $TOPO/$t ]]; then
            [[ -d $TOPO/@novo ]] || erro "não achei o sistema novo"
            mv -T "$TOPO/@" "$TOPO/$t"; sync -f "$TOPO"
        fi
        if [[ ! -e $TOPO/@ ]]; then mv -T "$TOPO/@novo" "$TOPO/@"; sync -f "$TOPO"; fi
        return 0
    fi
    n=$RAIZ/.gurim-ext4
    [[ -d $n ]] || return 0          # já trocou: falta só o GRUB
    for d in $EXT4_DIRS; do
        [[ -d $RAIZ/$d && -d $n/$d ]] || erro "a cópia nova está incompleta ($d)"
    done
    # "id" só existe com o preparo completo; "trocou" diz que as cinco pastas já estão no lugar
    [[ -s $n/id ]] || erro "a cópia nova não chegou ao fim"
    if [[ ! -e $n/trocou ]]; then
        for d in $EXT4_DIRS; do
            [[ -f $n/$d/.gurim-novo || -f $RAIZ/$d/.gurim-novo ]] || erro "a cópia nova está incompleta ($d)"
        done
        for d in $EXT4_DIRS; do
            if [[ -f $n/$d/.gurim-novo ]]; then gnumv --exchange --no-copy -T "$n/$d" "$RAIZ/$d"; sync -f "$RAIZ"; fi
            [[ $d == var ]] || continue
            while read -r p; do
                [[ $p == var/lib/* && $p != *..* && -e $n/$p && ! -e $RAIZ/$p ]] || continue
                mkdir -p "$(dirname "$RAIZ/$p")"; mv -T "$n/$p" "$RAIZ/$p"
            done <"$n/mover"
            sync -f "$RAIZ"
        done
        touch "$n/trocou"; sync -f "$RAIZ"
    fi
    rm -f /run/gurim-atualizar/raiz/{usr,etc,var,opt,boot}/.gurim-novo
    mv -T "$n" "$RAIZ/.gurim-anterior-$(cat "$n/id")"; sync -f "$RAIZ"
}
# O GRUB do sistema novo não entrou: o de antes volta ao lugar, com o GRUB dele
voltar_lugares() {
    local a d p
    aviso "a inicialização do sistema novo não ficou pronta; voltando ao de antes"
    devolver_resolv "$BASE/final"; desmontar_tudo; disco_aberto
    if [[ $FS == btrfs ]]; then
        a=$(cat "$TOPO/.gurim-troca")
        mv -T "$TOPO/@" "$TOPO/@falhou-$(date +%Y%m%d-%H%M%S)"; mv -T "$TOPO/$a" "$TOPO/@"
    else
        a=$(ls -d "$RAIZ"/.gurim-anterior-* | sort -V | tail -1)
        for d in $EXT4_DIRS; do gnumv --exchange --no-copy -T "$a/$d" "$RAIZ/$d"; done
        while read -r p; do
            [[ $p == var/lib/* && $p != *..* && -e $a/$p && ! -e $RAIZ/$p ]] && mv -T "$a/$p" "$RAIZ/$p" || true
        done <"$a/mover"
        mv -T "$a" "$RAIZ/.gurim-falhou-$(date +%s)"
    fi
    sync
    montar_final
    grub_final "$BASE/final" || aviso "o GRUB de antes também não entrou; use Consertar tudo no Recovery"
    devolver_resolv "$BASE/final"; ordem_de_antes; tirar_marca; desmontar_tudo
    erro "a inicialização do sistema novo falhou. O de antes voltou ao lugar. Detalhes nos registros."
}
# A cópia do boot guardada na partição de recuperação é refeita no primeiro início do sistema novo
agendar_copia_do_boot() {
    local r=$1 u=etc/systemd/system/gurim-recovery-copia.service
    [[ -x $r/usr/libexec/gurim-recovery-auxiliar && -x $r/usr/lib/gurim/recovery-depois-do-dpkg ]] || return 0
    cat >"$r/$u" <<'UNIT'
[Unit]
Description=Gurim Recovery: refaz a cópia do boot depois de um reparo ou troca do sistema
After=multi-user.target

[Service]
Type=oneshot
Nice=15
ExecStart=-/usr/libexec/gurim-recovery-auxiliar atualizar
ExecStartPost=/bin/rm -f /etc/systemd/system/gurim-recovery-copia.service /etc/systemd/system/graphical.target.wants/gurim-recovery-copia.service

[Install]
WantedBy=graphical.target
UNIT
    mkdir -p "$r/etc/systemd/system/graphical.target.wants"
    ln -sf ../gurim-recovery-copia.service "$r/etc/systemd/system/graphical.target.wants/gurim-recovery-copia.service"
}
terminar_troca() {
    trap '' TERM INT                 # daqui em diante parar seria pior
    andamento SEMVOLTA; andamento ETAPA 5
    passo "Trocando o sistema de lugar"
    trocar_lugares
    desmontar_tudo; disco_aberto
    montar_final
    grub_final "$BASE/final" || voltar_lugares
    agendar_copia_do_boot "$BASE/final"
    cp "$LOG" "$BASE/final/var/log/gurim-recovery-troca.log" 2>/dev/null || true
    sync
    devolver_resolv "$BASE/final"
    ordem_de_antes
    tirar_marca
    desmontar_tudo
    ok "sistema trocado; o de antes ficou guardado"
}
atualizar_pelo_recovery() {
    local velho novo livre preciso d pacotes grandes=() tinha_efi=nao marca antes
    if [[ $FS == btrfs ]]; then velho=$TOPO/@ marca=$TOPO/.gurim-troca; else velho=$RAIZ marca=$RAIZ/.gurim-troca; fi
    [[ ! -e $marca ]] || erro "há uma troca começada e não terminada"
    eh_gurim "$velho" || aviso "o sistema de hoje está danificado: trago dele tudo o que der"
    [[ -s $velho/etc/fstab && -s $velho/var/lib/dpkg/status ]] ||
        erro "o sistema de hoje perdeu arquivos essenciais (fstab ou a lista de programas). Suas pastas estão no disco: peça ajuda antes de instalar do zero"
    ! awk '$1 !~ /^#/ && $2 ~ /^\\/(boot|usr|var|etc|opt)$/ {a=1} END {exit !a}' "$velho/etc/fstab" ||
        erro "este computador tem /boot, /usr, /var, /etc ou /opt em partição separada. Use o instalador pelo pendrive"
    echo "    sistema de hoje: $(versao_de "$velho") · novo: $(versao_de "$SQ")"
    andamento ETAPA 3
    if [[ $FS == btrfs ]]; then
        if [[ -e $TOPO/@novo ]]; then
            aviso "descartando a cópia de trabalho de uma tentativa que não terminou"
            btrfs subvolume delete -R "$TOPO/@novo" >/dev/null 2>&1 || btrfs subvolume delete "$TOPO/@novo" >/dev/null || erro "não consegui descartar @novo"
        fi
    elif [[ -e $velho/.gurim-ext4 ]]; then
        # a marca "copiando" só existe em preparo que não terminou; sem ela, é uma troca agendada pelo Gurim Update
        [[ -e $velho/.gurim-ext4/copiando && ! -L $velho/.gurim-ext4 ]] || erro "o Gurim Update deixou uma troca preparada. Inicie o Gurim OS uma vez para ela terminar"
        rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4
    fi
    preciso=$(( $(du -sx --block-size=1M "$SQ" 2>/dev/null | cut -f1) + 2048 ))
    if [[ $FS == ext4 ]]; then
        for d in "${EXT4_GRANDES[@]}"; do [[ ! -e $velho/$d ]] || grandes+=("$d"); done
        for d in opt usr/local var/lib/gurim; do [[ ! -d $velho/$d ]] || preciso=$((preciso + $(du -sxm "$velho/$d" | cut -f1))); done
    fi
    livre=$(df --output=avail -BM "${marca%/*}" | tail -1 | tr -dc 0-9)
    ((livre > preciso)) || erro "falta espaço: preciso de $(gb "$preciso") livres e há $(gb "$livre"). Nada foi alterado"
    if [[ -d /sys/firmware/efi ]]; then tinha_efi=sim; simular_efi; fi
    mapfile -t pacotes < <(pacotes_seus "$velho" "$SQ")
    guardar_debs "$velho" "${pacotes[@]}"
    trap 'desmontar_tudo; descartar_novo' EXIT
    if [[ $FS == btrfs ]]; then
        btrfs subvolume create "$TOPO/@novo" >/dev/null
        montar -o subvol=@novo "$DEV" "$BASE/novo"
    else
        mkdir -m 755 "$velho/.gurim-ext4"; touch "$velho/.gurim-ext4/copiando"
        montar --bind "$velho/.gurim-ext4" "$BASE/novo"
    fi
    novo=$BASE/novo
    passo "Copiando o sistema novo"
    copiar_sistema "$novo" "${grandes[@]}"
    [[ -s $novo/usr/lib/os-release && -s $novo/usr/lib/systemd/systemd && -s $novo/etc/fstab ]] || erro "a cópia nova está incompleta; o sistema de hoje continua"
    andamento ETAPA 4
    if [[ $FS == ext4 ]]; then
        # /home, /root e /srv são os que já estão no disco: aqui ficam só as pastas vazias
        find /run/gurim-atualizar/novo/home /run/gurim-atualizar/novo/root /run/gurim-atualizar/novo/srv -xdev -mindepth 1 -delete
        local manter=()
        for d in "${TRAZER[@]}"; do
            case $d in root|srv|crypto_keyfile.bin|var/lib/flatpak|var/lib/docker|var/lib/containers|var/lib/libvirt) continue ;; esac
            manter+=("$d")
        done
        TRAZER=("${manter[@]}")
        trazer_o_que_e_seu "$velho" "$novo" --sem-raiz
        printf '%s\\n' "${grandes[@]}" >"$novo/mover"
    else
        trazer_o_que_e_seu "$velho" "$novo" --atravessar
    fi
    calar_copia "$novo"
    montar_sistema "$novo" isolado
    esp_falsa "$novo"
    ajustes_do_instalador "$novo" "$tinha_efi"
    manter_desktop "$velho" "$novo"
    reinstalar_seus "$novo" "${pacotes[@]}"
    motor_do_antigo "$velho" "$novo"
    sem_timeshift "$novo"
    configuracoes_prontas "$novo"
    passo "Gerando os arquivos de inicialização"
    chroot "$novo" update-initramfs -c -k all </dev/null || chroot "$novo" update-initramfs -u -k all </dev/null
    d=$(ls "$novo"/boot/vmlinuz-* | sort -V | tail -1); d=${d##*/vmlinuz-}
    [[ -n $d && -s $novo/boot/initrd.img-$d && -d $novo/usr/lib/modules/$d ]] || erro "o kernel do sistema novo está incompleto; o de hoje continua"
    chroot "$novo" lsinitramfs "/boot/initrd.img-$d" >/dev/null || erro "a inicialização do sistema novo está com defeito; o de hoje continua"
    falar_copia "$novo"
    devolver_resolv "$novo"
    desmontar_tudo
    disco_aberto
    rm -f /run/gurim-atualizar/esp-falsa.img
    if [[ $FS == ext4 ]]; then
        local n=$RAIZ/.gurim-ext4
        [[ ! -d $n/boot/efi ]] || find /run/gurim-atualizar/raiz/.gurim-ext4/boot/efi -xdev -mindepth 1 -delete
        # o que algum pacote criou nessas pastas dá lugar às suas, que mudam de lugar na troca
        [[ ! -e $velho/var/lib/flatpak ]] || rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4/var/lib/flatpak
        [[ ! -e $velho/var/lib/docker ]] || rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4/var/lib/docker
        [[ ! -e $velho/var/lib/containers ]] || rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4/var/lib/containers
        [[ ! -e $velho/var/lib/libvirt ]] || rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4/var/lib/libvirt
        for d in $EXT4_DIRS; do touch "$n/$d/.gurim-novo"; done
        date +%s >"$n/id"; chmod 700 "$n"
        antes=ext4
    else
        [[ ! -d $TOPO/@novo/boot/efi ]] || find /run/gurim-atualizar/topo/@novo/boot/efi -xdev -mindepth 1 -delete
        antes=@antes-$(versao_de "$TOPO/@" | tr -c 'A-Za-z0-9.+~\\n-' _)-$(date +%Y%m%d-%H%M)
        [[ ! -e $TOPO/$antes ]] || erro "o sistema acabou de ser trocado; espere um minuto"
    fi
    sync
    trap desmontar_tudo EXIT
    recovery_primeiro "$marca"
    echo "$antes" >"$marca.parte"; sync -f "$marca.parte"; mv -T "$marca.parte" "$marca"; sync -f "$marca"
    rm -f /run/gurim-atualizar/raiz/.gurim-ext4/copiando
    terminar_troca
}
descartar_novo() {  # só a cópia de trabalho, e só se a troca não começou
    disco_aberto 2>/dev/null || return 0
    if [[ $FS == btrfs && ! -e $TOPO/.gurim-troca && -e $TOPO/@novo ]]; then
        btrfs subvolume delete -R "$TOPO/@novo" >/dev/null 2>&1 || btrfs subvolume delete "$TOPO/@novo" >/dev/null 2>&1 || true
    elif [[ $FS == ext4 && ! -e $RAIZ/.gurim-troca && -e $RAIZ/.gurim-ext4/copiando ]] && ! grep -q "/.gurim-ext4/" /proc/self/mountinfo; then
        rm -rf --one-file-system -- /run/gurim-atualizar/raiz/.gurim-ext4
    fi
    desmontar_tudo
}
concluir_troca() {
    achar_alvo
    [[ -e $TOPO/.gurim-troca || -e $RAIZ/.gurim-troca ]] || { ok "nada para concluir"; return 0; }
    local m=$TOPO/.gurim-troca; [[ -e $m ]] || m=$RAIZ/.gurim-troca
    recovery_primeiro "$m"
    if troca_vencida "$m"; then
        [[ $FS != ext4 ]] || touch "$RAIZ/.gurim-ext4/copiando"
        ordem_de_antes; efibootmgr -q -N 2>/dev/null || true
        tirar_marca; desmontar_tudo
        erro "a troca tinha parado antes de mexer no sistema, e ele foi usado depois disso. Para não perder nada, ela foi cancelada: o computador está como estava. Se quiser, comece de novo"
    fi
    terminar_troca
}

case $ACAO in
    concluir) [[ ${GURIM_RECOVERY:-} == 1 ]] || erro "só no Gurim Recovery"; concluir_troca; exit ;;
    resgatar)''')
tr('''        candidatos=("$ALVO")
''','''        [[ -b $ALVO ]] || erro "partição não encontrada: $ALVO"
        candidatos=("$ALVO")
''')
tr('''        [[ -d $TOPO/@ ]] || erro "a partição $DEV não tem o subvolume @"
''','''        [[ -d $TOPO/@ || -e $TOPO/.gurim-troca ]] || erro "a partição $DEV não tem o subvolume @"
''')
tr('''PASTA_ISO=""; [[ -n $ISO && -z $OTA ]]''','''[[ -z $BAIXADO ]] || MIDIA_OTA=$BAIXADO
PASTA_ISO=""; [[ -n $ISO && -z $OTA ]]''')
tr('''if [[ -n $ISO && -z $OTA ]]; then
    [[ -f''','''if [[ -n $ISO && -z $OTA ]] && ((!ISO_CONFERIDA)); then
    [[ -f''')
tr('''if [[ $FS == btrfs ]]; then
    atualizar_btrfs
''','''if [[ ${GURIM_RECOVERY:-} == 1 ]]; then
    atualizar_pelo_recovery
    fim_etapa; exit 0
elif [[ $FS == btrfs ]]; then
    atualizar_btrfs
''')
open(p,"w").write(t)
