"""Gurim Pendrive — núcleo sem janela: pendrives pelo UDisks2, gravação de imagem com conferência e formatação.

Arquitetura (melhor que a do mintstick, que roda dd/mkfs como root por pkexec):
  - tudo passa pelo UDisks2 (D-Bus do sistema): ele lista os discos, desmonta, formata e, para gravar a
    imagem crua, abre o dispositivo e entrega só o descritor de arquivo ao app (OpenForRestore). A senha
    é pedida pelo polkit do próprio UDisks (uma vez); formatar mídia removível nem pede senha.
  - o app nunca roda como root e não tem ajudante root próprio.
  - gravação em fluxo: lê a imagem (ISO, IMG ou compactada .xz/.gz/.bz2/.zst) uma vez, grava em blocos
    de 4 MiB com fdatasync a cada 64 MiB (progresso honesto, sem "100% e depois espera"), calcula o SHA-256
    do que gravou e, no fim, lê de volta do pendrive (sem cache) e compara.
  - só aparecem discos removíveis/USB/SD; o disco do sistema e o pendrive da sessão ao vivo ficam de fora.
"""
import bz2
import gzip
import hashlib
import lzma
import os
import re
import shutil
import struct
import subprocess
import threading
import time

from gi.repository import Gio, GLib

UD = "org.freedesktop.UDisks2"
BLOCO = 4 << 20                 # 4 MiB por escrita
SINCRONIZAR_A_CADA = 64 << 20   # fdatasync: o progresso mostra o que já chegou no pendrive
INTERATIVO = Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION
PONTOS_DO_SISTEMA = {"/", "/boot", "/boot/efi", "/home", "/usr", "/var", "/cdrom", "/run/live/medium",
                     "/rofs", "/media/cdrom"}
TESTE_LOOP = os.environ.get("GURIM_PENDRIVE_LOOP") == "1"   # testes: aceita discos virtuais (loop)

# (id, rótulo, descrição, tipo do MBR, tamanho máximo do nome)
SISTEMAS = [("vfat", "FAT32", "Funciona em tudo: Windows, Mac, Linux, TV, som do carro. Arquivos até 4 GB.", "0x0c", 11),
            ("exfat", "exFAT", "Para arquivos grandes (filmes, ISOs). Windows, Mac e Linux.", "0x07", 15),
            ("ntfs", "NTFS", "Do Windows. Bom para HD externo usado no Windows.", "0x07", 32),
            ("ext4", "ext4", "Só Linux. Guarda permissões; bom para backup do Gurim.", "0x83", 16)]


class ErroPendrive(Exception):
    pass


def _texto(v):
    """Propriedades 'ay' do UDisks (caminhos com \\0 no fim) → str."""
    if isinstance(v, (bytes, bytearray, list)):
        return bytes(v).rstrip(b"\0").decode("utf-8", "replace")
    return v


