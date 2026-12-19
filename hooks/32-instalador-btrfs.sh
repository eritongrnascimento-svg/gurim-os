# Executado dentro do chroot. Instalador (live-installer do Mint) com Btrfs por padrão.
#
#  - Instalação automática: raiz em Btrfs com subvolumes @ e @home (layout que o Timeshift
#    usa para snapshots), montada com noatime e compressão zstd:1, inclusive com LUKS.
#  - Particionamento manual: "Atribuir a /" sugere Btrfs.
#  - Sem swapfile em raiz Btrfs: um swapfile ativo dentro do @ impede os snapshots.
#    A memória extra vem da zram (hook 60).
# Cada troca é conferida: se o código do Mint mudar, o build para aqui em vez de gerar
# um instalador pela metade.
L=/usr/lib/live-installer
[[ -f $L/installer.py ]] || { echo "live-installer ausente; nada a fazer"; exit 0; }
grep -q '^btrfs-progs\|^ii  btrfs-progs' <(dpkg -l btrfs-progs 2>/dev/null) || \
    apt-get install -y -q --no-install-recommends btrfs-progs > /dev/null

python3 - "$L" <<'PY'
import sys, os
L = sys.argv[1]

def trocar(arquivo, velho, novo, vezes=1, opcional=False):
    p = os.path.join(L, arquivo)
    s = open(p, encoding="utf-8").read()
    if novo in s and velho not in s:
        return  # já aplicado
    if opcional and velho not in s:
        return  # texto que versões novas do live-installer não têm mais
    if s.count(velho) != vezes:
        sys.exit(f"ERRO: {arquivo}: trecho esperado {vezes}x, achei {s.count(velho)}x:\n{velho[:120]}")
    open(p, "w", encoding="utf-8").write(s.replace(velho, novo))

OPC = "noatime,compress=zstd:1"

# ---- partitioning.py: raiz automática e sugestão manual em Btrfs
trocar("partitioning.py", "(True, '/', 'ext4', 'mkfs.ext4 -F {}', 0),",
       "(True, '/', 'btrfs', 'mkfs.btrfs -f -L Gurim {}', 0),  # Gurim OS: Btrfs")
trocar("partitioning.py", "assign_mount_point(partition, '/', 'ext4')",
       "assign_mount_point(partition, '/', 'btrfs')")
# só um texto de ajuda; o live-installer 2026.12.05 não o tem mais
trocar("main.py", '" - Recommended filesystem format: ext4\\n"',
       '" - Recommended filesystem format: btrfs\\n"', opcional=True)

# ---- installer.py: LUKS formata em Btrfs; raiz montada com subvolumes @ e @home
trocar("installer.py",
       'if os.system("mkfs.ext4 -F %s" % self.auto_root_partition) != 0:',
       'if subprocess.run(["mkfs.btrfs", "-f", "-L", "Gurim", self.auto_root_partition]).returncode != 0:')
trocar("installer.py",
       '        self.do_mount(self.auto_root_partition, "/target", "ext4", None)\n',
       f'''        # Gurim OS: raiz Btrfs com subvolumes @ e @home (snapshots do Timeshift)
        self.do_mount(self.auto_root_partition, "/target", "btrfs", None)
        subprocess.run(["btrfs", "subvolume", "create", "/target/@"], check=True)
        subprocess.run(["btrfs", "subvolume", "create", "/target/@home"], check=True)
        subprocess.run(["umount", "--force", "/target"], check=True)
        self.do_mount(self.auto_root_partition, "/target", "btrfs", "subvol=@,{OPC}")
        os.makedirs("/target/home", exist_ok=True)
        self.do_mount(self.auto_root_partition, "/target/home", "btrfs", "subvol=@home,{OPC}")
''')
# fstab da raiz: o live-installer 2026.12.03 trocou "defaults" por "errors=remount-ro"; aceita os dois
fstab_ext4 = '                fstab.write("%s /  ext4 {} 0 1\\n" % self.get_blkid(self.auto_root_partition))\n'
instalador = open(os.path.join(L, "installer.py"), encoding="utf-8").read()
fstab_opcao = next((o for o in ("errors=remount-ro", "defaults") if fstab_ext4.format(o) in instalador),
                   "errors=remount-ro")
trocar("installer.py",
       fstab_ext4.format(fstab_opcao),
       f'''                fstab.write("%s /  btrfs subvol=@,defaults,{OPC} 0 0\\n" % self.get_blkid(self.auto_root_partition))
                fstab.write("%s /home  btrfs subvol=@home,defaults,{OPC} 0 0\\n" % self.get_blkid(self.auto_root_partition))
''')
# montagem manual: compressão também ao instalar (não só no fstab)
trocar("installer.py",
       '                        self.do_mount(partition.path, "/target", fs, "subvol=@")\n',
       f'                        self.do_mount(partition.path, "/target", fs, "subvol=@,{OPC}")\n')
trocar("installer.py",
       '                            self.do_mount(partition.path, "/target/home", fs, "subvol=@home")\n',
       f'                            self.do_mount(partition.path, "/target/home", fs, "subvol=@home,{OPC}")\n')
# swapfile: não em raiz Btrfs
trocar("installer.py",
       '''        if not enabled:
            return
        size = self.setup.swapfile_size''',
       '''        if not enabled:
            return
        if subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "/target"],
                           capture_output=True, text=True).stdout.strip() == "btrfs":
            # Gurim OS: swapfile no subvolume @ bloqueia os snapshots; a zram cuida da memória extra
            print(" --> Btrfs root: no swapfile (zram is used instead)")
            return
        size = self.setup.swapfile_size''')
print("instalador: Btrfs (subvolumes @ e @home, zstd:1) por padrão")
PY
python3 -m py_compile "$L/installer.py" "$L/partitioning.py" "$L/main.py" \
    || { echo "ERRO: instalador ficou com erro de sintaxe"; exit 1; }
rm -rf "$L/__pycache__"
