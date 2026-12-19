"""Gurim Archive: formatos, itens e a árvore de pastas de um arquivo compactado (sem GTK).

    import gurim_archive_formatos as F
    fmt = F.detectar("/caminho/foto.tar.zst")      # "tar.zst"
    F.FORMATOS[fmt]["nome"]                          # "TAR.ZST"
    arv = F.Arvore(itens)                            # itens: lista de F.Item
    arv.filhos("pasta/sub")                          # lista de Item daquela pasta

O formato é decidido pelo conteúdo (bytes mágicos) e, quando o conteúdo é só um compressor
(gz, xz, zst...), olhando o começo do que está comprimido: um .gz que guarda um tar é tar.gz.
"""
import bz2
import gzip
import lzma
import os
import posixpath
import shutil
import subprocess

try:
    from compression import zstd as _zstd          # Python 3.14
except ImportError:                                # pragma: no cover
    _zstd = None

# motor: "7z" (programa 7z), "tar" (tarfile do Python), "rpm" (leitor próprio), "solto" (um arquivo só)
# editar: dá para adicionar, excluir e renomear dentro; criar: aparece no diálogo "Compactar"
FORMATOS = {
    "zip":     {"nome": "ZIP", "motor": "7z", "editar": True, "criar": True, "senha": True, "ext": ".zip"},
    "7z":      {"nome": "7Z", "motor": "7z", "editar": True, "criar": True, "senha": True, "ext": ".7z"},
    "rar":     {"nome": "RAR", "motor": "7z", "editar": False, "criar": False, "senha": True, "ext": ".rar"},
    "partes":  {"nome": "VOLUMES", "motor": "7z", "editar": False, "criar": False, "senha": True, "ext": ".001"},
    "iso":     {"nome": "ISO", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".iso"},
    "cab":     {"nome": "CAB", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".cab"},
    "cpio":    {"nome": "CPIO", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".cpio"},
    "ar":      {"nome": "AR", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".a"},
    "arj":     {"nome": "ARJ", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".arj"},
    "lzh":     {"nome": "LZH", "motor": "7z", "editar": False, "criar": False, "senha": False, "ext": ".lzh"},
    "deb":     {"nome": "DEB", "motor": "tar", "editar": False, "criar": False, "senha": False, "ext": ".deb"},
    "rpm":     {"nome": "RPM", "motor": "rpm", "editar": False, "criar": False, "senha": False, "ext": ".rpm"},
    "tar":     {"nome": "TAR", "motor": "tar", "editar": True, "criar": False, "senha": False, "ext": ".tar"},
    "tar.gz":  {"nome": "TAR.GZ", "motor": "tar", "editar": True, "criar": True, "senha": False, "ext": ".tar.gz"},
    "tar.bz2": {"nome": "TAR.BZ2", "motor": "tar", "editar": True, "criar": False, "senha": False, "ext": ".tar.bz2"},
    "tar.xz":  {"nome": "TAR.XZ", "motor": "tar", "editar": True, "criar": True, "senha": False, "ext": ".tar.xz"},
    "tar.zst": {"nome": "TAR.ZST", "motor": "tar", "editar": True, "criar": True, "senha": False, "ext": ".tar.zst"},
    "tar.lz4": {"nome": "TAR.LZ4", "motor": "tar", "editar": False, "criar": False, "senha": False, "ext": ".tar.lz4"},
    "gz":      {"nome": "GZ", "motor": "solto", "editar": False, "criar": False, "senha": False, "ext": ".gz"},
    "bz2":     {"nome": "BZ2", "motor": "solto", "editar": False, "criar": False, "senha": False, "ext": ".bz2"},
    "xz":      {"nome": "XZ", "motor": "solto", "editar": False, "criar": False, "senha": False, "ext": ".xz"},
    "zst":     {"nome": "ZST", "motor": "solto", "editar": False, "criar": False, "senha": False, "ext": ".zst"},
    "lz4":     {"nome": "LZ4", "motor": "solto", "editar": False, "criar": False, "senha": False, "ext": ".lz4"},
}
# ordem do diálogo "Compactar"
CRIAR = ["zip", "7z", "tar.gz", "tar.xz", "tar.zst"]

