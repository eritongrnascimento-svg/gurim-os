"""Gurim Archive: o trabalho com os arquivos compactados (sem GTK; roda em threads).

    import gurim_archive_motor as A
    arq = A.Arquivo("/caminho/x.zip", senha=None)
    itens = arq.listar(tarefa)                      # lista de F.Item
    arq.extrair(destino, ["pasta/a.txt"], base="pasta", politica="renomear", tarefa=tarefa)
    arq.testar(tarefa) ; arq.adicionar([...], "pasta") ; arq.excluir([...]) ; arq.renomear(a, b)
    A.criar(["/home/x/fotos"], "/home/x/fotos.7z", "7z", nivel=5, senha="...", tarefa=tarefa)

Motores: o programa 7z (zip, 7z, rar, iso, cab, cpio, volumes), o tarfile do Python (tar e tar
comprimido, .deb) e leitores próprios (rpm; .gz/.xz/.zst/.bz2/.lz4 soltos).

Segurança da extração: tudo sai primeiro numa pasta temporária escondida DENTRO do destino;
links simbólicos absolutos ou que apontam para fora são apagados; nomes com "/" no começo ou ".."
não saem do lugar (o 7z e o filtro "data" do tarfile já barram, e a entrega final confere de novo);
a entrega para o destino nunca entra num link que já existia lá. Nome de arquivo nunca passa pelo
shell: os programas são chamados com lista de argumentos, "--" antes dos nomes e, no 7z, listas de
nomes em arquivo (-i@) com curingas desligados (-spd).
"""
import bz2
import gzip
import lzma
import os
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import tempfile
import threading
import time
import zipfile
import zlib

import gurim_archive_formatos as F

try:
    from compression import zstd as _zstd          # Python 3.14
except ImportError:  # pragma: no cover
    _zstd = None

BLOCO = 1 << 20

# erros de dados estragados nos descompressores
ERROS_DADOS = (tarfile.TarError, EOFError, OSError, lzma.LZMAError, zlib.error, ValueError) + \
    ((_zstd.ZstdError,) if _zstd is not None and hasattr(_zstd, "ZstdError") else ())


# ------------------------------------------------------------------ erros
class ErroArquivo(Exception):
    pass


class SenhaNecessaria(ErroArquivo):
    """O arquivo (ou o item) é protegido e não veio senha."""


class SenhaErrada(ErroArquivo):
    pass


class Cancelado(ErroArquivo):
    pass


class MetodoNaoSuportado(ErroArquivo):
    pass


class Resultado:
    def __init__(self):
        self.extraidos = 0        # itens de primeiro nível que chegaram ao destino
        self.pulados = 0          # já existiam (política "pular")
        self.perigosos = []       # caminhos e links barrados
        self.avisos = []
        self.destino = ""
        self.caminhos = []        # onde cada item de primeiro nível ficou

    def __repr__(self):
        return f"Resultado(extraidos={self.extraidos}, pulados={self.pulados}, perigosos={self.perigosos})"


class Tarefa:
    """Progresso e cancelamento de uma operação. progresso(fracao|None, texto) é chamado da thread
    de trabalho (a interface repassa com GLib.idle_add), no máximo a cada 80 ms."""

    def __init__(self, progresso=None):
        self._progresso = progresso
        self._cancelado = threading.Event()
        self._proc = None
        self._ultimo = 0.0
        self.texto = ""

    @property
    def cancelado(self):
        return self._cancelado.is_set()

    def cancelar(self):
        self._cancelado.set()
        p = self._proc
        if p is not None and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    def checar(self):
        if self._cancelado.is_set():
            raise Cancelado("Cancelado.")

    def progresso(self, fracao, texto=None, forcar=False):
        if texto is not None:
            self.texto = texto
        agora = time.monotonic()
        if self._progresso and (forcar or agora - self._ultimo > 0.08):
            self._ultimo = agora
            self._progresso(fracao, self.texto)


SEM_TAREFA = Tarefa()


# ------------------------------------------------------------------ 7z
def programa_7z():
    for p in ("7z", "7zz", "7za"):
        c = shutil.which(p)
        if c:
            return c
    return None


def _ambiente():
    env = dict(os.environ)
    env["LC_ALL"] = "C.UTF-8"     # mensagens do 7z em inglês: é o que se lê para achar o erro
    env.pop("LANGUAGE", None)
    return env


_RE_PCT = re.compile(rb"(\d{1,3})%")


def _rodar_7z(args, tarefa, cwd=None):
    """Roda o 7z com progresso (-bsp1) e erros (-bse1) na mesma saída. Devolve (código, linhas)."""
    exe = programa_7z()
    if not exe:
        raise ErroArquivo("O programa 7z não está instalado (pacote 7zip).")
    p = subprocess.Popen([exe] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, cwd=cwd, env=_ambiente())
    tarefa._proc = p
    resto = b""
    linhas = []
    try:
        while True:
            pedaco = p.stdout.read1(65536)
            if not pedaco:
                break
            resto += pedaco
            partes = re.split(rb"[\b\r\n]+", resto)
            resto = partes.pop()
            for linha in partes:
                linha = linha.strip()
                if not linha:
                    continue
                m = _RE_PCT.match(linha)
                if m:
                    tarefa.progresso(min(int(m.group(1)), 100) / 100)
                    continue
                linhas.append(linha.decode("utf-8", "replace"))
                if len(linhas) > 2000:
                    del linhas[:1000]
        if resto.strip():
            linhas.append(resto.strip().decode("utf-8", "replace"))
        cod = p.wait()
    finally:
        tarefa._proc = None
        if p.poll() is None:
            p.kill()
            p.wait()
    if tarefa.cancelado:
        raise Cancelado("Cancelado.")
    return cod, linhas


def _erro_7z(cod, linhas, senha=None):
    texto = "\n".join(linhas)
    if "Cannot open encrypted archive" in texto or "Wrong password" in texto:
        if senha:
            raise SenhaErrada("Senha incorreta.")
        raise SenhaNecessaria("O arquivo é protegido por senha.")
    if "Unsupported Method" in texto:
        raise MetodoNaoSuportado("Método de compressão não suportado pelo 7z instalado.")
    erros = [l for l in linhas if l.startswith(("ERROR", "Open ERROR", "Can not open", "Cannot open"))
             or "Is not archive" in l or "Unexpected end" in l or "CRC Failed" in l or "Data Error" in l]
    if cod in (0, 1) and not erros:
        return
    if cod == 8:
        raise ErroArquivo("Memória insuficiente para o 7z.")
    msg = "; ".join(dict.fromkeys(e.replace("ERROR: ", "") for e in erros)) or (linhas[-1] if linhas else "")
    raise ErroArquivo(msg or f"7z terminou com o código {cod}.")


def _senha_args(senha):
    # sempre -p: sem ele o 7z para e pergunta a senha no terminal
    return [f"-p{senha or ''}"]


