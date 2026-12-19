"""Gurim Recovery — leitura e gravação de partições FAT (EFI e recuperação) sem montar, pelo mtools.

Um Volume é um dispositivo (/dev/sda1) ou uma imagem de disco com deslocamento (disco.img + bytes): o
mesmo código serve para o disco de verdade (como root) e para os testes com imagens em testes/recovery.
Nunca monta nada: a partição de recuperação fica sempre fora do sistema em uso.
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

ENV = {**os.environ, "MTOOLS_SKIP_CHECK": "1", "MTOOLS_NO_VFAT": "0", "LC_ALL": "C"}


class ErroFat(Exception):
    pass


class Volume:
    def __init__(self, caminho, deslocamento=0):
        self.caminho, self.deslocamento = caminho, int(deslocamento)

    @property
    def alvo(self):
        return f"{self.caminho}@@{self.deslocamento}" if self.deslocamento else self.caminho

    def __repr__(self):
        return f"Volume({self.alvo})"

    def _m(self, cmd, *args, timeout=600, entrada=None):
        r = subprocess.run([cmd, "-i", self.alvo, *args], capture_output=True, text=True, env=ENV,
                           timeout=timeout, input=entrada)
        if r.returncode:
            raise ErroFat(f"{cmd}: {(r.stderr or r.stdout).strip()[:300]}")
        return r.stdout

    # ---------------------------------------------------------- leitura
    def listar(self, pasta="::/"):
        """Caminhos relativos ('EFI/ubuntu/shimx64.efi') de todos os arquivos, sem as pastas."""
        try:
            txt = self._m("mdir", "-/", "-b", pasta)
        except ErroFat as e:
            if "not found" in str(e).lower() or "no such" in str(e).lower():
                return []
            raise
        r = []
        for ln in txt.splitlines():
            ln = ln.strip()
            if ln.startswith("::/") and not ln.endswith("/"):
                r.append(ln[3:])
        return sorted(r)

    def existe(self, rel):
        try:
            self._m("mdir", "-b", "::/" + rel.lstrip("/"))
            return True
        except ErroFat:
            return False

    def sha256(self, rel):
        """Lê os bytes gravados sem carregar o SquashFS inteiro na RAM."""
        with tempfile.TemporaryFile() as saida:
            r = subprocess.run(["mtype", "-i", self.alvo, "::/" + rel.lstrip("/")],
                               stdout=saida, stderr=subprocess.PIPE, env=ENV, timeout=600)
            if r.returncode:
                raise ErroFat(f"Falha ao ler {rel}: {r.stderr.decode(errors='replace')[:200]}")
            saida.seek(0)
            h = hashlib.sha256()
            for bloco in iter(lambda: saida.read(1024 * 1024), b""):
                h.update(bloco)
            return h.hexdigest()

    def ler(self, rel):
        r = subprocess.run(["mtype", "-i", self.alvo, "::/" + rel.lstrip("/")], capture_output=True, env=ENV,
                           timeout=120)
        if r.returncode:
            raise ErroFat(f"mtype: {r.stderr.decode(errors='replace').strip()[:200]}")
        return r.stdout

    def copiar_para_fora(self, destino, pasta="EFI"):
        """Copia ::/pasta inteira para destino/pasta (no disco local)."""
        os.makedirs(destino, exist_ok=True)
        if not self.existe(pasta):
            return False
        self._m("mcopy", "-n", "-s", "-m", "::/" + pasta, destino)
        return True

    def rotulo_e_serial(self):
        """(rótulo, 'ABCD-1234') do volume FAT."""
        txt = self._m("minfo")
        m = re.search(r"serial number:\s*([0-9A-Fa-f]{4})-?([0-9A-Fa-f]{4})", txt)
        rot = re.search(r'disk label="([^"]*)"', txt)
        serial = f"{m.group(1)}-{m.group(2)}".upper() if m else ""
        return ((rot.group(1).strip() if rot else ""), serial)

    # ---------------------------------------------------------- gravação
    def criar_pasta(self, rel):
        partes = [p for p in rel.strip("/").split("/") if p]
        atual = ""
        for p in partes:
            atual += "/" + p
            if not self.existe(atual):
                self._m("mmd", "::" + atual)

    def gravar_arquivo(self, origem, rel):
        pasta = os.path.dirname(rel.strip("/"))
        if pasta:
            self.criar_pasta(pasta)
        self._m("mcopy", "-o", "-m", origem, "::/" + rel.strip("/"))

    def gravar_bytes(self, dados, rel):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(dados)
        try:
            self.gravar_arquivo(f.name, rel)
        finally:
            os.unlink(f.name)

    def gravar_arvore(self, origem, destino_rel=""):
        """Copia a pasta local 'origem' (conteúdo) para ::/destino_rel, sobrescrevendo."""
        for raiz, dirs, arqs in os.walk(origem):
            dirs.sort()
            rel_raiz = os.path.relpath(raiz, origem)
            base = "/".join(x for x in (destino_rel.strip("/"), "" if rel_raiz == "." else rel_raiz) if x)
            if base:
                self.criar_pasta(base)
            for a in sorted(arqs):
                self._m("mcopy", "-o", "-m", os.path.join(raiz, a), "::/" + "/".join(x for x in (base, a) if x))

    def apagar(self, rel):
        try:
            if rel.endswith("/"):
                self._m("mdeltree", "::/" + rel.strip("/"))
            else:
                self._m("mdel", "::/" + rel.strip("/"))
        except ErroFat:
            pass

    def espaco_livre(self):
        txt = self._m("mdir", "::/")
        m = re.search(r"([\d ]+) bytes free", txt)
        return int(m.group(1).replace(" ", "")) if m else 0


def formatar(caminho, deslocamento, tamanho, rotulo, serial=None, setor=512):
    """mkfs.fat FAT32. serial 'ABCD-1234' mantém o UUID antigo (o fstab continua valendo)."""
    if not shutil.which("mkfs.fat"):
        raise ErroFat("mkfs.fat não encontrado (dosfstools)")
    args = ["mkfs.fat", "-F", "32", "-n", rotulo[:11]]
    if serial:
        args += ["-i", serial.replace("-", "")]
    if deslocamento:     # imagem: o mkfs.fat precisa do deslocamento em setores e do tamanho em blocos de 1 KiB
        args += ["--offset", str(deslocamento // setor), caminho, str(tamanho // 1024)]
    else:
        args += [caminho]
    r = subprocess.run(args, capture_output=True, text=True, env=ENV, timeout=300)
    if r.returncode:
        raise ErroFat("mkfs.fat: " + (r.stderr or r.stdout).strip()[:300])


def sha256_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def sha256_bytes(dados):
    return hashlib.sha256(dados).hexdigest()


def hashes_da_arvore(pasta):
    """{caminho relativo com '/': sha256} de todos os arquivos de uma pasta local."""
    r = {}
    for raiz, _dirs, arqs in os.walk(pasta):
        for a in arqs:
            c = os.path.join(raiz, a)
            r[os.path.relpath(c, pasta).replace(os.sep, "/")] = sha256_arquivo(c)
    return r
