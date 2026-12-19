"""Gurim Recovery — cópia de segurança do boot e montagem da partição de recuperação.

A cópia é feita primeiro numa pasta local ("palco") e depois gravada na partição de recuperação:
  ::/gurim/backup/manifesto.json        o que foi guardado, de onde, quando, e o SHA-256 de cada arquivo
  ::/gurim/backup/esp/EFI/...           a partição EFI inteira (arquivo por arquivo)
  ::/gurim/backup/gpt.bin               tabela de partições do disco do sistema (sgdisk --backup)
  ::/gurim/backup/uefi.txt              entradas da placa-mãe (efibootmgr -v)
  ::/gurim/backup/sistema/...           fstab, /etc/default/grub(.d), grub.cfg
  ::/gurim/backup/kernel/...            vmlinuz e initrd do sistema (o atual e, se couber, um anterior)
  ::/EFI/NexusBoot/Backups/<partuuid>/<Vendor>/...   carregadores no formato que o seletor do Nexus Boot
                                                     já sabe restaurar (com .sha256 e o marcador "ready")
Arranque da partição (shim e GRUB assinados, funciona com Secure Boot):
  ::/EFI/BOOT/BOOTX64.EFI (shim) · grubx64.efi · mmx64.efi · grub.cfg (também em ::/EFI/ubuntu/grub.cfg)
  ::/gurim/vmlinuz · ::/gurim/initrd.img · ::/gurim/recovery.squashfs (ambiente de recuperação)
"""
import datetime
import json
import os
import shutil
import socket

import gurim_recovery_fat as F

VERSAO_MANIFESTO = 1
PASTA = "gurim/backup"
NEXUS = "EFI/NexusBoot/Backups"
ARQ_NEXUS = ("shimx64.efi", "grubx64.efi", "grub.cfg", "systemd-bootx64.efi", "liminex64.efi", "mmx64.efi")
ARQ_NEXUS_WIN = ("Boot/bootmgfw.efi", "Boot/BCD")
ARQ_SISTEMA = {"fstab": "/etc/fstab", "default-grub": "/etc/default/grub", "grub.cfg": "/boot/grub/grub.cfg",
               "os-release": "/etc/os-release", "crypttab": "/etc/crypttab"}
SHIM = ("/usr/lib/shim/shimx64.efi.signed.latest", "/usr/lib/shim/shimx64.efi.signed", "/usr/lib/shim/shimx64.efi")
MOK = ("/usr/lib/shim/mmx64.efi.signed", "/usr/lib/shim/mmx64.efi")
GRUB = ("/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed",)
NEXUS_EFI = ("/usr/lib/nexus-boot/nexus-efi.efi", "/usr/share/nexus-boot/nexus-efi.efi")


def primeiro(caminhos):
    return next((c for c in caminhos if os.path.isfile(c)), None)


def agora():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


