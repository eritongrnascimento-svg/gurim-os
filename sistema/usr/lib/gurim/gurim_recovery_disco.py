"""Gurim Recovery — leitura de discos, partições, partição EFI e entradas da placa-mãe (UEFI).

Tudo aqui só LÊ (sem root, com o que o lsblk e o efibootmgr mostram) ou CALCULA planos. Quem grava é o
ajudante root (gurim-recovery-auxiliar). As funções de cálculo recebem os dados prontos, para os testes
rodarem com discos falsos.

Partição de recuperação: tipo "EFI System" (a placa-mãe inicia por ela sozinha), rótulo GPT
GURIM-RECOVERY, FAT32 com rótulo GURIMRECOV, 2 GiB, no fim do disco do sistema.
"""
import json
import os
import re
import subprocess

TIPO_ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
TIPO_LINUX = "0fc63daf-8483-4772-8e79-3d69d8477de4"
ROTULO_GPT = "GURIM-RECOVERY"
ROTULO_FAT = "GURIMRECOV"
TAMANHO_PADRAO = 2 * 1024 ** 3
TAMANHO_MINIMO = 1 * 1024 ** 3
SETOR = 512
ALINHAMENTO = 1024 ** 2                 # 1 MiB
RESERVA_GPT_FIM = 33 * SETOR            # cópia da tabela GPT no fim do disco
FOLGA_BTRFS = 8 * 1024 ** 3             # o sistema precisa continuar com pelo menos isto livre
NOME_ENTRADA = "Gurim Recovery"
CAMINHO_EFI = r"\EFI\BOOT\BOOTX64.EFI"


def _rodar(args, timeout=30):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           env={**os.environ, "LC_ALL": "C"})
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


# ------------------------------------------------------------------ discos
COLUNAS = "NAME,PATH,PKNAME,TYPE,START,SIZE,FSTYPE,FSVER,LABEL,UUID,PARTTYPE,PARTLABEL,PARTUUID,PARTN,MOUNTPOINTS,RM,TRAN,MODEL,PTTYPE,PTUUID,LOG-SEC,RO"


def ler_lsblk(texto=None):
    """Lista de discos, cada um com 'particoes'. texto: JSON pronto (testes)."""
    if texto is None:
        _c, texto = _rodar(["lsblk", "-b", "-J", "-o", COLUNAS])
    try:
        bruto = json.loads(texto)["blockdevices"]
    except (ValueError, KeyError):
        return []
    discos = []
    for d in bruto:
        if d.get("type") != "disk":
            continue
        disco = {k.replace("-", "_"): d.get(k) for k in d if k != "children"}
        disco["particoes"] = []
        for p in d.get("children") or []:
            if p.get("type") != "part":
                continue
            q = {k.replace("-", "_"): p.get(k) for k in p if k != "children"}
            q["mountpoints"] = [m for m in (p.get("mountpoints") or []) if m]
            q["filhos"] = p.get("children") or []      # LUKS/LVM por dentro
            disco["particoes"].append(q)
        disco["particoes"].sort(key=lambda x: x.get("start") or 0)
        discos.append(disco)
    return discos


def montada_em(p, ponto):
    if ponto in p.get("mountpoints", []):
        return True
    return any(ponto in (f.get("mountpoints") or []) for f in p.get("filhos", []))


def achar_sistema(discos):
    """(disco, partição da raiz, partição EFI em uso). Raiz dentro de LUKS/LVM também conta."""
    for d in discos:
        for p in d["particoes"]:
            if montada_em(p, "/"):
                esp = next((q for q in d["particoes"] if montada_em(q, "/boot/efi")), None)
                if esp is None:       # EFI montada em outro disco
                    esp = next((q for x in discos for q in x["particoes"] if montada_em(q, "/boot/efi")), None)
                return d, p, esp
    return None, None, None


def eh_esp(p):
    return (p.get("parttype") or "").lower() == TIPO_ESP


def achar_recovery(discos):
    """(disco, partição) da partição de recuperação do Gurim, se existir em algum disco."""
    for d in discos:
        for p in d["particoes"]:
            if (p.get("partlabel") or "") == ROTULO_GPT or (p.get("label") or "") == ROTULO_FAT:
                return d, p
    return None, None