def _pasta_trabalho():
    d = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), "gurim-archive")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def pasta_cache():
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "gurim-archive")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _lista_arquivo(itens):
    """Arquivo com um nome por linha (UTF-8) para -i@: nomes nunca vão na linha de comando."""
    fd, caminho = tempfile.mkstemp(prefix="lista-", suffix=".lst", dir=_pasta_trabalho())
    with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
        for n in itens:
            f.write(n + "\n")
    return caminho


def _modo_unix(attr):
    for t in reversed(attr.split()):
        if len(t) == 10 and t[0] in "-dlcbps" and all(c in "rwxsStT-" for c in t[1:]):
            return t
    return ""


def _listar_7z(caminho, senha, tarefa):
    exe = programa_7z()
    if not exe:
        raise ErroArquivo("O programa 7z não está instalado (pacote 7zip).")
    cmd = [exe, "l", "-slt", "-ba", "-sccUTF-8"] + _senha_args(senha) + ["--", caminho]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                         env=_ambiente())
    tarefa._proc = p
    itens = []
    erro = []

    def ler_erro():
        erro.append(p.stderr.read())
    t = threading.Thread(target=ler_erro, daemon=True)
    t.start()

    def fechar(reg):
        bruto = reg.get("Path")
        if bruto is None or ("Type" in reg and "Size" not in reg):
            return
        attr = reg.get("Attributes", "")
        modo = _modo_unix(attr)
        palavras = attr.split()
        win = palavras[0] if palavras and not _modo_unix(palavras[0]) else ""
        pasta = reg.get("Folder") == "+" or "D" in win or modo.startswith("d")
        cam, perigoso = F.normalizar(bruto)

        def inteiro(k):
            v = reg.get(k, "")
            return int(v) if v.isdigit() else -1
        itens.append(F.Item(cam, bruto=bruto, pasta=pasta, tamanho=inteiro("Size"),
                            compactado=inteiro("Packed Size"), mtime=reg.get("Modified", "")[:19],
                            crc=reg.get("CRC", ""), cifrado=reg.get("Encrypted") == "+",
                            link=reg.get("Symbolic Link", "") or ("→" if modo.startswith("l") else ""),
                            metodo=reg.get("Method", ""), perigoso=perigoso))
    reg = {}
    try:
        for linha in p.stdout:
            linha = linha.decode("utf-8", "surrogateescape").rstrip("\n")
            if not linha:
                if reg:
                    fechar(reg)
                    reg = {}
                    if len(itens) % 2000 == 0:
                        tarefa.checar()
                        tarefa.progresso(None, f"Lendo… {len(itens)} itens")
                continue
            k, sep, v = linha.partition(" = ")
            if sep:
                reg[k] = v
            elif linha.endswith(" ="):
                reg[linha[:-2]] = ""
        if reg:
            fechar(reg)
        cod = p.wait()
    finally:
        tarefa._proc = None
        if p.poll() is None:
            p.kill()
            p.wait()
    t.join(2)
    if tarefa.cancelado:
        raise Cancelado("Cancelado.")
    if cod != 0:
        texto = (erro[0] if erro else b"").decode("utf-8", "replace")
        _erro_7z(cod, texto.splitlines(), senha)
    return itens


# ------------------------------------------------------------------ leitura com contagem (progresso)
class _Contador:
    """Arquivo de leitura que conta os bytes (progresso) e para quando a tarefa é cancelada.
    Com `fim`, lê só o trecho [inicio, fim) (membro de um .deb, payload de um .rpm)."""

    def __init__(self, f, total, tarefa, texto, inicio=0, fim=None):
        self.f = f
        self.total = max(total, 1)
        self.tarefa = tarefa
        self.texto = texto
        self.lido = 0
        self.inicio = inicio
        self.fim = fim
        if fim is not None:
            f.seek(inicio)

    def read(self, n=-1):
        self.tarefa.checar()
        if self.fim is not None:
            resta = self.fim - self.inicio - self.lido
            if resta <= 0:
                return b""
            n = resta if n is None or n < 0 else min(n, resta)
        dados = self.f.read(n) if n is not None else self.f.read()
        self.lido += len(dados)
        self.tarefa.progresso(min(self.lido / self.total, 1.0), self.texto)
        return dados

    def readable(self):
        return True

    def close(self):
        pass


def _descomprimir(fonte, tipo):
    """Objeto de leitura com o conteúdo descomprimido de `fonte` (objeto de leitura)."""
    if tipo in ("", None):
        return fonte
    if tipo == "gz":
        return gzip.GzipFile(fileobj=fonte, mode="rb")
    if tipo == "bz2":
        return bz2.BZ2File(fonte, "rb")
    if tipo in ("xz", "lzma"):
        return lzma.LZMAFile(fonte, "rb")
    if tipo == "zst":
        if _zstd is None:
            raise ErroArquivo("Este Python não lê zstd.")
        return _zstd.ZstdFile(fonte, "rb")
    if tipo == "lz4":
        return _Lz4Leitor(fonte)
    raise ErroArquivo(f"Compressão não suportada: {tipo}")


