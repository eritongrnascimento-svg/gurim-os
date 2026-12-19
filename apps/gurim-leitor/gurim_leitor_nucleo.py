"""Núcleo do Gurim Leitor (sem GTK): abre EPUB, FB2, TXT e CBZ como uma lista de capítulos em HTML servidos pelo
esquema livro:// e lê a Bíblia guardada em JSON (convertida de USFM por tools/biblia-usfm-para-json.py).

Todo livro vira um objeto com: titulo, autor, capitulos [(titulo, href)], sumario [(titulo, href, nivel)],
capa() -> bytes|None e recurso(href) -> (bytes, mime)."""
import base64
import datetime
import hashlib
import html
import json
import mimetypes
import os
import posixpath
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile

EXTENSOES = {".epub", ".fb2", ".txt", ".cbz"}
IMAGENS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}
BIBLIAS = [os.path.expanduser("~/.local/share/gurim/biblia"), "/usr/share/gurim/biblia"]


def chave_natural(nome):
    n = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", n)]


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _filhos(el, nome):
    return [c for c in el if _local(c.tag) == nome]


def _primeiro(el, nome):
    for c in el.iter():
        if _local(c.tag) == nome:
            return c
    return None


def _texto(el):
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


class ErroLivro(Exception):
    pass


# ====================================================================== EPUB
class Epub:
    tipo = "EPUB"

    def __init__(self, caminho):
        self.caminho = caminho
        try:
            self.z = zipfile.ZipFile(caminho)
            cont = ET.fromstring(self.z.read("META-INF/container.xml"))
            self.opf = _primeiro(cont, "rootfile").get("full-path")
            raiz = ET.fromstring(self.z.read(self.opf))
        except (zipfile.BadZipFile, KeyError, ET.ParseError, AttributeError, OSError) as e:
            raise ErroLivro(f"Não parece um EPUB válido ({e.__class__.__name__}).")
        self.base = posixpath.dirname(self.opf)
        meta = _primeiro(raiz, "metadata")
        self.titulo = _texto(_primeiro(meta, "title")) if meta is not None else ""
        self.titulo = self.titulo or os.path.splitext(os.path.basename(caminho))[0]
        self.autor = _texto(_primeiro(meta, "creator")) if meta is not None else ""
        self.manifesto = {}
        capa_id = None
        for el in raiz.iter():
            nome = _local(el.tag)
            if nome == "item":
                self.manifesto[el.get("id")] = (self._resolver(el.get("href", "")), el.get("media-type", ""),
                                                el.get("properties", ""))
            elif nome == "meta" and el.get("name") == "cover":
                capa_id = el.get("content")
        self._capa = None
        for iid, (href, mt, props) in self.manifesto.items():
            if "cover-image" in props.split() or (iid == capa_id and mt.startswith("image/")):
                self._capa = href
        if not self._capa:   # muitos EPUBs só têm um arquivo chamado cover.*
            self._capa = next((h for h, mt, _p in self.manifesto.values() if mt.startswith("image/")
                               and "cover" in h.lower()), None)
        espinha = _primeiro(raiz, "spine")
        ordem = [self.manifesto[i.get("idref")][0] for i in (_filhos(espinha, "itemref") if espinha is not None else [])
                 if i.get("idref") in self.manifesto and i.get("linear", "yes") != "no"]
        if not ordem:
            raise ErroLivro("O EPUB não tem capítulos.")
        self.sumario = self._ler_sumario(raiz, espinha)
        nomes = {}
        for t, h, _n in self.sumario:   # o 1º item do sumário que aponta para o arquivo dá o nome do capítulo
            nomes.setdefault(h.split("#")[0], t)
        self.capitulos = [(nomes.get(h) or f"Parte {k + 1}", h) for k, h in enumerate(ordem)]

    def _resolver(self, href, base=None):
        href = urllib.parse.unquote(href.split("#")[0]) + ("#" + href.split("#", 1)[1] if "#" in href else "")
        return posixpath.normpath(posixpath.join(self.base if base is None else base, href))

    def _ler_sumario(self, raiz, espinha):
        nav = next((h for h, _m, p in self.manifesto.values() if "nav" in p.split()), None)
        if nav:
            try:
                doc = ET.fromstring(self.z.read(nav.split("#")[0]))
                base = posixpath.dirname(nav)
                for n in doc.iter():
                    if _local(n.tag) == "nav" and "toc" in (n.get("{http://www.idpf.org/2007/ops}type", "") + n.get("role", "")):
                        lista = []

                        def andar(ol, nivel):
                            for li in _filhos(ol, "li"):
                                a = next((c for c in li if _local(c.tag) in ("a", "span")), None)
                                if a is not None and a.get("href"):
                                    lista.append((_texto(a), self._resolver(a.get("href"), base), nivel))
                                for sub in _filhos(li, "ol"):
                                    andar(sub, nivel + 1)
                        ol = _primeiro(n, "ol")
                        if ol is not None:
                            andar(ol, 0)
                        if lista:
                            return lista
            except (KeyError, ET.ParseError):
                pass
        ncx_id = espinha.get("toc") if espinha is not None else None
        ncx = self.manifesto.get(ncx_id, (None,))[0] or next(
            (h for h, m, _p in self.manifesto.values() if m == "application/x-dtbncx+xml"), None)
        if ncx:
            try:
                doc = ET.fromstring(self.z.read(ncx))
                base = posixpath.dirname(ncx)
                lista = []

                def pontos(el, nivel):
                    for p in _filhos(el, "navPoint"):
                        rot, cont = _primeiro(p, "text"), _primeiro(p, "content")
                        if cont is not None:
                            lista.append((_texto(rot), self._resolver(cont.get("src", ""), base), nivel))
                        pontos(p, nivel + 1)
                mapa = _primeiro(doc, "navMap")
                if mapa is not None:
                    pontos(mapa, 0)
                return lista
            except (KeyError, ET.ParseError):
                pass
        return []

    def capa(self):
        if self._capa:
            try:
                return self.z.read(self._capa)
            except KeyError:
                pass
        return None

    def recurso(self, href):
        href = urllib.parse.unquote(href.split("#")[0]).lstrip("/")
        try:
            dados = self.z.read(href)
        except KeyError:
            raise ErroLivro(f"Arquivo não encontrado no livro: {href}")
        mt = next((m for h, m, _p in self.manifesto.values() if h == href), "") or \
            mimetypes.guess_type(href)[0] or "application/octet-stream"
        if mt == "application/xhtml+xml" or href.endswith((".xhtml", ".html", ".htm")):
            try:   # XHTML de verdade vai como XML; HTML "solto" (comum em EPUB mal feito) vai como HTML
                ET.fromstring(dados)
                mt = "application/xhtml+xml"
            except ET.ParseError:
                mt = "text/html"
        return dados, mt