def esps(discos):
    return [(d, p) for d in discos for p in d["particoes"] if eh_esp(p) and (p.get("partlabel") or "") != ROTULO_GPT]


# ------------------------------------------------------------------ espaço
def alinhar_cima(n, a=ALINHAMENTO):
    return (n + a - 1) // a * a


def alinhar_baixo(n, a=ALINHAMENTO):
    return n // a * a


def espacos_livres(disco):
    """[(início, fim)] em bytes, alinhados a 1 MiB, dos buracos do disco (GPT)."""
    tam = disco["size"]
    setor = SETOR             # o START do lsblk vem sempre em setores de 512 bytes
    ocupados = sorted(((p["start"] * setor, p["start"] * setor + p["size"]) for p in disco["particoes"]
                       if p.get("start") is not None), key=lambda x: x[0])
    livres, pos = [], ALINHAMENTO
    fim_util = tam - RESERVA_GPT_FIM
    for a, b in ocupados + [(fim_util, fim_util)]:
        ini, fim = alinhar_cima(pos), alinhar_baixo(a)
        if fim - ini >= ALINHAMENTO:
            livres.append((ini, fim))
        pos = max(pos, b)
    return livres


def plano_particao(disco, raiz, tamanho=TAMANHO_PADRAO, livre_btrfs=None):
    """Decide onde a partição de recuperação vai.

    Devolve dict: {"modo": "livre"|"encolher"|"impossivel", "inicio", "fim", "tamanho", "encolher": bytes,
    "motivo": texto}. "encolher" só com a raiz em Btrfs na última partição antes do espaço do fim, encolhendo
    o sistema de arquivos com ele ligado e depois a partição. livre_btrfs: bytes livres dentro do Btrfs."""
    if (disco.get("pttype") or "") != "gpt":
        return {"modo": "impossivel", "motivo": "O disco do sistema não usa GPT (tabela MBR/sem tabela)."}
    if tamanho < TAMANHO_MINIMO:
        return {"modo": "impossivel", "motivo": "Tamanho menor que o mínimo de 1 GiB."}
    livres = espacos_livres(disco)
    # 1) um buraco que caiba: o do fim primeiro (fica longe do sistema), senão o maior
    cabem = [x for x in livres if x[1] - x[0] >= tamanho]
    if cabem:
        ini, fim = max(cabem, key=lambda x: x[1])
        return {"modo": "livre", "inicio": fim - tamanho, "fim": fim, "tamanho": tamanho, "encolher": 0,
                "motivo": "Usa um espaço livre do disco; nenhuma partição muda."}
    # 2) encolher a raiz Btrfs, se for a última partição
    setor = SETOR             # o START do lsblk vem sempre em setores de 512 bytes
    ultima = max(disco["particoes"], key=lambda p: p.get("start") or 0, default=None)
    if raiz is None or ultima is None or ultima.get("path") != raiz.get("path"):
        return {"modo": "impossivel", "motivo": "Não há espaço livre e a partição do sistema não é a última do "
                                                "disco (não dá para encolher com segurança)."}
    if (raiz.get("fstype") or "") != "btrfs":
        return {"modo": "impossivel", "motivo": "Não há espaço livre. Só dá para abrir espaço com o sistema "
                                                "ligado quando ele é Btrfs; use um live para encolher."}
    fim_util = alinhar_baixo(disco["size"] - RESERVA_GPT_FIM)
    fim_raiz = raiz["start"] * setor + raiz["size"]
    sobra_fim = max(0, fim_util - alinhar_cima(fim_raiz))
    encolher = alinhar_cima(tamanho - sobra_fim)
    if livre_btrfs is not None and livre_btrfs - encolher < FOLGA_BTRFS:
        return {"modo": "impossivel", "motivo": "O sistema ficaria com menos de 8 GiB livres depois de "
                                                "encolher. Libere espaço antes (aba Limpeza do Gurim Update)."}
    novo_fim_raiz = alinhar_baixo(fim_raiz - encolher)
    return {"modo": "encolher", "inicio": fim_util - tamanho, "fim": fim_util, "tamanho": tamanho,
            "encolher": encolher, "novo_tamanho_raiz": novo_fim_raiz - raiz["start"] * setor,
            "motivo": f"Encolhe o sistema (Btrfs, com ele ligado) em {encolher // 1024 ** 2} MiB e põe a "
                      "partição de recuperação no fim do disco."}