def tamanho_legivel(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return (f"{n:.0f} {u}" if u in ("B", "KB") or n >= 100 else f"{n:.1f} {u}").replace(".", ",")
        n /= 1000
    return str(n)


# ====================================================================== dispositivos
class Pendrive:
    """Um disco removível inteiro (o bloco do disco, não as partições)."""

    def __init__(self, caminho_bloco, caminho_drive, dispositivo, tamanho, nome, barramento, removivel,
                 particoes, motivo_bloqueio=None):
        self.caminho_bloco, self.caminho_drive = caminho_bloco, caminho_drive
        self.dispositivo, self.tamanho, self.nome = dispositivo, tamanho, nome
        self.barramento, self.removivel = barramento, removivel
        self.particoes = particoes   # [(caminho do objeto, dispositivo, rótulo, tipo, [pontos de montagem])]
        self.motivo_bloqueio = motivo_bloqueio

    @property
    def montado(self):
        return [m for p in self.particoes for m in p[4]]

    def descricao(self):
        partes = [tamanho_legivel(self.tamanho)]
        if self.barramento:
            partes.append({"usb": "USB", "sdio": "cartão SD", "loop": "disco virtual"}.get(self.barramento,
                                                                                         self.barramento.upper()))
        rotulos = [p[2] for p in self.particoes if p[2]]
        if rotulos:
            partes.append(", ".join(rotulos[:2]))
        return " · ".join(partes) + f" · {self.dispositivo}"

    def __repr__(self):
        return f"<Pendrive {self.dispositivo} {self.nome} {self.tamanho}>"


class UDisks:
    """Acesso ao UDisks2 pelo D-Bus do sistema, com aviso quando um disco entra ou sai."""

    def __init__(self, ao_mudar=None):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.om = Gio.DBusObjectManagerClient.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusObjectManagerClientFlags.NONE, UD, "/org/freedesktop/UDisks2",
            None, None, None)
        self._ao_mudar = ao_mudar
        self._adiado = None
        if ao_mudar:
            for sinal in ("object-added", "object-removed", "interface-added", "interface-removed",
                          "interface-proxy-properties-changed"):
                self.om.connect(sinal, self._mudou)

    def _mudou(self, *_):
        if self._adiado:   # vários sinais seguidos ao plugar: avisa uma vez só
            GLib.source_remove(self._adiado)
        self._adiado = GLib.timeout_add(300, self._avisar)

    def _avisar(self):
        self._adiado = None
        self._ao_mudar()
        return False

    def _iface(self, caminho, nome):
        obj = self.om.get_object(caminho)
        return obj.get_interface(nome) if obj else None

    @staticmethod
    def _prop(iface, nome, padrao=None):
        v = iface.get_cached_property(nome) if iface else None
        return v.unpack() if v is not None else padrao

    def listar(self):
        """Pendrives, cartões e discos USB; os que não podem ser usados vêm com motivo_bloqueio."""
        blocos = {}
        for obj in self.om.get_objects():
            b = obj.get_interface(f"{UD}.Block")
            if b:
                blocos[obj.get_object_path()] = obj
        lista = []
        for caminho, obj in blocos.items():
            b = obj.get_interface(f"{UD}.Block")
            if obj.get_interface(f"{UD}.Partition"):
                continue   # só discos inteiros
            dev = _texto(self._prop(b, "PreferredDevice")) or _texto(self._prop(b, "Device"))
            tamanho = self._prop(b, "Size", 0)
            if not tamanho:
                continue
            drive_caminho = self._prop(b, "Drive", "/")
            loop = obj.get_interface(f"{UD}.Loop")
            if drive_caminho == "/":
                if not (TESTE_LOOP and loop):
                    continue
                arq = _texto(self._prop(loop, "BackingFile"))
                nome, barramento, removivel = f"Disco virtual ({os.path.basename(arq)})", "loop", True
                if self._prop(loop, "SetupByUID", -1) != os.getuid():
                    continue
            else:
                d = self._iface(drive_caminho, f"{UD}.Drive")
                if not d or self._prop(d, "Optical", False):
                    continue
                barramento = self._prop(d, "ConnectionBus", "")
                removivel = bool(self._prop(d, "Removable", False) or self._prop(d, "MediaRemovable", False))
                if not (removivel or barramento in ("usb", "sdio")):
                    continue   # disco interno: nunca aparece
                nome = " ".join(x for x in (self._prop(d, "Vendor", "").strip(), self._prop(d, "Model", "").strip())
                                if x) or "Pendrive"
            particoes = []
            for pc, po in blocos.items():
                p = po.get_interface(f"{UD}.Partition")
                if not p or self._prop(p, "Table") != caminho:
                    continue
                pb = po.get_interface(f"{UD}.Block")
                fs = po.get_interface(f"{UD}.Filesystem")
                pontos = [_texto(m) for m in self._prop(fs, "MountPoints", [])] if fs else []
                particoes.append((pc, _texto(self._prop(pb, "PreferredDevice")) or _texto(self._prop(pb, "Device")),
                                  self._prop(pb, "IdLabel", ""), self._prop(pb, "IdType", ""), pontos))
            fs_disco = obj.get_interface(f"{UD}.Filesystem")   # pendrive sem partição (gravado direto)
            if fs_disco:
                particoes.append((caminho, dev, self._prop(b, "IdLabel", ""), self._prop(b, "IdType", ""),
                                  [_texto(m) for m in self._prop(fs_disco, "MountPoints", [])]))
            particoes.sort(key=lambda p: p[1])
            motivo = None
            todos_pontos = [m for p in particoes for m in p[4]]
            if any(m in PONTOS_DO_SISTEMA for m in todos_pontos):
                motivo = "É o disco em que o sistema está rodando"
            elif self._prop(b, "ReadOnly", False):
                motivo = "Protegido contra gravação (veja a trava lateral do cartão)"
            lista.append(Pendrive(caminho, drive_caminho, dev, tamanho, nome, barramento, removivel,
                                  particoes, motivo))
        lista.sort(key=lambda p: p.dispositivo)
        return lista

    # ------------------------------------------------------------ ações
    def _chamar(self, caminho, iface, metodo, args, tipo, tempo=-1, fds=False):
        params = GLib.Variant(tipo, args) if tipo else None
        try:
            if fds:
                return self.bus.call_with_unix_fd_list_sync(UD, caminho, f"{UD}.{iface}", metodo, params, None,
                                                            INTERATIVO, tempo if tempo > 0 else GLib.MAXINT,
                                                            None, None)
            return self.bus.call_sync(UD, caminho, f"{UD}.{iface}", metodo, params, None, INTERATIVO,
                                      tempo if tempo > 0 else GLib.MAXINT, None)
        except GLib.Error as e:
            raise ErroPendrive(traduzir_erro(e.message)) from e

    def desmontar(self, pendrive):
        for caminho, _dev, _rot, _tipo, pontos in pendrive.particoes:
            if pontos:
                self._chamar(caminho, "Filesystem", "Unmount", ({"force": GLib.Variant("b", True)},), "(a{sv})")

    def _abrir(self, pendrive, metodo):
        r, lista = self._chamar(pendrive.caminho_bloco, "Block", metodo, ({},), "(a{sv})", fds=True)
        return lista.get(r.unpack()[0])

    def abrir_para_gravar(self, pendrive):
        return self._abrir(pendrive, "OpenForRestore")

    def abrir_para_ler(self, pendrive):
        return self._abrir(pendrive, "OpenForBackup")

    def formatar(self, pendrive, sistema, rotulo, apagar=False):
        """Tabela MBR nova + uma partição do tamanho todo. apagar=True escreve zeros no disco inteiro antes."""
        info = next(s for s in SISTEMAS if s[0] == sistema)
        opcoes = {"no-block": GLib.Variant("b", False)}
        if apagar:
            opcoes["erase"] = GLib.Variant("s", "zero")
        self._chamar(pendrive.caminho_bloco, "Block", "Format", ("dos", opcoes), "(sa{sv})")
        opts_fs = {"label": GLib.Variant("s", rotulo)}
        if sistema == "ext4":
            opts_fs["take-ownership"] = GLib.Variant("b", True)   # o usuário é o dono da raiz do pendrive
        self._chamar(pendrive.caminho_bloco, "PartitionTable", "CreatePartitionAndFormat",
                     (0, 0, info[3], "", {}, sistema, opts_fs),
                     "(ttssa{sv}sa{sv})")

    def ejetar(self, pendrive):
        if pendrive.caminho_drive and pendrive.caminho_drive != "/":
            d = self._iface(pendrive.caminho_drive, f"{UD}.Drive")
            if self._prop(d, "CanPowerOff", False):
                self._chamar(pendrive.caminho_drive, "Drive", "PowerOff", ({},), "(a{sv})")
            elif self._prop(d, "Ejectable", False):
                self._chamar(pendrive.caminho_drive, "Drive", "Eject", ({},), "(a{sv})")