# tipos MIME que o app abre (.desktop e menus do Dolphin)
MIMES = [
    "application/zip", "application/x-zip", "application/x-zip-compressed", "application/x-7z-compressed",
    "application/vnd.rar", "application/x-rar", "application/x-rar-compressed",
    "application/x-tar", "application/x-compressed-tar", "application/x-bzip-compressed-tar",
    "application/x-bzip2-compressed-tar", "application/x-xz-compressed-tar", "application/x-zstd-compressed-tar",
    "application/x-lz4-compressed-tar", "application/gzip", "application/x-gzip", "application/x-bzip",
    "application/x-bzip2", "application/x-xz", "application/zstd", "application/x-zstd", "application/x-lz4",
    "application/x-cd-image", "application/x-iso9660-image", "application/vnd.ms-cab-compressed",
    "application/x-cab", "application/vnd.debian.binary-package", "application/x-deb",
    "application/x-rpm", "application/x-redhat-package-manager", "application/x-cpio", "application/x-archive",
    "application/x-lzma", "application/x-lzma-compressed-tar", "application/x-arj", "application/x-lha",
    "application/x-lzh-compressed", "application/x-java-archive",
]

# sufixos de nome, do mais longo para o mais curto (nome sem extensão, formato pelo nome)
_SUFIXOS = [
    (".tar.gz", "tar.gz"), (".tar.bz2", "tar.bz2"), (".tar.xz", "tar.xz"), (".tar.zst", "tar.zst"),
    (".tar.zstd", "tar.zst"), (".tar.lz4", "tar.lz4"), (".tgz", "tar.gz"), (".tbz2", "tar.bz2"),
    (".tbz", "tar.bz2"), (".txz", "tar.xz"), (".tzst", "tar.zst"), (".tar.lzma", "tar.xz"), (".tlz", "tar.xz"),
    (".tar", "tar"), (".zip", "zip"),
    (".7z", "7z"), (".rar", "rar"), (".iso", "iso"), (".cab", "cab"), (".deb", "deb"), (".udeb", "deb"),
    (".rpm", "rpm"), (".cpio", "cpio"), (".gz", "gz"), (".bz2", "bz2"), (".xz", "xz"), (".zst", "zst"),
    (".zstd", "zst"), (".lz4", "lz4"), (".lzma", "xz"), (".arj", "arj"), (".lzh", "lzh"), (".lha", "lzh"), (".a", "ar"),
]


class FormatoDesconhecido(Exception):
    pass


def lz4_programa():
    return shutil.which("lz4")