def btrfs_livre(ponto="/"):
    """Bytes que ainda dá para usar dentro do Btrfs (estimativa do 'btrfs filesystem usage')."""
    c, txt = _rodar(["btrfs", "filesystem", "usage", "-b", ponto])
    m = re.search(r"Free \(estimated\):\s+(\d+)", txt)
    if c == 0 and m:
        return int(m.group(1))
    st = os.statvfs(ponto)
    return st.f_bavail * st.f_frsize


# ------------------------------------------------------------------ UEFI
def eh_uefi():
    return os.path.isdir("/sys/firmware/efi")


def ler_efibootmgr(texto=None):
    """{"atual", "proximo", "ordem": [...], "entradas": [{"num", "nome", "ativa", "partuuid", "caminho",
    "bruto"}]} a partir do `efibootmgr -v`."""
    if texto is None:
        _c, texto = _rodar(["efibootmgr", "-v"])
    r = {"atual": "", "proximo": "", "ordem": [], "timeout": None, "entradas": []}
    for ln in texto.splitlines():
        if ln.startswith("BootCurrent:"):
            r["atual"] = ln.split(":", 1)[1].strip()
        elif ln.startswith("BootNext:"):
            r["proximo"] = ln.split(":", 1)[1].strip()
        elif ln.startswith("BootOrder:"):
            r["ordem"] = [x for x in ln.split(":", 1)[1].strip().split(",") if x]
        elif ln.startswith("Timeout:"):
            m = re.search(r"\d+", ln)
            r["timeout"] = int(m.group()) if m else None
        else:
            m = re.match(r"^Boot([0-9A-Fa-f]{4})(\*?)\s+(.*)$", ln)
            if not m:
                continue
            resto = m.group(3)
            # efibootmgr 18: "Nome\tHD(...)/File(...)"; antigos: "Nome HD(...)File(...)"
            nome, _, disp = resto.partition("\t")
            if not disp:
                mm = re.match(r"^(.*?)\s+((?:HD|PciRoot|BBS|VenHw|FvVol|MemoryMapped|VenMedia)\(.*)$", resto)
                nome, disp = (mm.group(1), mm.group(2)) if mm else (resto, "")
            hd = re.search(r"HD\(\d+,GPT,([0-9a-fA-F-]{36})", disp)
            arq = re.search(r"File\(([^)]*)\)", disp) or re.search(r"(\\[^\s)]+\.[Ee][Ff][Ii])", disp)
            r["entradas"].append({"num": m.group(1).upper(), "nome": nome.strip(), "ativa": m.group(2) == "*",
                                  "partuuid": hd.group(1).lower() if hd else "",
                                  "caminho": arq.group(1) if arq else "", "bruto": disp.strip()})
    return r


def entrada_recovery(boot, partuuid):
    for e in boot["entradas"]:
        if e["partuuid"] == (partuuid or "").lower() and e["caminho"].upper() == CAMINHO_EFI.upper():
            return e
    return next((e for e in boot["entradas"] if e["nome"] == NOME_ENTRADA), None)


def secure_boot():
    """True/False/None (não deu para saber)."""
    c, txt = _rodar(["mokutil", "--sb-state"])
    if "enabled" in txt:
        return True
    if "disabled" in txt:
        return False
    return None


# ------------------------------------------------------------------ resumo para o app
def tamanho_texto(n):
    if n is None:
        return "—"
    for un in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or un == "TB":
            return (f"{n:.0f} {un}" if un == "B" else f"{n:.1f} {un}").replace(".", ",")
        n /= 1024


def estado(discos=None, boot=None):
    discos = ler_lsblk() if discos is None else discos
    boot = ler_efibootmgr() if boot is None else boot
    d, raiz, esp = achar_sistema(discos)
    dr, rec = achar_recovery(discos)
    return {"disco": d, "raiz": raiz, "esp": esp, "disco_recovery": dr, "recovery": rec,
            "entrada_uefi": entrada_recovery(boot, rec["partuuid"]) if rec else None,
            "boot": boot, "uefi": eh_uefi(), "esps": esps(discos)}