# ------------------------------------------------------------------ palco (pasta local)
def capturar(palco, esp_vol, esp_info, disco_info, raiz_info, uefi_txt="", gpt_bin=None, arquivos_sistema=None,
             kernels=(), grub_d="/etc/default/grub.d"):
    """Junta tudo no palco e devolve o manifesto (dict). Nada é gravado no disco do sistema.

    esp_vol: Volume da partição EFI. esp_info/disco_info/raiz_info: dicts do lsblk.
    kernels: [(versão, vmlinuz, initrd)] do mais novo para o mais antigo."""
    if os.path.exists(palco):
        shutil.rmtree(palco)
    os.makedirs(palco)
    tem_esp = esp_vol is not None and esp_vol.copiar_para_fora(os.path.join(palco, "esp"), "EFI")
    rotulo, serial = esp_vol.rotulo_e_serial() if tem_esp else ("", "")
    if gpt_bin and os.path.isfile(gpt_bin):
        shutil.copy2(gpt_bin, os.path.join(palco, "gpt.bin"))
    with open(os.path.join(palco, "uefi.txt"), "w", encoding="utf-8") as f:
        f.write(uefi_txt or "")
    os.makedirs(os.path.join(palco, "sistema"))
    for nome, origem in (ARQ_SISTEMA if arquivos_sistema is None else arquivos_sistema).items():
        if os.path.isfile(origem):
            shutil.copy2(origem, os.path.join(palco, "sistema", nome))
    if grub_d and os.path.isdir(grub_d):
        shutil.copytree(grub_d, os.path.join(palco, "sistema", "default-grub.d"),
                        ignore=shutil.ignore_patterns("*.dpkg-*"))
    guardados = []
    if kernels:
        os.makedirs(os.path.join(palco, "kernel"))
        for versao, vmlinuz, initrd in kernels:
            if os.path.isfile(vmlinuz) and os.path.isfile(initrd):
                shutil.copy2(vmlinuz, os.path.join(palco, "kernel", f"vmlinuz-{versao}"))
                shutil.copy2(initrd, os.path.join(palco, "kernel", f"initrd.img-{versao}"))
                guardados.append(versao)
    # formato do Nexus Boot
    if tem_esp and esp_info.get("partuuid"):
        _nexus(palco, esp_info["partuuid"].lower())
    hashes = F.hashes_da_arvore(palco)
    manifesto = {
        "versao": VERSAO_MANIFESTO, "data": agora(), "maquina": socket.gethostname(),
        "disco": {k: disco_info.get(k) for k in ("path", "size", "model", "ptuuid", "pttype")},
        "esp": {**{k: esp_info.get(k) for k in ("path", "partn", "start", "size", "partuuid", "partlabel",
                                                  "uuid", "parttype")}, "rotulo": rotulo, "serial": serial,
                "presente": bool(tem_esp)} if esp_info else None,
        # posição exata da partição do sistema: se a entrada sumir da tabela, ela volta no mesmo lugar sem formatar
        "raiz": {k: raiz_info.get(k) for k in ("path", "partn", "start", "size", "uuid", "partuuid", "fstype",
                                                "parttype", "partlabel")} if raiz_info else None,
        "kernels": guardados, "arquivos": hashes,
        "bytes": sum(os.path.getsize(os.path.join(r_, a)) for r_, _d, fs in os.walk(palco) for a in fs),
    }
    with open(os.path.join(palco, "manifesto.json"), "w", encoding="utf-8") as f:
        json.dump(manifesto, f, ensure_ascii=False, indent=1)
    return manifesto


def _nexus(palco, partuuid):
    efi = os.path.join(palco, "esp", "EFI")
    if not os.path.isdir(efi):
        return
    for vendor in sorted(os.listdir(efi)):
        origem = os.path.join(efi, vendor)
        if not os.path.isdir(origem) or vendor.lower() in ("boot", "nexusboot") or len(vendor) > 48 \
                or not vendor[:1].isalnum() or not all(c.isalnum() or c in "_-" for c in vendor):
            continue
        nomes = ARQ_NEXUS_WIN if vendor.lower() == "microsoft" else ARQ_NEXUS
        destino = os.path.join(palco, "nexus", partuuid, vendor)
        achou = False
        for rel in nomes:
            c = _achar_sem_caixa(origem, rel)
            if c:
                os.makedirs(destino, exist_ok=True)
                nome = os.path.basename(rel)
                shutil.copy2(c, os.path.join(destino, nome))
                with open(os.path.join(destino, nome + ".sha256"), "w") as f:
                    f.write(F.sha256_arquivo(c))
                achou = achou or nome.lower().endswith(".efi")
        if achou:
            open(os.path.join(destino, "ready"), "w").close()
        elif os.path.isdir(destino):
            shutil.rmtree(destino)


def _achar_sem_caixa(base, rel):
    """FAT não liga para maiúsculas: acha 'Boot/BCD' mesmo se estiver 'boot/bcd'."""
    atual = base
    for parte in rel.split("/"):
        try:
            nomes = os.listdir(atual)
        except OSError:
            return None
        achado = next((n for n in nomes if n.lower() == parte.lower()), None)
        if achado is None:
            return None
        atual = os.path.join(atual, achado)
    return atual if os.path.isfile(atual) else None