def traduzir_erro(msg):
    m = msg or ""
    if "NotAuthorized" in m or "not authorized" in m.lower() or "Dismissed" in m:
        return "A senha não foi confirmada. Nada foi alterado."
    if "target is busy" in m or "busy" in m.lower():
        return "O pendrive está em uso (um arquivo aberto ou o Dolphin dentro dele). Feche e tente de novo."
    if "No such" in m or "UnknownObject" in m or "not found" in m.lower():
        return "O pendrive foi removido."
    m = re.sub(r"^GDBus\.Error:[\w.]+:\s*", "", m)
    return m.strip() or "Erro desconhecido"


def validar_rotulo(sistema, rotulo):
    info = next(s for s in SISTEMAS if s[0] == sistema)
    if len(rotulo.encode("utf-8")) > info[4]:
        return f"No {info[1]} o nome pode ter até {info[4]} letras."
    if sistema == "vfat" and re.search(r'[*?.,;:/\\|+=<>\[\]"]', rotulo):
        return "No FAT32 o nome não pode ter * ? . , ; : / \\ | + = < > [ ] \""
    return None


# ====================================================================== imagens
class Imagem:
    """Arquivo de imagem: tamanho gravado, compressão e avisos (Windows, não híbrida)."""

    COMPACTADAS = {".xz": "xz", ".gz": "gzip", ".bz2": "bzip2", ".zst": "zstd"}

    def __init__(self, caminho):
        self.caminho = caminho
        self.nome = os.path.basename(caminho)
        self.tamanho_arquivo = os.path.getsize(caminho)
        ext = os.path.splitext(caminho)[1].lower()
        self.compressao = self.COMPACTADAS.get(ext)
        self.tamanho = self.tamanho_arquivo if not self.compressao else self._descompactado()
        self.windows = self._eh_windows()
        self.hibrida = self._eh_hibrida()
        self.sha256_esperado, self.sha256_origem = self._procurar_sha256()

    def _descompactado(self):
        try:
            if self.compressao == "xz":
                r = subprocess.run(["xz", "--robot", "-l", self.caminho], capture_output=True, text=True, timeout=20)
                for linha in r.stdout.splitlines():
                    c = linha.split("\t")
                    if c[0] == "totals" and len(c) > 4:
                        return int(c[4])
            elif self.compressao == "zstd" and shutil.which("zstd"):
                r = subprocess.run(["zstd", "-lv", self.caminho], capture_output=True, text=True, timeout=20)
                m = re.search(r"Decompressed Size:.*\((\d+) B\)", r.stdout)
                if m:
                    return int(m.group(1))
            elif self.compressao == "gzip":
                with open(self.caminho, "rb") as f:   # ISIZE: tamanho mod 4 GiB (só serve abaixo de 4 GiB)
                    f.seek(-4, 2)
                    n = struct.unpack("<I", f.read(4))[0]
                return n if self.tamanho_arquivo < (1 << 32) and n >= self.tamanho_arquivo else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        return None   # desconhecido: a gravação mostra o progresso pela leitura do arquivo

    def _cabeca(self, n=65536):
        if self.compressao:
            try:
                with self.abrir() as f:
                    return f.read(n)
            except (OSError, EOFError, lzma.LZMAError):
                return b""
        with open(self.caminho, "rb") as f:
            return f.read(n)

    def _eh_hibrida(self):
        """ISO de Linux "híbrida" tem tabela MBR (0x55AA no fim do 1º setor): dá boot gravada direto."""
        c = self._cabeca(512)
        return len(c) == 512 and c[510:512] == b"\x55\xaa"

    def _eh_windows(self):
        if self.compressao or not self.nome.lower().endswith(".iso"):
            return False
        try:
            with open(self.caminho, "rb") as f:
                f.seek(16 * 2048 + 40)   # identificação do volume ISO 9660
                vol = f.read(32).decode("ascii", "replace").strip()
        except OSError:
            return False
        return bool(re.match(r"(CCCOMA|CPBA|CENA|CCSA|SSS|IR\d|GRMC|GSP1|J_CCSA|CES_|ESD-ISO)", vol))

    def _procurar_sha256(self):
        """Procura o SHA-256 publicado ao lado da imagem: SHA256SUMS, sha256sum.txt, <arquivo>.sha256..."""
        pasta = os.path.dirname(self.caminho)
        for nome in (self.nome + ".sha256", self.nome + ".sha256sum", "SHA256SUMS", "sha256sum.txt",
                     "SHA256SUMS.txt", "sha256sums.txt", "CHECKSUM", "CHECKSUMS"):
            arq = os.path.join(pasta, nome)
            try:
                if os.path.getsize(arq) > 1_000_000:
                    continue
                with open(arq, encoding="utf-8", errors="replace") as f:
                    texto = f.read()
            except OSError:
                continue
            for linha in texto.splitlines():
                m = re.match(r"\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", linha)
                if m and (os.path.basename(m.group(2)) == self.nome or nome.startswith(self.nome)):
                    return m.group(1).lower(), nome
                m = re.match(r"SHA256 \((.+)\) = ([0-9a-fA-F]{64})", linha)
                if m and os.path.basename(m.group(1)) == self.nome:
                    return m.group(2).lower(), nome
            m = re.fullmatch(r"\s*([0-9a-fA-F]{64})\s*", texto)
            if m and nome.startswith(self.nome):
                return m.group(1).lower(), nome
        return None, None

    def abrir(self):
        """Arquivo-objeto com o conteúdo já descompactado."""
        if self.compressao == "xz":
            return lzma.open(self.caminho, "rb")
        if self.compressao == "gzip":
            return gzip.open(self.caminho, "rb")
        if self.compressao == "bzip2":
            return bz2.open(self.caminho, "rb")
        if self.compressao == "zstd":
            return _Zstd(self.caminho)
        return open(self.caminho, "rb", buffering=0)

    def tipo_texto(self):
        partes = []
        if self.compressao:
            partes.append(f"compactada ({self.compressao})")
        if self.nome.lower().endswith(".iso"):
            partes.append("ISO do Windows" if self.windows else ("ISO híbrida" if self.hibrida else "ISO"))
        elif not self.compressao:
            partes.append("imagem de disco")
        return " · ".join(partes)


