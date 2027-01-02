#!/usr/bin/python3
"""Gera o ambiente da partição de recuperação do Gurim (recovery.squashfs + initrd) a partir do sistema em que
roda (no build: dentro do chroot da ISO; nos testes: no próprio PC, sem root).

  gerar-recovery.py --saida PASTA [--kernel 7.0.0-48-generic] [--vmlinuz arquivo] [--projeto PASTA]

Sai em PASTA: recovery.squashfs, initrd.img, vmlinuz e ambiente.json. O ambiente é um recorte do sistema:
só os pacotes da lista (e as dependências deles), sem documentação, com o systemd como init, Xorg sem gerenciador
de janelas e o Gurim Recovery em tela cheia (modo recuperação). Não roda nenhum script de pacote: os caches
que os scripts gerariam são copiados prontos do sistema.
"""
import argparse
import fnmatch
import glob
import json
import os
import shutil
import stat
import subprocess
import sys
import time

PACOTES = """
apt dpkg bash dash login passwd systemd systemd-sysv udev kmod dbus util-linux mount fdisk gdisk parted dosfstools mtools btrfs-progs
e2fsprogs xfsprogs ntfs-3g cryptsetup-bin lvm2 mdadm efibootmgr grub-common grub-efi-amd64-bin grub2-common
shim-signed rsync zstd xz-utils squashfs-tools coreutils findutils grep sed gawk procps psmisc less nano
iproute2 network-manager wpasupplicant wireless-regdb ca-certificates curl gpgv pciutils usbutils smartmontools
python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-pango-1.0
xserver-xorg-core xserver-xorg-input-libinput xinit x11-xkb-utils x11-xserver-utils xkb-data
fonts-inter fonts-jetbrains-mono adwaita-icon-theme hicolor-icon-theme libgdk-pixbuf2.0-bin
librsvg2-common shared-mime-info locales tzdata
systemd-timesyncd dpkg-repack file debconf perl-base
""".split()
# Opcionais: entram se estiverem instalados no sistema de origem
OPCIONAIS = "grub-efi-amd64-signed firmware-sof-signed".split()
NAO_SEGUIR = {"systemd-resolved", "plymouth", "plymouth-theme-ubuntu-text", "ubuntu-pro-client", "snapd",
              "linux-firmware", "python3-apport", "apport", "wireless-regdb", "dconf-service", "xserver-xorg",
              "libgl1-amber-dri", "mesa-vulkan-drivers", "libllvm19", "libllvm20", "libllvm21"}
PULAR = ["/usr/share/doc/*", "/usr/share/man/*", "/usr/share/info/*", "/usr/share/help/*", "/usr/share/lintian/*",
         "/usr/share/bash-completion/*", "/usr/share/zsh/*", "/usr/share/fish/*", "/usr/share/gtk-doc/*",
         "/usr/share/locale/*", "/usr/share/i18n/locales/*", "/usr/share/icons/Adwaita/cursors/*",
         "/usr/lib/python3/dist-packages/*/tests/*", "/usr/share/X11/locale/[!C]*",
         "/usr/lib/x86_64-linux-gnu/dri/*", "/usr/lib/x86_64-linux-gnu/gallium-pipe/*"]
MANTER_LOCALE = ["/usr/share/locale/pt_BR/*", "/usr/share/i18n/locales/pt_BR", "/usr/share/i18n/locales/en_US",
                 "/usr/share/i18n/locales/i18n*", "/usr/share/i18n/locales/iso14651_t1*",
                 "/usr/share/i18n/locales/translit_*"]
CACHES = ["/etc/ld.so.cache", "/usr/share/glib-2.0/schemas/gschemas.compiled",
          "/usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders.cache",
          "/usr/lib/x86_64-linux-gnu/gio/modules/giomodule.cache", "/usr/share/mime/mime.cache",
          "/usr/share/mime/globs2", "/usr/share/mime/magic", "/usr/share/mime/types", "/usr/share/mime/aliases",
          "/usr/share/mime/subclasses", "/usr/share/mime/icons", "/usr/share/mime/generic-icons",
          "/usr/share/mime/treemagic", "/usr/share/mime/XMLnamespaces",
          "/usr/share/icons/Adwaita/icon-theme.cache", "/usr/share/icons/hicolor/icon-theme.cache",
          "/usr/lib/locale/C.utf8/LC_CTYPE"]
