"""Gurim Recovery — diagnóstico e consertos do boot (modo recuperação, como root).

O diagnóstico compara o disco de agora com o manifesto guardado na partição de recuperação e devolve uma
lista de problemas, cada um com o conserto que resolve. O registro de tudo o que é feito vai para a tela e
para /run/gurim-recovery/registro.txt (a partição de recuperação nunca é gravada no modo recuperação).

Consertos:
  recriar_raiz      a entrada da partição do sistema sumiu da tabela, mas os arquivos continuam no disco (a
                    assinatura do sistema de arquivos confere com o espelho): recria a entrada no mesmo lugar,
                    com o mesmo PARTUUID, SEM formatar; depois os outros consertos refazem EFI, GRUB e /boot
  recriar_esp       a partição EFI sumiu: cria de novo no mesmo lugar (mesmo PARTUUID, mesmo UUID do FAT,
                    assim o fstab e as entradas da placa continuam valendo) e devolve os arquivos da cópia
  restaurar_esp     a partição EFI existe mas faltam carregadores ou estão danificados: devolve da cópia,
                    conferindo o SHA-256; o que estava lá e era diferente fica como .gurim-anterior
  entradas_uefi     registra de novo "Gurim OS" e "Gurim Recovery" na placa-mãe (sem tirar as outras)
  fstab_esp         o fstab aponta para uma partição EFI que não existe mais: troca pelo UUID da atual
  kernel            falta kernel/initrd em /boot: devolve, nesta ordem, da cópia na partição de recuperação, do
                    servidor OTA do Gurim (quando configurado) ou do repositório oficial (precisa de internet)
  reinstalar_kernel o mesmo, à força (kernel ou initrd corrompidos): reinstala pelo repositório e gera o initrd
  grub              reinstala o GRUB pelo sistema instalado (chroot: grub-install + update-grub)
"""
import os
import re
import shutil
import subprocess
import tempfile
import time

import gurim_recovery_boot as B
import gurim_recovery_disco as D
import gurim_recovery_fat as F

REGISTRO = "/run/gurim-recovery/registro.txt"
CARREGADORES = ("EFI/ubuntu/shimx64.efi", "EFI/ubuntu/grubx64.efi")


class ErroReparo(Exception):
    pass


def registrar(texto, saida=None):
    linha = time.strftime("%H:%M:%S ") + texto
    try:
        os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
        with open(REGISTRO, "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except OSError:
        pass
    if saida:
        saida(texto)


def rodar(args, saida=None, timeout=900, entrada=None):
    registrar("$ " + " ".join(args), saida)
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=entrada,
                       env={**os.environ, "LC_ALL": "C", "MTOOLS_SKIP_CHECK": "1"})
    txt = (r.stdout + r.stderr).strip()
    if txt:
        registrar(txt[-2000:], saida)
    if r.returncode:
        raise ErroReparo(f"{args[0]} falhou ({r.returncode}): {txt[-300:]}")
    return r.stdout


# ------------------------------------------------------------------ diagnóstico
def problema(pid, titulo, texto, conserto, grave=True, **extra):
    return {"id": pid, "titulo": titulo, "texto": texto, "conserto": conserto, "grave": grave, **extra}


def achar_por(discos, chave, valor):
    if not valor:
        return None, None
    for d in discos:
        for p in d["particoes"]:
            if (p.get(chave) or "").lower() == valor.lower():
                return d, p
    return None, None


def volume_de(p):
    return F.Volume(p["path"])


def _uuid_bytes(b):
    h = b.hex()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def ler_assinatura(disco_path, start_setor):
    """(fstype, uuid) do sistema de arquivos que está no disco a partir do setor dado, lendo direto o
    superbloco (funciona mesmo sem a partição existir na tabela). None se não reconhecer ou não der para ler."""
    try:
        with open(disco_path, "rb") as f:
            base = int(start_setor) * D.SETOR
            f.seek(base + 0x10000)                 # btrfs: superbloco em 64 KiB
            sb = f.read(0x60)
            if sb[0x40:0x48] == b"_BHRfS_M":
                return "btrfs", _uuid_bytes(sb[0x20:0x30])
            f.seek(base + 1024)                    # ext2/3/4: superbloco em 1 KiB
            sb = f.read(0x80)
            if sb[0x38:0x3A] == b"\x53\xef":
                return "ext4", _uuid_bytes(sb[0x68:0x78])
            f.seek(base)                           # xfs: superbloco no começo
            sb = f.read(0x30)
            if sb[:4] == b"XFSB":
                return "xfs", _uuid_bytes(sb[0x20:0x30])
    except (OSError, ValueError, TypeError):
        pass
    return None