# ====================================================================== FB2
class Fb2:
    tipo = "FB2"

    def __init__(self, caminho):
        self.caminho = caminho
        try:
            with open(caminho, "rb") as f:
                dados = f.read()
            if dados[:2] == b"PK":   # .fb2.zip
                z = zipfile.ZipFile(caminho)
                dados = z.read(next(n for n in z.namelist() if n.lower().endswith(".fb2")))
            raiz = ET.fromstring(dados)
        except (ET.ParseError, OSError, StopIteration, zipfile.BadZipFile) as e:
            raise ErroLivro(f"Não parece um FB2 válido ({e.__class__.__name__}).")
        info = _primeiro(raiz, "title-info")
        self.titulo = _texto(_primeiro(info, "book-title")) if info is not None else ""
        self.titulo = self.titulo or os.path.splitext(os.path.basename(caminho))[0]
        a = _primeiro(info, "author") if info is not None else None
        self.autor = " ".join(t for t in (_texto(_primeiro(a, "first-name")), _texto(_primeiro(a, "last-name"))) if t) \
            if a is not None else ""
        self.binarios = {}
        for b in _filhos(raiz, "binary"):
            try:
                self.binarios[b.get("id")] = (base64.b64decode("".join(b.itertext())), b.get("content-type", "image/jpeg"))
            except ValueError:
                pass
        capa = _primeiro(info, "coverpage") if info is not None else None
        img = _primeiro(capa, "image") if capa is not None else None
        self._capa = self._ref_imagem(img) if img is not None else None
        corpos = [b for b in _filhos(raiz, "body") if b.get("name") not in ("notes", "comments")]
        self.paginas, self.capitulos, self.sumario = [], [], []
        for corpo in corpos:
            secoes = _filhos(corpo, "section") or [corpo]
            for s in secoes:
                t = _texto(_primeiro(s, "title")) or f"Parte {len(self.paginas) + 1}"
                href = f"cap{len(self.paginas)}.html"
                self.paginas.append((t, self._html(s)))
                self.capitulos.append((t, href))
                self.sumario.append((t, href, 0))
        if not self.paginas:
            raise ErroLivro("O FB2 não tem texto.")

    @staticmethod
    def _ref_imagem(el):
        for k, v in el.attrib.items():
            if _local(k) == "href":
                return v.lstrip("#")
        return None

    def _html(self, el):
        partes = []

        def emitir(e):
            n = _local(e.tag)
            dentro = (html.escape(e.text or "") + "".join(emitir(c) + html.escape(c.tail or "") for c in e))
            if n == "p":
                return f"<p>{dentro}</p>"
            if n == "title":
                return f"<h2>{dentro}</h2>"
            if n == "subtitle":
                return f"<h3>{dentro}</h3>"
            if n == "emphasis":
                return f"<em>{dentro}</em>"
            if n == "strong":
                return f"<strong>{dentro}</strong>"
            if n == "empty-line":
                return "<br/>"
            if n in ("epigraph", "cite"):
                return f"<blockquote>{dentro}</blockquote>"
            if n == "v":
                return f"{dentro}<br/>"
            if n == "stanza":
                return f"<p class='estrofe'>{dentro}</p>"
            if n == "image":
                ref = self._ref_imagem(e)
                return f"<p class='img'><img src='img/{html.escape(ref or '')}'/></p>" if ref else ""
            if n == "a":
                return dentro
            return dentro
        for c in el:
            partes.append(emitir(c))
        return "\n".join(partes)

    def capa(self):
        return self.binarios.get(self._capa, (None,))[0] if self._capa else None

    def recurso(self, href):
        href = urllib.parse.unquote(href.split("#")[0]).lstrip("/")
        if href.startswith("img/"):
            b = self.binarios.get(href[4:])
            if b:
                return b
        m = re.fullmatch(r"cap(\d+)\.html", href)
        if m and int(m.group(1)) < len(self.paginas):
            t, corpo = self.paginas[int(m.group(1))]
            return pagina_html(t, corpo), "text/html"
        raise ErroLivro(f"Não encontrado: {href}")