def _espiar_comprimido(caminho, tipo, n=1024):
    """Primeiros n bytes do conteúdo descomprimido (para saber se um .gz é um tar)."""
    try:
        if tipo == "gz":
            with gzip.open(caminho, "rb") as f:
                return f.read(n)
        if tipo == "bz2":
            with bz2.open(caminho, "rb") as f:
                return f.read(n)
        if tipo == "xz":
            with lzma.open(caminho, "rb") as f:
                return f.read(n)
        if tipo == "zst" and _zstd is not None:
            with _zstd.open(caminho, "rb") as f:
                return f.read(n)
        if tipo == "lz4" and lz4_programa():
            p = subprocess.Popen([lz4_programa(), "-dc", "--", caminho], stdout=subprocess.PIPE,
                                 stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                return p.stdout.read(n)
            finally:
                p.kill()
                p.wait()
    except Exception:  # noqa: BLE001 — arquivo estragado: decide pelo nome
        return b""
    return b""


def _e_tar(cabeca):
    return len(cabeca) >= 262 and cabeca[257:262] == b"ustar"


def _tar_antigo(cabeca):
    """tar v7 sem "ustar": confere a soma do cabeçalho."""
    if len(cabeca) < 512:
        return False
    try:
        soma = int(cabeca[148:156].replace(b"\0", b" ").strip() or b"-1", 8)
    except ValueError:
        return False
    calc = sum(cabeca[:148]) + 8 * 32 + sum(cabeca[156:512])
    return soma == calc


def detectar(caminho):
    """Id do formato (chave de FORMATOS). FormatoDesconhecido se não for arquivo compactado."""
    nome = os.path.basename(caminho).lower()
    try:
        with open(caminho, "rb") as f:
            cab = f.read(4096)
            iso = b""
            if os.path.getsize(caminho) > 32774:
                f.seek(32769)
                iso = f.read(5)
    except OSError as e:
        raise FormatoDesconhecido(str(e)) from e
    # volumes divididos (.7z.001, .zip.001, .001): o 7z junta as partes
    if nome.endswith(".001") and not cab.startswith(b"Rar!"):
        return "partes"
    if cab[:4] == b"\x7fELF" and cab[8:11] == b"AI\x02":
        raise FormatoDesconhecido("AppImage é um programa, não um arquivo compactado. Use a Gurim Store "
                                  "para instalar.")
    if cab.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if cab.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08", b"PK00")):
        return "zip"
    if cab.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if cab.startswith(b"MSCF"):
        return "cab"
    if cab.startswith(b"\x60\xea"):
        return "arj"
    if len(cab) > 7 and cab[2:4] == b"-l" and cab[6:7] == b"-":
        return "lzh"
    if cab.startswith(b"\xed\xab\xee\xdb"):
        return "rpm"
    if cab.startswith(b"!<arch>\n"):
        return "deb" if b"debian-binary" in cab[:200] else "ar"
    if cab.startswith((b"070701", b"070702", b"070707", b"\xc7\x71", b"\x71\xc7")):
        return "cpio"
    if _e_tar(cab) or (nome.endswith(".tar") and _tar_antigo(cab)):
        return "tar"
    comp = None
    if cab.startswith(b"\x1f\x8b"):
        comp = "gz"
    elif cab.startswith(b"BZh"):
        comp = "bz2"
    elif cab.startswith(b"\xfd7zXZ\x00") or (nome.endswith(".lzma") and cab[:1] == b"\x5d"):
        comp = "xz"
    elif cab.startswith(b"\x28\xb5\x2f\xfd"):
        comp = "zst"
    elif cab.startswith(b"\x04\x22\x4d\x18"):
        comp = "lz4"
    if comp:
        dentro = _espiar_comprimido(caminho, comp)
        if _e_tar(dentro) or _tar_antigo(dentro):
            return "tar." + comp
        return comp
    if iso == b"CD001" or (nome.endswith((".iso", ".img")) and iso in (b"BEA01", b"NSR02", b"NSR03")):
        return "iso"
    for suf, fmt in _SUFIXOS:          # último recurso: o nome (zip autoextraível do Windows, etc.)
        if nome.endswith(suf) and fmt in ("zip", "7z", "rar", "iso", "cab"):
            return fmt
    raise FormatoDesconhecido("Formato de arquivo não reconhecido.")


def nome_sem_extensao(caminho):
    """"fotos.tar.gz" -> "fotos"; "dados.7z.001" -> "dados"; "x.part1.rar" -> "x"."""
    n = os.path.basename(caminho)
    baixo = n.lower()
    if baixo.endswith(".001"):
        n, baixo = n[:-4], baixo[:-4]
    for suf, _f in _SUFIXOS:
        if baixo.endswith(suf) and len(n) > len(suf):
            n = n[:-len(suf)]
            break
    base, ext = os.path.splitext(n)
    if ext.lower().startswith(".part") and ext[5:].isdigit():
        n = base
    return n or "arquivo"


def nome_livre(caminho):
    """caminho, ou "nome (2).ext", "nome (3).ext"... o primeiro que não existe."""
    if not os.path.lexists(caminho):
        return caminho
    pasta, nome = os.path.split(caminho)
    base, ext = nome, ""
    for suf, _f in _SUFIXOS:
        if nome.lower().endswith(suf) and len(nome) > len(suf):
            base, ext = nome[:-len(suf)], nome[-len(suf):]
            break
    else:
        b, e = os.path.splitext(nome)
        if b and e:
            base, ext = b, e
    n = 2
    while True:
        c = os.path.join(pasta, f"{base} ({n}){ext}")
        if not os.path.lexists(c):
            return c
        n += 1


# ------------------------------------------------------------------ caminhos dentro do arquivo
def normalizar(caminho):
    """Caminho dentro do arquivo, sem "./", barras iniciais nem "..". Devolve (caminho, perigoso)."""
    c = caminho.replace("\\", "/") if "\\" in caminho and "/" not in caminho else caminho
    partes, perigoso = [], c.startswith("/")
    for p in c.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            perigoso = True
            continue
        partes.append(p)
    return "/".join(partes), perigoso


def pai(caminho):
    return caminho.rpartition("/")[0]


def juntar(pasta, nome):
    return f"{pasta}/{nome}" if pasta else nome


class Item:
    """Uma entrada do arquivo. tamanho/compactado = -1 quando não se sabe. Pastas que só aparecem
    no caminho de outros itens (sem entrada própria) têm bruto = None."""
    __slots__ = ("caminho", "nome", "bruto", "pasta", "tamanho", "compactado", "mtime", "crc", "cifrado",
                 "link", "metodo", "perigoso", "n")

    def __init__(self, caminho, bruto=None, pasta=False, tamanho=-1, compactado=-1, mtime="", crc="",
                 cifrado=False, link="", metodo="", perigoso=False):
        self.caminho = caminho
        self.nome = caminho.rpartition("/")[2]
        self.bruto = bruto
        self.pasta = pasta
        self.tamanho = tamanho
        self.compactado = compactado
        self.mtime = mtime
        self.crc = crc
        self.cifrado = cifrado
        self.link = link
        self.metodo = metodo
        self.perigoso = perigoso
        self.n = 0        # pastas: quantos itens tem dentro (todos os níveis)

    def __repr__(self):
        return f"Item({self.caminho!r}{'/' if self.pasta else ''})"


class Arvore:
    """Itens organizados por pasta. Pastas implícitas (só no caminho dos outros) são criadas;
    o tamanho de uma pasta é a soma do que tem dentro."""

    def __init__(self, itens):
        self.por_pasta = {"": {}}
        self.todos = {}
        arquivos = 0
        for it in itens:
            if not it.caminho:
                continue
            velho = self.todos.get(it.caminho)
            if velho is not None and velho.pasta and not it.pasta:
                continue          # arquivo com o mesmo nome de uma pasta: mantém a pasta
            self.todos[it.caminho] = it
            self._garantir_pasta(pai(it.caminho))
            self.por_pasta[pai(it.caminho)][it.nome] = it
            if it.pasta:
                self.por_pasta.setdefault(it.caminho, {})
            else:
                arquivos += 1
        # tamanhos das pastas
        for it in self.todos.values():
            if it.pasta:
                it.tamanho = it.compactado = it.n = 0
        self.total = 0
        self.total_compactado = 0
        self.compactado_conhecido = True
        for it in self.todos.values():
            if it.pasta:
                continue
            t = max(it.tamanho, 0)
            c = it.compactado
            self.total += t
            if c >= 0:
                self.total_compactado += c
            else:
                self.compactado_conhecido = False
            p = pai(it.caminho)
            while True:
                if p:
                    d = self.todos[p]
                    d.tamanho += t
                    d.n += 1
                    if c > 0:
                        d.compactado += c
                if not p:
                    break
                p = pai(p)
        self.n_arquivos = arquivos
        self.n_pastas = sum(1 for it in self.todos.values() if it.pasta)

    def _garantir_pasta(self, p):
        if p in self.por_pasta:
            return
        self._garantir_pasta(pai(p))
        it = self.todos.get(p)
        if it is None or not it.pasta:
            it = Item(p, pasta=True)
            self.todos[p] = it
        self.por_pasta[p] = {}
        self.por_pasta[pai(p)][it.nome] = it

    def existe_pasta(self, p):
        return p in self.por_pasta

    def filhos(self, p):
        return list(self.por_pasta.get(p, {}).values())

    def descendentes(self, caminhos):
        """Todos os itens dentro dos caminhos dados (inclusive eles)."""
        saida = []
        for c in caminhos:
            it = self.todos.get(c)
            if it is None:
                continue
            saida.append(it)
            if it.pasta:
                pref = c + "/"
                saida.extend(x for k, x in self.todos.items() if k.startswith(pref))
        return saida

    def raiz_unica(self):
        """Nome da pasta, se tudo estiver dentro de uma pasta só (para "Extrair aqui")."""
        r = self.por_pasta[""]
        if len(r) == 1:
            it = next(iter(r.values()))
            if it.pasta:
                return it.nome
        return None

    def buscar(self, texto, limite=50000):
        """Itens cujo nome tem o texto (ou casa com o padrão, se houver * ou ?)."""
        import fnmatch
        t = texto.strip().lower()
        if not t:
            return []
        padrao = any(c in t for c in "*?[")
        saida = []
        for it in self.todos.values():
            n = it.nome.lower()
            if (fnmatch.fnmatchcase(n, t) if padrao else t in n):
                saida.append(it)
                if len(saida) >= limite:
                    break
        return saida


# ------------------------------------------------------------------ textos
def tamanho_humano(n):
    if n is None or n < 0:
        return "—"
    if n < 1024:
        return f"{n} B"
    for u in ("KB", "MB", "GB", "TB"):
        n /= 1024
        if n < 1024 or u == "TB":
            s = f"{n:.1f}" if n < 100 else f"{n:.0f}"
            return f"{s.replace('.', ',')} {u}"
    return "—"


def dentro(raiz, caminho):
    """caminho (já absoluto e normalizado) fica dentro de raiz?"""
    raiz = os.path.normpath(raiz)
    caminho = os.path.normpath(caminho)
    return caminho == raiz or caminho.startswith(raiz.rstrip(os.sep) + os.sep)


def caminho_seguro(base, relativo):
    """Junta base + relativo (caminho de dentro do arquivo) garantindo que não sai de base."""
    rel, _p = normalizar(relativo)
    final = os.path.normpath(os.path.join(base, rel)) if rel else os.path.normpath(base)
    if not dentro(base, final):
        raise ValueError(f"caminho fora do destino: {relativo}")
    return final


def posix_relativo(caminho, base):
    return posixpath.relpath(caminho, base) if base else caminho