def lugar_livre(disco, ini, fim):
    """None se os setores ini..fim estão livres no disco; senão o caminho da partição que ocupa."""
    for p in disco.get("particoes") or []:
        a = p.get("start") or 0
        b = a + p["size"] // D.SETOR - 1
        if not (fim < a or ini > b):
            return p["path"]
    return None


def problema_sem_raiz(raiz_m, d_sis, ler_sig):
    titulo = "A partição do sistema sumiu"
    if not raiz_m.get("start") or not raiz_m.get("size"):
        return problema("sem_raiz", titulo, "A partição onde o Gurim OS está instalado não aparece, e a cópia é antiga "
                        "(não guardou a posição dela no disco). Confira se o disco está ligado.", None)
    if d_sis is None:
        return problema("sem_raiz", titulo, "O disco do Gurim OS não aparece. Confira se ele está ligado e se é o "
                        "mesmo disco de antes.", None)
    ini = int(raiz_m["start"])
    fim = ini + int(raiz_m["size"]) // D.SETOR - 1
    ocupado = lugar_livre(d_sis, ini, fim)
    if ocupado:
        return problema("sem_raiz", titulo, f"O lugar onde o sistema ficava agora é ocupado por {ocupado}. O Recovery "
                        "não mexe em outra partição.", None)
    sig = ler_sig(d_sis["path"], ini) if ler_sig else None
    if sig and (sig[1] or "").lower() == (raiz_m.get("uuid") or "").lower():
        return problema("sem_raiz", titulo,
                        "A partição do Gurim OS foi apagada da tabela, mas os arquivos continuam no disco. O Recovery "
                        "recria a partição no mesmo lugar (sem formatar, seus arquivos ficam), refaz a partição EFI, o "
                        "GRUB e os arquivos de boot pelo espelho e deixa o Gurim OS pronto para a próxima "
                        "inicialização.", "recriar_raiz", disco=d_sis)
    return problema("sem_raiz", titulo,
                    "A partição do Gurim OS foi apagada e o lugar dela foi formatado ou sobrescrito: os arquivos do "
                    "sistema não estão mais lá. Para voltar a iniciar é preciso reinstalar o sistema (pelo pendrive "
                    "ou, quando existir, pelo servidor do Gurim).", None)


