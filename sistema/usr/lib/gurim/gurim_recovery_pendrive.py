"""Gurim Recovery — pendrive do Gurim: inicia o modo recuperação em qualquer computador e instala o Gurim OS.

Feito do zero no pendrive escolhido (tudo nele é apagado), em quatro partes:
  1  1 MiB   arranque de computadores antigos (BIOS)
  2  1 GiB   FAT32 GURIMPEND: shim e GRUB assinados, kernel, initrd e o ambiente de recuperação
  3  resto   ext4 GURIM-ISO: a ISO do Gurim OS, conferida pela lista assinada (pode ser baixada depois)
  4  1 MiB   ISO 9660 mínima: o instalador não oferece para formatar um disco que tem isso, então ninguém apaga o
             pendrive achando que é o computador
Nunca aceita disco interno nem o disco em que o sistema está; quem chama manda o número de série que a pessoa viu, e
ele é conferido de novo aqui antes de apagar.
"""
import fcntl
import json
import os
import re
import shutil
import struct
import subprocess
import time

import gurim_recovery_boot as B
import gurim_recovery_fat as F
import gurim_recovery_reparo as R
import gurim_recovery_servidor as S

AMBIENTE = "/usr/lib/gurim/recovery"
ARRANQUE = "/usr/lib/gurim-recovery/share/bios"           # boot.img e core.img (gerados no build)
ROTULO, ROTULO_ISO = "GURIMPEND", "GURIM-ISO"
MIB, FAT = 1024 ** 2, 1024
MONTADO = "/run/gurim-recovery/pendrive"
MINIMO, MINIMO_ISO = 3 * 10 ** 9, 7 * 10 ** 9
ETAPAS = ("Preparar o pendrive", "Gravar o Gurim Recovery", "Baixar o Gurim OS", "Gravar e conferir o Gurim OS",
          "Conferir o pendrive")


def _lsblk():
    r = subprocess.run(["lsblk", "-J", "-b", "--tree", "-o", "NAME,PATH,TYPE,SIZE,MODEL,VENDOR,SERIAL,TRAN,RM,HOTPLUG,RO,LABEL,FSTYPE,"
                        "MOUNTPOINTS,PTUUID,PARTN,UUID"], capture_output=True, text=True, timeout=30)
    discos = json.loads(r.stdout or "{}").get("blockdevices", [])
    # sem a árvore (partições dentro do disco) não dá para saber se um pendrive está em uso: melhor não mostrar nenhum
    if any(d.get("type") == "part" for d in discos):
        raise R.ErroReparo("Não consegui ler a divisão dos discos.")
    return discos


def _todos(d):
    yield d
    for f in d.get("children") or []:
        yield from _todos(f)


def listar():
    """Pendrives ligados agora (só USB, graváveis, que não guardam o sistema em uso)."""
    saida = []
    inicio = particao_de_inicio()
    for d in _lsblk():
        if d.get("type") != "disk" or d.get("tran") != "usb" or d.get("ro") or not d.get("size"):
            continue
        partes = list(_todos(d))
        pontos = {p for x in partes for p in (x.get("mountpoints") or []) if p}
        if pontos & {"/", "/boot", "/boot/efi", "/home", "/usr", "/var", "[SWAP]"}:
            continue
        if any(x.get("path") == inicio for x in partes):          # o pendrive em que este Recovery está rodando
            continue
        nome = " ".join(x for x in ((d.get("vendor") or "").strip(), (d.get("model") or "").strip()) if x) or "Pendrive"
        saida.append({"dev": d["path"], "nome": nome, "tamanho": int(d["size"]), "serie": d.get("serial") or "",
                      "tabela": d.get("ptuuid") or "", "rotulos": [x["label"] for x in partes if x.get("label")],
                      "removivel": bool(d.get("rm")), "montado": sorted(pontos),
                      "gurim": any(x.get("label") == ROTULO for x in partes)})
    return saida


def particao_de_inicio():
    try:
        with open("/etc/gurim-recovery-particao") as f:
            return f.read().strip()
    except OSError:
        return ""