# ====================================================================== TXT
CABECALHO_CAP = re.compile(r"^\s*(cap[íi]tulo|chapter|parte|livro)\s+([0-9ivxlc]+|[a-zà-ú]+)\b.*$", re.I)


def ler_texto(caminho):
    with open(caminho, "rb") as f:
        dados = f.read()
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return dados.decode(cod)
        except UnicodeDecodeError:
            continue
    return dados.decode("utf-8", "replace")


class Txt:
    tipo = "TXT"

    def __init__(self, caminho):
        self.caminho = caminho
        try:
            texto = ler_texto(caminho).replace("\r\n", "\n")
        except OSError as e:
            raise ErroLivro(e.strerror or str(e))
        self.titulo = os.path.splitext(os.path.basename(caminho))[0]
        self.autor = ""
        linhas = texto.split("\n")
        cortes = [k for k, l in enumerate(linhas) if len(l) < 80 and CABECALHO_CAP.match(l)]
        if len(cortes) < 2:   # sem capítulos marcados: pedaços de ~600 linhas
            cortes = list(range(0, len(linhas), 600))
        elif cortes[0] != 0:
            cortes = [0] + cortes
        self.paginas = []
        for n, ini in enumerate(cortes):
            fim = cortes[n + 1] if n + 1 < len(cortes) else len(linhas)
            bloco = "\n".join(linhas[ini:fim]).strip()
            if not bloco:
                continue
            primeira = bloco.split("\n", 1)[0].strip()
            if CABECALHO_CAP.match(primeira) or (n == 0 and 0 < len(primeira) < 80):
                t = primeira
            else:
                t = self.titulo if n == 0 else f"Parte {n + 1}"
            paras = [p for p in re.split(r"\n\s*\n", bloco) if p.strip()]
            corpo = "\n".join(f"<p>{html.escape(p.strip()).replace(chr(10), '<br/>')}</p>" for p in paras)
            self.paginas.append((t[:80], corpo))
        if not self.paginas:
            self.paginas = [(self.titulo, "<p>(arquivo vazio)</p>")]
        self.capitulos = [(t, f"cap{k}.html") for k, (t, _c) in enumerate(self.paginas)]
        self.sumario = [(t, h, 0) for t, h in self.capitulos]

    def capa(self):
        return None

    def recurso(self, href):
        m = re.fullmatch(r"cap(\d+)\.html", urllib.parse.unquote(href.split("#")[0]).lstrip("/"))
        if m and int(m.group(1)) < len(self.paginas):
            t, corpo = self.paginas[int(m.group(1))]
            return pagina_html(t, corpo), "text/html"
        raise ErroLivro(f"Não encontrado: {href}")