class _Lz4Leitor:
    """lz4 -dc com a entrada vinda de uma thread (assim o progresso conta os bytes comprimidos)."""

    def __init__(self, fonte):
        exe = F.lz4_programa()
        if not exe:
            raise ErroArquivo("Para abrir .lz4 instale o pacote lz4.")
        self.p = subprocess.Popen([exe, "-dc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL)
        self.erro = None

        def alimentar():
            try:
                while True:
                    d = fonte.read(BLOCO)
                    if not d:
                        break
                    self.p.stdin.write(d)
            except Exception as e:  # noqa: BLE001
                self.erro = e
            finally:
                try:
                    self.p.stdin.close()
                except OSError:
                    pass
        self.t = threading.Thread(target=alimentar, daemon=True)
        self.t.start()

    def read(self, n=-1):
        d = self.p.stdout.read(n)
        if not d:
            self.t.join()
            if self.erro is not None:
                raise self.erro if isinstance(self.erro, Cancelado) else ErroArquivo(str(self.erro))
            if self.p.wait() != 0:
                raise ErroArquivo("Dados lz4 corrompidos.")
        return d

    def readable(self):
        return True

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()


# ------------------------------------------------------------------ .deb (ar + tar)
def _membros_ar(caminho):
    """[(nome, início, tamanho)] dos membros de um arquivo ar."""
    saida = []
    with open(caminho, "rb") as f:
        if f.read(8) != b"!<arch>\n":
            raise ErroArquivo("Pacote .deb inválido.")
        while True:
            cab = f.read(60)
            if len(cab) < 60:
                break
            nome = cab[:16].decode("ascii", "replace").strip().rstrip("/")
            try:
                tam = int(cab[48:58].decode().strip())
            except ValueError as e:
                raise ErroArquivo("Pacote .deb inválido.") from e
            inicio = f.tell()
            saida.append((nome, inicio, tam))
            f.seek(inicio + tam + (tam & 1))
    return saida


def _comp_pelo_nome(nome):
    for suf, t in ((".gz", "gz"), (".xz", "xz"), (".zst", "zst"), (".bz2", "bz2"), (".lzma", "xz")):
        if nome.endswith(suf):
            return t
    return ""


# ------------------------------------------------------------------ rpm (cabeçalho + cpio newc)
def _rpm_payload(caminho):
    """(início do payload, compressão, {tag: valor}) de um .rpm."""
    with open(caminho, "rb") as f:
        lead = f.read(96)
        if lead[:4] != b"\xed\xab\xee\xdb":
            raise ErroArquivo("Pacote .rpm inválido.")

        def cabecalho(alinhar):
            c = f.read(16)
            if c[:4] != b"\x8e\xad\xe8\x01":
                raise ErroArquivo("Pacote .rpm inválido (cabeçalho).")
            n, tam = struct.unpack(">II", c[8:16])
            indice = f.read(16 * n)
            dados = f.read(tam)
            if alinhar:
                f.seek((f.tell() + 7) & ~7)
            tags = {}
            for i in range(n):
                tag, tipo, off, _cont = struct.unpack(">IIII", indice[16 * i:16 * i + 16])
                if tipo in (6, 9) and tag in (1000, 1001, 1002, 1004, 1124, 1125):
                    fim = dados.find(b"\0", off)
                    tags[tag] = dados[off:fim].decode("utf-8", "replace")
            return tags
        cabecalho(True)
        tags = cabecalho(False)
        inicio = f.tell()
        magia = f.read(6)
    if magia.startswith(b"\x1f\x8b"):
        comp = "gz"
    elif magia.startswith(b"\xfd7zXZ"):
        comp = "xz"
    elif magia.startswith(b"\x28\xb5\x2f\xfd"):
        comp = "zst"
    elif magia.startswith(b"BZh"):
        comp = "bz2"
    elif magia.startswith(b"0707"):
        comp = ""
    elif magia[:1] == b"\x5d":
        comp = "xz"
    else:
        raise ErroArquivo("Compressão do .rpm não reconhecida.")
    return inicio, comp, tags


def _cpio_newc(leitor):
    """Gera (nome, modo, tamanho, mtime, ler(n)->bytes) de um cpio newc/crc/odc (fluxo)."""
    def exato(n):
        partes, falta = [], n
        while falta:
            d = leitor.read(falta)
            if not d:
                raise ErroArquivo("cpio truncado.")
            partes.append(d)
            falta -= len(d)
        return b"".join(partes)
    pos = 0
    while True:
        magia = exato(6)
        pos += 6
        if magia in (b"070701", b"070702"):
            h = exato(104)
            pos += 104
            campos = [int(h[i:i + 8], 16) for i in range(0, 104, 8)]
            modo, mtime, tam, ntam = campos[1], campos[5], campos[6], campos[11]
            nome = exato(ntam)
            pos += ntam
            pad = (-pos) % 4
            exato(pad)
            pos += pad
            alinhar = True
        elif magia == b"070707":
            h = exato(70)
            pos += 70
            modo, mtime, ntam, tam = int(h[12:18], 8), int(h[42:53], 8), int(h[53:59], 8), int(h[59:70], 8)
            nome = exato(ntam)
            pos += ntam
            alinhar = False
        else:
            raise ErroArquivo("Formato cpio não suportado.")
        nome = nome.rstrip(b"\0").decode("utf-8", "surrogateescape")
        if nome == "TRAILER!!!":
            return
        restante = [tam]

        def ler(n=-1, restante=restante):
            if restante[0] <= 0:
                return b""
            n = restante[0] if n is None or n < 0 else min(n, restante[0])
            d = exato(n)
            restante[0] -= len(d)
            return d
        yield nome, modo, tam, mtime, ler
        while restante[0] > 0:
            ler(BLOCO)
        pos += tam
        if alinhar:
            pad = (-pos) % 4
            exato(pad)
            pos += pad


# ------------------------------------------------------------------ segurança da extração
def _pasta_temporaria(destino):
    os.makedirs(destino, exist_ok=True)
    return tempfile.mkdtemp(prefix=".gurim-archive-", dir=destino)


def limpar_links(raiz, resultado):
    """Apaga links simbólicos absolutos ou que apontam para fora de `raiz`, e o que não é arquivo,
    pasta ou link (dispositivos, FIFOs)."""
    raiz_real = os.path.realpath(raiz)
    for pasta, dirs, arqs in os.walk(raiz):
        for nome in dirs + arqs:
            p = os.path.join(pasta, nome)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode):
                alvo = os.readlink(p)
                lexico = os.path.normpath(os.path.join(pasta, alvo))
                if os.path.isabs(alvo) or not F.dentro(raiz, lexico) or \
                        not F.dentro(raiz_real, os.path.realpath(p)):
                    os.unlink(p)
                    resultado.perigosos.append(f"{os.path.relpath(p, raiz)} → {alvo}")
            elif not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                os.unlink(p)
                resultado.perigosos.append(os.path.relpath(p, raiz))


def _apagar(p):
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p)
    else:
        os.unlink(p)


def _mesclar(origem, destino, politica, resultado):
    """Move origem -> destino. Com "substituir" e "pular", pastas que já existem são mescladas e os
    arquivos repetidos seguem a política; com "renomear" o item novo ganha " (2)" no nome. Um link
    que já existe no destino nunca é seguido (vale como arquivo). Devolve o caminho final ou None."""
    if not os.path.lexists(destino):
        shutil.move(origem, destino)
        return destino
    o_pasta = os.path.isdir(origem) and not os.path.islink(origem)
    d_pasta = os.path.isdir(destino) and not os.path.islink(destino)
    if o_pasta and d_pasta and politica != "renomear":
        for nome in os.listdir(origem):
            _mesclar(os.path.join(origem, nome), os.path.join(destino, nome), politica, resultado)
        return destino
    if politica == "substituir":
        _apagar(destino)
        shutil.move(origem, destino)
        return destino
    if politica == "pular":
        resultado.pulados += 1
        return None
    novo = F.nome_livre(destino)
    shutil.move(origem, novo)
    return novo


def _entregar(temp, base, itens, destino, politica, resultado):
    """Leva o que foi extraído em `temp` para `destino`. `base` é a pasta do arquivo de onde os itens
    partem (o caminho dela não entra no destino). itens=None: tudo o que está em temp/base."""
    origem_base = F.caminho_seguro(temp, base) if base else temp
    if not os.path.isdir(origem_base):
        return
    limpar_links(origem_base, resultado)
    if itens is None:
        nomes = sorted(os.listdir(origem_base))
    else:
        nomes = []
        for c in itens:
            rel = F.posix_relativo(c, base) if base else c
            if not rel or rel.startswith(".."):
                continue
            primeiro = rel.split("/")[0]
            if primeiro not in nomes:
                nomes.append(primeiro)
    os.makedirs(destino, exist_ok=True)
    for nome in nomes:
        o = F.caminho_seguro(origem_base, nome)
        if not os.path.lexists(o):
            continue
        d = F.caminho_seguro(destino, nome)
        final = _mesclar(o, d, politica, resultado)
        if final:
            resultado.extraidos += 1
            resultado.caminhos.append(final)