def diagnosticar(manifesto, discos, boot, ler_fstab=None, ler_boot_dir=None, ler_sig=ler_assinatura):
    """Lista de problemas (vazia = boot em ordem). ler_fstab()/ler_boot_dir(): funções que leem o sistema
    instalado (montado só leitura pelo chamador); None = não deu para montar."""
    if not manifesto:
        return [problema("sem_copia", "Sem cópia de segurança do boot",
                         "A partição de recuperação não tem a cópia do boot. Dá para consertar o GRUB pelo "
                         "sistema instalado, mas não para recriar a partição EFI.", "grub")]
    probs = []
    esp_m = manifesto.get("esp") or {}
    d_esp, p_esp = achar_por(discos, "partuuid", esp_m.get("partuuid"))
    if p_esp is None:
        d_esp, p_esp = achar_por(discos, "uuid", esp_m.get("serial") or esp_m.get("uuid"))
    disco_m = manifesto.get("disco") or {}
    d_sis, _ = achar_por(discos, "ptuuid", disco_m.get("ptuuid"))
    if d_sis is None:
        d_sis = next((d for d in discos if d.get("path") == disco_m.get("path")), None)
    if p_esp is None:
        probs.append(problema("sem_esp", "A partição EFI sumiu",
                              "A partição de boot (EFI) do Gurim OS não está mais no disco. Sem ela a placa-mãe "
                              "não acha o sistema.", "recriar_esp", disco=d_sis))
    else:
        try:
            presentes = {x.lower() for x in volume_de(p_esp).listar()}
            faltam = [c for c in CARREGADORES if c.lower() not in presentes]
        except F.ErroFat:
            faltam, presentes = list(CARREGADORES), set()
            probs.append(problema("esp_ilegivel", "A partição EFI está danificada",
                                  "Não dá para ler a partição EFI (formatação perdida).", "recriar_esp",
                                  disco=d_esp, particao=p_esp))
        if faltam and presentes:
            probs.append(problema("esp_sem_arquivos", "Faltam arquivos de boot",
                                  "Faltam na partição EFI: " + ", ".join(faltam) + ".", "restaurar_esp",
                                  particao=p_esp))
        if (p_esp.get("parttype") or "").lower() != D.TIPO_ESP:
            probs.append(problema("esp_tipo", "Tipo da partição EFI trocado",
                                  "A partição EFI não está marcada como \"EFI System\"; a placa-mãe ignora.",
                                  "tipo_esp", disco=d_esp, particao=p_esp))
    # entradas da placa-mãe
    if boot is not None and D.eh_uefi():
        alvo = (esp_m.get("partuuid") or "").lower()
        tem = any(e["partuuid"] == alvo and "ubuntu" in e["caminho"].lower() for e in boot["entradas"])
        if not tem:
            probs.append(problema("sem_entrada", "A placa-mãe esqueceu o Gurim OS",
                                  "Não há entrada de boot do Gurim OS na placa-mãe (UEFI).", "entradas_uefi",
                                  grave=False))
    # sistema instalado
    raiz_m = manifesto.get("raiz") or {}
    _d, p_raiz = achar_por(discos, "uuid", raiz_m.get("uuid"))
    if p_raiz is None:
        probs.append(problema_sem_raiz(raiz_m, d_sis, ler_sig))
    else:
        if ler_fstab:
            fstab = ler_fstab()
            if fstab is not None and esp_m:
                m = re.search(r"^UUID=(\S+)\s+/boot/efi\s", fstab, re.M)
                atual = (p_esp or {}).get("uuid") if p_esp else None
                if m and atual and m.group(1).upper() != atual.upper():
                    probs.append(problema("fstab_esp", "O sistema procura a partição EFI antiga",
                                          f"O fstab aponta para UUID={m.group(1)}, mas a partição EFI agora é "
                                          f"{atual}.", "fstab_esp", grave=False, uuid_novo=atual))
        if ler_boot_dir:
            nomes = ler_boot_dir()
            if nomes is not None:
                if not any(n.startswith("vmlinuz-") for n in nomes) or not any(n.startswith("initrd.img-") for n in nomes):
                    probs.append(problema("sem_kernel", "O kernel do sistema sumiu",
                                          "Não há kernel ou initrd em /boot do sistema instalado.", "kernel"))
                if "grub" not in nomes:
                    probs.append(problema("sem_grub", "A configuração do GRUB sumiu",
                                          "Falta /boot/grub no sistema instalado.", "grub"))
    return probs


# ------------------------------------------------------------------ consertos
def plano_recriar_esp(manifesto, disco):
    """(argumentos do sgdisk, texto) para recriar a ESP exatamente onde estava. Recusa se o lugar estiver
    ocupado por outra partição."""
    esp = manifesto["esp"]
    ini, tam = int(esp["start"]), int(esp["size"]) // D.SETOR
    fim = ini + tam - 1
    for p in disco["particoes"]:
        a = p.get("start") or 0
        b = a + p["size"] // D.SETOR - 1
        if not (fim < a or ini > b):
            raise ErroReparo(f"O lugar da partição EFI antiga agora é ocupado por {p['path']}. "
                             "Libere o espaço ou escolha outro lugar.")
    n = int(esp.get("partn") or 1)
    if any(int(p.get("partn") or 0) == n for p in disco["particoes"]):
        n = next(i for i in range(1, 129) if all(int(p.get("partn") or 0) != i for p in disco["particoes"]))
    args = ["sgdisk", f"-n{n}:{ini}:{fim}", f"-t{n}:ef00", f"-c{n}:{esp.get('partlabel') or 'EFI'}"]
    if esp.get("partuuid"):
        args.append(f"-u{n}:{esp['partuuid']}")
    texto = (f"Criar a partição {n} em {disco['path']} (setores {ini}–{fim}, {tam * D.SETOR // 1024 ** 2} MiB, "
             f"tipo EFI), formatar em FAT32 com o UUID {esp.get('serial') or 'novo'} e devolver os arquivos da cópia.")
    return args + [disco["path"]], texto, n


