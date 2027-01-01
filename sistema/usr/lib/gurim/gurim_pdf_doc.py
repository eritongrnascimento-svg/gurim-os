"""Gurim PDF: tudo o que mexe no arquivo, sem interface (dá para testar sozinho).

Toda operação tem a forma  funcao(origem, destino, ...)  e grava um PDF novo em `destino`, sem tocar
na origem. A Sessao guarda as versões em ordem (desfazer/refazer = andar na lista) e só escreve no
arquivo do usuário ao salvar.

Coordenadas: as que vêm da tela são "visuais" (a página como aparece, já girada), em pontos, com a
origem no canto de cima à esquerda. O Poppler (anotações, formulários) usa a página visual com a origem
embaixo; o pikepdf (páginas, carimbos) usa a página sem giro — `carimbar` cuida da conversão.

Bibliotecas: pikepdf (páginas, junção, carimbos, metadados), Poppler GI (anotações, formulários,
imagens das páginas), cairo + PangoCairo (o que é carimbado), ghostscript (comprimir), tesseract ou
ocrmypdf (OCR).
"""
import io
import os
import re
import shutil
import subprocess
import tempfile

import cairo
import gi

gi.require_version("Poppler", "0.18")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GLib, Pango, PangoCairo, Poppler  # noqa: E402

TIPOS_TEXTO = ("realce", "sublinhado", "tachado")


def _pk():
    import pikepdf
    return pikepdf


def uri(caminho):
    return GLib.filename_to_uri(os.path.abspath(caminho), None)


def abrir_poppler(caminho, senha=None):
    """Poppler.Document; GLib.Error com Poppler.Error.ENCRYPTED se faltar a senha."""
    doc = Poppler.Document.new_from_file(uri(caminho), senha or None)
    if doc is not None:
        doc.caminho, doc.destinos = caminho, None      # para `destino_por_bytes`
    return doc


def texto_de_bytes(b):
    """Texto de um PDF que não veio em UTF-8: UTF-16 com BOM ou Latin-1."""
    for bom, cod in ((b"\xfe\xff", "utf-16-be"), (b"\xff\xfe", "utf-16-le")):
        if b.startswith(bom):
            return b[2:].decode(cod, "replace")
    return b.decode("latin-1")


def _sem_escape(b):
    """O Poppler entrega o nome do destino com o byte zero escrito como \\0 e a barra como \\\\."""
    return re.sub(rb"\\(.)", lambda m: b"\0" if m[1] == b"0" else m[1], b, flags=re.S)


def _destinos(caminho):
    """{nome em bytes: (índice da página, topo em pontos ou None)} dos destinos com nome do PDF."""
    pk, saida = _pk(), {}
    with pk.open(caminho) as pdf:
        paginas = {p.obj.objgen: i for i, p in enumerate(pdf.pages)}
        fila, vistos = [pdf.Root.Names.Dests], set()
        while fila:
            no = fila.pop()
            if no.objgen != (0, 0):
                if no.objgen in vistos:
                    continue
                vistos.add(no.objgen)
            fila.extend(no.get("/Kids", []))
            nomes = list(no.get("/Names", []))
            for nome, d in zip(nomes[::2], nomes[1::2]):
                try:
                    d = d.D if isinstance(d, pk.Dictionary) else d
                    onde = {"/XYZ": 3, "/FitH": 2, "/FitBH": 2, "/FitR": 5}.get(str(d[1]))
                    topo = d[onde] if onde and len(d) > onde else None
                    saida[bytes(nome)] = (paginas[d[0].objgen], None if topo is None else float(topo))
                except (KeyError, ValueError, TypeError, AttributeError, IndexError):
                    continue
    return saida


def destino_por_bytes(doc, nome):
    """Procura um destino cujo nome não é UTF-8 (o PyGObject não consegue passá-lo ao Poppler)."""
    if doc.destinos is None:
        try:
            doc.destinos = _destinos(doc.caminho)
        except Exception:  # noqa: BLE001 - arquivo fora do padrão: o link só não leva a lugar nenhum
            doc.destinos = {}
    return doc.destinos.get(_sem_escape(nome))


def precisa_senha(erro):
    return isinstance(erro, GLib.Error) and erro.matches(Poppler.Error.quark(), Poppler.Error.ENCRYPTED)


def esta_criptografado(caminho):
    pk = _pk()
    try:
        with pk.open(caminho) as pdf:
            return pdf.is_encrypted
    except pk.PasswordError:
        return True


def numero_de_paginas(caminho):
    with _pk().open(caminho) as pdf:
        return len(pdf.pages)


def tamanho_legivel(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}".replace(".", ",")
        n /= 1024