# ------------------------------------------------------------------ o arquivo
class Arquivo:
    def __init__(self, caminho, senha=None, formato=None):
        self.caminho = os.path.abspath(caminho)
        self.formato = formato or F.detectar(self.caminho)
        self.info = F.FORMATOS[self.formato]
        self.motor = self.info["motor"]
        self.senha = senha
        self.cabecalho_cifrado = False   # 7z/rar com os nomes cifrados (pediu senha para listar)
        self.tem_cifrados = False
        self.itens = []
        self.dados_pacote = {}           # deb/rpm: nome, versão, resumo

    # ---------------------------------------------------------- o que dá para fazer
    @property
    def pode_editar(self):
        if not self.info["editar"]:
            return False
        if self.formato == "zip" and os.path.exists(os.path.splitext(self.caminho)[0] + ".z01"):
            return False
        return os.access(self.caminho, os.W_OK) and os.access(os.path.dirname(self.caminho), os.W_OK)

    def comentario(self):
        if self.formato != "zip":
            return ""
        try:
            with zipfile.ZipFile(self.caminho) as z:
                return z.comment.decode("utf-8", "replace")
        except (OSError, zipfile.BadZipFile, NotImplementedError):
            return ""

    # ---------------------------------------------------------- listar
    def listar(self, tarefa=SEM_TAREFA):
        if self.motor == "7z":
            try:
                itens = _listar_7z(self.caminho, self.senha, tarefa)
            except SenhaNecessaria:
                self.cabecalho_cifrado = True      # nomes cifrados: a senha é pedida já para abrir
                raise
        elif self.motor == "tar":
            itens = self._listar_tar(tarefa)
        elif self.motor == "rpm":
            itens = self._listar_rpm(tarefa)
        else:
            itens = self._listar_solto()
        self.tem_cifrados = any(it.cifrado for it in itens)
        self.itens = itens
        return itens

    # tar: (prefixo, início, fim, compressão)
    def _fontes_tar(self):
        if self.formato == "deb":
            fontes = []
            for nome, ini, t in _membros_ar(self.caminho):
                if nome.startswith("control.tar"):
                    fontes.append(("DEBIAN", ini, ini + t, _comp_pelo_nome(nome)))
                elif nome.startswith("data.tar"):
                    fontes.append(("", ini, ini + t, _comp_pelo_nome(nome)))
            if not fontes:
                raise ErroArquivo("Pacote .deb sem conteúdo.")
            return fontes
        return [("", 0, None, self.formato.partition(".")[2])]

    def _abrir_tar(self, fonte, tarefa, texto):
        prefixo, ini, fim, comp = fonte
        f = open(self.caminho, "rb")
        total = (fim - ini) if fim is not None else os.path.getsize(self.caminho)
        cont = _Contador(f, total, tarefa, texto, inicio=ini, fim=fim)
        try:
            dados = _descomprimir(cont, comp)
            tf = tarfile.open(fileobj=dados, mode="r|")
        except (tarfile.TarError, ErroArquivo) + ERROS_DADOS as e:
            f.close()
            raise ErroArquivo(f"Arquivo tar inválido: {e}") from e

        def fechar():
            tf.close()
            try:
                dados.close()
            except Exception:  # noqa: BLE001
                pass
            f.close()
        return prefixo, tf, fechar

    @staticmethod
    def _nome_tar(prefixo, nome):
        cam, perigoso = F.normalizar(nome)
        return (F.juntar(prefixo, cam) if cam else prefixo), perigoso

    def _listar_tar(self, tarefa):
        itens = []
        if self.formato == "deb":
            self._ler_control_deb()
        for fonte in self._fontes_tar():
            prefixo, tf, fechar = self._abrir_tar(fonte, tarefa, "Lendo…")
            try:
                for m in tf:
                    cam, perigoso = self._nome_tar(prefixo, m.name)
                    if not cam:
                        continue
                    link = m.linkname if (m.issym() or m.islnk()) else ""
                    itens.append(F.Item(cam, bruto=m.name, pasta=m.isdir(), tamanho=m.size if m.isreg() else 0,
                                        compactado=-1, mtime=time.strftime("%Y-%m-%d %H:%M:%S",
                                                                           time.localtime(m.mtime)),
                                        link=link, perigoso=perigoso))
                    if len(itens) % 5000 == 0:
                        tarefa.progresso(None, f"Lendo… {len(itens)} itens")
            except Cancelado:
                raise
            except ERROS_DADOS as e:
                raise ErroArquivo(f"Arquivo corrompido ou incompleto: {e}") from e
            finally:
                fechar()
        return itens

    def _ler_control_deb(self):
        try:
            for fonte in self._fontes_tar():
                if fonte[0] != "DEBIAN":
                    continue
                _p, tf, fechar = self._abrir_tar(fonte, Tarefa(), "")
                try:
                    for m in tf:
                        if F.normalizar(m.name)[0] == "control" and m.isreg():
                            texto = tf.extractfile(m).read(65536).decode("utf-8", "replace")
                            for linha in texto.splitlines():
                                k, sep, v = linha.partition(": ")
                                if sep and k in ("Package", "Version", "Architecture", "Description",
                                                 "Maintainer", "Depends"):
                                    self.dados_pacote[k] = v
                            break
                finally:
                    fechar()
        except Exception:  # noqa: BLE001 — só informação extra
            pass

    def _listar_rpm(self, tarefa):
        inicio, comp, tags = _rpm_payload(self.caminho)
        self.dados_pacote = {"Package": tags.get(1000, ""), "Version": "-".join(
            x for x in (tags.get(1001, ""), tags.get(1002, "")) if x), "Description": tags.get(1004, "")}
        itens = []
        total = os.path.getsize(self.caminho)
        with open(self.caminho, "rb") as f:
            dados = _descomprimir(_Contador(f, total - inicio, tarefa, "Lendo…", inicio=inicio, fim=total), comp)
            try:
                for nome, modo, tam, mtime, _ler in _cpio_newc(dados):
                    cam, perigoso = F.normalizar(nome)
                    if not cam:
                        continue
                    itens.append(F.Item(cam, bruto=nome, pasta=stat.S_ISDIR(modo),
                                        tamanho=tam if stat.S_ISREG(modo) else 0,
                                        mtime=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime)),
                                        link="→" if stat.S_ISLNK(modo) else "", perigoso=perigoso))
            except Cancelado:
                raise
            except ERROS_DADOS as e:
                raise ErroArquivo(f"Pacote corrompido: {e}") from e
        return itens

    def _nome_solto(self):
        n = os.path.basename(self.caminho)
        for ext in ("." + self.formato, ".zstd", ".lzma"):
            if n.lower().endswith(ext) and len(n) > len(ext):
                return n[:-len(ext)]
        return n + ".saida"

    def _listar_solto(self):
        tam = -1
        try:
            if self.formato == "gz":
                with open(self.caminho, "rb") as f:
                    f.seek(-4, 2)
                    tam = struct.unpack("<I", f.read(4))[0]
            elif self.formato == "zst" and _zstd is not None:
                with open(self.caminho, "rb") as f:
                    info = _zstd.get_frame_info(f.read(18))
                    if info.decompressed_size is not None:
                        tam = info.decompressed_size
            elif self.formato == "xz" and shutil.which("xz"):
                r = subprocess.run(["xz", "--robot", "--list", "--", self.caminho], capture_output=True,
                                   text=True, stdin=subprocess.DEVNULL, timeout=20)
                for linha in r.stdout.splitlines():
                    if linha.startswith("totals"):
                        tam = int(linha.split("\t")[4])
        except Exception:  # noqa: BLE001
            tam = -1
        st = os.stat(self.caminho)
        nome = self._nome_solto()
        return [F.Item(nome, bruto=nome, tamanho=tam, compactado=st.st_size,
                       mtime=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)))]

    # ---------------------------------------------------------- extrair
    def extrair(self, destino, itens=None, base="", politica="renomear", tarefa=SEM_TAREFA):
        """Extrai `itens` (caminhos normalizados; None = tudo) para `destino`. Os caminhos ficam
        relativos a `base` (pasta do arquivo que está aberta na janela)."""
        destino = os.path.abspath(destino)
        resultado = Resultado()
        resultado.destino = destino
        temp = _pasta_temporaria(destino)
        try:
            tarefa.progresso(0, "Extraindo…", forcar=True)
            if self.motor == "7z":
                self._extrair_7z(temp, itens, tarefa, resultado)
            elif self.motor == "tar":
                self._extrair_tar(temp, itens, tarefa, resultado)
            elif self.motor == "rpm":
                self._extrair_rpm(temp, itens, tarefa, resultado)
            else:
                self._extrair_solto(temp, tarefa)
            tarefa.checar()
            _entregar(temp, base, itens, destino, politica, resultado)
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        return resultado

    def _brutos(self, itens):
        """Nomes como o 7z os conhece, para a lista -i@."""
        por_cam = {}
        for it in self.itens:
            por_cam.setdefault(it.caminho, it)
        nomes = []
        for c in itens:
            it = por_cam.get(c)
            nomes.append(it.bruto if it is not None and it.bruto else c)
        return nomes

    def _extrair_7z(self, temp, itens, tarefa, resultado):
        if self.formato == "rar" and os.environ.get("GURIM_ARCHIVE_SEM_RAR_7Z") == "1":
            self._extrair_rar_alternativo(temp, tarefa)
            return
        args = ["x", "-y", "-bsp1", "-bso0", "-bse1", "-scsUTF-8", "-sccUTF-8", "-spd"] + \
            _senha_args(self.senha) + [f"-o{temp}"]
        lista = None
        if itens is not None:
            lista = _lista_arquivo(self._brutos(itens))
            args.append(f"-i@{lista}")
        args += ["--", self.caminho]
        try:
            cod, linhas = _rodar_7z(args, tarefa)
        finally:
            if lista:
                os.unlink(lista)
        for l in linhas:
            if "Dangerous link path was ignored" in l or "Dangerous symbolic link path" in l:
                # o 7z recusa todo link com "..", até os que ficam dentro (ex.: docs/atalho -> ../leia-me.txt),
                # e deixa um arquivo vazio no lugar: o link é refeito aqui se ficar dentro do destino
                partes = l.split(" : ")
                if len(partes) >= 3:
                    self._refazer_link(temp, partes[1], " : ".join(partes[2:]), resultado)
                else:
                    resultado.perigosos.append(l.split(":", 1)[-1].strip())
        linhas = [l for l in linhas if "Dangerous link path" not in l and "Dangerous symbolic link" not in l]
        # item que passaria por um link ou por cima de um arquivo (zip slip barrado): aviso, não erro
        for l in list(linhas):
            if "Cannot open output file" in l and ("errno=20" in l or "errno=21" in l or "errno=40" in l):
                linhas.remove(l)
                alvo = l.rsplit(" : ", 1)[-1]
                resultado.perigosos.append(os.path.relpath(alvo, temp) if alvo.startswith(temp) else alvo)
        try:
            _erro_7z(cod if any(l.startswith("ERROR") for l in linhas) else 0, linhas, self.senha)
        except MetodoNaoSuportado:
            if self.formato != "rar":
                raise
            shutil.rmtree(temp, ignore_errors=True)
            os.makedirs(temp, exist_ok=True)
            self._extrair_rar_alternativo(temp, tarefa)

    @staticmethod
    def _refazer_link(temp, relativo, alvo, resultado):
        try:
            lugar = F.caminho_seguro(temp, relativo)
        except ValueError:
            resultado.perigosos.append(f"{relativo} → {alvo}")
            return
        final = os.path.normpath(os.path.join(os.path.dirname(lugar), alvo))
        pasta_real = os.path.realpath(os.path.dirname(lugar))
        if os.path.isabs(alvo) or not F.dentro(temp, final) or not F.dentro(os.path.realpath(temp), pasta_real):
            if os.path.isfile(lugar) and not os.path.islink(lugar) and os.path.getsize(lugar) == 0:
                os.unlink(lugar)
            resultado.perigosos.append(f"{relativo} → {alvo}")
            return
        if os.path.lexists(lugar):
            if os.path.isdir(lugar) and not os.path.islink(lugar):
                resultado.perigosos.append(f"{relativo} → {alvo}")
                return
            os.unlink(lugar)
        os.symlink(alvo, lugar)

    def _extrair_rar_alternativo(self, temp, tarefa):
        """Sem o codec RAR do 7z (pacote 7zip-rar): unrar, bsdtar ou unrar-free (só RAR4). Extrai tudo
        e a entrega leva só o que foi pedido."""
        tarefa.progresso(None, "Extraindo (RAR)…", forcar=True)
        if shutil.which("unrar") and os.environ.get("GURIM_ARCHIVE_SEM_UNRAR") != "1":
            cmd = ["unrar", "x", "-o+", "-y", "-idq", f"-p{self.senha}" if self.senha else "-p-", "--",
                   self.caminho, temp + os.sep]
        elif shutil.which("bsdtar"):
            cmd = ["bsdtar", "-x", "-f", self.caminho, "-C", temp]
        elif shutil.which("unrar-free"):
            cmd = ["unrar-free", "-x", "-f", self.caminho, temp + os.sep]
        else:
            raise ErroArquivo("Para extrair RAR instale o pacote 7zip-rar (ou unrar).")
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                             env=_ambiente())
        tarefa._proc = p
        try:
            _o, err = p.communicate()
        finally:
            tarefa._proc = None
        tarefa.checar()
        if p.returncode != 0:
            texto = err.decode("utf-8", "replace").strip()
            if "password" in texto.lower() or p.returncode == 11:
                raise SenhaErrada("Senha incorreta.") if self.senha else SenhaNecessaria("Precisa de senha.")
            raise ErroArquivo(texto.splitlines()[-1] if texto else f"{cmd[0]} falhou ({p.returncode}).")

    @staticmethod
    def _escolhido(cam, itens):
        if itens is None:
            return True
        for c in itens:
            if cam == c or cam.startswith(c + "/"):
                return True
        return False

    def _extrair_tar(self, temp, itens, tarefa, resultado):
        conjunto = None if itens is None else list(itens)

        def filtro(m, caminho):
            try:
                return tarfile.data_filter(m, caminho)
            except tarfile.FilterError as e:
                resultado.perigosos.append(f"{m.name} ({e.__class__.__name__})")
                return None
        for fonte in self._fontes_tar():
            prefixo, tf, fechar = self._abrir_tar(fonte, tarefa, "Extraindo…")
            try:
                for m in tf:
                    cam, perigoso = self._nome_tar(prefixo, m.name)
                    if not cam or not self._escolhido(cam, conjunto):
                        continue
                    if perigoso:
                        resultado.perigosos.append(m.name)
                        continue
                    m2 = m.replace(name=cam, deep=False)
                    if m.islnk():
                        alvo, ruim = self._nome_tar(prefixo, m.linkname)
                        if ruim:
                            resultado.perigosos.append(f"{m.name} → {m.linkname}")
                            continue
                        m2.linkname = alvo
                    try:
                        tf.extract(m2, temp, set_attrs=True, filter=filtro)
                    except (tarfile.FilterError, tarfile.ExtractError) as e:
                        resultado.perigosos.append(f"{m.name} ({e})")
                    except tarfile.StreamError as e:     # link físico para item que não foi extraído
                        resultado.avisos.append(f"{m.name}: {e}")
                    except (FileNotFoundError, KeyError) as e:
                        resultado.avisos.append(f"{m.name}: {e}")
            except Cancelado:
                raise
            except ERROS_DADOS as e:
                raise ErroArquivo(f"Arquivo corrompido ou incompleto: {e}") from e
            finally:
                fechar()

    def _extrair_rpm(self, temp, itens, tarefa, resultado):
        inicio, comp, _t = _rpm_payload(self.caminho)
        total = os.path.getsize(self.caminho)
        with open(self.caminho, "rb") as f:
            dados = _descomprimir(_Contador(f, total - inicio, tarefa, "Extraindo…", inicio=inicio, fim=total),
                                  comp)
            for nome, modo, _tam, mtime, ler in _cpio_newc(dados):
                cam, perigoso = F.normalizar(nome)
                if not cam or not self._escolhido(cam, itens):
                    continue
                if perigoso:
                    resultado.perigosos.append(nome)
                    continue
                destino = F.caminho_seguro(temp, cam)
                pasta = os.path.dirname(destino)
                os.makedirs(pasta, exist_ok=True)
                if not F.dentro(os.path.realpath(temp), os.path.realpath(pasta)):
                    resultado.perigosos.append(nome)       # passaria por um link
                    continue
                if stat.S_ISDIR(modo):
                    os.makedirs(destino, exist_ok=True)
                    continue
                if os.path.lexists(destino):
                    _apagar(destino)
                if stat.S_ISLNK(modo):
                    os.symlink(ler().decode("utf-8", "surrogateescape"), destino)
                    continue
                if not stat.S_ISREG(modo):
                    resultado.perigosos.append(nome)
                    continue
                with open(destino, "wb") as s:
                    while True:
                        d = ler(BLOCO)
                        if not d:
                            break
                        s.write(d)
                os.chmod(destino, (stat.S_IMODE(modo) & 0o755) | 0o600)
                try:
                    os.utime(destino, (mtime, mtime))
                except OSError:
                    pass

    def _extrair_solto(self, temp, tarefa):
        destino = F.caminho_seguro(temp, self._nome_solto())
        with open(self.caminho, "rb") as f:
            dados = _descomprimir(_Contador(f, os.path.getsize(self.caminho), tarefa, "Extraindo…"), self.formato)
            try:
                with open(destino, "wb") as s:
                    while True:
                        d = dados.read(BLOCO)
                        if not d:
                            break
                        s.write(d)
            except Cancelado:
                raise
            except ERROS_DADOS as e:
                raise ErroArquivo(f"Arquivo corrompido ou incompleto: {e}") from e
            finally:
                try:
                    dados.close()
                except Exception:  # noqa: BLE001
                    pass

    # ---------------------------------------------------------- testar
    def testar(self, tarefa=SEM_TAREFA):
        """Confere a integridade. Devolve a lista de problemas ([] = tudo certo)."""
        tarefa.progresso(0, "Testando…", forcar=True)
        if self.motor == "7z":
            cod, linhas = _rodar_7z(["t", "-bsp1", "-bso0", "-bse1", "-sccUTF-8"] + _senha_args(self.senha) +
                                    ["--", self.caminho], tarefa)
            texto = "\n".join(linhas)
            if "Wrong password" in texto or "Cannot open encrypted archive" in texto:
                raise SenhaErrada("Senha incorreta.") if self.senha else SenhaNecessaria("Precisa de senha.")
            if "Unsupported Method" in texto:
                raise MetodoNaoSuportado("Método não suportado pelo 7z instalado (RAR: pacote 7zip-rar).")
            problemas = [l.replace("ERROR: ", "") for l in linhas if l.startswith(("ERROR", "WARNING"))
                         or "CRC Failed" in l or "Data Error" in l or "Unexpected end" in l]
            if cod != 0 and not problemas:
                problemas = [linhas[-1] if linhas else f"código {cod}"]
            return problemas
        try:
            if self.motor == "tar":
                for fonte in self._fontes_tar():
                    _p, tf, fechar = self._abrir_tar(fonte, tarefa, "Testando…")
                    try:
                        for m in tf:
                            if m.isreg():
                                f = tf.extractfile(m)
                                while f.read(BLOCO):
                                    pass
                    finally:
                        fechar()
            elif self.motor == "rpm":
                inicio, comp, _t = _rpm_payload(self.caminho)
                total = os.path.getsize(self.caminho)
                with open(self.caminho, "rb") as f:
                    dados = _descomprimir(_Contador(f, total - inicio, tarefa, "Testando…", inicio=inicio,
                                                    fim=total), comp)
                    for _n, _m, _t2, _mt, ler in _cpio_newc(dados):
                        while ler(BLOCO):
                            pass
            else:
                with open(self.caminho, "rb") as f:
                    dados = _descomprimir(_Contador(f, os.path.getsize(self.caminho), tarefa, "Testando…"),
                                          self.formato)
                    while dados.read(BLOCO):
                        pass
                    dados.close()
        except Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 — qualquer erro de dados é "corrompido"
            return [f"Dados corrompidos: {e}"]
        return []

    # ---------------------------------------------------------- editar
    def _checar_edicao(self):
        if not self.pode_editar:
            raise ErroArquivo(f"Não dá para alterar arquivos {self.info['nome']} (ou falta permissão de escrita).")

    def _args_edicao(self):
        a = ["-bsp1", "-bso0", "-bse1", "-scsUTF-8", "-sccUTF-8", "-spd"]
        if self.senha:
            a += _senha_args(self.senha)
            if self.formato == "zip":
                a.append("-mem=AES256")
            if self.formato == "7z" and self.cabecalho_cifrado:
                a.append("-mhe=on")
        return a

    def adicionar(self, arquivos, pasta="", tarefa=SEM_TAREFA):
        """Adiciona arquivos/pastas do disco dentro de `pasta` do arquivo (substitui os de mesmo nome)."""
        self._checar_edicao()
        arquivos = [os.path.abspath(a) for a in arquivos]
        for a in arquivos:
            if not os.path.lexists(a):
                raise ErroArquivo(f"Não encontrado: {a}")
            if a == self.caminho:
                raise ErroArquivo("Não dá para adicionar o arquivo dentro dele mesmo.")
        tarefa.progresso(0, "Adicionando…", forcar=True)
        if self.motor == "tar":
            self._reescrever_tar(tarefa, novos=arquivos, pasta=pasta)
            return
        montagem = None
        try:
            if pasta:
                # monta pasta/ com links físicos (ou cópias) ao lado do arquivo e adiciona de lá
                montagem = tempfile.mkdtemp(prefix=".gurim-archive-add-", dir=os.path.dirname(self.caminho))
                alvo = F.caminho_seguro(montagem, pasta)
                os.makedirs(alvo, exist_ok=True)
                for a in arquivos:
                    _ligar_ou_copiar(a, os.path.join(alvo, os.path.basename(a)), tarefa)
                topo = F.normalizar(pasta)[0].split("/")[0]
                cod, linhas = _rodar_7z(["a", "-snl"] + self._args_edicao() + ["--", self.caminho, topo],
                                        tarefa, cwd=montagem)
            else:
                cod, linhas = _rodar_7z(["a", "-snl"] + self._args_edicao() + ["--", self.caminho] + arquivos,
                                        tarefa)
            _erro_7z(cod, linhas, self.senha)
        finally:
            if montagem:
                shutil.rmtree(montagem, ignore_errors=True)

    def excluir(self, caminhos, tarefa=SEM_TAREFA):
        self._checar_edicao()
        tarefa.progresso(None, "Excluindo…", forcar=True)
        if self.motor == "tar":
            alvo = list(caminhos)
            self._reescrever_tar(tarefa, transformar=lambda cam: None if self._escolhido(cam, alvo) else cam)
            return
        lista = _lista_arquivo(self._brutos(caminhos))
        try:
            cod, linhas = _rodar_7z(["d"] + self._args_edicao() + [f"-i@{lista}", "--", self.caminho], tarefa)
        finally:
            os.unlink(lista)
        _erro_7z(cod, linhas, self.senha)

    def renomear(self, velho, novo, tarefa=SEM_TAREFA):
        """Renomeia/move um item (e o que tem dentro, se for pasta). `novo` é o caminho completo."""
        self._checar_edicao()
        novo_n, perigoso = F.normalizar(novo)
        if not novo_n or perigoso:
            raise ErroArquivo("Nome inválido.")
        tarefa.progresso(None, "Renomeando…", forcar=True)
        if self.motor == "tar":
            def transformar(cam):
                if cam == velho:
                    return novo_n
                if cam.startswith(velho + "/"):
                    return novo_n + cam[len(velho):]
                return cam
            self._reescrever_tar(tarefa, transformar=transformar)
            return
        bruto = self._brutos([velho])[0]
        cod, linhas = _rodar_7z(["rn"] + self._args_edicao() + ["--", self.caminho, bruto, novo_n], tarefa)
        _erro_7z(cod, linhas, self.senha)

    def _reescrever_tar(self, tarefa, transformar=None, novos=(), pasta=""):
        """Regrava o tar (comprimido ou não) num temporário ao lado e troca no fim."""
        comp = self.formato.partition(".")[2]
        fd, tmp = tempfile.mkstemp(prefix=".gurim-archive-", suffix=".tmp", dir=os.path.dirname(self.caminho))
        os.close(fd)
        ok = False
        try:
            saida = _abrir_tar_escrita(tmp, comp, None)
            try:
                pref = F.normalizar(pasta)[0]
                nomes_novos = {F.juntar(pref, os.path.basename(a)) for a in novos}
                for fonte in self._fontes_tar():
                    prefixo, tf, fechar = self._abrir_tar(fonte, tarefa, "Regravando…")
                    try:
                        for m in tf:
                            cam = self._nome_tar(prefixo, m.name)[0]
                            if any(cam == n or cam.startswith(n + "/") for n in nomes_novos):
                                continue            # será substituído
                            novo = transformar(cam) if transformar and cam else cam
                            if novo is None:
                                continue
                            if novo != cam:
                                m = m.replace(name=novo, deep=False)
                            if m.isreg():
                                saida.addfile(m, tf.extractfile(m))
                            else:
                                saida.addfile(m)
                    finally:
                        fechar()
                for a in novos:
                    _adicionar_ao_tar(saida, a, F.juntar(pref, os.path.basename(a)), tarefa)
            finally:
                saida.close()
            os.chmod(tmp, stat.S_IMODE(os.stat(self.caminho).st_mode))
            os.replace(tmp, self.caminho)
            ok = True
        except Cancelado:
            raise
        except ERROS_DADOS as e:
            raise ErroArquivo(f"Não deu para regravar: {e}") from e
        finally:
            if not ok and os.path.exists(tmp):
                os.unlink(tmp)