def versoes():
    """ISOs que o servidor oferece: [{"canal","versao","iso":{...}}], a estável primeiro. Tudo sai de listas assinadas."""
    import gurim_ota as O
    import gurim_iso as I
    from urllib.request import Request, urlopen
    canais = O.ler_canais(trabalho="/run/gurim-recovery/ota" if os.geteuid() == 0 else None)["canais"]
    saida = []
    for canal in ("estavel", "recente"):
        e = canais[canal]
        if any(x["versao"] == e["versao"] for x in saida):
            continue
        if "iso" in e:
            saida.append({"canal": canal, "versao": e["versao"], "iso": e["iso"]})
            continue
        nome = f"gurim-os-{e['versao']}-amd64.iso"
        for lista in I.listas_do_servidor(e["versao"]):
            dados, assinatura = lista[0], lista[1]
            soma = next((s for s, v in (I.ler_assinada(dados, assinatura) or {}).items() if v == e["versao"]), None)
            if not soma:
                continue
            url = f"versoes/{e['versao']}/{nome}"
            for b in O.servidores():
                try:
                    with urlopen(Request(f"{b}/{url}", method="HEAD", headers={"User-Agent": "Gurim"}), timeout=20) as r:
                        tam = int(r.headers["Content-Length"])
                except (OSError, ValueError, TypeError):
                    continue
                saida.append({"canal": canal, "versao": e["versao"], "iso": {"url": url, "tamanho": tam, "sha256": soma}})
                break
            break
    return saida


def menu(serial, versao=None):
    """grub.cfg do pendrive (UEFI e BIOS). Com ISO, a entrada de instalar; o pedido feito pela tela vale uma vez."""
    args = "quiet loglevel=3 gurim.pendrive"
    ln = ["# Pendrive do Gurim — gerado pelo Gurim Recovery", "set timeout=10", "set default=recovery", "set gfxpayload=keep",
          f"search --no-floppy --fs-uuid --set=root {serial}",
          "if [ \"$grub_platform\" = pc ]; then insmod all_video; insmod font; fi",
          "if loadfont /gurim/unicode.pf2; then set gfxmode=auto; insmod gfxterm; terminal_output gfxterm; fi",
          "set menu_color_normal=light-gray/black", "set menu_color_highlight=black/light-cyan"]
    if versao:
        ln += ["if [ -s /gurim/grubenv ]; then load_env -f /gurim/grubenv instalar; fi",
               'if [ "$instalar" = 1 ]; then set default=instalar; set timeout=3; set instalar=0; '
               "save_env -f /gurim/grubenv instalar; fi"]
    ln += ['menuentry "Gurim Recovery (consertar ou recuperar este computador)" --id recovery {',
           f"    linux /gurim/vmlinuz boot=gurim-recovery rec={serial} {args}", "    initrd /gurim/initrd.img", "}"]
    if versao:
        casper = ("boot=casper iso-scan/filename=/gurim.iso username=gurim hostname=gurim locale=pt_BR.UTF-8 "
                  "keyboard-configuration/layoutcode=br")
        for titulo, ident, extra in ((f"Instalar o Gurim OS {versao}", "instalar", "quiet splash --"),
                                     (f"Instalar o Gurim OS {versao} (vídeo simples)", "instalar-simples", "nomodeset --")):
            ln += [f'menuentry "{titulo}" --id {ident} {{', f"    search --no-floppy --label --set=iso {ROTULO_ISO}",
                   "    loopback loop ($iso)/gurim.iso", f"    linux (loop)/casper/vmlinuz {casper} {extra}",
                   "    initrd (loop)/casper/initrd.lz", "}"]
    ln += ['menuentry "Gurim Recovery (vídeo simples, se a tela ficar preta)" --id simples {',
           f"    linux /gurim/vmlinuz boot=gurim-recovery rec={serial} gurim.pendrive nomodeset",
           "    initrd /gurim/initrd.img", "}",
           'if [ "$grub_platform" = efi ]; then menuentry "Configurações da placa-mãe (UEFI)" { fwsetup }; fi',
           'menuentry "Reiniciar" { reboot }', 'menuentry "Desligar" { halt }', ""]
    return "\n".join(ln)


def _env(instalar):
    t = f"# GRUB Environment Block\ninstalar={instalar}\n"
    return (t + "#" * (1024 - len(t))).encode()


def _sh(args, saida, **k):
    return R.rodar(args, saida, **k)


