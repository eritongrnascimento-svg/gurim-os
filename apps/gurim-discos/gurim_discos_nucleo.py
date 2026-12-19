"""Gurim Discos — núcleo sem janela: discos, partições, espaço livre, saúde (SMART) e ações, tudo pelo UDisks2.

Regras de segurança (o motivo de existir: montar disco pelo Gnome Disks já deixou o sistema sem boot):
  - "Montar ao iniciar" grava no /etc/fstab SEMPRE com `nofail` e tempo-limite curto: se o disco sumir ou
    falhar, o sistema liga do mesmo jeito. O ponto de montagem é o mesmo de hoje (os caminhos não mudam).
    A linha é mostrada antes de gravar. Entradas que o sistema usa (/, /boot, /home, swap...) nunca são mexidas.
  - Partições do sistema em uso (/, /boot/efi, /home, swap ativa) não podem ser apagadas, formatadas,
    redimensionadas nem desmontadas; o disco do sistema não aceita tabela de partições nova.
  - Ações longas rodam fora da janela; o UDisks pede a senha pelo polkit (uma vez).
"""
import mmap
import os
import random
import re
import threading
import time

from gi.repository import Gio, GLib

UD = "org.freedesktop.UDisks2"
INTERATIVO = Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION
MIB = 1 << 20
TESTE_LOOP = os.environ.get("GURIM_DISCOS_LOOP") == "1"   # testes: mostra discos virtuais (loop) do usuário
PONTOS_DO_SISTEMA = ("/", "/boot", "/boot/efi", "/efi", "/home", "/usr", "/var", "/opt", "/srv", "/tmp",
                     "/cdrom", "/run/live/medium", "/rofs")