# ====================================================================== CBZ (quadrinhos)
class Cbz:
    tipo = "Quadrinhos"

    def __init__(self, caminho):
        self.caminho = caminho
        try:
            self.z = zipfile.ZipFile(caminho)
        except (zipfile.BadZipFile, OSError) as e:
            raise ErroLivro(f"Não parece um CBZ válido ({e.__class__.__name__}).")
        self.imagens = sorted((n for n in self.z.namelist() if os.path.splitext(n)[1].lower() in IMAGENS
                               and not os.path.basename(n).startswith(".") and "__MACOSX" not in n), key=chave_natural)
        if not self.imagens:
            raise ErroLivro("O arquivo de quadrinhos não tem imagens.")
        self.titulo = os.path.splitext(os.path.basename(caminho))[0]
        self.autor = ""
        self.capitulos = [(f"Página {k + 1}", f"pag{k}.html") for k in range(len(self.imagens))]
        self.sumario = [(t, h, 0) for t, h in self.capitulos]

    def capa(self):
        return self.z.read(self.imagens[0])

    def recurso(self, href):
        href = urllib.parse.unquote(href.split("#")[0]).lstrip("/")
        m = re.fullmatch(r"pag(\d+)\.html", href)
        if m and int(m.group(1)) < len(self.imagens):
            k = int(m.group(1))
            return pagina_html(f"Página {k + 1}", f"<div class='quadrinho'><img src='img/{k}'/></div>",
                               classe="quadrinhos"), "text/html"
        m = re.fullmatch(r"img/(\d+)", href)
        if m and int(m.group(1)) < len(self.imagens):
            nome = self.imagens[int(m.group(1))]
            return self.z.read(nome), mimetypes.guess_type(nome)[0] or "image/jpeg"
        raise ErroLivro(f"Não encontrado: {href}")


def pagina_html(titulo, corpo, classe=""):
    return (f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'/><title>{html.escape(titulo)}</title>"
            f"</head><body class='{classe}'>{corpo}</body></html>").encode()


def abrir(caminho):
    ext = os.path.splitext(caminho)[1].lower()
    if caminho.lower().endswith(".fb2.zip"):
        ext = ".fb2"
    cls = {".epub": Epub, ".fb2": Fb2, ".txt": Txt, ".cbz": Cbz}.get(ext)
    if not cls:
        raise ErroLivro("Formato não suportado. O Gurim Leitor abre EPUB, FB2, TXT e CBZ (PDF fica com o Gurim PDF).")
    if not os.path.isfile(caminho):
        raise ErroLivro("Arquivo não encontrado.")
    return cls(caminho)


def id_do_livro(caminho):
    return hashlib.md5(os.path.realpath(caminho).encode()).hexdigest()