# ------------------------------------------------------------------ sessão (desfazer/refazer)
class Sessao:
    """Versões do documento aberto. `original` é o arquivo do usuário (None: documento novo, como o
    resultado de "Juntar"). A versão 0 é o próprio original enquanto ninguém grava por cima dele."""
    LIMITE = 40

    def __init__(self, original, pasta_cache, senha=None, inicial=None):
        os.makedirs(pasta_cache, exist_ok=True)
        self.pasta = tempfile.mkdtemp(prefix="sessao-", dir=pasta_cache)
        self.original = original
        self.senha = senha or None
        self._n = 0
        if inicial:                       # documento novo já gravado em algum lugar
            v0 = self._novo()
            shutil.copyfile(inicial, v0)
        elif self.senha:                  # protegido: trabalha numa cópia aberta; ao salvar, protege de novo
            v0 = self._novo()
            with _pk().open(original, password=self.senha) as pdf:
                pdf.save(v0)
        else:
            v0 = original
        self.versoes, self.rotulos, self.atual = [v0], ["Aberto"], 0
        self.salva = 0 if original else -1

    def _novo(self):
        self._n += 1
        return os.path.join(self.pasta, f"v{self._n:04d}.pdf")

    @property
    def caminho(self):
        return self.versoes[self.atual]

    @property
    def modificado(self):
        return self.atual != self.salva

    def proximo(self):
        return self._novo()

    def confirmar(self, novo, rotulo=""):
        """Entra a versão `novo` (já gravada). Joga fora o que dava para refazer."""
        for v in self.versoes[self.atual + 1:]:
            self._apagar(v)
        del self.versoes[self.atual + 1:]
        del self.rotulos[self.atual + 1:]
        if self.salva > self.atual:
            self.salva = -1
        self.versoes.append(novo)
        self.rotulos.append(rotulo)
        self.atual += 1
        while len(self.versoes) > self.LIMITE:
            self._apagar(self.versoes.pop(0))
            self.rotulos.pop(0)
            self.atual -= 1
            self.salva = self.salva - 1 if self.salva > 0 else -1

    def aplicar(self, funcao, *args, rotulo="", **kw):
        novo = self._novo()
        try:
            r = funcao(self.caminho, novo, *args, **kw)
        except Exception:
            self._apagar(novo)
            raise
        self.confirmar(novo, rotulo)
        return r

    def descartar(self, novo):
        self._apagar(novo)

    def _apagar(self, v):
        if v and os.path.dirname(v) == self.pasta:
            try:
                os.unlink(v)
            except OSError:
                pass

    def pode_desfazer(self):
        return self.atual > 0

    def pode_refazer(self):
        return self.atual < len(self.versoes) - 1

    def desfazer(self):
        if self.pode_desfazer():
            self.atual -= 1
            return self.rotulos[self.atual + 1]
        return None

    def refazer(self):
        if self.pode_refazer():
            self.atual += 1
            return self.rotulos[self.atual]
        return None

    def salvar(self, destino=None, proteger=True):
        """Grava a versão atual em `destino` (padrão: o original). Mantém a senha do arquivo aberto."""
        destino = os.path.abspath(destino or self.original)
        # alguma versão é o próprio destino (a v0 sem cópia): leva para o cache antes de sobrescrever
        for i, v in enumerate(self.versoes):
            if os.path.abspath(v) == destino and os.path.exists(v):
                copia = self._novo()
                shutil.copyfile(v, copia)
                self.versoes[i] = copia
        tmp = destino + ".gurim-tmp"
        try:
            if self.senha and proteger:
                pk = _pk()
                with pk.open(self.caminho) as pdf:
                    pdf.save(tmp, encryption=pk.Encryption(owner=self.senha, user=self.senha, R=6))
            else:
                shutil.copyfile(self.caminho, tmp)
            os.replace(tmp, destino)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.original = destino
        self.salva = self.atual
        return destino

    def fechar(self):
        shutil.rmtree(self.pasta, ignore_errors=True)


# ------------------------------------------------------------------ páginas (pikepdf)
_HERDA = ("/Resources", "/MediaBox", "/CropBox", "/Rotate")


def _folhas(pdf):
    """Páginas na ordem, com os atributos herdados copiados para elas (para poder reordenar a
    árvore sem perder recursos nem tamanho)."""
    folhas = []

    def andar(no, herdado, fundo=0):
        if fundo > 64:
            return
        h = dict(herdado)
        for k in _HERDA:
            if k in no:
                h[k] = no[k]
        if "/Kids" in no and no.get("/Type") != "/Page":
            for f in no.Kids:
                andar(f, h, fundo + 1)
        else:
            for k, v in h.items():
                if k not in no:
                    no[k] = v
            folhas.append(no)
    andar(pdf.Root.Pages, {})
    return folhas


def reordenar(origem, destino, ordem):
    """`ordem`: nova sequência de índices (0..n-1, cada um uma vez). Mantém os mesmos objetos de
    página: sumário, links e formulários continuam apontando para as páginas certas."""
    pk = _pk()
    with pk.open(origem) as pdf:
        folhas = _folhas(pdf)
        if sorted(ordem) != list(range(len(folhas))):
            raise ValueError("ordem inválida")
        raiz = pdf.Root.Pages
        novas = [folhas[i] for i in ordem]
        for f in novas:
            f.Parent = raiz
        raiz.Kids = pk.Array(novas)
        raiz.Count = len(novas)
        pdf.save(destino)


def mover(origem, destino, paginas, para):
    """Move as `paginas` (em bloco, na ordem) para antes da posição `para` (contada na ordem antiga)."""
    n = numero_de_paginas(origem)
    sel = sorted(set(paginas))
    resto = [i for i in range(n) if i not in sel]
    pos = len([i for i in resto if i < para])
    ordem = resto[:pos] + sel + resto[pos:]
    reordenar(origem, destino, ordem)
    return ordem


def girar(origem, destino, paginas, graus):
    with _pk().open(origem) as pdf:
        for i in paginas:
            pdf.pages[i].rotate(graus, relative=True)
        pdf.save(destino)


def excluir(origem, destino, paginas):
    with _pk().open(origem) as pdf:
        sel = sorted(set(paginas), reverse=True)
        if len(sel) >= len(pdf.pages):
            raise ValueError("O PDF precisa ficar com pelo menos uma página.")
        for i in sel:
            del pdf.pages[i]
        pdf.save(destino)