# ------------------------------------------------------------------ criar
NIVEIS = [(0, "Sem compressão (só guardar)"), (1, "Mais rápida"), (3, "Rápida"), (5, "Normal"),
          (7, "Máxima"), (9, "Ultra")]
_ZST_NIVEL = {0: 1, 1: 1, 2: 2, 3: 3, 4: 5, 5: 7, 6: 9, 7: 12, 8: 16, 9: 19}


def _abrir_tar_escrita(caminho, comp, nivel):
    if comp == "":
        return tarfile.open(caminho, "w", format=tarfile.PAX_FORMAT)
    if comp == "gz":
        return tarfile.open(caminho, "w:gz", compresslevel=6 if nivel is None else max(nivel, 1),
                            format=tarfile.PAX_FORMAT)
    if comp == "bz2":
        return tarfile.open(caminho, "w:bz2", compresslevel=9 if nivel is None else max(nivel, 1),
                            format=tarfile.PAX_FORMAT)
    if comp == "xz":
        return tarfile.open(caminho, "w:xz", preset=6 if nivel is None else nivel, format=tarfile.PAX_FORMAT)
    if comp == "zst":
        return tarfile.open(caminho, "w:zst", level=_ZST_NIVEL.get(5 if nivel is None else nivel, 3),
                            format=tarfile.PAX_FORMAT)
    raise ErroArquivo(f"Não dá para gravar tar.{comp}.")