# Módulos do kernel: o que serve para ler e consertar discos, teclado/mouse, rede com e sem fio e vídeo simples
MODULOS = ["kernel/drivers/net/usb", "kernel/drivers/net/vmxnet3", "kernel/drivers/net/hyperv",
           "kernel/drivers/net/wireless", "kernel/net/wireless", "kernel/net/mac80211",
           "kernel/drivers/net/mdio", "kernel/drivers/net/pcs", "kernel/drivers/net/phy/realtek",
           "kernel/drivers/ata", "kernel/drivers/nvme", "kernel/drivers/scsi", "kernel/drivers/usb",
           "kernel/drivers/block", "kernel/drivers/md", "kernel/drivers/virtio", "kernel/drivers/hid",
           "kernel/drivers/input", "kernel/drivers/mmc", "kernel/drivers/net/ethernet", "kernel/drivers/net/mii.ko*",
           "kernel/drivers/net/phy", "kernel/drivers/net/virtio_net.ko*", "kernel/drivers/net/net_failover.ko*",
           "kernel/drivers/gpu/drm/tiny", "kernel/drivers/gpu/drm/virtio", "kernel/drivers/gpu/drm/drm_*",
           "kernel/drivers/gpu/drm/display", "kernel/drivers/gpu/drm/ttm",
           "kernel/drivers/char", "kernel/drivers/platform/x86", "kernel/drivers/firmware",
           "kernel/drivers/nvdimm", "kernel/drivers/dax", "kernel/drivers/thunderbolt", "kernel/drivers/pci",
           "kernel/fs", "kernel/lib", "kernel/crypto", "kernel/arch", "kernel/net/packet", "kernel/net/ipv6",
           "kernel/net/unix", "kernel/drivers/acpi", "kernel/drivers/cpufreq", "kernel/drivers/tty"]
PULAR_MODULOS = ["kernel/drivers/usb/gadget/*", "kernel/drivers/usb/serial/*", "kernel/drivers/usb/misc/*",
                 "kernel/drivers/net/ethernet/mellanox/*", "kernel/drivers/net/ethernet/chelsio/*",
                 "kernel/drivers/net/ethernet/qlogic/*", "kernel/drivers/net/ethernet/sfc/*",
                 "kernel/drivers/net/ethernet/huawei/*", "kernel/drivers/net/ethernet/pensando/*",
                 "kernel/drivers/net/ethernet/fungible/*", "kernel/drivers/net/ethernet/cavium/*",
                 "kernel/drivers/net/ethernet/emulex/*", "kernel/drivers/net/ethernet/microsoft/*",
                 "kernel/drivers/net/ethernet/marvell/octeon*", "kernel/drivers/scsi/qla2xxx/*",
                 "kernel/drivers/scsi/lpfc/*", "kernel/drivers/scsi/mpi3mr/*", "kernel/drivers/scsi/bfa/*",
                 "kernel/fs/ocfs2/*", "kernel/fs/gfs2/*", "kernel/fs/ceph/*", "kernel/fs/smb/*", "kernel/fs/nfs*",
                 "kernel/fs/afs/*", "kernel/fs/coda/*", "kernel/fs/orangefs/*", "kernel/fs/bcachefs/*"]


def log(*a):
    print("gerar-recovery:", *a, flush=True)