def recriar_raiz(manifesto, disco, saida=None):
    """Recria a ENTRADA da partição do sistema no mesmo lugar (mesmo PARTUUID e tipo). Não formata nada."""
    r = manifesto["raiz"]
    ini = int(r["start"])
    fim = ini + int(r["size"]) // D.SETOR - 1
    ocupado = lugar_livre(disco, ini, fim)
    if ocupado:
        raise ErroReparo(f"O lugar da partição do sistema agora é ocupado por {ocupado}.")
    sig = ler_assinatura(disco["path"], ini)
    if not sig or sig[1].lower() != (r.get("uuid") or "").lower():
        raise ErroReparo("Os arquivos do sistema não estão mais no lugar de antes; recriar a partição não adiantaria.")
    n = int(r.get("partn") or 2)
    if any(int(p.get("partn") or 0) == n for p in disco["particoes"]):
        n = next(i for i in range(1, 129) if all(int(p.get("partn") or 0) != i for p in disco["particoes"]))
    args = ["sgdisk", f"-n{n}:{ini}:{fim}", f"-t{n}:{r.get('parttype') or '8300'}"]
    if r.get("partlabel"):
        args.append(f"-c{n}:{r['partlabel']}")
    if r.get("partuuid"):
        args.append(f"-u{n}:{r['partuuid']}")
    rodar(args + [disco["path"]], saida)
    if shutil.which("partx"):
        subprocess.run(["partx", "-u", disco["path"]], capture_output=True)
    dev = caminho_particao(disco["path"], n)
    for _ in range(20):
        if os.path.exists(dev):
            break
        time.sleep(0.5)
    if not os.path.exists(dev):
        rodar(["partx", "-a", "--nr", str(n), disco["path"]], saida)
    registrar(f"partição do sistema recriada em {dev} (sem formatar; {sig[0]} {sig[1]} conferido)", saida)
    return dev


def caminho_particao(disco_path, n):
    return f"{disco_path}p{n}" if re.search(r"\d$", disco_path) else f"{disco_path}{n}"


def recriar_esp(manifesto, disco, rec_vol, saida=None):
    args, _txt, n = plano_recriar_esp(manifesto, disco)
    rodar(args, saida)
    rodar(["partx", "-u", disco["path"]], saida) if shutil.which("partx") else None
    dev = caminho_particao(disco["path"], n)
    for _ in range(20):
        if os.path.exists(dev):
            break
        time.sleep(0.5)
    if not os.path.exists(dev):
        rodar(["partx", "-a", "--nr", str(n), disco["path"]], saida)
    F.formatar(dev, 0, 0, manifesto["esp"].get("rotulo") or "EFI", serial=manifesto["esp"].get("serial") or None)
    registrar(f"partição EFI recriada em {dev}", saida)
    return restaurar_esp(F.Volume(dev), rec_vol, saida, tudo=True)