# ====================================================================== Bíblia
LIVROS = [  # (código USFM, nome, testamento)
    ("GEN", "Gênesis"), ("EXO", "Êxodo"), ("LEV", "Levítico"), ("NUM", "Números"), ("DEU", "Deuteronômio"),
    ("JOS", "Josué"), ("JDG", "Juízes"), ("RUT", "Rute"), ("1SA", "1 Samuel"), ("2SA", "2 Samuel"),
    ("1KI", "1 Reis"), ("2KI", "2 Reis"), ("1CH", "1 Crônicas"), ("2CH", "2 Crônicas"), ("EZR", "Esdras"),
    ("NEH", "Neemias"), ("EST", "Ester"), ("JOB", "Jó"), ("PSA", "Salmos"), ("PRO", "Provérbios"),
    ("ECC", "Eclesiastes"), ("SNG", "Cânticos"), ("ISA", "Isaías"), ("JER", "Jeremias"), ("LAM", "Lamentações"),
    ("EZK", "Ezequiel"), ("DAN", "Daniel"), ("HOS", "Oseias"), ("JOL", "Joel"), ("AMO", "Amós"),
    ("OBA", "Obadias"), ("JON", "Jonas"), ("MIC", "Miqueias"), ("NAM", "Naum"), ("HAB", "Habacuque"),
    ("ZEP", "Sofonias"), ("HAG", "Ageu"), ("ZEC", "Zacarias"), ("MAL", "Malaquias"),
    ("MAT", "Mateus"), ("MRK", "Marcos"), ("LUK", "Lucas"), ("JHN", "João"), ("ACT", "Atos"),
    ("ROM", "Romanos"), ("1CO", "1 Coríntios"), ("2CO", "2 Coríntios"), ("GAL", "Gálatas"), ("EPH", "Efésios"),
    ("PHP", "Filipenses"), ("COL", "Colossenses"), ("1TH", "1 Tessalonicenses"), ("2TH", "2 Tessalonicenses"),
    ("1TI", "1 Timóteo"), ("2TI", "2 Timóteo"), ("TIT", "Tito"), ("PHM", "Filemom"), ("HEB", "Hebreus"),
    ("JAS", "Tiago"), ("1PE", "1 Pedro"), ("2PE", "2 Pedro"), ("1JN", "1 João"), ("2JN", "2 João"),
    ("3JN", "3 João"), ("JUD", "Judas"), ("REV", "Apocalipse")]
NOME_DO_LIVRO = dict(LIVROS)
NOVO_TESTAMENTO = {c for c, _n in LIVROS[39:]}

# Versículos do dia: um por dia do ano, em volta (referências conhecidas de consolo, fé e sabedoria)
VERSICULOS_DO_DIA = [
    ("PSA", 23, 1), ("JHN", 3, 16), ("PHP", 4, 13), ("JER", 29, 11), ("ISA", 41, 10), ("ROM", 8, 28),
    ("PRO", 3, 5), ("MAT", 11, 28), ("PSA", 46, 1), ("JOS", 1, 9), ("ISA", 40, 31), ("PSA", 121, 1),
    ("PSA", 121, 2), ("1CO", 13, 4), ("MAT", 6, 33), ("ROM", 12, 2), ("GAL", 5, 22), ("2TI", 1, 7),
    ("PSA", 37, 5), ("HEB", 11, 1), ("JHN", 14, 6), ("JHN", 14, 27), ("PSA", 119, 105), ("LAM", 3, 22),
    ("LAM", 3, 23), ("PHP", 4, 6), ("PHP", 4, 7), ("1PE", 5, 7), ("MAT", 5, 9), ("MAT", 5, 14),
    ("PSA", 34, 8), ("PSA", 27, 1), ("PRO", 16, 3), ("ISA", 26, 3), ("ROM", 15, 13), ("EPH", 2, 8),
    ("COL", 3, 23), ("1JN", 4, 19), ("JAS", 1, 5), ("PSA", 118, 24), ("MIC", 6, 8), ("ECC", 3, 1),
    ("PSA", 91, 1), ("PSA", 91, 2), ("DEU", 31, 6), ("ZEP", 3, 17), ("NUM", 6, 24), ("NUM", 6, 25),
    ("NUM", 6, 26), ("2CO", 5, 17), ("HEB", 13, 8), ("MAT", 28, 20), ("JHN", 8, 32), ("JHN", 15, 13),
    ("ROM", 5, 8), ("1TH", 5, 16), ("1TH", 5, 17), ("1TH", 5, 18), ("PSA", 100, 4), ("PSA", 103, 2),
    ("PRO", 17, 17), ("PRO", 18, 10), ("ISA", 43, 2), ("ISA", 9, 6), ("MAT", 7, 7), ("LUK", 1, 37),
    ("PSA", 139, 14), ("PSA", 16, 11), ("PSA", 55, 22), ("PSA", 62, 1), ("GAL", 6, 9), ("EPH", 4, 32),
    ("COL", 3, 13), ("1CO", 16, 14), ("2CO", 12, 9), ("ROM", 10, 9), ("JHN", 1, 5), ("JHN", 11, 25),
    ("PSA", 19, 1), ("PSA", 4, 8), ("PRO", 4, 23), ("PRO", 22, 6), ("ISA", 55, 8), ("ISA", 30, 15),
    ("HEB", 12, 1), ("JAS", 1, 17), ("1JN", 1, 9), ("REV", 21, 4), ("PSA", 30, 5), ("PSA", 145, 18)]