# ------------------------------------------------------------------ gravação na partição de recuperação
def gravar_backup(rec_vol, palco):
    """Troca a cópia antiga pela nova. O manifesto vai por último: se a gravação parar no meio, a
    verificação acusa (falta o manifesto novo) em vez de aceitar uma cópia pela metade."""
    rec_vol.apagar(PASTA + "/manifesto.json")
    rec_vol.apagar(PASTA + "/")
    rec_vol.criar_pasta(PASTA)
    for item in sorted(os.listdir(palco)):
        c = os.path.join(palco, item)
        if item in ("manifesto.json", "nexus"):
            continue
        if os.path.isdir(c):
            rec_vol.gravar_arvore(c, f"{PASTA}/{item}")
        else:
            rec_vol.gravar_arquivo(c, f"{PASTA}/{item}")
    nx = os.path.join(palco, "nexus")
    if os.path.isdir(nx):
        for uuid in os.listdir(nx):
            rec_vol.apagar(f"{NEXUS}/{uuid}/")
            rec_vol.gravar_arvore(os.path.join(nx, uuid), f"{NEXUS}/{uuid}")
    rec_vol.gravar_arquivo(os.path.join(palco, "manifesto.json"), PASTA + "/manifesto.json")


def ler_manifesto(rec_vol):
    try:
        return json.loads(rec_vol.ler(PASTA + "/manifesto.json"))
    except (F.ErroFat, ValueError):
        return None


def verificar(rec_vol, manifesto=None):
    """[(arquivo, 'ok'|'diferente'|'falta')] de tudo o que o manifesto diz que foi guardado (sem a pasta nexus,
    que é conferida pelo próprio Nexus)."""
    manifesto = manifesto or ler_manifesto(rec_vol)
    if not manifesto:
        return None
    presentes = set(rec_vol.listar(f"::/{PASTA}"))
    r = []
    for rel, h in sorted(manifesto["arquivos"].items()):
        if rel.startswith("nexus/") or rel == "manifesto.json":
            continue
        caminho = f"{PASTA}/{rel}"
        if caminho not in presentes:
            r.append((rel, "falta"))
            continue
        try:
            r.append((rel, "ok" if F.sha256_bytes(rec_vol.ler(caminho)) == h else "diferente"))
        except F.ErroFat:
            r.append((rel, "falta"))
    return r


# ------------------------------------------------------------------ arranque da partição
# Boot direto para a tela gráfica, sem mensagens de texto nem cursor piscando
ARGS_GRAFICOS = ("quiet splash loglevel=3 rd.udev.log_level=3 udev.log_level=3 systemd.show_status=false "
                 "vt.global_cursor_default=0")


def grub_cfg(serial_rec, serial_esp="", kernel_args=ARGS_GRAFICOS, nexus=False):
    """Menu da partição de recuperação (lido pelo GRUB assinado dela e pela entrada do GRUB do sistema)."""
    linhas = [
        "# Gurim Recovery — gerado pelo Gurim Recovery; é refeito a cada atualização da partição.",
        "set timeout=8", "set default=0", "set gfxpayload=keep",
        f"search --no-floppy --fs-uuid --set=root {serial_rec}",
        "if loadfont unicode; then set gfxmode=auto; terminal_output gfxterm; fi",   # GRUB assinado: módulos embutidos
        "set menu_color_normal=light-gray/black", "set menu_color_highlight=black/light-cyan",
        "",
        'menuentry "Gurim Recovery" --class recovery {',
        f"    linux /gurim/vmlinuz boot=gurim-recovery rec={serial_rec} {kernel_args}",
        "    initrd /gurim/initrd.img", "}",
        'menuentry "Gurim Recovery (vídeo simples, se a tela ficar preta)" --class recovery {',
        f"    linux /gurim/vmlinuz boot=gurim-recovery rec={serial_rec} nomodeset",
        "    initrd /gurim/initrd.img", "}",
    ]
    if serial_esp:
        linhas += [
            'menuentry "Iniciar o Gurim OS (sistema instalado)" --class gurim {',
            f"    search --no-floppy --fs-uuid --set=esp {serial_esp}",
            '    if [ -f ($esp)/EFI/ubuntu/shimx64.efi ]; then chainloader ($esp)/EFI/ubuntu/shimx64.efi',
            '    elif [ -f ($esp)/EFI/ubuntu/grubx64.efi ]; then chainloader ($esp)/EFI/ubuntu/grubx64.efi',
            '    else echo "A partição EFI do sistema não foi encontrada. Use o Gurim Recovery para consertar."; '
            'sleep 8; fi', "}",
        ]
    if nexus:
        linhas += ['if [ -f /EFI/NexusBoot/nexus-efi.efi ]; then',
                   '  menuentry "Seletor do Nexus Boot (reparar boot de outros sistemas)" --class nexus {',
                   "      chainloader /EFI/NexusBoot/nexus-efi.efi", "  }", "fi"]
    linhas += ['menuentry "Configurações da placa-mãe (UEFI)" --class settings { fwsetup }',
               'menuentry "Reiniciar" --class restart { reboot }',
               'menuentry "Desligar" --class shutdown { halt }', ""]
    return "\n".join(linhas)