def _parte(dev, n):
    return f"{dev}p{n}" if dev[-1].isdigit() else f"{dev}{n}"


def _desmontar(dev):
    for d in _lsblk():
        if d["path"] == dev:
            for x in _todos(d):
                for p in x.get("mountpoints") or []:
                    if p:
                        r = subprocess.run(["umount", p], capture_output=True, text=True, timeout=120)
                        if r.returncode:
                            raise R.ErroReparo(f"O pendrive está em uso ({p}). Feche os arquivos abertos nele e tente de novo.")


def arranque_bios(dev, inicio_bios):
    """O que o grub-bios-setup faz: boot.img no setor 0 (sem tocar na tabela) e core.img na partição de arranque."""
    with open(os.path.join(ARRANQUE, "boot.img"), "rb") as f:
        boot = bytearray(f.read())
    with open(os.path.join(ARRANQUE, "core.img"), "rb") as f:
        core = bytearray(f.read())
    if len(boot) != 512 or len(core) > MIB - 512:
        raise R.ErroReparo("arranque para BIOS inválido")
    core += bytes(-len(core) % 512)
    setores = len(core) // 512
    struct.pack_into("<Q", boot, 0x5C, inicio_bios)           # onde começa o core.img
    boot[0x66:0x68] = b"\x90\x90"                             # confia no número de disco que a BIOS informa
    struct.pack_into("<QHH", core, 0x1F4, inicio_bios + 1, setores - 1, 0x820)
    with open(dev, "r+b", buffering=0) as d:
        mbr = bytearray(d.read(512))
        mbr[:440] = boot[:440]
        d.seek(inicio_bios * 512)
        d.write(core)
        d.seek(0)
        d.write(mbr)
        os.fsync(d.fileno())


def conferir_alvo(dev, serie, tamanho):
    p = next((x for x in listar() if x["dev"] == dev), None)
    if not p or p["serie"] != serie or p["tamanho"] != int(tamanho):
        raise R.ErroReparo("O pendrive escolhido saiu ou mudou de lugar. Escolha de novo.")
    return p


def criar(dev, serie, tamanho, saida=None, versao=None, iso=None, parar=None):
    """Apaga o pendrive e faz o do Gurim. versao: baixa essa ISO do servidor; iso: usa um arquivo; nenhum: só o Recovery."""
    import gurim_iso as I
    import gurim_ota as O
    alvo = conferir_alvo(dev, serie, tamanho)
    com_iso = bool(versao or iso)
    oferta = None
    if alvo["tamanho"] < (MINIMO_ISO if com_iso else MINIMO):
        raise R.ErroReparo(f"O pendrive é pequeno: precisa de {'8' if com_iso else '4'} GB ou mais.")
    if versao:
        oferta = next((x for x in versoes() if x["versao"] == versao), None)
        if not oferta:
            raise R.ErroReparo(f"O servidor não oferece a ISO do Gurim OS {versao}.")
    precisa = oferta["iso"]["tamanho"] if oferta else os.path.getsize(iso) if iso else 0
    if precisa and alvo["tamanho"] - (FAT + 80) * MIB < precisa * 1.02:
        raise R.ErroReparo("A ISO não cabe neste pendrive. Use um maior.")
    if iso and os.stat(iso).st_dev in {os.stat(x["path"]).st_rdev for d in _lsblk() if d["path"] == dev for x in _todos(d)}:
        raise R.ErroReparo("A ISO está dentro do próprio pendrive, que vai ser apagado. Copie para o computador antes.")
    R.etapa(saida, ETAPAS[0])
    _desmontar(dev)
    conferir_alvo(dev, serie, tamanho)
    with open(dev, "rb") as trava:            # o udev (e quem monta sozinho) espera terminar
        fcntl.flock(trava, fcntl.LOCK_EX)
        vol = _dividir_e_gravar(dev, saida)
    subprocess.run(["udevadm", "trigger", "--settle", dev], capture_output=True, timeout=60)
    if com_iso:
        guardar_iso(_parte(dev, 3), vol, saida, oferta, iso, parar)
    R.etapa(saida, ETAPAS[4])
    subprocess.run(["sync"], timeout=1800)
    subprocess.run(["blockdev", "--flushbufs", dev], capture_output=True, timeout=600)
    amb = B._ler_json(vol, "gurim/ambiente.json") or {}
    if not amb.get("arquivos"):
        raise R.ErroReparo("O pendrive não guardou os arquivos direito. Ele pode estar com defeito: tente outro.")
    for nome, soma in amb["arquivos"].items():
        if vol.sha256(nome) != soma:
            raise R.ErroReparo("O pendrive não guardou os arquivos direito. Ele pode estar com defeito: tente outro.")
    R.registrar("pendrive pronto e conferido", saida)