def rodar(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


# ------------------------------------------------------------------ pacotes
def instalados():
    r = rodar(["dpkg-query", "-W", "-f", "${Package}\t${db:Status-Status}\t${Version}\n"])
    return {ln.split("\t")[0]: ln.split("\t")[2] for ln in r.stdout.splitlines() if "\tinstalled\t" in ln}


def fechamento(raizes, inst):
    """Os pacotes da lista mais as dependências (Depends/Pre-Depends) que estão instaladas."""
    feito, fila = set(), [p for p in raizes if p in inst]
    while fila:
        lote, fila = fila[:200], fila[200:]
        lote = [p for p in lote if p not in feito]
        if not lote:
            continue
        feito.update(lote)
        r = rodar(["dpkg-query", "-W", "-f", "${Package}\t${Depends}, ${Pre-Depends}\n", *lote])
        for ln in r.stdout.splitlines():
            _p, _, deps = ln.partition("\t")
            for grupo in deps.split(","):
                alts = [a.strip().split(" ")[0].split(":")[0] for a in grupo.split("|") if a.strip()]
                escolha = next((a for a in alts if a in inst), None)
                if escolha is None:       # virtual: procura quem fornece
                    escolha = next((p for a in alts for p in provedores(a, inst)), None)
                if escolha and escolha not in feito and escolha not in NAO_SEGUIR:
                    fila.append(escolha)
    return feito


_PROV = None


def provedores(virtual, inst):
    global _PROV
    if _PROV is None:
        _PROV = {}
        r = rodar(["dpkg-query", "-W", "-f", "${Package}\t${Provides}\n"])
        for ln in r.stdout.splitlines():
            p, _, prov = ln.partition("\t")
            if p not in inst:
                continue
            for x in prov.split(","):
                x = x.strip().split(" ")[0]
                if x:
                    _PROV.setdefault(x, []).append(p)
    return _PROV.get(virtual, [])


def arquivos_dos_pacotes(pacotes):
    r = rodar(["dpkg-query", "-L", *sorted(pacotes)])
    return sorted({ln for ln in r.stdout.splitlines() if ln.startswith("/")})


def pular(c):
    if any(fnmatch.fnmatch(c, p) for p in MANTER_LOCALE):
        return False
    return any(fnmatch.fnmatch(c, p) for p in PULAR)


# ------------------------------------------------------------------ cópia
_LINKS = {}


def copiar(c, destino_raiz):
    """Copia c (do sistema) para destino_raiz + c, mantendo links e permissões. Pastas só são criadas."""
    try:
        st = os.lstat(c)
    except OSError:
        return 0
    d = destino_raiz + c
    if stat.S_ISDIR(st.st_mode):
        os.makedirs(d, exist_ok=True)
        return 0
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if os.path.lexists(d):
        return 0
    if stat.S_ISLNK(st.st_mode):
        os.symlink(os.readlink(c), d)
        return 0
    if not stat.S_ISREG(st.st_mode):
        return 0
    chave = (st.st_dev, st.st_ino)
    if st.st_nlink > 1 and chave in _LINKS:      # links fixos (ex.: os binários do rust-coreutils)
        try:
            os.link(_LINKS[chave], d)
            return 0
        except OSError:
            pass
    _LINKS[chave] = d
    try:
        shutil.copy2(c, d)
    except PermissionError:
        return 0
    return st.st_size


def esqueleto(raiz):
    for p in ("dev", "proc", "sys", "run", "tmp", "mnt", "media", "root", "var/tmp", "var/log", "var/lib",
              "etc", "home", "srv", "opt", "boot"):
        os.makedirs(os.path.join(raiz, p), exist_ok=True)
    os.chmod(os.path.join(raiz, "tmp"), 0o1777)
    os.chmod(os.path.join(raiz, "var/tmp"), 0o1777)
    for link, alvo in (("bin", "usr/bin"), ("sbin", "usr/sbin"), ("lib", "usr/lib"), ("lib64", "usr/lib64")):
        c = os.path.join(raiz, link)
        if os.path.isdir("/" + alvo) and not os.path.lexists(c):
            # o alvo existe já: um pacote com caminho em /lib (ex.: /lib/firmware) vem antes de /usr na lista
            os.makedirs(os.path.join(raiz, alvo), exist_ok=True)
            os.symlink(alvo, c)


def escrever(raiz, rel, texto, modo=0o644):
    c = os.path.join(raiz, rel.lstrip("/"))
    os.makedirs(os.path.dirname(c), exist_ok=True)
    if os.path.lexists(c):
        os.unlink(c)
    with open(c, "w", encoding="utf-8") as f:
        f.write(texto)
    os.chmod(c, modo)


def configurar_rede(raiz):
    # A sessão live não recebe o netplan do sistema instalado. O arquivo local
    # de mesmo nome mascara a regra do Ubuntu que deixa Ethernet sem gerência.
    escrever(raiz, "etc/NetworkManager/conf.d/10-globally-managed-devices.conf",
             "[keyfile]\nunmanaged-devices=\n")
    escrever(raiz, "etc/NetworkManager/conf.d/90-gurim-recovery.conf",
             "[main]\ndns=default\nrc-manager=file\nsystemd-resolved=false\ndhcp=internal\n"
             "[device-gurim-ethernet]\nmatch-device=type:ethernet\nmanaged=1\n")
    alias = os.path.join(raiz, "etc/systemd/system/dbus-org.freedesktop.nm-dispatcher.service")
    os.makedirs(os.path.dirname(alias), exist_ok=True)
    if not os.path.lexists(alias):
        os.symlink("/usr/lib/systemd/system/NetworkManager-dispatcher.service", alias)
    escrever(raiz, "etc/resolv.conf", "# Gerenciado pelo NetworkManager durante a recuperação.\n")
    escrever(raiz, "etc/nsswitch.conf", "passwd: files\ngroup: files\nshadow: files\nhosts: files dns\n"
             "networks: files\nservices: files\nprotocols: files\n")
    # Somente as CAs públicas do pacote da distribuição, sem certificados privados do PC.
    certs = sorted(glob.glob(os.path.join(raiz, "usr/share/ca-certificates/mozilla/*.crt")))
    if not certs:
        raise RuntimeError("Recovery sem certificados públicos HTTPS")
    pem = []
    for cert in certs:
        with open(cert, encoding="ascii") as f:
            pem.append(f.read().strip())
    escrever(raiz, "etc/ssl/certs/ca-certificates.crt", "\n".join(pem) + "\n")
    # Carregar apenas módulos correspondentes aos dispositivos detectados pelo udev.
    # As dependências são incluídas em modulos() a partir do kernel da imagem.
    for padrao in ("rtl_nic", "rtlwifi", "rtw88", "rtw89", "ath9k_htc", "ath10k",
                   "intel/iwlwifi", "iwlwifi-*", "mediatek/mt79*", "regulatory.db*"):
        for src in glob.glob("/usr/lib/firmware/" + padrao):
            dst = os.path.join(raiz, src.lstrip("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.isdir(src):
                for pasta, _, arquivos in os.walk(src):
                    for nome in arquivos:
                        copiar(os.path.join(pasta, nome), raiz)
            elif os.path.isfile(src) and not os.path.lexists(dst):
                shutil.copy2(src, dst, follow_symlinks=not os.path.basename(src).startswith("iwlwifi-"))
    for pkg in ("linux-firmware-intel-wireless", "linux-firmware-realtek", "linux-firmware-qualcomm-wireless",
                "linux-firmware-mediatek", "linux-firmware", "wireless-regdb", "ca-certificates"):
        src = "/usr/share/doc/" + pkg + "/copyright"
        if os.path.isfile(src):
            dst = os.path.join(raiz, src.lstrip("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)


def dependencias_rede(base, destino):
    # Cada placa tem seu próprio driver. A tabela do kernel inclui módulos
    # auxiliares que ficam fora de drivers/net (MDIO, USB, cfg80211, etc.).
    with open(os.path.join(base, "modules.dep")) as f:
        tabela = {nome: deps.split() for nome, deps in (linha.split(":", 1) for linha in f)}
    fila = [n for n in tabela if n.startswith(("kernel/drivers/net/", "kernel/net/wireless/",
            "kernel/net/mac80211/")) and os.path.isfile(os.path.join(destino, n))]
    vistos = set()
    while fila:
        n = fila.pop()
        if n in vistos:
            continue
        vistos.add(n)
        fila.extend(tabela.get(n, []))
        alvo = os.path.join(destino, n)
        if not os.path.exists(alvo):
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            shutil.copy2(os.path.join(base, n), alvo)


def alternativas(raiz):
    """awk, pager...: os links de /etc/alternatives não pertencem a pacote nenhum; sem eles não há o comando."""
    for nome in sorted(os.listdir("/etc/alternatives")):
        elo = os.path.join("/etc/alternatives", nome)
        if not os.path.islink(elo) or not os.path.exists(raiz + os.path.realpath(elo)):
            continue
        for pasta in ("/usr/bin", "/usr/sbin"):
            c = os.path.join(pasta, nome)
            if os.path.islink(c) and os.readlink(c) == elo:
                copiar(elo, raiz)
                copiar(c, raiz)


def configurar(raiz, versao_app):
    configurar_rede(raiz)
    alternativas(raiz)
    for p in ("etc/apt/apt.conf.d", "etc/apt/preferences.d", "var/lib/apt/lists/partial", "var/cache/apt/archives/partial",
              "var/lib/dpkg/info", "var/lib/dpkg/updates"):
        os.makedirs(os.path.join(raiz, p), exist_ok=True)
    escrever(raiz, "var/lib/dpkg/status", "")
    escrever(raiz, "etc/passwd", "root:x:0:0:root:/root:/bin/bash\nmessagebus:x:100:101::/nonexistent:/usr/sbin/nologin\n"
             "systemd-network:x:998:998::/:/usr/sbin/nologin\nsystemd-timesync:x:997:997::/:/usr/sbin/nologin\n"
             "_apt:x:42:65534::/nonexistent:/usr/sbin/nologin\n"
             "nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin\n")
    escrever(raiz, "etc/group", "root:x:0:\ntty:x:5:\ndisk:x:6:\nvideo:x:44:\naudio:x:29:\ninput:x:105:\n"
             "render:x:106:\nkvm:x:107:\nmessagebus:x:101:\nsystemd-journal:x:999:\nsystemd-network:x:998:\n"
             "systemd-timesync:x:997:\nnetdev:x:108:\nnogroup:x:65534:\n")
    escrever(raiz, "etc/shadow", "root:*:20000:0:99999:7:::\n", 0o640)
    escrever(raiz, "etc/gshadow", "root:*::\n", 0o640)
    escrever(raiz, "etc/hostname", "gurim-recovery\n")
    escrever(raiz, "etc/hosts", "127.0.0.1 localhost\n127.0.1.1 gurim-recovery\n")
    escrever(raiz, "etc/machine-id", "")
    escrever(raiz, "etc/fstab", "# Gurim Recovery: nada é montado sozinho\n")
    escrever(raiz, "etc/default/locale", "LANG=pt_BR.UTF-8\n")
    escrever(raiz, "etc/locale.conf", "LANG=pt_BR.UTF-8\n")
    escrever(raiz, "etc/vconsole.conf", "KEYMAP=br-abnt2\n")
    escrever(raiz, "etc/X11/xorg.conf.d/00-teclado.conf",
             'Section "InputClass"\n  Identifier "teclado"\n  MatchIsKeyboard "on"\n'
             '  Option "XkbLayout" "br"\nEndSection\n')
    escrever(raiz, "etc/systemd/journald.conf.d/gurim.conf", "[Journal]\nStorage=volatile\nRuntimeMaxUse=32M\n")
    escrever(raiz, "etc/os-release", 'NAME="Gurim Recovery"\nPRETTY_NAME="Gurim Recovery"\nID=gurim-recovery\n'
             f'ID_LIKE="ubuntu debian"\nVERSION="{versao_app}"\n')
    # sessão: Xorg sem gerenciador de janelas e o app em tela cheia no tty1
    escrever(raiz, "usr/lib/gurim/recovery-sessao", """#!/bin/sh
# Gurim Recovery: sessão gráfica do modo recuperação (roda dentro do xinit).
export LANG=pt_BR.UTF-8 GDK_BACKEND=x11 NO_AT_BRIDGE=1 GURIM_RECOVERY_MODO=recuperacao HOME=/root
setxkbmap br 2>/dev/null
xset s off -dpms 2>/dev/null
xsetroot -solid "#0b1220" 2>/dev/null
while :; do
    python3 /usr/bin/gurim-recovery --recuperacao
    [ $? -eq 3 ] && break          # 3 = o app pediu para sair para o terminal
done
""", 0o755)
    escrever(raiz, "etc/systemd/system/gurim-recovery-sessao.service", """[Unit]
Description=Gurim Recovery (modo recuperação)
After=systemd-user-sessions.service systemd-udev-settle.service dbus.service
Conflicts=getty@tty1.service

[Service]
ExecStartPre=-/usr/bin/pkill -x plymouthd
ExecStart=/usr/bin/xinit /usr/lib/gurim/recovery-sessao -- /usr/lib/xorg/Xorg :0 vt1 -nolisten tcp -keeptty -novtswitch
TTYPath=/dev/tty1
StandardInput=tty
StandardOutput=journal
Restart=always
RestartSec=2

[Install]
WantedBy=gurim-recovery.target
""")
    escrever(raiz, "etc/systemd/system/gurim-recovery.target", """[Unit]
Description=Gurim Recovery
Requires=basic.target
Wants=gurim-recovery-sessao.service NetworkManager.service getty@tty2.service systemd-timesyncd.service
After=basic.target
AllowIsolate=yes
""")
    for nome, alvo in (("etc/systemd/system/default.target", "/etc/systemd/system/gurim-recovery.target"),):
        c = os.path.join(raiz, nome)
        if os.path.lexists(c):
            os.unlink(c)
        os.symlink(alvo, c)
    # serviços que não fazem sentido aqui
    for s in ("apt-daily", "apt-daily-upgrade", "motd-news", "e2scrub_reap", "fstrim",
              "systemd-firstboot", "ssh", "cups", "ModemManager", "lvm2-monitor", "mdmonitor", "smartmontools",
              "mdadm-shutdown", "systemd-pcrphase", "systemd-pcrphase-sysinit", "systemd-tpm2-setup",
              "systemd-tpm2-setup-early", "systemd-boot-update", "systemd-hwdb-update"):
        for ext in (".service", ".timer"):
            c = os.path.join(raiz, "etc/systemd/system", s + ext)
            if not os.path.lexists(c):
                os.symlink("/dev/null", c)


def modulos(raiz, kver, origem="/lib/modules"):
    base = os.path.join(origem, kver)
    if not os.path.isdir(base):
        raise RuntimeError(f"módulos do kernel {kver} não encontrados em {origem}")
    total = 0
    for rel in MODULOS:
        for c in sorted(glob.glob(os.path.join(base, rel))):
            andar = os.walk(c) if os.path.isdir(c) else [(os.path.dirname(c), [], [os.path.basename(c)])]
            for raiz_d, _dirs, arqs in andar:
                for nome in arqs:
                    cam = os.path.join(raiz_d, nome)
                    relm = os.path.relpath(cam, base)
                    if any(fnmatch.fnmatch(relm, p) for p in PULAR_MODULOS):
                        continue
                    d = os.path.join(raiz, "usr/lib/modules", kver, relm)
                    if not os.path.exists(d):
                        os.makedirs(os.path.dirname(d), exist_ok=True)
                        shutil.copy2(cam, d)
                        total += os.path.getsize(cam)
    dependencias_rede(base, os.path.join(raiz, "usr/lib/modules", kver))
    for nome in os.listdir(base):
        if nome in ("modules.builtin", "modules.order", "modules.builtin.modinfo"):
            shutil.copy2(os.path.join(base, nome), os.path.join(raiz, "usr/lib/modules", kver, nome))
    r = rodar(["depmod", "-b", raiz, kver])
    if r.returncode:
        raise RuntimeError("depmod: " + r.stderr.strip()[:200])
    return total


def app_gurim(raiz, projeto):
    """Os arquivos do Gurim Recovery e do motor visual (do projeto, se dado; senão do sistema)."""
    fonte = os.path.join(projeto, "sistema") if projeto else "/"
    arqs = ["usr/bin/gurim-recovery", "usr/lib/gurim/gurim_motor.py", "usr/lib/gurim/gurim_aparencia.py",
            "usr/share/icons/hicolor/scalable/apps/gurim-recovery.svg", "usr/share/icons/hicolor/scalable/apps/gurim-logo.svg",
            # serviço de recuperação (servidor OTA): cliente, chave pública e endereço
            "usr/lib/gurim/gurim_ota.py", "usr/share/gurim/ota/chave-ota.gpg", "etc/gurim/ota.conf"]
    # O motor da troca de versão é uma cópia do próprio Recovery: mexer no Gurim Update não afeta a recuperação.
    motor = []
    for pasta, _d, nomes in os.walk(os.path.join(fonte, "usr/lib/gurim-recovery")):
        motor += [os.path.relpath(os.path.join(pasta, n), fonte) for n in nomes if not n.endswith(".pyc")]
    if "usr/lib/gurim-recovery/sbin/gurim-atualizar-sistema" not in motor:
        raise FileNotFoundError("usr/lib/gurim-recovery/sbin/gurim-atualizar-sistema")
    arqs += sorted(motor)
    pasta_lib = os.path.join(fonte, "usr/lib/gurim")
    arqs += [os.path.join("usr/lib/gurim", a) for a in sorted(os.listdir(pasta_lib)) if a.startswith("gurim_recovery_")]
    for rel in arqs:
        o = os.path.join(fonte, rel)
        if os.path.isfile(o):
            d = os.path.join(raiz, rel)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(o, d)
            if rel.startswith(("usr/bin/", "usr/lib/gurim-recovery/sbin/", "usr/lib/gurim-recovery/libexec/")):
                os.chmod(d, 0o755)
        else:
            if rel in motor or rel.endswith(("gurim_ota.py", "chave-ota.gpg", "ota.conf")):
                raise FileNotFoundError(o)
            log("aviso: falta", rel)


def principal():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", required=True)
    ap.add_argument("--kernel", default=os.uname().release)
    ap.add_argument("--vmlinuz", default=None)
    ap.add_argument("--modulos", default="/lib/modules")
    ap.add_argument("--projeto", default=None)
    ap.add_argument("--sem-squashfs", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    saida = os.path.abspath(a.saida)
    raiz = os.path.join(saida, "raiz")
    if os.path.exists(raiz):
        shutil.rmtree(raiz)
    os.makedirs(raiz)
    inst = instalados()
    faltam = [p for p in PACOTES if p not in inst]
    if faltam:
        log("aviso: não instalados (ficam de fora):", " ".join(faltam))
    essenciais = [ln.split("\t")[0] for ln in rodar(["dpkg-query", "-W", "-f", "${Package}\t${Essential}\n"]).stdout.splitlines()
                  if ln.endswith("\tyes") and ln.split("\t")[0] in inst]
    pac = fechamento(PACOTES + essenciais + [p for p in OPCIONAIS if p in inst], inst)
    log(f"{len(pac)} pacotes")
    esqueleto(raiz)
    total = 0
    for c in arquivos_dos_pacotes(pac):
        if not pular(c):
            total += copiar(c, raiz)
    for c in CACHES:
        if os.path.exists(c):
            total += copiar(c, raiz)
    for c in ("/usr/lib/locale/pt_BR.utf8", "/usr/lib/locale/C.utf8"):
        if os.path.isdir(c):
            for r_, _d, fs in os.walk(c):
                for f in fs:
                    total += copiar(os.path.join(r_, f), raiz)
    log(f"arquivos dos pacotes: {total // 1024 ** 2} MiB")
    versao_app = "?"
    try:
        fonte = os.path.join(a.projeto, "sistema/usr/bin/gurim-recovery") if a.projeto else "/usr/bin/gurim-recovery"
        versao_app = next(ln.split('"')[1] for ln in open(fonte) if ln.startswith("VERSAO = "))
    except (OSError, StopIteration):
        pass
    configurar(raiz, versao_app)
    app_gurim(raiz, a.projeto)
    mt = modulos(raiz, a.kernel, a.modulos)
    log(f"módulos: {mt // 1024 ** 2} MiB")
    info = {"kernel": a.kernel, "versao": versao_app, "pacotes": len(pac), "data": time.strftime("%Y-%m-%d %H:%M")}
    if not a.sem_squashfs:
        sq = os.path.join(saida, "recovery.squashfs")
        if os.path.exists(sq):
            os.unlink(sq)
        args = ["mksquashfs", raiz, sq, "-comp", "zstd", "-Xcompression-level", "19", "-b", "1M", "-noappend",
                "-quiet", "-no-progress"]
        if os.geteuid() != 0:
            args.append("-all-root")
        r = rodar(args)
        if r.returncode:
            log("mksquashfs falhou:", r.stderr[-400:])
            return 1
        info["squashfs"] = os.path.getsize(sq)
        log(f"recovery.squashfs: {os.path.getsize(sq) // 1024 ** 2} MiB")
    conf = os.path.join(a.projeto, "sistema/usr/share/gurim/recovery/initramfs") if a.projeto \
        else "/usr/share/gurim/recovery/initramfs"
    r = rodar(["mkinitramfs", "-d", conf, "-o", os.path.join(saida, "initrd.img"), a.kernel])
    if r.returncode:
        log("mkinitramfs falhou:", r.stderr[-400:])
        return 1
    info["initrd"] = os.path.getsize(os.path.join(saida, "initrd.img"))
    vml = a.vmlinuz or f"/boot/vmlinuz-{a.kernel}"
    try:
        shutil.copy2(vml, os.path.join(saida, "vmlinuz"))
    except OSError as e:
        log(f"erro: não deu para copiar o kernel {vml}: {e}")
        return 1
    with open(os.path.join(saida, "ambiente.json"), "w") as f:
        json.dump(info, f, indent=1)
    log(f"pronto em {int(time.time() - t0)} s")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
