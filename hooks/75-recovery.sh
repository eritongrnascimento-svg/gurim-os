# Executado dentro do chroot. Gurim Recovery: o app, o auxiliar root e o AMBIENTE DE RECUPERAÇÃO
# (recovery.squashfs + initrd.img + vmlinuz) em /usr/lib/gurim/recovery/. O app copia esse ambiente para a
# partição GURIM-RECOVERY quando o usuário a cria; nada de partição é feito no build.
# Idempotente: refaz o ambiente se o kernel ou o app mudaram (ambiente.json guarda os dois).
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -q --no-install-recommends -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)

chmod 755 /usr/bin/gurim-recovery /usr/libexec/gurim-recovery-auxiliar /usr/lib/gurim/recovery-depois-do-dpkg /usr/lib/gurim-recovery/{sbin,libexec}/*
chmod 644 /usr/lib/gurim/gurim_recovery_*.py /usr/share/polkit-1/actions/io.github.gurim.recovery.policy \
          /usr/share/applications/io.github.gurim.Recovery.desktop /etc/apt/apt.conf.d/99gurim-recovery

GERAR=/tmp/gurim/tools/gerar-recovery.py
[[ -f $GERAR ]] || { echo "ERRO: $GERAR ausente"; exit 1; }

# O que o ambiente precisa e a ISO ainda não tem (a lista é a do gerador; o que não existir no
# repositório fica de fora, como o próprio gerador avisa)
mapfile -t faltam < <(python3 - "$GERAR" <<'EOF'
import importlib.util, subprocess, sys
s = importlib.util.spec_from_file_location("g", sys.argv[1]); g = importlib.util.module_from_spec(s)
sys.argv = ["g"]; s.loader.exec_module(g)
inst = g.instalados()
for p in g.PACOTES:
    if p not in inst:
        print(p)
EOF
)
for ferramenta in squashfs-tools initramfs-tools zstd; do
    dpkg -s "$ferramenta" >/dev/null 2>&1 || faltam+=("$ferramenta")
done
if (( ${#faltam[@]} )); then
    disponiveis=()
    for p in "${faltam[@]}"; do
        apt-cache show "$p" >/dev/null 2>&1 && disponiveis+=("$p")
    done
    if (( ${#disponiveis[@]} )); then
        echo "Recovery: instalando ${disponiveis[*]}"
        "${APT[@]}" install "${disponiveis[@]}" > /tmp/gurim/recovery-pacotes.log 2>&1 \
            || { tail -30 /tmp/gurim/recovery-pacotes.log; exit 1; }
    fi
fi

# Kernel: o mais novo instalado na ISO (o mesmo que o sistema usa)
kver=$(ls -1 /lib/modules | sort -V | tail -1)
[[ -n $kver && -f /boot/vmlinuz-$kver ]] || { echo "ERRO: kernel não encontrado (/lib/modules: $kver)"; exit 1; }
app=$(sed -n 's/^VERSAO = "\(.*\)"/\1/p' /usr/bin/gurim-recovery)
DEST=/usr/lib/gurim/recovery
if [[ -f $DEST/ambiente.json ]] && grep -q "\"kernel\": \"$kver\"" "$DEST/ambiente.json" \
        && grep -q "\"versao\": \"$app\"" "$DEST/ambiente.json" && [[ -s $DEST/recovery.squashfs && -s $DEST/vmlinuz && -s $DEST/initrd.img ]]; then
    if [[ ! -f $DEST/SHA256SUMS ]] || ! (cd "$DEST" && sha256sum -c SHA256SUMS); then
        echo "Recovery: regenerando ambiente sem conferência válida"
    else
        echo "Recovery: ambiente já pronto (kernel $kver, app $app)"
        exit 0
    fi
fi
TRAB=/tmp/gurim/recovery-amb
rm -rf "$TRAB"
python3 "$GERAR" --saida "$TRAB" --kernel "$kver" --vmlinuz "/boot/vmlinuz-$kver" > /tmp/gurim/recovery.log 2>&1 \
    || { tail -30 /tmp/gurim/recovery.log; exit 1; }
grep "gerar-recovery:" /tmp/gurim/recovery.log | grep -E "aviso|pacotes|squashfs|pronto" || true
for n in recovery.squashfs initrd.img vmlinuz; do
    [[ -s $TRAB/$n ]] || { echo "ERRO: o gerador não produziu $n"; exit 1; }
done
mkdir -p "$DEST"
install -m644 "$TRAB/recovery.squashfs" "$TRAB/initrd.img" "$TRAB/ambiente.json" "$DEST/"
install -m644 "$TRAB/vmlinuz" "$DEST/vmlinuz"
(cd "$DEST" && sha256sum vmlinuz initrd.img recovery.squashfs > SHA256SUMS)
rm -rf "$TRAB"
echo "Recovery: ambiente em $DEST ($(du -sh "$DEST" | cut -f1), kernel $kver, app $app)"
