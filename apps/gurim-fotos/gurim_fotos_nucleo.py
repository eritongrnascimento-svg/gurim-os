"""Gurim Fotos — núcleo sem janela: lista da pasta, carga com a orientação certa, miniaturas (usa o cache
padrão ~/.cache/thumbnails), dados da foto (exiftool), girar sem perder qualidade, lixeira com desfazer."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

EXTENSOES = {".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg", ".svgz",
             ".heic", ".heif", ".avif", ".jxl", ".ico", ".tga", ".qoi", ".jp2", ".pnm", ".ppm", ".pgm", ".pbm",
             ".dds", ".exr", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".orf", ".rw2", ".raf"}
ANIMAVEIS = {".gif", ".webp"}
COM_TAG_DE_ORIENTACAO = {".jpg", ".jpeg", ".jpe", ".jfif", ".tif", ".tiff", ".heic", ".heif", ".avif", ".webp", ".jxl"}
LIMITE_PIXELS = 120_000_000   # acima disso carrega reduzida (memória): 120 MP já é foto de satélite


def chave_natural(nome):
    """foto2 antes de foto10; sem diferença entre maiúsculas e acentos."""
    import unicodedata
    n = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", n)]


def eh_imagem(caminho):
    return os.path.splitext(caminho)[1].lower() in EXTENSOES


def listar_pasta(pasta, ordem="nome", ocultos=False):
    """Fotos da pasta. scandir dá o tipo sem stat: com milhares de fotos, só a ordem por data consulta o disco."""
    itens = []
    por_data = ordem in ("data", "data-desc")
    try:
        with os.scandir(pasta) as it:
            for e in it:
                n = e.name
                if (not ocultos and n.startswith(".")) or not eh_imagem(n):
                    continue
                try:
                    if not e.is_file():
                        continue
                    mt = e.stat().st_mtime if por_data else 0
                except OSError:
                    continue
                itens.append((os.path.join(pasta, n), n, mt))
    except OSError:
        return []
    if ordem == "data":
        itens.sort(key=lambda t: (t[2], chave_natural(t[1])))
    elif ordem == "data-desc":
        itens.sort(key=lambda t: (-t[2], chave_natural(t[1])))
    else:
        itens.sort(key=lambda t: chave_natural(t[1]))
    return [t[0] for t in itens]


def _mtime(c):
    try:
        return os.path.getmtime(c)
    except OSError:
        return 0


def tamanho_legivel(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1000 or u == "GB":
            return (f"{n:.0f} {u}" if u in ("B", "KB") or n >= 100 else f"{n:.1f} {u}").replace(".", ",")
        n /= 1000
    return ""


# ====================================================================== carga
class Imagem:
    """Imagem carregada: pixbuf já na orientação certa (ou animação), tamanho original e erro."""

    def __init__(self, caminho):
        self.caminho = caminho
        self.pixbuf = None
        self.animacao = None
        self.largura = self.altura = 0     # tamanho real do arquivo (antes de reduzir, se reduziu)
        self.reduzida = False
        self.erro = None

    def carregar(self):
        ext = os.path.splitext(self.caminho)[1].lower()
        try:
            info = GdkPixbuf.Pixbuf.get_file_info(self.caminho)
            fmt, w, h = info if isinstance(info, tuple) else (info, 0, 0)
            if fmt is None:
                raise GLib.Error("formato não reconhecido")
            self.largura, self.altura = w, h
            if ext in ANIMAVEIS:
                anim = GdkPixbuf.PixbufAnimation.new_from_file(self.caminho)
                if not anim.is_static_image():
                    self.animacao = anim
                    self.pixbuf = anim.get_static_image()
                    self.largura, self.altura = anim.get_width(), anim.get_height()
                    return self
            if w and h and w * h > LIMITE_PIXELS:
                f = (LIMITE_PIXELS / (w * h)) ** 0.5
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(self.caminho, int(w * f), int(h * f), True)
                self.reduzida = True
            else:
                pb = GdkPixbuf.Pixbuf.new_from_file(self.caminho)
            pb = pb.apply_embedded_orientation() or pb
            self.pixbuf = pb
            # largura/altura na orientação de exibição
            if not self.reduzida:
                self.largura, self.altura = pb.get_width(), pb.get_height()
            elif (pb.get_width() > pb.get_height()) != (w > h):
                self.largura, self.altura = h, w
        except GLib.Error as e:
            self.erro = _erro_amigavel(e.message, ext)
        return self


def _erro_amigavel(msg, ext):
    if ext in (".heic", ".heif") and "loader" in (msg or "").lower():
        return "Falta o leitor de HEIC (pacote heif-gdk-pixbuf)."
    if "Couldn't recognize" in (msg or "") or "não reconhecido" in (msg or ""):
        return "Este arquivo não parece ser uma imagem, ou está corrompido."
    return msg or "Não deu para abrir a imagem."


class Carregador:
    """Carrega em segundo plano, com cache pequeno (atual + vizinhas). pronto(imagem) no laço principal."""

    def __init__(self, maximo=5):
        self.cache = {}         # caminho → (mtime, Imagem)
        self.ordem = []
        self.maximo = maximo
        self.trava = threading.Lock()
        self.pendentes = set()

    def pegar(self, caminho):
        with self.trava:
            v = self.cache.get(caminho)
        if v and v[0] == _mtime(caminho):
            return v[1]
        return None

    def pedir(self, caminho, pronto=None):
        img = self.pegar(caminho)
        if img:
            if pronto:
                GLib.idle_add(lambda: (pronto(img), False)[1])
            return
        with self.trava:
            if caminho in self.pendentes and not pronto:
                return
            self.pendentes.add(caminho)

        def tarefa():
            im = Imagem(caminho).carregar()
            with self.trava:
                self.pendentes.discard(caminho)
                self.cache[caminho] = (_mtime(caminho), im)
                if caminho in self.ordem:
                    self.ordem.remove(caminho)
                self.ordem.append(caminho)
                while len(self.ordem) > self.maximo:
                    self.cache.pop(self.ordem.pop(0), None)
            if pronto:
                GLib.idle_add(lambda: (pronto(im), False)[1])
        threading.Thread(target=tarefa, daemon=True).start()

    def esquecer(self, caminho):
        with self.trava:
            self.cache.pop(caminho, None)
            if caminho in self.ordem:
                self.ordem.remove(caminho)


# ====================================================================== miniaturas
def _pasta_miniaturas(tamanho):
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "thumbnails", "normal" if tamanho <= 128 else "large")


def miniatura(caminho, tamanho=96):
    """Pixbuf pequeno. Usa a miniatura padrão do freedesktop (a mesma do Dolphin) se estiver em dia;
    senão gera e grava no cache padrão (só para arquivos fora de ~/.cache)."""
    uri = Gio.File.new_for_path(caminho).get_uri()
    md5 = hashlib.md5(uri.encode()).hexdigest()
    pasta = _pasta_miniaturas(tamanho)
    arq = os.path.join(pasta, md5 + ".png")
    mt = int(_mtime(caminho))
    base = os.path.dirname(pasta)
    # a do nosso tamanho e, se não houver, as maiores que o Dolphin já tenha feito (mesmo nome: md5 da URI)
    for sub in dict.fromkeys((os.path.basename(pasta), "normal", "large", "x-large", "xx-large")):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(os.path.join(base, sub, md5 + ".png"))
        except GLib.Error:
            continue
        if pb.get_option("tEXt::Thumb::MTime") == str(mt) and max(pb.get_width(), pb.get_height()) >= min(tamanho, 128):
            return _caber(pb, tamanho)
    try:
        lado = 128 if tamanho <= 128 else 256
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(caminho, lado, lado, True)
        pb = pb.apply_embedded_orientation() or pb
    except GLib.Error:
        return None
    try:
        os.makedirs(pasta, mode=0o700, exist_ok=True)
        tmp = arq + f".{os.getpid()}.tmp"
        pb.savev(tmp, "png", ["tEXt::Thumb::URI", "tEXt::Thumb::MTime", "tEXt::Software"],
                 [uri, str(mt), "Gurim Fotos"])
        os.chmod(tmp, 0o600)
        os.replace(tmp, arq)
    except (GLib.Error, OSError):
        pass
    return _caber(pb, tamanho)


def _caber(pb, tamanho):
    w, h = pb.get_width(), pb.get_height()
    f = tamanho / max(w, h)
    if f >= 1:
        return pb
    return pb.scale_simple(max(1, int(w * f)), max(1, int(h * f)), GdkPixbuf.InterpType.BILINEAR)


# ====================================================================== dados da foto
def dados(caminho):
    """[(seção, rótulo, valor)] legíveis. Com exiftool (vem no Gurim): câmera, exposição, data, GPS."""
    linhas = []
    try:
        st = os.stat(caminho)
        linhas.append(("Arquivo", "Tamanho", tamanho_legivel(st.st_size)))
    except OSError:
        return linhas, None
    gps = None
    if shutil.which("exiftool"):
        try:
            r = subprocess.run(["exiftool", "-j", "-n", "-fast", "--", caminho], capture_output=True, text=True,
                               timeout=8)
            info = (json.loads(r.stdout) or [{}])[0] if r.stdout.strip() else {}
        except (OSError, ValueError, subprocess.TimeoutExpired):
            info = {}
        g = info.get
        w, h = g("ImageWidth"), g("ImageHeight")
        if w and h:
            if g("Orientation") in (5, 6, 7, 8):
                w, h = h, w
            mp = w * h / 1e6
            linhas.append(("Arquivo", "Dimensões", f"{w} × {h}" + (f"  ({mp:.1f} MP)".replace(".", ",") if mp >= 1 else "")))
        if g("FileType"):
            linhas.append(("Arquivo", "Formato", str(g("FileType"))))
        data = g("DateTimeOriginal") or g("CreateDate")
        if data and isinstance(data, str) and not data.startswith("0000"):
            linhas.append(("Foto", "Tirada em", _data_legivel(data)))
        cam = " ".join(x for x in (str(g("Make") or "").strip(), str(g("Model") or "").strip()) if x)
        if cam:
            fab = str(g("Make") or "").strip()
            modelo = str(g("Model") or "").strip()
            linhas.append(("Foto", "Câmera", modelo if fab and modelo.lower().startswith(fab.lower().split()[0]) else cam))
        if g("LensModel"):
            linhas.append(("Foto", "Lente", str(g("LensModel"))))
        exp = []
        if g("FNumber"):
            exp.append(f"f/{g('FNumber'):g}".replace(".", ","))
        if g("ExposureTime"):
            t = g("ExposureTime")
            exp.append(f"1/{round(1 / t)} s" if 0 < t < 1 else f"{t:g} s".replace(".", ","))
        if g("ISO"):
            exp.append(f"ISO {g('ISO')}")
        if g("FocalLength"):
            exp.append(f"{g('FocalLength'):g} mm".replace(".", ","))
        if exp:
            linhas.append(("Foto", "Exposição", " · ".join(exp)))
        if g("Flash") is not None and isinstance(g("Flash"), int):
            linhas.append(("Foto", "Flash", "disparou" if g("Flash") & 1 else "não disparou"))
        if g("Software"):
            linhas.append(("Foto", "Programa", str(g("Software"))))
        lat, lon = g("GPSLatitude"), g("GPSLongitude")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and (lat or lon):
            gps = (lat, lon)
            linhas.append(("Local", "Coordenadas", f"{lat:.5f}, {lon:.5f}"))
    else:
        try:
            info = GdkPixbuf.Pixbuf.get_file_info(caminho)
            if info and info[1]:
                linhas.append(("Arquivo", "Dimensões", f"{info[1]} × {info[2]}"))
        except GLib.Error:
            pass
    linhas.append(("Arquivo", "Modificado", GLib.DateTime.new_from_unix_local(int(st.st_mtime)).format("%d/%m/%Y %H:%M")))
    linhas.append(("Arquivo", "Pasta", os.path.dirname(caminho)))
    return linhas, gps


def _data_legivel(s):
    m = re.match(r"(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2})", s)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)} {m.group(4)}:{m.group(5)}" if m else s


def link_mapa(gps):
    lat, lon = gps
    return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}"


# ====================================================================== girar e salvar
# orientação EXIF depois de girar 90° no sentido horário, a partir da atual (1..8)
_HORARIO = {1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2}


def orientacao_atual(caminho):
    if not shutil.which("exiftool"):
        return None
    try:
        r = subprocess.run(["exiftool", "-n", "-s3", "-Orientation", "--", caminho], capture_output=True,
                           text=True, timeout=8)
        v = r.stdout.strip()
        return int(v) if v.isdigit() else 1
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def salvar_giro(caminho, quartos):
    """Grava o giro (quartos = voltas de 90° no sentido horário, 1..3).
    JPEG, HEIC, TIFF, WebP...: muda só a marca de orientação (sem perder qualidade, a foto não é recodificada).
    PNG e outros: regrava a imagem girada (PNG não perde qualidade). Devolve o texto do que foi feito."""
    quartos %= 4
    if not quartos:
        return "Nada para salvar."
    ext = os.path.splitext(caminho)[1].lower()
    if ext in COM_TAG_DE_ORIENTACAO and shutil.which("exiftool"):
        o = orientacao_atual(caminho) or 1
        for _ in range(quartos):
            o = _HORARIO.get(o, 6)
        r = subprocess.run(["exiftool", "-q", "-overwrite_original", "-P", "-n", f"-Orientation={o}", "--", caminho],
                           capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            return "Giro salvo sem perder qualidade."
    if ext == ".png" or ext in (".bmp", ".tif", ".tiff"):
        pb = GdkPixbuf.Pixbuf.new_from_file(caminho)
        pb = pb.apply_embedded_orientation() or pb
        pb = pb.rotate_simple({1: GdkPixbuf.PixbufRotation.CLOCKWISE, 2: GdkPixbuf.PixbufRotation.UPSIDEDOWN,
                               3: GdkPixbuf.PixbufRotation.COUNTERCLOCKWISE}[quartos])
        tipo = {".png": "png", ".bmp": "bmp", ".tif": "tiff", ".tiff": "tiff"}[ext]
        tmp = caminho + ".gurim-tmp"
        pb.savev(tmp, tipo, [], [])
        st = os.stat(caminho)
        os.chmod(tmp, st.st_mode & 0o7777)
        os.replace(tmp, caminho)
        return "Giro salvo."
    raise OSError(0, f"Não dá para salvar o giro em {ext.lstrip('.').upper()} sem perder qualidade.")


# ====================================================================== lixeira
def para_lixeira(caminho):
    Gio.File.new_for_path(caminho).trash(None)


def desfazer_lixeira(caminho):
    """Traz de volta da lixeira o arquivo que estava em `caminho` (o mais recente com esse nome)."""
    caminho = os.path.realpath(caminho)
    lixo = Gio.File.new_for_uri("trash:///")
    melhor = None
    try:
        en = lixo.enumerate_children("standard::name,trash::orig-path,trash::deletion-date",
                                     Gio.FileQueryInfoFlags.NONE, None)
        for info in en:
            orig = info.get_attribute_byte_string("trash::orig-path")
            if orig and os.path.realpath(orig) == caminho:
                data = info.get_deletion_date()
                if melhor is None or (data and melhor[1] and data.compare(melhor[1]) > 0):
                    melhor = (info.get_name(), data)
    except GLib.Error:
        return False
    if not melhor:
        return False
    try:
        lixo.get_child(melhor[0]).move(Gio.File.new_for_path(caminho), Gio.FileCopyFlags.NONE, None, None, None)
        return True
    except GLib.Error:
        return False


def caminho_de_argumento(arg):
    if arg.startswith("file://"):
        return urllib.parse.unquote(arg[7:])
    return os.path.abspath(arg)