def montar_arranque(rec_vol, serial_rec, serial_esp="", shim=None, grub=None, mok=None, nexus_efi=None,
                    vmlinuz=None, initrd=None, squashfs=None, kernel_args=ARGS_GRAFICOS):
    """Grava (ou atualiza) o que faz a partição iniciar. Os arquivos grandes do ambiente só são trocados
    quando mudam (mesmo hash)."""
    arquivos = {"gurim/vmlinuz": vmlinuz, "gurim/initrd.img": initrd,
                "gurim/recovery.squashfs": squashfs}
    hashes = {}
    for destino, origem in arquivos.items():
        if not origem or not os.path.isfile(origem) or not os.path.getsize(origem):
            raise F.ErroFat(f"Ambiente incompleto: falta {destino}. Reinstale o Gurim Recovery completo.")
        hashes[destino] = F.sha256_arquivo(origem)
    shim, grub, mok = shim or primeiro(SHIM), grub or primeiro(GRUB), mok or primeiro(MOK)
    if not shim or not grub:
        raise F.ErroFat("shim ou GRUB assinado não encontrado (pacotes shim-signed e grub-efi-amd64-signed)")
    # Menu e carregador só depois da leitura de volta dos três arquivos.
    for destino, origem in arquivos.items():
        if not rec_vol.existe(destino) or rec_vol.sha256(destino) != hashes[destino]:
            rec_vol.gravar_arquivo(origem, destino)
            if rec_vol.sha256(destino) != hashes[destino]:
                raise F.ErroFat(f"SHA-256 não confere após gravar {destino}")
    rec_vol.gravar_arquivo(shim, "EFI/BOOT/BOOTX64.EFI")
    rec_vol.gravar_arquivo(grub, "EFI/BOOT/grubx64.efi")
    if mok:
        rec_vol.gravar_arquivo(mok, "EFI/BOOT/mmx64.efi")
    nexus_efi = nexus_efi or primeiro(NEXUS_EFI)
    if nexus_efi:
        rec_vol.gravar_arquivo(nexus_efi, "EFI/NexusBoot/nexus-efi.efi")
    cfg = grub_cfg(serial_rec, serial_esp, kernel_args, nexus=bool(nexus_efi)).encode()
    for destino in ("EFI/BOOT/grub.cfg", "EFI/ubuntu/grub.cfg"):     # o GRUB assinado procura nos dois
        rec_vol.gravar_bytes(cfg, destino)
    dados = {"data": agora(), "arquivos": hashes}
    rec_vol.gravar_bytes(json.dumps(dados, indent=1).encode(), "gurim/ambiente.json")
    return dados


def _ler_json(vol, rel):
    try:
        return json.loads(vol.ler(rel))
    except (F.ErroFat, ValueError):
        return None


# ------------------------------------------------------------------ entrada no GRUB do sistema
def script_grub_d():
    """/etc/grub.d/42_gurim-recovery: põe "Gurim Recovery" no menu do sistema (lê o menu da partição)."""
    return r'''#!/bin/sh
# Gurim Recovery: entrada no menu do GRUB do sistema. Gerado pelo Gurim Recovery.
set -e
command -v blkid >/dev/null 2>&1 || exit 0
dev=$(blkid -t PARTLABEL=GURIM-RECOVERY -o device 2>/dev/null | head -n1)
[ -n "$dev" ] || dev=$(blkid -t LABEL=GURIMRECOV -o device 2>/dev/null | head -n1)
[ -n "$dev" ] || exit 0
uuid=$(blkid -s UUID -o value "$dev" 2>/dev/null)
[ -n "$uuid" ] || exit 0
cat <<EOF
menuentry "Gurim Recovery" --class recovery {
    insmod part_gpt
    insmod fat
    search --no-floppy --fs-uuid --set=root $uuid
    configfile /EFI/BOOT/grub.cfg
}
EOF
'''