def restaurar_esp(esp_vol, rec_vol, saida=None, tudo=False):
    """Devolve os arquivos da cópia. tudo=False: só os que faltam ou que não são carregadores válidos."""
    manifesto = B.ler_manifesto(rec_vol)
    if not manifesto:
        raise ErroReparo("Sem cópia de segurança do boot na partição de recuperação.")
    with tempfile.TemporaryDirectory(prefix="gurim-esp-", dir="/run" if os.access("/run", os.W_OK) else None) as tmp:
        rec_vol._m("mcopy", "-n", "-s", "-m", f"::/{B.PASTA}/esp/EFI", tmp)
        base = os.path.join(tmp, "EFI")
        ruins = []
        for rel, h in manifesto["arquivos"].items():
            if rel.startswith("esp/"):
                c = os.path.join(tmp, rel[4:])
                if not os.path.isfile(c) or F.sha256_arquivo(c) != h:
                    ruins.append(rel)
        if ruins:
            raise ErroReparo("A cópia de segurança está danificada (" + ", ".join(ruins[:5]) + "). Nada foi gravado.")
        presentes = {x.lower(): x for x in esp_vol.listar()}
        gravados = 0
        for raiz_d, _dirs, arqs in os.walk(base):
            for a in arqs:
                c = os.path.join(raiz_d, a)
                rel = "EFI/" + os.path.relpath(c, base).replace(os.sep, "/")
                atual = presentes.get(rel.lower())
                if atual and not tudo:
                    try:
                        dados = esp_vol.ler(atual)
                    except F.ErroFat:
                        dados = b""
                    if dados == open(c, "rb").read():
                        continue
                    if rel.lower().endswith(".efi") and dados[:2] == b"MZ":
                        continue        # carregador válido (talvez mais novo que a cópia): fica
                    esp_vol.gravar_bytes(dados, atual + ".gurim-anterior")
                esp_vol.gravar_arquivo(c, rel)
                gravados += 1
        registrar(f"{gravados} arquivo(s) devolvidos à partição EFI", saida)
        return gravados


def entradas_uefi(disco_path, partn, rec_disco=None, rec_partn=None, saida=None):
    boot = D.ler_efibootmgr()
    nomes = {e["nome"] for e in boot["entradas"]}
    if "Gurim OS" not in nomes:
        rodar(["efibootmgr", "-q", "-c", "-d", disco_path, "-p", str(partn), "-L", "Gurim OS",
               "-l", r"\EFI\ubuntu\shimx64.efi"], saida)
    if rec_disco and rec_partn and D.NOME_ENTRADA not in nomes:
        # a da recuperação vai para o fim da ordem (não muda o que inicia primeiro)
        ordem = boot["ordem"][:]
        rodar(["efibootmgr", "-q", "-c", "-d", rec_disco, "-p", str(rec_partn), "-L", D.NOME_ENTRADA,
               "-l", D.CAMINHO_EFI], saida)
        novo = D.ler_efibootmgr()
        rec = next((e["num"] for e in novo["entradas"] if e["nome"] == D.NOME_ENTRADA), None)
        gurim = next((e["num"] for e in novo["entradas"] if e["nome"] == "Gurim OS"), None)
        nova_ordem = ([gurim] if gurim else []) + [x for x in ordem if x not in (gurim, rec)] + ([rec] if rec else [])
        rodar(["efibootmgr", "-q", "-o", ",".join(nova_ordem)], saida)


def tipo_esp(disco_path, partn, saida=None):
    rodar(["sgdisk", f"-t{partn}:ef00", disco_path], saida)


def trocar_fstab_esp(texto, uuid_novo):
    return re.sub(r"^UUID=\S+(\s+/boot/efi\s)", rf"UUID={uuid_novo}\1", texto, flags=re.M)