def extrair(origem, destino, paginas):
    pk = _pk()
    with pk.open(origem) as pdf, pk.new() as novo:
        for i in paginas:
            novo.pages.append(pdf.pages[i])
        novo.save(destino)


def inserir(origem, destino, outro, posicao, paginas=None, senha=None):
    """Põe páginas de `outro` antes da posição `posicao` (len = no fim)."""
    pk = _pk()
    with pk.open(origem) as pdf, pk.open(outro, password=senha or "") as o:
        sel = range(len(o.pages)) if paginas is None else paginas
        for k, i in enumerate(sel):
            pdf.pages.insert(posicao + k, o.pages[i])
        pdf.save(destino)


def pagina_em_branco(origem, destino, posicao, largura=None, altura=None):
    pk = _pk()
    with pk.open(origem) as pdf:
        if largura is None:
            ref = pdf.pages[max(0, min(posicao, len(pdf.pages) - 1))]
            caixa = [float(x) for x in ref.mediabox]
            largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
        pg = pk.Dictionary(Type=pk.Name.Page, MediaBox=[0, 0, largura, altura], Resources=pk.Dictionary(),
                           Contents=pdf.make_stream(b""))
        pdf.pages.insert(posicao, pk.Page(pg))
        pdf.save(destino)


def juntar(arquivos, destino, senhas=None):
    """Um PDF com todos, em ordem, e um item de sumário por arquivo."""
    pk = _pk()
    senhas = senhas or {}
    abertos = []
    try:
        with pk.new() as novo:
            marcas = []
            for a in arquivos:
                o = pk.open(a, password=senhas.get(a, ""))
                abertos.append(o)
                marcas.append((os.path.splitext(os.path.basename(a))[0], len(novo.pages)))
                novo.pages.extend(o.pages)
            with novo.open_outline() as sumario:
                for titulo, pagina in marcas:
                    sumario.root.append(pk.OutlineItem(titulo, pagina))
            novo.save(destino)
    finally:
        for o in abertos:
            o.close()


def interpretar_intervalos(texto, total):
    """'1-3, 5, 8-' -> [[0,1,2],[4],[7..total-1]] (páginas contadas a partir de 1)."""
    grupos = []
    for parte in re.split(r"[;,]", texto):
        parte = parte.strip()
        if not parte:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", parte)
        if m:
            a = int(m.group(1) or 1)
            b = int(m.group(2) or total)
        elif parte.isdigit():
            a = b = int(parte)
        else:
            raise ValueError(f"Intervalo inválido: {parte}")
        if not (1 <= a <= b <= total):
            raise ValueError(f"Fora do documento (1 a {total}): {parte}")
        grupos.append(list(range(a - 1, b)))
    if not grupos:
        raise ValueError("Nenhum intervalo")
    return grupos


def paginas_de(texto, total):
    """'1-3,5' -> [0,1,2,4] (sem repetir, na ordem)."""
    vistas, saida = set(), []
    for g in interpretar_intervalos(texto, total):
        for i in g:
            if i not in vistas:
                vistas.add(i)
                saida.append(i)
    return saida


def dividir(origem, pasta, grupos, nome=None):
    """Um arquivo por grupo de páginas. Devolve os caminhos."""
    base = nome or os.path.splitext(os.path.basename(origem))[0]
    os.makedirs(pasta, exist_ok=True)
    saida = []
    for k, g in enumerate(grupos, 1):
        a = os.path.join(pasta, f"{base}-parte-{k:02d}.pdf")
        extrair(origem, a, g)
        saida.append(a)
    return saida


def grupos_a_cada(n, total):
    return [list(range(i, min(i + n, total))) for i in range(0, total, n)]


# ------------------------------------------------------------------ carimbos (conteúdo da página)
def _matriz_visual(rot, w, h):
    """Leva coordenadas da página visual (de cima para baixo) para a página sem giro (cairo).
    w, h: tamanho SEM giro."""
    rot %= 360
    if rot == 90:
        return cairo.Matrix(0, -1, 1, 0, 0, h)
    if rot == 180:
        return cairo.Matrix(-1, 0, 0, -1, w, h)
    if rot == 270:
        return cairo.Matrix(0, 1, -1, 0, w, 0)
    return cairo.Matrix()


def carimbar(origem, destino, desenhos):
    """`desenhos`: {pagina: funcao(cr, largura, altura)} — a função desenha na página visual em
    pontos (origem em cima à esquerda). O desenho vira conteúdo da página (não é anotação)."""
    pk = _pk()
    with pk.open(origem) as pdf:
        paginas = sorted(desenhos)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=os.path.dirname(os.path.abspath(destino)))
        os.close(fd)
        try:
            sup = cairo.PDFSurface(tmp, 10, 10)
            caixas = []
            for i in paginas:
                pg = pdf.pages[i]
                cx = [float(x) for x in pg.cropbox]
                w, h = cx[2] - cx[0], cx[3] - cx[1]
                rot = int(pg.obj.get("/Rotate", 0)) % 360
                vw, vh = (h, w) if rot in (90, 270) else (w, h)
                # a sobreposição é posta pelo qpdf já desfazendo o giro da página: desenha na visual
                sup.set_size(vw, vh)
                cr = cairo.Context(sup)
                desenhos[i](cr, vw, vh)
                cr.show_page()
                caixas.append(pk.Rectangle(*cx))
            sup.finish()
            with pk.open(tmp) as cam:
                for k, i in enumerate(paginas):
                    pdf.pages[i].add_overlay(cam.pages[k], caixas[k])
                pdf.save(destino)
        finally:
            os.unlink(tmp)


def _cor(c, padrao=(0, 0, 0)):
    if not c:
        return padrao
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c[:3])