def _dividir_e_gravar(dev, saida):
    _sh(["wipefs", "-a", "-f", dev], saida)
    subprocess.run(["sgdisk", "--zap-all", dev], capture_output=True, timeout=60)
    _sh(["sgdisk", "-a", "2048", "-n1:2048:4095", "-t1:ef02", "-n4:4096:6143", "-t4:8300",
         "-c4:GURIM-LEIA", f"-n2:6144:+{FAT}M", "-t2:ef00", "-c2:GURIM-PENDRIVE",
         "-n3:0:0", "-t3:8300", "-c3:GURIM-ISO", dev], saida)
    subprocess.run(["blockdev", "--rereadpt", dev], capture_output=True, timeout=60)
    for _ in range(40):
        if os.path.exists(_parte(dev, 3)):
            break
        time.sleep(0.25)
    else:
        raise R.ErroReparo("O pendrive não aceitou a nova divisão. Tire, coloque de novo e repita.")
    F.formatar(_parte(dev, 2), 0, 0, ROTULO)
    _sh(["mkfs.ext4", "-q", "-F", "-m", "0", "-T", "largefile4", "-O", "^has_journal", "-L", ROTULO_ISO, _parte(dev, 3)],
        saida, timeout=1800)
    R.etapa(saida, ETAPAS[1])
    vol = F.Volume(_parte(dev, 2))
    serial = vol.rotulo_e_serial()[1]
    B.montar_arranque(vol, serial, vmlinuz=f"{AMBIENTE}/vmlinuz", initrd=f"{AMBIENTE}/initrd.img",
                      squashfs=f"{AMBIENTE}/recovery.squashfs")
    fonte = next((c for c in ("/usr/share/grub/unicode.pf2", "/boot/grub/fonts/unicode.pf2") if os.path.isfile(c)), None)
    if fonte:
        vol.gravar_arquivo(fonte, "gurim/unicode.pf2")
    _menu(vol, serial, None)
    arranque_bios(dev, 2048)
    with open(os.path.join(ARRANQUE, "guarda.iso"), "rb") as f, open(_parte(dev, 4), "r+b", buffering=0) as d:
        d.write(f.read())
        os.fsync(d.fileno())
    return vol


def _menu(vol, serial, versao, instalar=0):
    vol.gravar_bytes(_env(instalar), "gurim/grubenv")
    vol.gravar_bytes(json.dumps({"versao": versao}).encode(), "gurim/pendrive.json")
    cfg = menu(serial, versao).encode()
    for c in ("EFI/BOOT/grub.cfg", "EFI/ubuntu/grub.cfg"):
        vol.gravar_bytes(cfg, c)


def ler_estado(vol):
    return B._ler_json(vol, "gurim/pendrive.json")