# fs: (rótulo, tipo GPT, tipo MBR, máximo do nome)
SISTEMAS = {
    "ext4": ("ext4", "0fc63daf-8483-4772-8e79-3d69d8477de4", "0x83", 16),
    "ntfs": ("NTFS", "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "0x07", 32),
    "exfat": ("exFAT", "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "0x07", 15),
    "vfat": ("FAT32", "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "0x0c", 11),
    "btrfs": ("Btrfs", "0fc63daf-8483-4772-8e79-3d69d8477de4", "0x83", 255),
    "xfs": ("XFS", "0fc63daf-8483-4772-8e79-3d69d8477de4", "0x83", 12),
    "swap": ("Swap (memória virtual)", "0657fd6d-a4ab-43c4-84e5-0933c84b4f4f", "0x82", 15),
}
FORMATAVEIS = ("ext4", "ntfs", "exfat", "vfat", "btrfs", "swap")
NOMES_FS = {"ext4": "ext4", "ext3": "ext3", "ext2": "ext2", "ntfs": "NTFS", "exfat": "exFAT", "vfat": "FAT32",
            "btrfs": "Btrfs", "xfs": "XFS", "swap": "Swap", "f2fs": "F2FS", "iso9660": "ISO 9660",
            "crypto_LUKS": "Criptografada (LUKS)", "LVM2_member": "LVM", "linux_raid_member": "RAID",
            "udf": "UDF", "BitLocker": "BitLocker", "": "Sem sistema de arquivos"}
TIPOS_ESPECIAIS = {"c12a7328-f81f-11d2-ba4b-00a0c93ec93b": "Partição EFI (boot)",
                   "21686148-6449-6e6f-744e-656564454649": "BIOS boot",
                   "e3c9e316-0b5c-4db8-817d-f92df00215ae": "Reservada da Microsoft",
                   "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "Recuperação do Windows",
                   "0xef": "Partição EFI (boot)", "0x27": "Recuperação do Windows"}
FSTAB_OPCOES_PADRAO = "nofail,x-systemd.device-timeout=10s,x-gvfs-show"
# bits de CanResize do UDisks (BDFSResizeFlags)
OFF_ENCOLHER, OFF_CRESCER, ON_ENCOLHER, ON_CRESCER = 2, 4, 8, 16


class ErroDiscos(Exception):
    pass


def _texto(v):
    if isinstance(v, (bytes, bytearray, list)):
        return bytes(v).rstrip(b"\0").decode("utf-8", "replace")
    return v or ""


def tamanho_legivel(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB", "PB"):
        if n < 1000 or u == "PB":
            return (f"{n:.0f} {u}" if u in ("B", "KB") or n >= 100 else f"{n:.1f} {u}").replace(".", ",")
        n /= 1000
    return ""


def traduzir_erro(msg):
    m = msg or ""
    if "NotAuthorized" in m or "not authorized" in m.lower() or "Dismissed" in m:
        return "A senha não foi confirmada. Nada foi alterado."
    if "target is busy" in m or "is busy" in m.lower():
        return "Está em uso (um arquivo aberto, um terminal ou o Dolphin dentro dela). Feche e tente de novo."
    if "UnknownObject" in m or "No such" in m:
        return "O disco ou a partição não existe mais (foi removido?)."
    if "wrong fs type" in m or "bad superblock" in m:
        return "O sistema de arquivos está com erro. Use Reparar."
    return re.sub(r"^GDBus\.Error:[\w.]+:\s*", "", m).strip() or "Erro desconhecido"


# ====================================================================== modelo
class Particao:
    """Uma partição (ou um trecho de espaço livre, livre=True)."""

    def __init__(self, **kw):
        self.caminho = None          # objeto do UDisks (None no espaço livre)
        self.dispositivo = ""
        self.numero = 0
        self.inicio = 0              # offset em bytes
        self.tamanho = 0
        self.fs = ""                 # IdType
        self.uso = ""                # IdUsage (filesystem, other, crypto, raid...)
        self.rotulo = ""
        self.uuid = ""
        self.tipo = ""               # tipo da partição (GUID ou 0xNN)
        self.nome_gpt = ""
        self.pontos = []             # pontos de montagem
        self.fstab = None            # (dados da entrada) se está no /etc/fstab
        self.usado = None            # bytes usados (só montada)
        self.livre = False
        self.estendida = False       # contêiner MBR (as lógicas vêm à parte)
        self.swap_ativa = False
        self.__dict__.update(kw)

    @property
    def montada(self):
        return bool(self.pontos)

    @property
    def do_sistema(self):
        return self.swap_ativa or any(p in PONTOS_DO_SISTEMA for p in self.pontos) or \
            bool(self.fstab and self.fstab[0] in PONTOS_DO_SISTEMA)

    def nome_fs(self):
        if self.livre:
            return "Espaço livre"
        if self.estendida:
            return "Estendida"
        return NOMES_FS.get(self.fs, self.fs.upper() if self.fs else "Desconhecido")

    def titulo(self):
        if self.livre:
            return "Espaço livre"
        especial = TIPOS_ESPECIAIS.get(self.tipo.lower())
        return self.rotulo or self.nome_gpt or especial or f"Partição {self.numero}"

    def __repr__(self):
        return f"<Particao {self.dispositivo or 'livre'} {self.fs} {self.tamanho}>"


class Disco:
    def __init__(self, **kw):
        self.caminho = None          # bloco do disco inteiro
        self.drive = "/"
        self.dispositivo = ""
        self.tamanho = 0
        self.modelo = ""
        self.serie = ""
        self.barramento = ""
        self.removivel = False
        self.rotacional = False
        self.tabela = None           # "gpt", "dos" ou None
        self.particoes = []          # em ordem, com o espaço livre no meio
        self.smart = None            # dict com o resumo (ou None)
        self.somente_leitura = False
        self.loop = False
        self.__dict__.update(kw)

    @property
    def do_sistema(self):
        return any(p.do_sistema for p in self.particoes)

    def tipo_texto(self):
        if self.loop:
            return "Disco virtual"
        if self.barramento == "usb":
            return "USB"
        if self.barramento == "sdio":
            return "Cartão SD"
        if "nvme" in self.dispositivo:
            return "SSD NVMe"
        return "HD" if self.rotacional else "SSD"

    def icone(self):
        if self.barramento == "sdio":
            return "media-flash"
        if self.removivel or self.barramento == "usb":
            return "drive-removable-media-usb"
        return "drive-harddisk" if self.rotacional else "drive-harddisk-solidstate"

    def __repr__(self):
        return f"<Disco {self.dispositivo} {self.modelo} {self.tamanho}>"


# ====================================================================== fstab
def ler_fstab(caminho="/etc/fstab"):
    """[(dispositivo, ponto, tipo, opções)] das linhas válidas."""
    linhas = []
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            for linha in f:
                c = linha.split("#", 1)[0].split()
                if len(c) >= 4:
                    linhas.append((c[0], c[1].replace("\\040", " "), c[2], c[3]))
    except OSError:
        pass
    return linhas


def nome_de_pasta(texto):
    t = re.sub(r"[^\w.-]+", "-", texto, flags=re.UNICODE).strip("-.")
    return t[:40] or "disco"


def ponto_sugerido(p):
    """Mantém o caminho de hoje (se está montada); senão /mnt/<nome>."""
    for m in p.pontos:
        if m not in PONTOS_DO_SISTEMA:
            return m
    return "/mnt/" + nome_de_pasta(p.rotulo or p.uuid[:8] or os.path.basename(p.dispositivo))


def opcoes_fstab(fs, extras=""):
    base = FSTAB_OPCOES_PADRAO
    if fs in ("ntfs", "vfat", "exfat"):
        base += f",uid={os.getuid()},gid={os.getgid()}"   # o dono é o usuário (estes sistemas não guardam dono)
    if fs == "ntfs":
        base += ",windows_names"
    return base + ("," + extras if extras else "")


def linha_fstab(p, ponto, opcoes):
    return f"UUID={p.uuid}  {ponto.replace(' ', chr(92) + '040')}  {'auto' if p.fs == 'ntfs' else p.fs}  {opcoes}  0  0"


def validar_ponto(ponto):
    if not ponto.startswith("/") or "//" in ponto or "\n" in ponto or "\t" in ponto:
        return "O caminho precisa começar com / (exemplo: /mnt/Arquivos)."
    if ponto.rstrip("/") in PONTOS_DO_SISTEMA or ponto.rstrip("/") in ("", "/bin", "/etc", "/lib", "/sbin",
                                                                       "/proc", "/sys", "/dev", "/run", "/media"):
        return "Esse caminho é do sistema. Escolha outro (exemplo: /mnt/Arquivos)."
    return None


# ====================================================================== UDisks
class UDisks:
    def __init__(self, ao_mudar=None):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.om = Gio.DBusObjectManagerClient.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusObjectManagerClientFlags.NONE, UD, "/org/freedesktop/UDisks2",
            None, None, None)
        self._ao_mudar, self._adiado = ao_mudar, None
        if ao_mudar:
            for s in ("object-added", "object-removed", "interface-added", "interface-removed",
                      "interface-proxy-properties-changed"):
                self.om.connect(s, self._mudou)

    def _mudou(self, *_):
        if self._adiado:
            GLib.source_remove(self._adiado)
        self._adiado = GLib.timeout_add(350, self._avisar)

    def _avisar(self):
        self._adiado = None
        self._ao_mudar()
        return False

    @staticmethod
    def _prop(iface, nome, padrao=None):
        v = iface.get_cached_property(nome) if iface else None
        return v.unpack() if v is not None else padrao

    def _iface(self, caminho, nome):
        obj = self.om.get_object(caminho)
        return obj.get_interface(f"{UD}.{nome}") if obj else None

    # ------------------------------------------------------------ leitura
    def listar(self):
        objs = {o.get_object_path(): o for o in self.om.get_objects()}
        fstab = ler_fstab()
        swaps = _swaps_ativas()
        discos = []
        for caminho, obj in objs.items():
            b = obj.get_interface(f"{UD}.Block")
            if not b or obj.get_interface(f"{UD}.Partition"):
                continue
            tamanho = self._prop(b, "Size", 0)
            dev = _texto(self._prop(b, "Device"))
            if not tamanho or re.search(r"/(zram|ram|sr|dm-|md)\d", dev):
                continue
            drive = self._prop(b, "Drive", "/")
            loop = obj.get_interface(f"{UD}.Loop")
            if drive == "/":
                if not (TESTE_LOOP and loop and self._prop(loop, "SetupByUID", -1) == os.getuid()):
                    continue
            d = self._iface(drive, "Drive") if drive != "/" else None
            disco = Disco(caminho=caminho, drive=drive, dispositivo=dev, tamanho=tamanho, loop=bool(loop),
                          somente_leitura=self._prop(b, "ReadOnly", False))
            if d:
                disco.modelo = " ".join(x for x in (self._prop(d, "Vendor", "").strip(),
                                                    self._prop(d, "Model", "").strip()) if x)
                disco.serie = self._prop(d, "Serial", "")
                disco.barramento = self._prop(d, "ConnectionBus", "")
                disco.removivel = bool(self._prop(d, "Removable", False) or self._prop(d, "MediaRemovable", False))
                disco.rotacional = (self._prop(d, "RotationRate", 0) or 0) > 0
                if self._prop(d, "Optical", False):
                    continue
            else:
                disco.modelo = "Disco virtual (" + os.path.basename(_texto(self._prop(loop, "BackingFile"))) + ")"
            disco.modelo = disco.modelo or os.path.basename(dev)
            pt = obj.get_interface(f"{UD}.PartitionTable")
            disco.tabela = self._prop(pt, "Type") if pt else None
            parts = []
            for pc, po in objs.items():
                p = po.get_interface(f"{UD}.Partition")
                if p and self._prop(p, "Table") == caminho:
                    parts.append(self._particao(pc, po, fstab, swaps))
            if not pt and obj.get_interface(f"{UD}.Filesystem"):   # disco sem tabela (formatado direto)
                inteira = self._particao(caminho, obj, fstab, swaps)
                inteira.inicio, inteira.tamanho = 0, tamanho
                parts.append(inteira)
            disco.particoes = _com_espaco_livre(sorted(parts, key=lambda x: x.inicio), tamanho, disco.tabela)
            disco.smart = self._smart(obj, drive)
            discos.append(disco)
        discos.sort(key=lambda x: (not x.do_sistema, x.removivel or x.barramento == "usb", x.loop, x.dispositivo))
        return discos

    def _particao(self, caminho, obj, fstab, swaps):
        b = obj.get_interface(f"{UD}.Block")
        p = obj.get_interface(f"{UD}.Partition")
        fs = obj.get_interface(f"{UD}.Filesystem")
        part = Particao(caminho=caminho, dispositivo=_texto(self._prop(b, "Device")),
                        fs=self._prop(b, "IdType", ""), uso=self._prop(b, "IdUsage", ""),
                        rotulo=self._prop(b, "IdLabel", ""), uuid=self._prop(b, "IdUUID", ""))
        if p:
            part.numero = self._prop(p, "Number", 0)
            part.inicio = self._prop(p, "Offset", 0)
            part.tamanho = self._prop(p, "Size", 0)
            part.tipo = self._prop(p, "Type", "")
            part.nome_gpt = self._prop(p, "Name", "")
            part.estendida = bool(self._prop(p, "IsContainer", False))
        if fs:
            part.pontos = [_texto(m) for m in self._prop(fs, "MountPoints", [])]
        for item_tipo, item in self._prop(b, "Configuration", []):
            if item_tipo == "fstab":
                part.fstab = (_texto(item.get("dir")), _texto(item.get("type")), _texto(item.get("opts")),
                              item)
        if part.fstab is None and part.uuid:   # o UDisks só preenche Configuration para algumas formas
            for dev, ponto, tipo, opts in fstab:
                if dev in (f"UUID={part.uuid}", part.dispositivo):
                    part.fstab = (ponto, tipo, opts, None)
        part.swap_ativa = part.fs == "swap" and os.path.realpath(part.dispositivo) in swaps
        if part.pontos:
            try:
                st = os.statvfs(part.pontos[0])
                part.usado = (st.f_blocks - st.f_bfree) * st.f_frsize
            except OSError:
                pass
        return part

    def _smart(self, obj, drive):
        if drive == "/":
            return None
        ata = self._iface(drive, "Drive.Ata")
        if ata and self._prop(ata, "SmartSupported", False) and self._prop(ata, "SmartEnabled", False):
            temp = self._prop(ata, "SmartTemperature", 0) or 0
            return {"tipo": "ata", "falhando": self._prop(ata, "SmartFailing", False),
                    "horas": (self._prop(ata, "SmartPowerOnSeconds", 0) or 0) // 3600,
                    "temperatura": round(temp - 273.15) if temp > 0 else None,
                    "setores_ruins": self._prop(ata, "SmartNumBadSectors", 0) or 0,
                    "atributos_falhando": self._prop(ata, "SmartNumAttributesFailing", 0) or 0,
                    "atributos_falharam": self._prop(ata, "SmartNumAttributesFailedInThePast", 0) or 0,
                    "teste": self._prop(ata, "SmartSelftestStatus", ""),
                    "teste_falta": self._prop(ata, "SmartSelftestPercentRemaining", -1)}
        nvme = self._iface(drive, "NVMe.Controller")
        if nvme:
            temp = self._prop(nvme, "SmartTemperature", 0) or 0
            aviso = self._prop(nvme, "SmartCriticalWarning", []) or []
            return {"tipo": "nvme", "falhando": bool(aviso), "avisos": list(aviso),
                    "horas": self._prop(nvme, "SmartPowerOnHours", 0) or 0,
                    "temperatura": round(temp - 273.15) if temp > 0 else None,
                    "setores_ruins": 0, "atributos_falhando": 0, "atributos_falharam": 0,
                    "teste": self._prop(nvme, "SmartSelftestStatus", ""),
                    "teste_falta": self._prop(nvme, "SmartSelftestPercentRemaining", -1)}
        return None

    def atributos_smart(self, disco):
        """[(id, nome, valor normalizado, pior, limite, valor legível, falhando)] (só ATA)."""
        r = self._chamar(disco.drive, "Drive.Ata", "SmartGetAttributes", ({},), "(a{sv})", interativo=False)
        lista = []
        for (aid, nome, _flags, valor, pior, limite, pretty, unidade, _exp) in r.unpack()[0]:
            lista.append((aid, nome, valor, pior, limite, _legivel_smart(pretty, unidade),
                          limite > 0 and 0 < valor <= limite))
        return lista

    def capacidades(self, fs):
        """(verifica, repara, bits de redimensionar) do UDisks para este sistema de arquivos."""
        def perguntar(metodo):
            try:
                r = self.bus.call_sync(UD, "/org/freedesktop/UDisks2/Manager", f"{UD}.Manager", metodo,
                                       GLib.Variant("(s)", (fs,)), None, Gio.DBusCallFlags.NONE, 5000, None)
                return r.unpack()[0]
            except GLib.Error:
                return None
        if not fs or fs in ("swap", "crypto_LUKS", "LVM2_member"):
            return False, False, 0
        c, r, z = perguntar("CanCheck"), perguntar("CanRepair"), perguntar("CanResize")
        return bool(c and c[0]), bool(r and r[0]), (z[1] if z and z[0] else 0)

    # ------------------------------------------------------------ ações
    def _chamar(self, caminho, iface, metodo, args, tipo, interativo=True, tempo=-1):
        try:
            return self.bus.call_sync(UD, caminho, f"{UD}.{iface}", metodo, GLib.Variant(tipo, args) if tipo else None,
                                      None, INTERATIVO if interativo else Gio.DBusCallFlags.NONE,
                                      tempo if tempo > 0 else GLib.MAXINT, None)
        except GLib.Error as e:
            raise ErroDiscos(traduzir_erro(e.message)) from e

    def montar(self, p, somente_leitura=False):
        opts = {}
        if somente_leitura:
            opts["options"] = GLib.Variant("s", "ro")
        return self._chamar(p.caminho, "Filesystem", "Mount", (opts,), "(a{sv})").unpack()[0]

    def desmontar(self, p, forcar=False):
        _bloquear_sistema(p, "desmontar")
        self._chamar(p.caminho, "Filesystem", "Unmount", ({"force": GLib.Variant("b", forcar)},), "(a{sv})")

    def _desmontar_se_preciso(self, p):
        if p.montada:
            self.desmontar(p)

    def verificar(self, p):
        """True = sem erros. Precisa estar desmontada (desmonta e volta a montar)."""
        _bloquear_sistema(p, "verificar")
        estava = p.montada
        self._desmontar_se_preciso(p)
        try:
            return self._chamar(p.caminho, "Filesystem", "Check", ({},), "(a{sv})").unpack()[0]
        finally:
            if estava:
                self._remontar(p)

    def reparar(self, p):
        _bloquear_sistema(p, "reparar")
        estava = p.montada
        self._desmontar_se_preciso(p)
        try:
            return self._chamar(p.caminho, "Filesystem", "Repair", ({},), "(a{sv})").unpack()[0]
        finally:
            if estava:
                self._remontar(p)

    def _remontar(self, p):
        try:
            self.montar(p)
        except ErroDiscos:
            pass

    def renomear(self, p, rotulo):
        erro = validar_rotulo(p.fs, rotulo)
        if erro:
            raise ErroDiscos(erro)
        self._chamar(p.caminho, "Filesystem", "SetLabel", (rotulo, {}), "(sa{sv})")

    def formatar(self, disco, p, fs, rotulo):
        _bloquear_sistema(p, "formatar")
        self._desmontar_se_preciso(p)
        opts = {"label": GLib.Variant("s", rotulo), "no-block": GLib.Variant("b", False),
                "update-partition-type": GLib.Variant("b", True)}
        if fs in ("ext4", "btrfs", "xfs"):
            opts["take-ownership"] = GLib.Variant("b", True)
        self._chamar(p.caminho, "Block", "Format", (fs, opts), "(sa{sv})")

    def apagar(self, p):
        _bloquear_sistema(p, "apagar")
        if p.fstab:
            raise ErroDiscos("Esta partição está no início do sistema (fstab). Desligue \"Montar ao iniciar\" antes.")
        self._desmontar_se_preciso(p)
        self._chamar(p.caminho, "Partition", "Delete", ({},), "(a{sv})")

    def criar(self, disco, livre, tamanho, fs, rotulo):
        """Nova partição no espaço livre, já formatada. tamanho em bytes (alinhado a 1 MiB)."""
        if not disco.tabela:
            raise ErroDiscos("O disco não tem tabela de partições. Crie uma antes (menu do disco).")
        if disco.tabela == "dos" and fs != "swap" and _primarias(disco) >= 4:
            raise ErroDiscos("Tabela MBR com 4 partições já: não cabe outra. (GPT não tem esse limite.)")
        inicio = _alinhar_cima(livre.inicio)
        tamanho = min(_alinhar_baixo(tamanho), livre.inicio + livre.tamanho - inicio)
        if tamanho < MIB:
            raise ErroDiscos("Espaço pequeno demais para uma partição.")
        info = SISTEMAS[fs]
        tipo = info[1] if disco.tabela == "gpt" else info[2]
        opts_fs = {"label": GLib.Variant("s", rotulo)} if fs != "swap" or rotulo else {}
        if fs in ("ext4", "btrfs", "xfs"):
            opts_fs["take-ownership"] = GLib.Variant("b", True)
        r = self._chamar(disco.caminho, "PartitionTable", "CreatePartitionAndFormat",
                         (inicio, tamanho, tipo, rotulo if disco.tabela == "gpt" else "", {}, fs, opts_fs),
                         "(ttssa{sv}sa{sv})")
        return r.unpack()[0]

    def nova_tabela(self, disco, tipo="gpt"):
        if disco.do_sistema:
            raise ErroDiscos("É o disco do sistema: não dá para apagar a tabela de partições dele.")
        if any(p.fstab for p in disco.particoes):
            raise ErroDiscos("Há partição deste disco no início do sistema (fstab). Desligue \"Montar ao iniciar\" antes.")
        for p in disco.particoes:
            if p.montada:
                self.desmontar(p)
        self._chamar(disco.caminho, "Block", "Format", (tipo, {"no-block": GLib.Variant("b", False)}), "(sa{sv})")

    def redimensionar(self, disco, p, novo):
        """Muda o FIM da partição (o início fica). Encolher: sistema de arquivos e depois a partição;
        crescer: partição e depois o sistema de arquivos ocupa tudo."""
        _bloquear_sistema(p, "redimensionar")
        novo = _alinhar_baixo(novo)
        _c, _r, bits = self.capacidades(p.fs)
        encolher = novo < p.tamanho
        maximo = maximo_redimensionar(disco, p)
        if novo > maximo:
            raise ErroDiscos("Não há espaço livre depois da partição para esse tamanho.")
        if encolher and p.usado is not None and novo < p.usado + 64 * MIB:
            raise ErroDiscos("Menor que o espaço já usado.")
        online = bool(bits & (ON_ENCOLHER if encolher else ON_CRESCER))
        offline = bool(bits & (OFF_ENCOLHER if encolher else OFF_CRESCER))
        if not (online or offline):
            raise ErroDiscos(f"O {p.nome_fs()} não pode ser {'encolhido' if encolher else 'aumentado'}.")
        estava = p.montada
        if p.montada and not online:
            self.desmontar(p)
        elif not p.montada and not offline:
            self.montar(p)
        try:
            if p.fs.startswith("ext") and not (p.montada and online):
                # o resize2fs só aceita ext desmontado depois de um e2fsck -f (o Repair do UDisks)
                if not self._chamar(p.caminho, "Filesystem", "Repair", ({},), "(a{sv})").unpack()[0]:
                    raise ErroDiscos("O sistema de arquivos tem erros que o reparo não resolveu. Nada foi mudado.")
            if encolher:
                self._chamar(p.caminho, "Filesystem", "Resize", (novo, {}), "(ta{sv})")
                self._chamar(p.caminho, "Partition", "Resize", (novo, {}), "(ta{sv})")
            else:
                self._chamar(p.caminho, "Partition", "Resize", (novo, {}), "(ta{sv})")
                self._chamar(p.caminho, "Filesystem", "Resize", (0, {}), "(ta{sv})")
        finally:
            if estava and not online:
                self._remontar(p)
            elif not estava and not offline:
                try:
                    self.desmontar(p)
                except ErroDiscos:
                    pass

    def minimo_redimensionar(self, p):
        """Menor tamanho seguro: usado + 10 % + 256 MB. Desmontada: monta só leitura um instante para medir."""
        usado = p.usado
        if usado is None and p.uso == "filesystem" and p.fs not in ("swap",):
            ponto = None
            try:
                ponto = self.montar(p, somente_leitura=True)
                st = os.statvfs(ponto)
                usado = (st.f_blocks - st.f_bfree) * st.f_frsize
            except (ErroDiscos, OSError):
                usado = None
            finally:
                if ponto:
                    try:
                        self._chamar(p.caminho, "Filesystem", "Unmount", ({},), "(a{sv})")
                    except ErroDiscos:
                        pass
        if usado is None:
            return None
        return _alinhar_cima(int(usado * 1.10) + 256 * MIB)

    def montar_ao_iniciar(self, p, ponto, opcoes=None):
        """Grava no fstab pelo UDisks (atômico), com nofail. Mantém o caminho de hoje."""
        if p.do_sistema:
            raise ErroDiscos("Partição do sistema: a linha dela no fstab não é mexida por aqui.")
        if not p.uuid:
            raise ErroDiscos("A partição não tem UUID (sem sistema de arquivos?).")
        erro = validar_ponto(ponto)
        if erro:
            raise ErroDiscos(erro)
        opcoes = opcoes or opcoes_fstab(p.fs)
        if "nofail" not in opcoes.split(","):
            opcoes = "nofail," + opcoes   # sem nofail um disco que some trava o boot: nunca grava sem
        item = {"fsname": GLib.Variant("ay", f"UUID={p.uuid}".encode() + b"\0"),
                "dir": GLib.Variant("ay", ponto.encode() + b"\0"),
                "type": GLib.Variant("ay", ("auto" if p.fs == "ntfs" else p.fs).encode() + b"\0"),
                "opts": GLib.Variant("ay", opcoes.encode() + b"\0"),
                "freq": GLib.Variant("i", 0), "passno": GLib.Variant("i", 0)}
        novo = GLib.Variant("(sa{sv})", ("fstab", item))
        if p.fstab and p.fstab[3] is not None:
            antigo = GLib.Variant("(sa{sv})", ("fstab", p.fstab[3]))
            self._chamar_v(p.caminho, "UpdateConfigurationItem", GLib.Variant.new_tuple(antigo, novo,
                                                                                    GLib.Variant("a{sv}", {})))
        else:
            self._chamar_v(p.caminho, "AddConfigurationItem", GLib.Variant.new_tuple(novo, GLib.Variant("a{sv}", {})))

    def nao_montar_ao_iniciar(self, p):
        if p.do_sistema:
            raise ErroDiscos("Partição do sistema: a linha dela no fstab não é mexida por aqui.")
        if not p.fstab or p.fstab[3] is None:
            raise ErroDiscos("A linha desta partição no fstab não foi escrita do jeito que o UDisks entende. "
                             "Edite o /etc/fstab à mão.")
        self._chamar_v(p.caminho, "RemoveConfigurationItem",
                       GLib.Variant.new_tuple(GLib.Variant("(sa{sv})", ("fstab", p.fstab[3])), GLib.Variant("a{sv}", {})))

    def _chamar_v(self, caminho, metodo, params):
        try:
            return self.bus.call_sync(UD, caminho, f"{UD}.Block", metodo, params, None, INTERATIVO, GLib.MAXINT, None)
        except GLib.Error as e:
            raise ErroDiscos(traduzir_erro(e.message)) from e

    def abrir_para_medir(self, disco):
        """Descritor só de leitura, com O_DIRECT (sem cache), pelo UDisks (OpenForBenchmark)."""
        try:
            r, fds = self.bus.call_with_unix_fd_list_sync(
                UD, disco.caminho, f"{UD}.Block", "OpenForBenchmark",
                GLib.Variant("(a{sv})", ({"writable": GLib.Variant("b", False)},)), None, INTERATIVO, GLib.MAXINT,
                None, None)
        except GLib.Error as e:
            raise ErroDiscos(traduzir_erro(e.message)) from e
        return fds.get(r.unpack()[0])

    def smart_teste(self, disco, tipo="short"):
        iface = "Drive.Ata" if disco.smart and disco.smart["tipo"] == "ata" else "NVMe.Controller"
        self._chamar(disco.drive, iface, "SmartSelftestStart", (tipo, {}), "(sa{sv})")

    def ejetar(self, disco):
        for p in disco.particoes:
            if p.montada:
                self.desmontar(p)
        d = self._iface(disco.drive, "Drive")
        if self._prop(d, "CanPowerOff", False):
            self._chamar(disco.drive, "Drive", "PowerOff", ({},), "(a{sv})")
        elif self._prop(d, "Ejectable", False):
            self._chamar(disco.drive, "Drive", "Eject", ({},), "(a{sv})")


# ====================================================================== ajudas
def _bloquear_sistema(p, acao):
    if p.do_sistema:
        raise ErroDiscos(f"Não dá para {acao}: é uma partição que o sistema está usando agora. "
                         "Para isso, ligue o computador pelo pendrive do Gurim.")


def _swaps_ativas():
    try:
        with open("/proc/swaps") as f:
            return {os.path.realpath(l.split()[0]) for l in f.read().splitlines()[1:] if l.strip()}
    except OSError:
        return set()


def _alinhar_cima(n):
    return (n + MIB - 1) // MIB * MIB


def _alinhar_baixo(n):
    return n // MIB * MIB


def _primarias(disco):
    return sum(1 for p in disco.particoes if not p.livre and p.numero and p.numero <= 4)


def _com_espaco_livre(parts, tamanho, tabela):
    """Insere trechos de espaço livre (≥ 4 MiB) entre as partições. As lógicas MBR ficam dentro da
    estendida: a estendida sai do mapa e o livre dentro dela aparece."""
    if not tabela:
        return parts
    fim_util = tamanho - (MIB if tabela == "gpt" else 0)   # GPT guarda a cópia da tabela no fim
    visiveis = [p for p in parts if not p.estendida]
    estendida = next((p for p in parts if p.estendida), None)
    saida, pos = [], MIB
    for p in visiveis:
        if p.inicio - pos >= 4 * MIB:
            saida.append(Particao(livre=True, inicio=pos, tamanho=p.inicio - pos, dentro_estendida=bool(
                estendida and estendida.inicio <= pos < estendida.inicio + estendida.tamanho)))
        saida.append(p)
        pos = max(pos, p.inicio + p.tamanho)
    if fim_util - pos >= 4 * MIB:
        saida.append(Particao(livre=True, inicio=pos, tamanho=fim_util - pos))
    return saida


def maximo_redimensionar(disco, p):
    """Até onde a partição pode crescer: o fim do espaço livre logo depois dela."""
    i = disco.particoes.index(p)
    seguinte = disco.particoes[i + 1] if i + 1 < len(disco.particoes) else None
    if seguinte and seguinte.livre:
        return _alinhar_baixo(seguinte.inicio + seguinte.tamanho - p.inicio)
    return p.tamanho


def validar_rotulo(fs, rotulo):
    info = SISTEMAS.get(fs)
    limite = info[3] if info else 32
    if len(rotulo.encode("utf-8")) > limite:
        return f"No {NOMES_FS.get(fs, fs)} o nome pode ter até {limite} letras."
    if fs == "vfat" and re.search(r'[*?.,;:/\\|+=<>\[\]"]', rotulo):
        return "No FAT32 o nome não pode ter * ? . , ; : / \\ | + = < > [ ] \""
    return None


def _legivel_smart(v, unidade):
    if unidade == 2:   # ms
        h = v // 3_600_000
        return f"{h} h" if h < 24 * 60 else f"{h // 24} dias"
    if unidade == 3:
        return f"{v} setores"
    if unidade == 4:   # mK
        return f"{(v - 273150) / 1000:.0f} °C"
    return str(v)


def resumo_saude(s):
    """(estado: ok|atencao|ruim|desconhecido, texto)"""
    if not s:
        return "desconhecido", "Sem dados de saúde (SMART)"
    if s["falhando"]:
        return "ruim", "O disco avisa que vai falhar: copie seus arquivos já"
    if s["setores_ruins"] or s["atributos_falhando"]:
        n = s["setores_ruins"]
        return "atencao", (f"{n} setor{'es' if n != 1 else ''} com defeito" if n else "Algum indicador abaixo do limite") + \
            ": faça backup"
    return "ok", "Saudável"


# ====================================================================== teste de velocidade
def pasta_para_escrita(disco, minimo):
    """Onde o teste de escrita grava o arquivo temporário: uma partição montada deste disco em que o usuário
    pode escrever e com espaço sobrando. Na partição do sistema, a pasta de cache do usuário. None = sem teste."""
    candidatos = []
    for p in disco.particoes:
        for m in p.pontos:
            if m == "/home" or (m == "/" and "/home" not in [x for q in disco.particoes for x in q.pontos]):
                candidatos.append(os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "gurim"))
            elif m not in PONTOS_DO_SISTEMA:
                candidatos.append(m)
    for pasta in candidatos:
        try:
            os.makedirs(pasta, exist_ok=True)
            st = os.statvfs(pasta)
            if os.access(pasta, os.W_OK) and st.f_bavail * st.f_frsize > minimo * 2 + 64 * MIB:
                return pasta
        except OSError:
            continue
    return None


class Velocidade(threading.Thread):
    """Mede o disco sem mexer nos dados:
      - leitura: AMOSTRAS trechos de BLOCO espalhados do começo ao fim do disco (sem cache, O_DIRECT);
      - tempo de acesso: ACESSOS leituras de 4 KB em pontos aleatórios;
      - escrita: grava um arquivo temporário numa partição montada do disco (O_DIRECT + fsync) e apaga.
        O disco em si nunca é escrito direto.
    avisar(fase, fração, texto) e terminar(ok, resultado|erro) no laço principal."""

    AMOSTRAS, BLOCO, ACESSOS, ESCRITA = 48, 16 * MIB, 300, 512 * MIB

    def __init__(self, ud, disco, escrever, avisar, terminar):
        super().__init__(daemon=True)
        self.ud, self.disco, self.escrever = ud, disco, escrever
        self._avisar, self._terminar = avisar, terminar
        self.cancelado = False
        self.amostras = []

    def avisar(self, *a):
        GLib.idle_add(lambda: (self._avisar(*a), False)[1])

    def run(self):
        try:
            r = (True, self._medir())
        except ErroDiscos as e:
            r = (False, str(e))
        except OSError as e:
            r = (False, f"Erro no teste: {e.strerror or e}")
        GLib.idle_add(lambda: (self._terminar(*r), False)[1])

    def _medir(self):
        self.amostras = []   # (posição 0..1, bytes/s): a janela desenha enquanto mede
        res = {"leitura": self.amostras, "acesso": None, "escrita": None, "escrita_pasta": None}
        self.avisar("preparar", 0, "Pedindo permissão para ler o disco…")
        fd = self.ud.abrir_para_medir(self.disco)
        try:
            tamanho = os.lseek(fd, 0, os.SEEK_END)
            buf = mmap.mmap(-1, self.BLOCO)   # memória alinhada (O_DIRECT exige)
            n = self.AMOSTRAS if tamanho > self.BLOCO * self.AMOSTRAS * 2 else max(4, tamanho // (self.BLOCO * 2))
            for i in range(n):
                if self.cancelado:
                    return res
                pos = (tamanho - self.BLOCO) * i // max(1, n - 1) // 4096 * 4096
                t0 = time.perf_counter()
                lido = os.preadv(fd, [buf], pos)
                dt = time.perf_counter() - t0
                if lido <= 0:
                    break
                res["leitura"].append((pos / tamanho, lido / dt))
                media = sum(v for _x, v in res["leitura"]) / len(res["leitura"])
                self.avisar("leitura", (i + 1) / n, f"Leitura: {tamanho_legivel(media)}/s")
            pequeno = mmap.mmap(-1, 4096)
            tempos = []
            for i in range(self.ACESSOS):
                if self.cancelado:
                    return res
                pos = random.randrange(0, max(1, tamanho - 4096) // 4096) * 4096
                t0 = time.perf_counter()
                os.preadv(fd, [pequeno], pos)
                tempos.append(time.perf_counter() - t0)
                if i % 20 == 0:
                    self.avisar("acesso", (i + 1) / self.ACESSOS, "Tempo de acesso…")
            tempos.sort()
            res["acesso"] = tempos[len(tempos) // 2] * 1000   # mediana, em ms
        finally:
            os.close(fd)
        if self.escrever and not self.cancelado:
            pasta = pasta_para_escrita(self.disco, self.ESCRITA)
            res["escrita_pasta"] = pasta
            if pasta:
                res["escrita"] = self._escrita(pasta)
        res["leitura_media"] = (sum(v for _x, v in res["leitura"]) / len(res["leitura"])) if res["leitura"] else None
        return res

    def _escrita(self, pasta):
        caminho = os.path.join(pasta, f".gurim-discos-teste-{os.getpid()}")
        buf = mmap.mmap(-1, self.BLOCO)
        buf.write(os.urandom(self.BLOCO))   # dados aleatórios: SSD que comprime não "trapaceia"
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        try:
            fd = os.open(caminho, flags | getattr(os, "O_DIRECT", 0), 0o600)
        except OSError:   # sistemas sem O_DIRECT (alguns FUSE): sem ele, o fsync no fim mede o mesmo
            fd = os.open(caminho, flags, 0o600)
        try:
            feito, t0 = 0, time.perf_counter()
            while feito < self.ESCRITA and not self.cancelado:
                feito += os.pwritev(fd, [buf], feito)
                self.avisar("escrita", feito / self.ESCRITA, f"Escrita em {pasta}…")
            os.fsync(fd)
            dt = time.perf_counter() - t0
        finally:
            os.close(fd)
            try:
                os.unlink(caminho)
            except OSError:
                pass
        return None if self.cancelado else feito / dt


class Tarefa(threading.Thread):
    """Roda funcao() fora da janela e chama terminar(ok, resultado_ou_erro) no laço principal."""

    def __init__(self, funcao, terminar):
        super().__init__(daemon=True)
        self.funcao, self.terminar = funcao, terminar

    def run(self):
        try:
            r = (True, self.funcao())
        except ErroDiscos as e:
            r = (False, str(e))
        except OSError as e:
            r = (False, e.strerror or str(e))
        GLib.idle_add(lambda: (self.terminar(*r), False)[1])