def _layout(cr, texto, tamanho, fonte="Sans", negrito=False, largura=None):
    lay = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription.from_string(f"{fonte} {'Bold ' if negrito else ''}{tamanho:.1f}px")
    lay.set_font_description(fd)
    if largura:
        lay.set_width(int(largura * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    lay.set_text(texto, -1)
    return lay


def desenho_texto(texto, x, y, tamanho=14, cor="#000000", fonte="Sans", negrito=False, largura=None):
    def f(cr, _w, _h):
        cr.set_source_rgb(*_cor(cor))
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, _layout(cr, texto, tamanho, fonte, negrito, largura))
    return f


def _superficie_imagem(caminho):
    """cairo.ImageSurface de qualquer imagem (PNG direto; outros formatos pelo Pillow)."""
    try:
        return cairo.ImageSurface.create_from_png(caminho)
    except Exception:
        from PIL import Image
        with Image.open(caminho) as im:
            buf = io.BytesIO()
            im.convert("RGBA").save(buf, "PNG")
        buf.seek(0)
        return cairo.ImageSurface.create_from_png(buf)


def desenho_imagem(caminho, x, y, largura, altura, manter=True):
    img = _superficie_imagem(caminho)

    def f(cr, _w, _h):
        iw, ih = img.get_width(), img.get_height()
        sx, sy = largura / iw, altura / ih
        ox, oy = x, y
        if manter:
            s = min(sx, sy)
            ox, oy = x + (largura - iw * s) / 2, y + (altura - ih * s) / 2
            sx = sy = s
        cr.save()
        cr.translate(ox, oy)
        cr.scale(sx, sy)
        cr.set_source_surface(img, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BEST)
        cr.paint()
        cr.restore()
    return f


def desenho_tracos(tracos, x, y, largura, altura, cor="#0c1a42", espessura=2.0, caixa=None):
    """Assinatura desenhada: `tracos` = listas de pontos (no espaço `caixa` = (w, h) do quadro onde
    foi desenhada), encaixada no retângulo (x, y, largura, altura) sem distorcer. Vetorial."""
    pts = [p for t in tracos for p in t]
    if not pts:
        return lambda *_: None
    if caixa is None:
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    else:
        x0, y0, x1, y1 = 0, 0, caixa[0], caixa[1]
    bw, bh = max(x1 - x0, 1), max(y1 - y0, 1)
    s = min(largura / bw, altura / bh)
    ox, oy = x + (largura - bw * s) / 2, y + (altura - bh * s) / 2

    def f(cr, _w, _h):
        cr.set_source_rgb(*_cor(cor))
        cr.set_line_width(espessura)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for t in tracos:
            if not t:
                continue
            cr.move_to(ox + (t[0][0] - x0) * s, oy + (t[0][1] - y0) * s)
            for px, py in t[1:]:
                cr.line_to(ox + (px - x0) * s, oy + (py - y0) * s)
            if len(t) == 1:
                cr.rel_line_to(0.1, 0)
            cr.stroke()
    return f


def marca_dagua(origem, destino, texto, paginas=None, tamanho=0, cor="#c0392b", opacidade=0.18, angulo=45):
    import math
    n = numero_de_paginas(origem)
    sel = range(n) if paginas is None else paginas

    def f(cr, w, h):
        t = tamanho or max(18, min(w, h) / max(4, len(texto) * 0.55))
        lay = _layout(cr, texto, t, negrito=True)
        _i, log = lay.get_pixel_extents()
        cr.save()
        cr.translate(w / 2, h / 2)
        cr.rotate(-math.radians(angulo))
        cr.translate(-log.width / 2, -log.height / 2)
        r, g, b = _cor(cor)
        cr.set_source_rgba(r, g, b, opacidade)
        PangoCairo.show_layout(cr, lay)
        cr.restore()
    carimbar(origem, destino, {i: f for i in sel})


POSICOES = ("baixo-centro", "baixo-direita", "baixo-esquerda", "cima-centro", "cima-direita", "cima-esquerda")


def numerar(origem, destino, formato="{n}", posicao="baixo-centro", inicio=1, tamanho=10,
            cor="#333333", paginas=None, margem=24):
    """`formato`: '{n}', 'Página {n} de {total}', '{n}/{total}'..."""
    n = numero_de_paginas(origem)
    sel = list(range(n)) if paginas is None else list(paginas)
    total = len(sel) + inicio - 1
    desenhos = {}
    for k, i in enumerate(sel):
        texto = formato.replace("{n}", str(k + inicio)).replace("{total}", str(total))

        def f(cr, w, h, texto=texto):
            lay = _layout(cr, texto, tamanho)
            _i, log = lay.get_pixel_extents()
            vert, horiz = posicao.split("-")
            x = {"esquerda": margem, "centro": (w - log.width) / 2, "direita": w - margem - log.width}[horiz]
            y = margem if vert == "cima" else h - margem - log.height
            cr.set_source_rgb(*_cor(cor))
            cr.move_to(x, y)
            PangoCairo.show_layout(cr, lay)
        desenhos[i] = f
    carimbar(origem, destino, desenhos)


# ------------------------------------------------------------------ anotações e formulários (Poppler)
def _cor_poppler(c):
    r, g, b = _cor(c)
    cor = Poppler.Color()
    cor.red, cor.green, cor.blue = int(r * 65535), int(g * 65535), int(b * 65535)
    return cor


def _ret(h, x1, y1, x2, y2):
    """Retângulo visual de cima para baixo -> Poppler (visual, de baixo para cima)."""
    r = Poppler.Rectangle()
    r.x1, r.x2 = min(x1, x2), max(x1, x2)
    r.y1, r.y2 = h - max(y1, y2), h - min(y1, y2)
    return r


def _ponto(h, x, y):
    p = Poppler.Point()
    p.x, p.y = x, h - y
    return p


class TextoDaPagina:
    """Letras da página com a posição de cada uma (visual, de cima para baixo). A seleção segue a ordem
    de leitura, como no Okular: do caractere mais perto do começo do arraste até o mais perto do fim."""

    def __init__(self, pagina):
        self.texto = pagina.get_text() or ""
        ok, rets = pagina.get_text_layout()
        self.rets = [(r.x1, r.y1, r.x2, r.y2) for r in rets] if ok and rets else []
        if len(self.rets) != len(self.texto):     # não bate (raro): sem seleção por letra
            n = min(len(self.rets), len(self.texto))
            self.rets, self.texto = self.rets[:n], self.texto[:n]

    def _mais_perto(self, x, y):
        melhor, dist = None, None
        for i, (x1, y1, x2, y2) in enumerate(self.rets):
            if self.texto[i] == "\n":
                continue
            dx = max(x1 - x, 0, x - x2)
            dy = max(y1 - y, 0, y - y2)
            d = dx * dx + dy * dy * 4          # a distância vertical pesa mais: fica na mesma linha
            if dist is None or d < dist:
                melhor, dist = i, d
        return melhor

    def intervalo(self, x1, y1, x2, y2):
        a, b = self._mais_perto(x1, y1), self._mais_perto(x2, y2)
        if a is None or b is None:
            return None
        return (a, b) if a <= b else (b, a)

    def retangulos(self, x1, y1, x2, y2):
        iv = self.intervalo(x1, y1, x2, y2)
        if iv is None:
            return []
        linhas = []
        for i in range(iv[0], iv[1] + 1):
            if self.texto[i] == "\n":
                continue
            r = self.rets[i]
            if r[2] - r[0] <= 0:
                continue
            if linhas:
                u = linhas[-1]
                alt = max(u[3] - u[1], 1)
                if abs((r[1] + r[3]) / 2 - (u[1] + u[3]) / 2) < alt * 0.5 and r[0] >= u[0] - 1:
                    linhas[-1] = (u[0], min(u[1], r[1]), max(u[2], r[2]), max(u[3], r[3]))
                    continue
            linhas.append(r)
        return linhas

    def selecionado(self, x1, y1, x2, y2):
        iv = self.intervalo(x1, y1, x2, y2)
        return "" if iv is None else self.texto[iv[0]:iv[1] + 1]

    def palavra(self, x, y):
        """Retângulos e texto da palavra sob o ponto (duplo clique)."""
        i = self._mais_perto(x, y)
        if i is None:
            return [], ""
        a = b = i
        while a > 0 and self.texto[a - 1].isalnum():
            a -= 1
        while b < len(self.texto) - 1 and self.texto[b + 1].isalnum():
            b += 1
        r = [self.rets[k] for k in range(a, b + 1)]
        return [(min(x[0] for x in r), min(x[1] for x in r), max(x[2] for x in r), max(x[3] for x in r))], \
            self.texto[a:b + 1]


def retangulos_do_texto(pagina, x1, y1, x2, y2):
    return TextoDaPagina(pagina).retangulos(x1, y1, x2, y2)


def texto_selecionado(pagina, x1, y1, x2, y2):
    return TextoDaPagina(pagina).selecionado(x1, y1, x2, y2)


def anotar(origem, destino, pagina, tipo, dados, senha=None):
    """Anotação nova (editável depois em qualquer leitor). Tipos e dados (visuais, em pontos):
      realce/sublinhado/tachado  {"retangulos": [(x1,y1,x2,y2), ...]}
      nota          {"x", "y", "texto"}
      texto_livre   {"ret": (x1,y1,x2,y2), "texto", "tamanho"}
      tinta         {"tracos": [[(x,y),...], ...], "espessura"}
      retangulo     {"ret": (...), "espessura", "preencher": cor ou None}
      elipse        {"ret": (...), "espessura"}
      seta          {"de": (x,y), "para": (x,y), "espessura"}
    `dados["cor"]` (#rrggbb) e `dados["opacidade"]` valem para todos."""
    import math
    doc = abrir_poppler(origem, senha)
    pg = doc.get_page(pagina)
    _w, h = pg.get_size()
    cor = dados.get("cor") or {"realce": "#ffd84a", "nota": "#f6b800"}.get(tipo, "#d0312d")
    esp = float(dados.get("espessura", 2))

    def borda(a):
        a.set_border_width(esp) if hasattr(a, "set_border_width") else None

    if tipo in TIPOS_TEXTO:
        rets = dados["retangulos"]
        if not rets:
            raise ValueError("nenhum texto marcado")
        quads = []
        for x1, y1, x2, y2 in rets:
            q = Poppler.Quadrilateral()
            q.p1, q.p2 = _ponto(h, x1, y1), _ponto(h, x2, y1)
            q.p3, q.p4 = _ponto(h, x1, y2), _ponto(h, x2, y2)
            quads.append(q)
        caixa = _ret(h, min(r[0] for r in rets), min(r[1] for r in rets),
                     max(r[2] for r in rets), max(r[3] for r in rets))
        novo = {"realce": Poppler.AnnotTextMarkup.new_highlight, "sublinhado": Poppler.AnnotTextMarkup.new_underline,
                "tachado": Poppler.AnnotTextMarkup.new_strikeout}[tipo]
        a = novo(doc, caixa, quads)
    elif tipo == "nota":
        x, y = dados["x"], dados["y"]
        a = Poppler.AnnotText.new(doc, _ret(h, x, y, x + 20, y + 20))
        a.set_contents(dados.get("texto", ""))
        a.set_icon("Note")
    elif tipo == "texto_livre":
        a = Poppler.AnnotFreeText.new(doc, _ret(h, *dados["ret"]))
        a.set_contents(dados.get("texto", ""))
        fd = Poppler.FontDescription.new("Sans")
        fd.size_pt = float(dados.get("tamanho", 12))
        a.set_font_desc(fd)
        a.set_font_color(_cor_poppler(cor))
        cor = dados.get("fundo") or "#ffffff"
        a.set_border_width(0)
    elif tipo in ("tinta", "seta"):
        # o Poppler GI não deixa montar a lista de traços (Poppler.Path sem anotação de vetor):
        # a anotação de tinta vai pelo pikepdf, com aparência própria
        if tipo == "seta":
            (x1, y1), (x2, y2) = dados["de"], dados["para"]
            ang = math.atan2(y2 - y1, x2 - x1)
            ponta = max(8.0, esp * 4)
            tracos = [[(x1, y1), (x2, y2)],
                      [(x2 - ponta * math.cos(ang - 0.45), y2 - ponta * math.sin(ang - 0.45)), (x2, y2),
                       (x2 - ponta * math.cos(ang + 0.45), y2 - ponta * math.sin(ang + 0.45))]]
        else:
            tracos = [t for t in dados["tracos"] if t]
        _tinta(origem, destino, pagina, tracos, cor, esp, float(dados.get("opacidade", 1)), senha,
               "Seta" if tipo == "seta" else "")
        return
    elif tipo in ("retangulo", "elipse"):
        classe = Poppler.AnnotSquare if tipo == "retangulo" else Poppler.AnnotCircle
        a = classe.new(doc, _ret(h, *dados["ret"]))
        a.set_border_width(esp)
        if dados.get("preencher"):
            a.set_interior_color(_cor_poppler(dados["preencher"]))
    else:
        raise ValueError(f"tipo desconhecido: {tipo}")
    a.set_color(_cor_poppler(cor))
    if "opacidade" in dados and hasattr(a, "set_opacity"):
        a.set_opacity(float(dados["opacidade"]))
    if hasattr(a, "set_label"):
        a.set_label(os.environ.get("USER", ""))
    pg.add_annot(a)
    if not doc.save(uri(destino)):
        raise RuntimeError("o Poppler não conseguiu gravar o PDF")


def _visual_para_pdf(pg, rot):
    """Função (u, v) visual de cima para baixo -> (X, Y) do espaço da página sem giro (pikepdf)."""
    cx = [float(x) for x in pg.cropbox]
    w, h = cx[2] - cx[0], cx[3] - cx[1]
    m = _matriz_visual(rot, w, h)

    def f(u, v):
        x, y = m.transform_point(u, v)
        return cx[0] + x, cx[3] - y
    return f


def _tinta(origem, destino, pagina, tracos, cor, esp, opacidade, senha, assunto=""):
    import datetime
    pk = _pk()
    with pk.open(origem, password=senha or "") as pdf:
        pg = pdf.pages[pagina]
        conv = _visual_para_pdf(pg, int(pg.obj.get("/Rotate", 0)))
        pts = [[conv(x, y) for x, y in t] for t in tracos]
        todos = [p for t in pts for p in t]
        m = esp + 2
        ret = [min(p[0] for p in todos) - m, min(p[1] for p in todos) - m,
               max(p[0] for p in todos) + m, max(p[1] for p in todos) + m]
        r, g, b = _cor(cor)
        cmd = [f"{r:.3f} {g:.3f} {b:.3f} RG {esp:.2f} w 1 J 1 j"]
        if opacidade < 1:
            cmd.insert(0, "/GS0 gs")
        for t in pts:
            cmd.append(f"{t[0][0]:.2f} {t[0][1]:.2f} m")
            for x, y in (t[1:] or [(t[0][0] + 0.1, t[0][1])]):
                cmd.append(f"{x:.2f} {y:.2f} l")
            cmd.append("S")
        recursos = pk.Dictionary()
        if opacidade < 1:
            recursos.ExtGState = pk.Dictionary(GS0=pk.Dictionary(Type=pk.Name.ExtGState, CA=opacidade))
        ap = pdf.make_stream(" ".join(cmd).encode(), Type=pk.Name.XObject, Subtype=pk.Name.Form,
                             BBox=ret, Resources=recursos)
        agora = datetime.datetime.now().strftime("D:%Y%m%d%H%M%S")
        annot = pk.Dictionary(
            Type=pk.Name.Annot, Subtype=pk.Name.Ink, Rect=ret, F=4, P=pg.obj,
            InkList=pk.Array([pk.Array([c for p in t for c in p]) for t in pts]),
            C=[r, g, b], BS=pk.Dictionary(W=esp, S=pk.Name.S), CA=opacidade, M=pk.String(agora),
            T=pk.String(os.environ.get("USER", "")), AP=pk.Dictionary(N=ap))
        if assunto:
            annot.Subj = pk.String(assunto)
        if "/Annots" not in pg.obj:
            pg.obj.Annots = pdf.make_indirect(pk.Array())
        pg.obj.Annots.append(pdf.make_indirect(annot))
        pdf.save(destino)


NOMES_ANOTACAO = {
    Poppler.AnnotType.HIGHLIGHT: "Realce", Poppler.AnnotType.UNDERLINE: "Sublinhado",
    Poppler.AnnotType.STRIKE_OUT: "Tachado", Poppler.AnnotType.SQUIGGLY: "Ondulado",
    Poppler.AnnotType.TEXT: "Nota", Poppler.AnnotType.FREE_TEXT: "Texto livre", Poppler.AnnotType.INK: "Desenho",
    Poppler.AnnotType.SQUARE: "Retângulo", Poppler.AnnotType.CIRCLE: "Elipse", Poppler.AnnotType.LINE: "Linha",
    Poppler.AnnotType.STAMP: "Carimbo", Poppler.AnnotType.POLYGON: "Polígono", Poppler.AnnotType.POLY_LINE: "Linha",
}


def anotacoes(pagina):
    """[(tipo, nome, conteudo, (x1,y1,x2,y2) visual de cima para baixo)] das anotações editáveis."""
    _w, h = pagina.get_size()
    saida = []
    for m in pagina.get_annot_mapping():
        t = m.annot.get_annot_type()
        if t not in NOMES_ANOTACAO:
            continue
        a = m.area
        saida.append((t, NOMES_ANOTACAO[t], m.annot.get_contents() or "", (a.x1, h - a.y2, a.x2, h - a.y1)))
    return saida


def remover_anotacao(origem, destino, pagina, indice, senha=None):
    """`indice` na lista de `anotacoes(pagina)`."""
    doc = abrir_poppler(origem, senha)
    pg = doc.get_page(pagina)
    lista = [m.annot for m in pg.get_annot_mapping() if m.annot.get_annot_type() in NOMES_ANOTACAO]
    pg.remove_annot(lista[indice])
    if not doc.save(uri(destino)):
        raise RuntimeError("o Poppler não conseguiu gravar o PDF")


def editar_anotacao(origem, destino, pagina, indice, texto, senha=None):
    doc = abrir_poppler(origem, senha)
    pg = doc.get_page(pagina)
    lista = [m.annot for m in pg.get_annot_mapping() if m.annot.get_annot_type() in NOMES_ANOTACAO]
    lista[indice].set_contents(texto)
    if not doc.save(uri(destino)):
        raise RuntimeError("o Poppler não conseguiu gravar o PDF")


def campos(pagina):
    """[(id, tipo, nome, valor, (x1,y1,x2,y2) visual de cima para baixo, extra)] dos campos de formulário.
    tipo: 'texto', 'caixa' (marcar), 'botao', 'escolha', 'assinatura'; extra: opções da escolha."""
    _w, h = pagina.get_size()
    saida = []
    for m in pagina.get_form_field_mapping():
        f = m.field
        a = m.area
        ret = (a.x1, h - a.y2, a.x2, h - a.y1)
        t = f.get_field_type()
        extra = None
        if t == Poppler.FormFieldType.TEXT:
            tipo, valor = "texto", f.text_get_text() or ""
            extra = {"multilinha": f.text_get_text_type() == Poppler.FormTextType.MULTILINE}
        elif t == Poppler.FormFieldType.BUTTON:
            bt = f.button_get_button_type()
            tipo = "botao" if bt == Poppler.FormButtonType.PUSH else "caixa"
            valor = f.button_get_state()
        elif t == Poppler.FormFieldType.CHOICE:
            tipo = "escolha"
            extra = [f.choice_get_item(k) for k in range(f.choice_get_n_items())]
            valor = next((k for k in range(len(extra)) if f.choice_is_item_selected(k)), -1)
        elif t == Poppler.FormFieldType.SIGNATURE:
            tipo, valor = "assinatura", None
        else:
            continue
        saida.append((f.get_id(), tipo, f.get_name() or f.get_partial_name() or "", valor, ret, extra))
    return saida


def preencher(origem, destino, valores, senha=None):
    """`valores`: {id do campo: texto (campo de texto), bool (caixa), índice (escolha)}."""
    doc = abrir_poppler(origem, senha)
    for fid, v in valores.items():
        f = doc.get_form_field(fid)
        if f is None:
            raise KeyError(f"campo {fid} não existe")
        t = f.get_field_type()
        if t == Poppler.FormFieldType.TEXT:
            f.text_set_text(str(v))
        elif t == Poppler.FormFieldType.BUTTON:
            f.button_set_state(bool(v))
        elif t == Poppler.FormFieldType.CHOICE:
            f.choice_unselect_all()
            if int(v) >= 0:
                f.choice_select_item(int(v))
    if not doc.save(uri(destino)):
        raise RuntimeError("o Poppler não conseguiu gravar o PDF")


# ------------------------------------------------------------------ imagens, compressão, OCR, metadados
def renderizar(pagina, escala, fundo=True):
    """cairo.ImageSurface da página (escala 1 = 72 dpi)."""
    w, h = pagina.get_size()
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32 if not fundo else cairo.FORMAT_RGB24,
                             max(1, int(w * escala)), max(1, int(h * escala)))
    cr = cairo.Context(sup)
    if fundo:
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
    cr.scale(escala, escala)
    pagina.render(cr)
    return sup


