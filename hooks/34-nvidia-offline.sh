# Executado dentro do chroot. Driver NVIDIA dentro da ISO, para o instalador instalar
# sem internet quando encontrar uma placa NVIDIA (Turing/RTX 20/GTX 16 em diante).
#
# Usa os módulos pré-compilados e assinados do Ubuntu (linux-modules-nvidia-*-open-generic):
# funcionam com Secure Boot e não compilam nada (sem DKMS, sem headers, sem gcc).
# Só baixa os .deb para /var/cache/gurim/nvidia-pool; não instala nada no sistema da ISO.
# O build.sh move esses .deb para o pool da ISO (pool/non-free) antes de empacotar.
# Placas antigas (Maxwell/Pascal, ramo 580) continuam com o gurim-gpu no primeiro boot, com internet.
export DEBIAN_FRONTEND=noninteractive
DESTINO=/var/cache/gurim/nvidia-pool
rm -rf "$DESTINO"; mkdir -p "$DESTINO/partial"

serie=""
for p in $(apt-cache search --names-only '^nvidia-driver-[0-9]+-open$' | awk '{print $1}' | sort -V -r); do
    apt-cache show "$p" 2>/dev/null | grep -qi transitional && continue
    serie=$(grep -oP '[0-9]+' <<<"$p" | head -1); break
done
[[ -n $serie ]] || { echo "ERRO: nenhum nvidia-driver-*-open no repositório"; exit 1; }

# Kernel da ISO: os módulos precisam ser exatamente desta versão
kernel=$(basename "$(readlink -f /boot/vmlinuz)"); kernel=${kernel#vmlinuz-}
[[ -n $kernel && -d /lib/modules/$kernel ]] || { echo "ERRO: kernel da ISO não encontrado"; exit 1; }
modulos="linux-modules-nvidia-$serie-open-$kernel"
apt-cache show "$modulos" > /dev/null 2>&1 \
    || { echo "ERRO: $modulos não existe no repositório (kernel $kernel)"; exit 1; }

# --download-only resolve contra o sistema da ISO: baixa só o que ainda falta nele
apt-get install -y -q --download-only --no-install-recommends \
    -o Dir::Cache::archives="$DESTINO" \
    "nvidia-driver-$serie-open" "linux-modules-nvidia-$serie-open-generic" "$modulos" nvidia-prime \
    > /tmp/gurim/nvidia-pool.log 2>&1 || { tail -30 /tmp/gurim/nvidia-pool.log; exit 1; }
rm -rf "$DESTINO/partial" "$DESTINO/lock"
ls "$DESTINO"/nvidia-driver-"$serie"-open_*.deb "$DESTINO"/"$modulos"_*.deb > /dev/null 2>&1 \
    || { echo "ERRO: o driver não foi baixado"; exit 1; }
if ls "$DESTINO"/nvidia-dkms-* > /dev/null 2>&1; then
    echo "ERRO: o apt escolheu o DKMS em vez dos módulos prontos"; exit 1
fi
echo "$serie" > "$DESTINO/SERIE"
echo "Driver NVIDIA $serie (kernel $kernel) no pool da ISO: $(ls "$DESTINO"/*.deb | wc -l) pacote(s), $(du -sh "$DESTINO" | cut -f1)"