def _sem_acento(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


class Biblia:
    """Bíblia em JSON: {"nome", "sigla", "licenca", "livros": [{"id": "GEN", "nome": "Gênesis",
    "capitulos": [["texto v1", "texto v2", …], …]}]}"""
    tipo = "Bíblia"
    autor = ""

    def __init__(self, caminho):
        self.caminho = caminho
        with open(caminho, encoding="utf-8") as f:
            d = json.load(f)
        self.nome = d.get("nome", "Bíblia")
        self.sigla = d.get("sigla", "")
        self.licenca = d.get("licenca", "")
        self.titulo = self.nome
        self.livros = d["livros"]
        self.por_id = {l["id"]: l for l in self.livros}
        self.capitulos, self.sumario = [], []
        for l in self.livros:
            self.sumario.append((l["nome"], f"{l['id']}/1.html", 0))
            for c in range(1, len(l["capitulos"]) + 1):
                self.capitulos.append((f"{l['nome']} {c}", f"{l['id']}/{c}.html"))

    def capa(self):
        return None

    def versiculo(self, livro, cap, v):
        try:
            return self.por_id[livro]["capitulos"][cap - 1][v - 1]
        except (KeyError, IndexError):
            return None

    def referencia(self, livro, cap, v=None):
        nome = self.por_id.get(livro, {}).get("nome") or NOME_DO_LIVRO.get(livro, livro)
        return f"{nome} {cap}" + (f":{v}" if v else "")

    def recurso(self, href):
        m = re.fullmatch(r"([0-9A-Z]{3})/(\d+)\.html", urllib.parse.unquote(href.split("#")[0]).lstrip("/"))
        if not m or m.group(1) not in self.por_id:
            raise ErroLivro(f"Não encontrado: {href}")
        l = self.por_id[m.group(1)]
        c = int(m.group(2))
        if not 1 <= c <= len(l["capitulos"]):
            raise ErroLivro(f"{l['nome']} não tem o capítulo {c}")
        versos = "".join(f"<span class='v' id='v{n}'><sup>{n}</sup>{html.escape(t)} </span>"
                         for n, t in enumerate(l["capitulos"][c - 1], 1) if t)   # vazio (fundido no anterior) some
        corpo = f"<h1 class='livro'>{html.escape(l['nome'])}</h1><h2 class='cap'>{c}</h2><p class='biblia'>{versos}</p>"
        if self.licenca and c == len(l["capitulos"]) and l is self.livros[-1]:
            corpo += f"<p class='licenca'>{html.escape(self.licenca)}</p>"
        return pagina_html(f"{l['nome']} {c}", corpo, classe="biblia"), "text/html"

    def buscar(self, termo, limite=300):
        """[(livro, cap, v, texto)] com todas as palavras do termo (sem diferença de acento/maiúscula)."""
        palavras = _sem_acento(termo).split()
        if not palavras:
            return []
        achados = []
        for l in self.livros:
            for c, versos in enumerate(l["capitulos"], 1):
                for v, t in enumerate(versos, 1):
                    st = _sem_acento(t)
                    if all(p in st for p in palavras):
                        achados.append((l["id"], c, v, t))
                        if len(achados) >= limite:
                            return achados
        return achados

    def do_dia(self, dia=None):
        dia = dia or datetime.date.today()
        refs = [r for r in VERSICULOS_DO_DIA if self.versiculo(*r)]
        if not refs:
            return None
        livro, cap, v = refs[dia.timetuple().tm_yday % len(refs)]
        return livro, cap, v, self.versiculo(livro, cap, v)


def biblias():
    """Caminhos das Bíblias instaladas (a do usuário primeiro)."""
    out = []
    for d in BIBLIAS:
        try:
            out += sorted(os.path.join(d, n) for n in os.listdir(d) if n.endswith(".json"))
        except OSError:
            pass
    return out


# ====================================================================== USFM → JSON
def _limpar_usfm(t):
    t = re.sub(r"\\f\s.*?\\f\*", "", t, flags=re.S)        # notas de rodapé
    t = re.sub(r"\\x\s.*?\\x\*", "", t, flags=re.S)        # referências cruzadas
    t = re.sub(r"\\w\s+([^|\\]*?)(\|[^\\]*)?\\w\*", r"\1", t)  # palavra com número Strong
    t = re.sub(r"\\\+?[a-z]+[0-9]*\*", "", t)              # fechamentos \add* \nd* …
    t = re.sub(r"\\\+?[a-z]+[0-9]*\s?", "", t)             # demais marcadores
    t = re.sub(r"\s+", " ", t)
    return re.sub(r" ([.,;:!?])", r"\1", t).strip()   # "vós ." (nota tirada) → "vós."


def usfm_para_livro(texto):
    """Um arquivo USFM → {"id", "nome", "capitulos"} (títulos de seção e notas ficam de fora)."""
    m = re.search(r"\\id\s+([0-9A-Z]{3})", texto)
    if not m:
        return None
    cod = m.group(1)
    nome = NOME_DO_LIVRO.get(cod)
    if not nome:   # livros fora dos 66 (apócrifos, introduções): ficam de fora
        return None
    caps, atual, verso = [], None, None
    for linha in texto.split("\n"):
        linha = linha.strip()
        if not linha:
            continue
        mc = re.match(r"\\c\s+(\d+)", linha)
        if mc:   # a posição na lista é o número do capítulo (capítulo que faltar fica vazio)
            n = int(mc.group(1))
            while len(caps) < n:
                caps.append([])
            atual = caps[n - 1]
            verso = None
            continue
        if atual is None or re.match(r"\\(s\d?|ms\d?|mr|r|d|toc\d|h|mt\d?|ide|rem|cl|sp)\b", linha):
            continue
        for parte in re.split(r"(?=\\v\s+\d+)", linha):
            mv = re.match(r"\\v\s+(\d+)\S*\s*(.*)", parte, re.S)
            if mv:
                n = int(mv.group(1))
                while len(atual) < n - 1:   # versículo pulado na tradução: fica vazio
                    atual.append("")
                atual.append(_limpar_usfm(mv.group(2)))
                verso = len(atual) - 1
            elif verso is not None:
                extra = _limpar_usfm(parte)
                if extra:
                    atual[verso] = (atual[verso] + " " + extra).strip()
    return {"id": cod, "nome": nome, "capitulos": caps}


def usfm_para_biblia(textos, nome, sigla, licenca):
    livros = [l for l in (usfm_para_livro(t) for t in textos) if l and l["capitulos"]]
    ordem = {c: k for k, (c, _n) in enumerate(LIVROS)}
    livros.sort(key=lambda l: ordem[l["id"]])
    return {"nome": nome, "sigla": sigla, "licenca": licenca, "livros": livros}