def exportar_imagens(origem, pasta, paginas=None, dpi=150, formato="png", senha=None, progresso=None, base=None):
    doc = abrir_poppler(origem, senha)
    n = doc.get_n_pages()
    sel = list(range(n)) if paginas is None else list(paginas)
    base = base or os.path.splitext(os.path.basename(origem))[0]
    os.makedirs(pasta, exist_ok=True)
    saida = []
    for k, i in enumerate(sel):
        sup = renderizar(doc.get_page(i), dpi / 72)
        nome = os.path.join(pasta, f"{base}-pagina-{i + 1:03d}.{'jpg' if formato == 'jpg' else 'png'}")
        if formato == "jpg":
            from PIL import Image
            im = Image.frombuffer("RGBA", (sup.get_width(), sup.get_height()), bytes(sup.get_data()),
                                  "raw", "BGRA", sup.get_stride(), 1)
            im.convert("RGB").save(nome, "JPEG", quality=90, dpi=(dpi, dpi))
        else:
            sup.write_to_png(nome)
        saida.append(nome)
        if progresso:
            progresso((k + 1) / len(sel))
    return saida


NIVEIS = {"forte": "/screen", "media": "/ebook", "leve": "/printer"}


def comprimir(origem, destino, nivel="media"):
    """Ghostscript. Devolve (tamanho antes, tamanho depois). Se não ganhar nada, mantém o original."""
    gs = shutil.which("gs")
    if not gs:
        raise RuntimeError("ghostscript (gs) não está instalado")
    tmp = destino + ".gs.pdf"
    # pela entrada e saída padrão: o perfil do AppArmor do gs (Ubuntu) só deixa ele abrir arquivos na
    # pasta pessoal, em /mnt e /media — um PDF num disco em /run/media falharia
    cmd = [gs, "-q", "-sstdout=%stderr", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
           "-dCompatibilityLevel=1.6", f"-dPDFSETTINGS={NIVEIS.get(nivel, '/ebook')}",
           "-dDetectDuplicateImages=true", "-dCompressFonts=true", "-sOutputFile=-", "-"]
    with open(origem, "rb") as ent, open(tmp, "wb") as sai:
        r = subprocess.run(cmd, stdin=ent, stdout=sai, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0 or os.path.getsize(tmp) < 64:
        os.unlink(tmp)
        raise RuntimeError("ghostscript falhou: " + (r.stderr.strip()[-400:] or str(r.returncode)))
    antes, depois = os.path.getsize(origem), os.path.getsize(tmp)
    if depois < antes:
        os.replace(tmp, destino)
    else:
        os.unlink(tmp)
        shutil.copyfile(origem, destino)
        depois = antes
    return antes, depois


def idiomas_ocr():
    try:
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [l.strip() for l in r.stdout.splitlines()[1:] if l.strip() and l.strip() != "osd"]


def ocr_disponivel():
    return bool(shutil.which("ocrmypdf") or shutil.which("tesseract"))


def ocr(origem, destino, idioma="por+eng", progresso=None, usar_ocrmypdf=True):
    """Torna o PDF pesquisável: texto invisível por cima das páginas digitalizadas (as que já têm texto
    ficam como estão). ocrmypdf se houver; senão, tesseract página por página."""
    disp = idiomas_ocr()
    langs = "+".join(l for l in idioma.split("+") if l in disp) or (disp[0] if disp else "eng")
    if usar_ocrmypdf and shutil.which("ocrmypdf"):
        r = subprocess.run(["ocrmypdf", "--skip-text", "-l", langs, "--output-type", "pdf", origem, destino],
                           capture_output=True, text=True)
        if r.returncode in (0, 6):     # 6 = já tinha texto
            if r.returncode == 6:
                shutil.copyfile(origem, destino)
            return -1
        raise RuntimeError("ocrmypdf falhou: " + r.stderr.strip()[-400:])
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract não está instalado")
    doc = abrir_poppler(origem)
    n = doc.get_n_pages()
    pk = _pk()
    feitas = 0
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(destino))) as tmp, pk.open(origem) as pdf:
        camadas = []
        for i in range(n):
            pg = doc.get_page(i)
            if (pg.get_text() or "").strip():
                camadas.append(None)
            else:
                png = os.path.join(tmp, f"p{i}.png")
                renderizar(pg, 300 / 72).write_to_png(png)
                base = os.path.join(tmp, f"p{i}")
                r = subprocess.run(["tesseract", png, base, "--dpi", "300", "-l", langs, "-c", "textonly_pdf=1",
                                    "pdf"], capture_output=True, text=True)
                if r.returncode != 0 or not os.path.exists(base + ".pdf"):
                    raise RuntimeError("tesseract falhou: " + r.stderr.strip()[-300:])
                camadas.append(base + ".pdf")
                feitas += 1
            if progresso:
                progresso((i + 1) / n)
        abertos = []
        try:
            for i, c in enumerate(camadas):
                if c:
                    o = pk.open(c)
                    abertos.append(o)
                    pdf.pages[i].add_overlay(o.pages[0], pk.Rectangle(*[float(x) for x in pdf.pages[i].cropbox]))
            pdf.save(destino)
        finally:
            for o in abertos:
                o.close()
    return feitas


CAMPOS_META = (("/Title", "Título"), ("/Author", "Autor"), ("/Subject", "Assunto"), ("/Keywords", "Palavras-chave"),
               ("/Creator", "Criado com"), ("/Producer", "Produtor"))


def ler_metadados(origem):
    with _pk().open(origem) as pdf:
        info = pdf.docinfo
        return {k: str(info.get(k, "")) for k, _n in CAMPOS_META}


def gravar_metadados(origem, destino, valores):
    pk = _pk()
    with pk.open(origem) as pdf:
        for k, _n in CAMPOS_META:
            v = (valores.get(k) or "").strip()
            if v:
                pdf.docinfo[k] = pk.String(v)
            elif k in pdf.docinfo:
                del pdf.docinfo[k]
        try:
            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                meta.load_from_docinfo(pdf.docinfo, delete_missing=True)
        except Exception:
            pass
        pdf.save(destino)