def guardar_iso(parte, vol, saida=None, oferta=None, iso=None, parar=None):
    """Põe a ISO conferida na terceira partição. O menu só ganha "Instalar" depois dela conferida no pendrive."""
    import gurim_iso as I
    import gurim_ota as O
    serial = vol.rotulo_e_serial()[1]
    R.soltar(MONTADO)
    os.makedirs(MONTADO, exist_ok=True)
    _sh(["mount", "-t", "ext4", parte, MONTADO], saida)
    try:
        final = os.path.join(MONTADO, "gurim.iso")
        medidor = R.Medidor(saida)

        def parou():
            if parar is not None and parar.is_set():
                raise R.Parado("Parado a pedido. O que já foi baixado fica no pendrive e continua depois.")
        if oferta:
            R.etapa(saida, ETAPAS[2])
            i = oferta["iso"]
            if not O.caminho_seguro(i["url"]):
                raise R.ErroReparo("Dados da ISO inválidos na lista.")
            nova = os.path.join(MONTADO, "baixando", os.path.basename(i["url"]))
            os.makedirs(os.path.dirname(nova), exist_ok=True)
            if os.path.exists(final):
                _menu(vol, serial, None)          # não cabem duas: a de antes só serve se for a mesma
                if os.path.getsize(final) == i["tamanho"]:
                    os.replace(final, nova)
                else:
                    os.unlink(final)
            for velho in os.listdir(os.path.dirname(nova)):
                if not velho.startswith(os.path.basename(nova)):
                    os.unlink(os.path.join(os.path.dirname(nova), velho))

            def prog(feito, total, _t):
                parou()
                medidor(feito, total)
            S.esperando_a_rede(lambda andou: O._baixar_arquivo(
                O._fontes(None), i["url"], O.Path(nova), i["tamanho"], i["sha256"],
                lambda f: (andou(f), prog(f, i["tamanho"], "")), 0, i["tamanho"]), saida, parar)
            versao, soma = oferta["versao"], i["sha256"]
            os.replace(nova, final)
        else:
            R.etapa(saida, ETAPAS[3])
            total = os.path.getsize(iso)

            def prog2(fr):
                parou()
                medidor(int(fr * total), total)
            try:
                _c, versao = I.conferir(iso, final, prog2)
            except I.NaoConfere as e:
                txt = str(e).replace(" Nada foi alterado.", "")
                raise R.ErroReparo(txt[:1].upper() + txt[1:] + " O pendrive ficou só com o Recovery, que já funciona.")
            soma = None
        for n in os.listdir(MONTADO):
            if n == "baixando":
                shutil.rmtree(os.path.join(MONTADO, n), ignore_errors=True)
        # lê de volta do pendrive, não da memória
        R.etapa(saida, ETAPAS[3])
        subprocess.run(["sync", "-f", final], timeout=3600)
        fd = os.open(final, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
        tam = os.path.getsize(final)
        lida = I.so_somar(final, lambda fr: (parou(), medidor(int(fr * tam), tam)))
        if lida != (soma or I.so_somar(iso)):
            os.unlink(final)
            raise R.ErroReparo("O pendrive não guardou a ISO direito. Ele pode estar com defeito: tente outro.")
    finally:
        R.soltar(MONTADO)
    _menu(vol, serial, versao)
    R.registrar(f"Gurim OS {versao} guardado e conferido no pendrive", saida)
    return versao


# ------------------------------------------------------------------ com o computador iniciado pelo pendrive
def meu():
    """(volume, partição da ISO, versão guardada) do pendrive que iniciou este Recovery, ou None."""
    p = particao_de_inicio()
    if not p or not R.pelo_pendrive():
        return None
    for d in _lsblk():
        partes = list(_todos(d))
        if any(x["path"] == p for x in partes):
            iso = next((x["path"] for x in partes if x.get("label") == ROTULO_ISO), None)
            vol = F.Volume(p)
            return {"vol": vol, "iso": iso, "versao": (ler_estado(vol) or {}).get("versao"), "tamanho": int(d["size"])}
    return None


def baixar_para_instalar(versao, saida=None, parar=None):
    m = meu()
    if not m or not m["iso"]:
        raise R.ErroReparo("Não achei o espaço da ISO neste pendrive.")
    oferta = next((x for x in versoes() if x["versao"] == versao), None)
    if not oferta:
        raise R.ErroReparo(f"O servidor não oferece a ISO do Gurim OS {versao}.")
    return guardar_iso(m["iso"], m["vol"], saida, oferta, None, parar)


def iniciar_instalador():
    """O próximo início, pelo pendrive, abre o instalador. Devolve True se a placa-mãe já foi avisada (UEFI)."""
    m = meu()
    if not m or not m["versao"]:
        raise R.ErroReparo("Este pendrive ainda não tem o Gurim OS.")
    _menu(m["vol"], m["vol"].rotulo_e_serial()[1], m["versao"], 1)
    os.sync()
    if not os.path.isdir("/sys/firmware/efi"):
        return False
    r = subprocess.run(["efibootmgr"], capture_output=True, text=True, timeout=30)
    atual = re.search(r"^BootCurrent: *([0-9A-Fa-f]{4})", r.stdout, re.M)
    return bool(atual) and subprocess.run(["efibootmgr", "-q", "-n", atual.group(1)], capture_output=True, timeout=30).returncode == 0