class _Zstd:
    """Leitura de .zst pelo programa zstd (sem dependência Python extra)."""

    def __init__(self, caminho):
        self.p = subprocess.Popen(["zstd", "-dcq", caminho], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self, n):
        return self.p.stdout.read(n)

    def close(self):
        self.p.stdout.close()
        self.p.kill()
        self.p.wait()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ====================================================================== gravação
class Gravacao(threading.Thread):
    """Grava a imagem no pendrive e confere. avisar(fase, feito, total, velocidade, texto) e
    terminar(ok, mensagem, sha256) são chamados no laço principal (GLib.idle_add)."""

    FASES = ("preparar", "gravar", "finalizar", "conferir")

    def __init__(self, udisks, imagem, pendrive, conferir, avisar, terminar):
        super().__init__(daemon=True)
        self.ud, self.img, self.pd, self.conferir = udisks, imagem, pendrive, conferir
        self._avisar, self._terminar = avisar, terminar
        self.cancelado = False

    def cancelar(self):
        self.cancelado = True

    def avisar(self, *a):
        GLib.idle_add(self._avisar, *a)

    def run(self):
        try:
            ok, msg, sha = self._gravar()
        except ErroPendrive as e:
            ok, msg, sha = False, str(e), None
        except OSError as e:
            ok, msg, sha = False, f"Erro ao gravar: {e.strerror or e}", None
        GLib.idle_add(self._terminar, ok, msg, sha)

    def _gravar(self):
        if self.img.tamanho and self.img.tamanho > self.pd.tamanho:
            raise ErroPendrive(f"A imagem ({tamanho_legivel(self.img.tamanho)}) não cabe no pendrive "
                               f"({tamanho_legivel(self.pd.tamanho)}).")
        self.avisar("preparar", 0, 0, 0, "Desmontando o pendrive…")
        self.ud.desmontar(self.pd)
        self.avisar("preparar", 0, 0, 0, "Pedindo permissão para gravar…")
        fd = self.ud.abrir_para_gravar(self.pd)
        h = hashlib.sha256()
        gravado, desde_sync = 0, 0
        total = self.img.tamanho or self.img.tamanho_arquivo
        inicio = time.monotonic()
        janela = []   # (tempo, bytes) dos últimos segundos: velocidade sem pulos
        try:
            with self.img.abrir() as origem:
                bruto = getattr(origem, "fileobj", None) or getattr(origem, "_fp", None)
                while not self.cancelado:
                    dados = origem.read(BLOCO)
                    if not dados:
                        break
                    h.update(dados)
                    mv = memoryview(dados)
                    while mv:
                        n = os.write(fd, mv)
                        mv = mv[n:]
                    gravado += len(dados)
                    desde_sync += len(dados)
                    if desde_sync >= SINCRONIZAR_A_CADA:
                        os.fdatasync(fd)
                        desde_sync = 0
                    agora = time.monotonic()
                    janela.append((agora, gravado))
                    while len(janela) > 2 and agora - janela[0][0] > 4:
                        janela.pop(0)
                    vel = (gravado - janela[0][1]) / max(0.001, agora - janela[0][0]) if len(janela) > 1 else 0
                    feito = gravado if self.img.tamanho else _posicao(bruto, gravado)
                    self.avisar("gravar", feito, total, vel, "")
            if self.cancelado:
                return False, "Gravação cancelada. O pendrive ficou incompleto: formate antes de usar.", None
            self.avisar("finalizar", gravado, gravado, 0, "Terminando de gravar no pendrive…")
            os.fdatasync(fd)
        finally:
            os.close(fd)
        sha = h.hexdigest()
        if self.img.sha256_esperado and sha != self.img.sha256_esperado:
            return False, (f"A imagem não confere com o {self.img.sha256_origem}: o arquivo baixado está "
                           "corrompido ou incompleto. Baixe de novo."), sha
        if self.conferir:
            r = self._conferir(gravado, sha)
            if r:
                return False, r, sha
        dur = time.monotonic() - inicio
        return True, f"{tamanho_legivel(gravado)} gravados em {_duracao(dur)}.", sha

    def _conferir(self, n, sha):
        self.avisar("conferir", 0, n, 0, "Conferindo o que foi gravado…")
        fd = self.ud.abrir_para_ler(self.pd)
        h = hashlib.sha256()
        lido = 0
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)   # lê do pendrive, não do cache
            inicio = time.monotonic()
            while lido < n and not self.cancelado:
                dados = os.read(fd, min(BLOCO, n - lido))
                if not dados:
                    break
                h.update(dados)
                lido += len(dados)
                self.avisar("conferir", lido, n, lido / max(0.001, time.monotonic() - inicio), "")
        finally:
            os.close(fd)
        if self.cancelado:
            return "Conferência cancelada (a gravação terminou)."
        if lido != n or h.hexdigest() != sha:
            return ("O pendrive não devolveu os mesmos dados que foram gravados. Ele pode estar com defeito "
                    "ou ser falsificado (capacidade menor que a anunciada).")
        return None


def _posicao(bruto, padrao):
    try:
        return bruto.tell()
    except (AttributeError, OSError, ValueError):
        return padrao


def _duracao(s):
    s = int(s)
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def sha256_arquivo(caminho, avisar=None, cancelado=lambda: False):
    """SHA-256 do arquivo (para conferir antes de gravar, quando a pessoa cola o código)."""
    h = hashlib.sha256()
    total = os.path.getsize(caminho)
    feito = 0
    with open(caminho, "rb", buffering=0) as f:
        while not cancelado():
            d = f.read(BLOCO)
            if not d:
                break
            h.update(d)
            feito += len(d)
            if avisar:
                avisar(feito, total)
    return h.hexdigest()