# ------------------------------------------------------------------ sistema instalado (montagem)
class SistemaMontado:
    """Monta o sistema instalado em /run/gurim-recovery/sistema (Btrfs: subvolume @). escrita=False só lê."""

    def __init__(self, raiz_dev, fstype, esp_dev=None, escrita=False, alvo="/run/gurim-recovery/sistema"):
        self.raiz_dev, self.fstype, self.esp_dev, self.escrita, self.alvo = raiz_dev, fstype, esp_dev, escrita, alvo
        self.montados = []

    def __enter__(self):
        os.makedirs(self.alvo, exist_ok=True)
        opc = "rw" if self.escrita else "ro"
        if self.fstype == "btrfs":
            opc += ",subvol=@"
        self._mount(["-t", self.fstype, "-o", opc, self.raiz_dev, self.alvo])
        if self.escrita:
            if self.esp_dev:
                self._mount(["-t", "vfat", self.esp_dev, os.path.join(self.alvo, "boot/efi")])
            for p in ("dev", "proc", "sys", "run"):
                self._mount(["--rbind" if p in ("dev", "sys") else "--bind", "/" + p, os.path.join(self.alvo, p)])
        return self

    def _mount(self, args):
        subprocess.run(["mount", *args], check=True, capture_output=True)
        self.montados.append(args[-1])

    def __exit__(self, *_):
        for m in reversed(self.montados):
            subprocess.run(["umount", "-R", "-l", m], capture_output=True)

    def ler(self, rel):
        try:
            with open(os.path.join(self.alvo, rel.lstrip("/")), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def listar(self, rel):
        try:
            return os.listdir(os.path.join(self.alvo, rel.lstrip("/")))
        except OSError:
            return None

    def chroot(self, args, saida=None):
        return rodar(["chroot", self.alvo, *args], saida, timeout=1800)


def reinstalar_grub(sis, saida=None):
    sis.chroot(["grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--bootloader-id=ubuntu",
                "--uefi-secure-boot", "--recheck"], saida)
    sis.chroot(["update-grub"], saida)


def kernels_do_sistema(sis):
    """Versões de kernel que o sistema instalado tem módulos (/lib/modules), da mais nova para a mais velha."""
    vs = [v for v in (sis.listar("/lib/modules") or []) if re.match(r"^\d+\.\d+", v)]
    return sorted(vs, key=lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[.-]", v)], reverse=True)


def _kernel_da_particao(sis, rec_vol, saida):
    manifesto = B.ler_manifesto(rec_vol) if rec_vol else None
    if not manifesto or not manifesto.get("kernels"):
        registrar("a cópia na partição de recuperação não tem kernel guardado", saida)
        return False
    destino = os.path.join(sis.alvo, "boot")
    for v in manifesto["kernels"]:
        for nome in (f"vmlinuz-{v}", f"initrd.img-{v}"):
            if not os.path.exists(os.path.join(destino, nome)):
                with open(os.path.join(destino, nome), "wb") as f:
                    f.write(rec_vol.ler(f"{B.PASTA}/kernel/{nome}"))
                registrar(f"devolvido /boot/{nome} (da partição de recuperação)", saida)
    return True


def _kernel_do_servidor_ota(sis, saida):
    """Servidor OTA do Gurim (Parte II do plano). Enquanto /etc/gurim/ota.conf não existir no sistema, pula."""
    if not sis.ler("/etc/gurim/ota.conf"):
        registrar("servidor de atualização do Gurim ainda não configurado neste sistema; pulando", saida)
        return False
    registrar("servidor de atualização do Gurim: download de kernel ainda não disponível; pulando", saida)
    return False


class _RedeNoSistema:
    """O resolv.conf do sistema instalado aponta para o systemd-resolved, que não roda aqui: usa o do
    ambiente de recuperação (NetworkManager) enquanto o apt baixa, e devolve o original no fim."""

    def __init__(self, sis):
        self.c = os.path.join(sis.alvo, "etc/resolv.conf")
        self.guardado = None

    def __enter__(self):
        fonte = next((f for f in ("/run/NetworkManager/resolv.conf", "/etc/resolv.conf") if os.path.isfile(f)), None)
        if fonte:
            self.guardado = os.readlink(self.c) if os.path.islink(self.c) else (
                open(self.c, "rb").read() if os.path.exists(self.c) else None)
            if os.path.lexists(self.c):
                os.unlink(self.c)
            shutil.copyfile(fonte, self.c)
        return self

    def __exit__(self, *_):
        if self.guardado is None:
            return
        os.unlink(self.c)
        if isinstance(self.guardado, str):
            os.symlink(self.guardado, self.c)
        else:
            with open(self.c, "wb") as f:
                f.write(self.guardado)


def tem_internet(timeout=5):
    r = subprocess.run(["curl", "-sS", "-o", "/dev/null", "-m", str(timeout), "-I", "https://archive.ubuntu.com/"],
                       capture_output=True)
    return r.returncode == 0


def _kernel_do_repositorio(sis, saida, versoes=None):
    if not tem_internet():
        registrar("sem internet: não dá para baixar o kernel do repositório", saida)
        return False
    versoes = versoes or kernels_do_sistema(sis)[:1]
    if not versoes:
        registrar("o sistema não tem nenhum kernel em /lib/modules; instalando o kernel padrão", saida)
    pacotes = [f"{pre}-{v}" for v in versoes for pre in ("linux-image", "linux-modules")] or ["linux-generic"]
    with _RedeNoSistema(sis):
        sis.chroot(["apt-get", "update", "-q"], saida)
        sis.chroot(["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "--reinstall", "-y", "-q",
                    "-o", "Dpkg::Options::=--force-confold", *pacotes], saida)
    for v in versoes:
        sis.chroot(["update-initramfs", "-c" if not os.path.exists(os.path.join(sis.alvo, f"boot/initrd.img-{v}"))
                    else "-u", "-k", v], saida)
    registrar("kernel reinstalado pelo repositório: " + " ".join(pacotes), saida)
    return True


def repor_kernel(sis, rec_vol, saida=None, forcar=False):
    """Devolve o kernel e o initrd. forcar=True (kernel corrompido): pula a cópia e reinstala pela internet."""
    origens = [] if forcar else [lambda: _kernel_da_particao(sis, rec_vol, saida)]
    origens += [lambda: _kernel_do_servidor_ota(sis, saida), lambda: _kernel_do_repositorio(sis, saida)]
    for origem in origens:
        if origem():
            return
    raise ErroReparo("Não deu para devolver o kernel: a partição de recuperação não tem cópia e não há internet. "
                     "Conecte o cabo de rede ou o Wi-Fi e tente de novo.")


def reformatar_esp(p, manifesto, rec_vol, saida=None):
    """A partição EFI existe mas não dá para ler: formata de novo (mesmo UUID) e devolve tudo da cópia."""
    esp = manifesto.get("esp") or {}
    F.formatar(p["path"], 0, 0, esp.get("rotulo") or "EFI", serial=esp.get("serial") or None)
    registrar(f"partição EFI {p['path']} formatada de novo", saida)
    return restaurar_esp(F.Volume(p["path"]), rec_vol, saida, tudo=True)


# ------------------------------------------------------------------ modo recuperação: contexto e orquestração
ORDEM = ("recriar_raiz", "recriar_esp", "reformatar_esp", "tipo_esp", "restaurar_esp", "fstab_esp", "kernel", "grub", "entradas_uefi")


def contexto(rec_dev=None):
    """Tudo o que o diagnóstico precisa, lido agora (como root, no ambiente de recuperação)."""
    if rec_dev is None:
        try:
            with open("/etc/gurim-recovery-particao") as f:
                rec_dev = f.read().strip()
        except OSError:
            rec_dev = None
    discos = D.ler_lsblk()
    if not rec_dev:
        _d, p = D.achar_recovery(discos)
        rec_dev = p["path"] if p else None
    rec_vol = F.Volume(rec_dev) if rec_dev else None
    manifesto = B.ler_manifesto(rec_vol) if rec_vol else None
    boot = D.ler_efibootmgr() if D.eh_uefi() else None
    return {"rec_dev": rec_dev, "rec_vol": rec_vol, "manifesto": manifesto, "discos": discos, "boot": boot}


def _raiz_e_esp(ctx):
    m = ctx["manifesto"] or {}
    _d, raiz = achar_por(ctx["discos"], "uuid", (m.get("raiz") or {}).get("uuid"))
    esp_m = m.get("esp") or {}
    _d2, esp = achar_por(ctx["discos"], "partuuid", esp_m.get("partuuid"))
    return raiz, esp


def diagnosticar_contexto(ctx):
    raiz, _esp = _raiz_e_esp(ctx)
    leituras = {"fstab": None, "boot": None}
    if raiz and os.geteuid() == 0:
        try:
            with SistemaMontado(raiz["path"], raiz.get("fstype") or "auto") as sis:
                leituras["fstab"] = sis.ler("/etc/fstab")
                leituras["boot"] = sis.listar("/boot")
        except (subprocess.CalledProcessError, OSError):
            pass
    probs = diagnosticar(ctx["manifesto"], ctx["discos"], ctx["boot"],
                         ler_fstab=lambda: leituras["fstab"], ler_boot_dir=lambda: leituras["boot"])
    for p in probs:          # partição ilegível: reformatar no lugar (recriar recusaria, o lugar está ocupado)
        if p["id"] == "esp_ilegivel":
            p["conserto"] = "reformatar_esp"
    return probs


def consertar(prob, ctx, saida=None):
    c = prob.get("conserto")
    m, rv = ctx["manifesto"], ctx["rec_vol"]
    registrar(f"== {prob['titulo']}", saida)
    if c == "recriar_raiz":
        recriar_raiz(m, prob["disco"], saida)
    elif c == "recriar_esp":
        if not prob.get("disco"):
            raise ErroReparo("Não achei o disco do sistema (o disco foi trocado?).")
        recriar_esp(m, prob["disco"], rv, saida)
    elif c == "reformatar_esp":
        reformatar_esp(prob["particao"], m, rv, saida)
    elif c == "restaurar_esp":
        restaurar_esp(F.Volume(prob["particao"]["path"]), rv, saida)
    elif c == "tipo_esp":
        tipo_esp(prob["disco"]["path"], prob["particao"]["partn"], saida)
    elif c in ("fstab_esp", "kernel", "reinstalar_kernel", "grub"):
        raiz, esp = _raiz_e_esp(ctx)
        if not raiz:
            raise ErroReparo("A partição do sistema não foi encontrada.")
        with SistemaMontado(raiz["path"], raiz.get("fstype") or "auto", esp["path"] if esp else None,
                            escrita=True) as sis:
            if c == "fstab_esp":
                c_fstab = os.path.join(sis.alvo, "etc/fstab")
                texto = sis.ler("/etc/fstab") or ""
                shutil.copy2(c_fstab, c_fstab + ".gurim-anterior")
                with open(c_fstab, "w", encoding="utf-8") as f:
                    f.write(trocar_fstab_esp(texto, prob["uuid_novo"]))
                registrar("fstab corrigido (o antigo ficou em /etc/fstab.gurim-anterior)", saida)
            elif c in ("kernel", "reinstalar_kernel"):
                repor_kernel(sis, rv, saida, forcar=c == "reinstalar_kernel")
                sis.chroot(["update-grub"], saida)
            else:
                reinstalar_grub(sis, saida)
    elif c == "entradas_uefi":
        ctx2 = contexto(ctx["rec_dev"])
        _raiz, esp = _raiz_e_esp(ctx2)
        if not esp:
            raise ErroReparo("A partição EFI ainda não existe; conserte ela antes.")
        d_esp = next(d for d in ctx2["discos"] if esp in d["particoes"])
        d_rec, p_rec = D.achar_recovery(ctx2["discos"])
        entradas_uefi(d_esp["path"], esp["partn"], d_rec["path"] if d_rec else None,
                      p_rec["partn"] if p_rec else None, saida)
    else:
        raise ErroReparo("Este problema não tem conserto automático.")
    registrar("ok", saida)


def consertar_tudo(ctx, saida=None):
    """Conserta em ordem e diagnostica de novo depois de cada passo (um conserto pode resolver outros)."""
    feitos, erros = [], []
    for _ in range(len(ORDEM) + 1):
        probs = [p for p in diagnosticar_contexto(ctx) if p.get("conserto") and p["id"] not in feitos]
        if not probs:
            break
        p = min(probs, key=lambda x: ORDEM.index(x["conserto"]) if x["conserto"] in ORDEM else 99)
        feitos.append(p["id"])
        try:
            consertar(p, ctx, saida)
        except (ErroReparo, F.ErroFat, subprocess.CalledProcessError, OSError) as e:
            erros.append((p["titulo"], str(e)))
            registrar(f"ERRO: {e}", saida)
        ctx = contexto(ctx["rec_dev"])
    resto = diagnosticar_contexto(ctx)
    if feitos and not erros and not any(p.get("grave") for p in resto):
        ativar_proximo_boot(saida)
    return feitos, erros, resto


def ativar_proximo_boot(saida=None):
    """Deixa o Gurim OS como o próximo boot (BootNext): reiniciou, o sistema volta a iniciar."""
    if not D.eh_uefi():
        return False
    b = D.ler_efibootmgr()
    g = next((e for e in b["entradas"] if e["nome"] == "Gurim OS" or "ubuntu" in (e.get("caminho") or "").lower()),
             None)
    if not g:
        registrar("não achei a entrada do Gurim OS na placa-mãe para a próxima inicialização", saida)
        return False
    subprocess.run(["efibootmgr", "-q", "-n", g["num"]], capture_output=True)
    registrar("pronto: o Gurim OS inicia na próxima reinicialização", saida)
    return True