class _LeitorContado:
    def __init__(self, f, tarefa, conta):
        self.f, self.tarefa, self.conta = f, tarefa, conta

    def read(self, n=-1):
        self.tarefa.checar()
        d = self.f.read(n)
        self.conta(len(d))
        return d


def _adicionar_ao_tar(tf, origem, nome, tarefa, conta=None):
    """Como tf.add(), mas com progresso e cancelamento dentro de arquivos grandes."""
    conta = conta or (lambda n: None)
    pilha = [(origem, nome)]
    while pilha:
        o, n = pilha.pop()
        tarefa.checar()
        try:
            ti = tf.gettarinfo(o, arcname=n)
        except OSError as e:
            raise ErroArquivo(f"Não deu para ler {o}: {e}") from e
        if ti is None:          # socket etc.
            continue
        if ti.isreg():
            with open(o, "rb") as f:
                tf.addfile(ti, _LeitorContado(f, tarefa, conta))
        else:
            tf.addfile(ti)
        if ti.isdir():
            for filho in sorted(os.listdir(o), reverse=True):
                pilha.append((os.path.join(o, filho), f"{n}/{filho}"))


def _tamanho_total(arquivos):
    total = 0
    for a in arquivos:
        if os.path.isdir(a) and not os.path.islink(a):
            for pasta, _d, arqs in os.walk(a):
                for x in arqs:
                    try:
                        total += os.lstat(os.path.join(pasta, x)).st_size
                    except OSError:
                        pass
        else:
            try:
                total += os.lstat(a).st_size
            except OSError:
                pass
    return total


def _ligar_ou_copiar(origem, destino, tarefa):
    """Árvore com links físicos (rápido, sem ocupar espaço) e cópia quando não dá."""
    if os.path.islink(origem):
        os.symlink(os.readlink(origem), destino)
    elif os.path.isdir(origem):
        os.makedirs(destino, exist_ok=True)
        for n in os.listdir(origem):
            tarefa.checar()
            _ligar_ou_copiar(os.path.join(origem, n), os.path.join(destino, n), tarefa)
        shutil.copystat(origem, destino)
    else:
        try:
            os.link(origem, destino)
        except OSError:
            shutil.copy2(origem, destino)


def tamanho_volume(texto):
    """"100m", "700 MB", "4g", "1.5G" -> bytes (0 = sem divisão). Sem unidade = MB."""
    t = (texto or "").strip().lower().replace(",", ".").replace(" ", "")
    if not t or t in ("0", "nao", "não"):
        return 0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kmg]?)b?", t)
    if not m:
        raise ErroArquivo("Tamanho de volume inválido (ex.: 100 MB, 4 GB).")
    mult = {"": 1 << 20, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}[m.group(2)]
    return int(float(m.group(1)) * mult)


def _volumes_de(saida):
    pasta, nome = os.path.split(saida)
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return []
    return sorted(os.path.join(pasta, n) for n in nomes
                  if n.startswith(nome + ".") and n[len(nome) + 1:].isdigit())


def _apagar_saida(saida):
    for c in [saida] + _volumes_de(saida):
        try:
            os.unlink(c)
        except OSError:
            pass


def criar(arquivos, saida, formato, nivel=5, senha=None, cifrar_nomes=False, volume=0, comentario="",
          tarefa=SEM_TAREFA):
    """Cria um arquivo novo. `volume` em bytes (0 = um arquivo só; zip e 7z). Devolve a lista de
    arquivos criados (vários com volumes). Cancelado ou com erro, não sobra arquivo pela metade."""
    if formato not in F.CRIAR:
        raise ErroArquivo(f"Não dá para criar {formato}.")
    arquivos = [os.path.abspath(a) for a in arquivos]
    saida = os.path.abspath(saida)
    if not arquivos:
        raise ErroArquivo("Nada para compactar.")
    for a in arquivos:
        if not os.path.lexists(a):
            raise ErroArquivo(f"Não encontrado: {a}")
        if a == saida:
            raise ErroArquivo("O arquivo de saída não pode estar entre os que serão compactados.")
    if os.path.lexists(saida) or _volumes_de(saida):
        raise ErroArquivo(f"Já existe: {saida}")
    if senha and not F.FORMATOS[formato]["senha"]:
        raise ErroArquivo(f"{F.FORMATOS[formato]['nome']} não tem senha; use ZIP ou 7Z.")
    os.makedirs(os.path.dirname(saida), exist_ok=True)
    tarefa.progresso(0, "Compactando…", forcar=True)
    if formato in ("zip", "7z"):
        args = ["a", f"-t{formato}", f"-mx={int(nivel)}", "-snl", "-bsp1", "-bso0", "-bse1", "-scsUTF-8",
                "-sccUTF-8", "-spd"]
        if senha:
            args += _senha_args(senha)
            if formato == "zip":
                args.append("-mem=AES256")
            elif cifrar_nomes:
                args.append("-mhe=on")
        if volume:
            args.append(f"-v{int(volume)}b")
        args += ["--", saida] + arquivos
        try:
            cod, linhas = _rodar_7z(args, tarefa)
            _erro_7z(cod, linhas)
            criados = _volumes_de(saida) if volume else [saida]
            if comentario and formato == "zip" and not volume:
                with zipfile.ZipFile(saida, "a") as z:
                    z.comment = comentario.encode("utf-8")[:65535]
        except BaseException:
            _apagar_saida(saida)
            raise
        return criados
    comp = formato.partition(".")[2]
    total = max(_tamanho_total(arquivos), 1)
    feito = [0]

    def conta(n):
        feito[0] += n
        tarefa.progresso(min(feito[0] / total, 1.0))
    tmp = saida + ".parcial"
    try:
        tf = _abrir_tar_escrita(tmp, comp, int(nivel))
        try:
            for a in arquivos:
                _adicionar_ao_tar(tf, a, os.path.basename(a.rstrip("/")) or "raiz", tarefa, conta)
        finally:
            tf.close()
        os.replace(tmp, saida)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return [saida]


# ------------------------------------------------------------------ atalho para os menus do Dolphin
def extrair_aqui(caminho, senha=None, tarefa=SEM_TAREFA, pasta=None):
    """Como o "Extrair aqui" do Dolphin: se tudo estiver numa pasta só (ou for um item só), vai para
    a pasta do arquivo; senão, uma pasta com o nome do arquivo é criada. Nunca escreve por cima:
    nomes repetidos ganham " (2)". Devolve o Resultado."""
    arq = Arquivo(caminho, senha=senha)
    arq.listar(tarefa)
    arv = F.Arvore(arq.itens)
    pasta = pasta or os.path.dirname(arq.caminho)
    if arv.raiz_unica() or len(arv.por_pasta[""]) == 1:
        return arq.extrair(pasta, None, "", "renomear", tarefa)
    destino = F.nome_livre(os.path.join(pasta, F.nome_sem_extensao(arq.caminho)))
    return arq.extrair(destino, None, "", "renomear", tarefa)
