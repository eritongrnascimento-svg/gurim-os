"""Acha emojis e ícones no meio do texto de uma captura.

O leitor de texto só conhece letras: um emoji vira "&" e um ícone de pasta vira "P3". Aqui cada figura é achada
na imagem. A que combina com um emoji da fonte do sistema volta como emoji; as outras são ícones e são descartadas.
As figuras são apagadas da foto antes da leitura final, para não estragar as palavras vizinhas.
"""
from __future__ import annotations

import functools
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

LISTA = Path(__file__).with_name("emojis.txt")
FONTE = "Noto Color Emoji"
LADO, COLUNAS = 24, 64
_SUAVE = ImageFilter.GaussianBlur(1.0)   # a figura pequena da tela é menos nítida que o modelo
PARECE = 15.5            # diferença até a qual a figura no meio do texto é o emoji
PARECE_SOZINHO = 9.5    # no começo da linha ou longe do texto, onde ícone é comum, a exigência é maior
_NUMERO = re.compile(r"[(\[]?[+\-–R$€£#]*\d[\d.,:/hx%ºª°\-]*[)\],.;:!?%]*$")
_ITEM = re.compile(r"\w{1,2}[).:]$")
_SINAIS = frozenset("-–—&+=•/:;,.!?%…*()")
# amostras de cor e botões redondos são iguais a estes: só valem encostados numa palavra
_LISOS = frozenset("🟥🟧🟨🟩🟦🟪🟫🔴🟠🟡🟢🔵🟣🟤⚫⚪🔶🔷🔸🔹🔺🔻🔲🔳🔘🛑")
_LETRAS_SOLTAS = frozenset("aeoéàyiáóòh")


@dataclass(frozen=True)
class Figura:
    caixa: tuple[int, int, int, int]
    emoji: str = ""       # vazio: ícone, que não entra no texto


# ------------------------------------------------------------------ modelos dos emojis
def _desenhar_modelos(emojis: list[str]) -> Image.Image:
    import cairo
    import gi

    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo

    linhas = math.ceil(len(emojis) / COLUNAS)
    folha = Image.new("RGBA", (COLUNAS * LADO, linhas * LADO))
    fonte = Pango.FontDescription(FONTE)
    fonte.set_absolute_size(64 * Pango.SCALE)
    for n, e in enumerate(emojis):
        sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, 120, 120)
        cr = cairo.Context(sup)
        cr.move_to(16, 12)
        p = PangoCairo.create_layout(cr)
        p.set_font_description(fonte)
        p.set_text(e, -1)
        PangoCairo.show_layout(cr, p)
        im = Image.frombuffer("RGBa", (120, 120), bytes(sup.get_data()), "raw", "BGRa", sup.get_stride(), 1)
        caixa = im.getchannel(3).getbbox()
        if caixa is None:
            continue
        im = _encaixar(im.crop(caixa), (0, 0, 0, 0))
        folha.paste(im.convert("RGBA"), (n % COLUNAS * LADO, n // COLUNAS * LADO))
    return folha


def _encaixar(im: Image.Image, fundo) -> Image.Image:
    """Leva a figura para o quadrado do modelo, sem deformar."""
    e = LADO / max(im.size)
    w, h = max(1, round(im.width * e)), max(1, round(im.height * e))
    quadro = Image.new(im.mode, (LADO, LADO), fundo)
    quadro.paste(im.resize((w, h), Image.Resampling.LANCZOS if e > 1 else Image.Resampling.BOX),
                 ((LADO - w) // 2, (LADO - h) // 2))
    return quadro


@functools.lru_cache(maxsize=1)
def _modelos() -> tuple[list[str], Image.Image] | None:
    """A folha é desenhada uma vez, com a fonte do sistema, e fica guardada no cache do usuário."""
    try:
        import gi

        gi.require_version("PangoCairo", "1.0")
        from gi.repository import PangoCairo

        familia = next((f for f in PangoCairo.FontMap.get_default().list_families() if f.get_name() == FONTE), None)
        if familia is None:
            return None
        emojis = LISTA.read_text(encoding="utf-8").split()
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "gurim-captura"
        fontes = [p.stat() for p in Path("/usr/share/fonts/truetype/noto").glob("NotoColorEmoji*.ttf")]
        marca = "-".join(str(int(x)) for f in fontes for x in (f.st_size, f.st_mtime)) or "0"
        arquivo = base / f"emojis-{LADO}-{len(emojis)}-{marca}.png"
        tamanho = (COLUNAS * LADO, math.ceil(len(emojis) / COLUNAS) * LADO)
        try:
            with Image.open(arquivo) as guardada:
                folha = guardada.convert("RGBA")
            if folha.size == tamanho:
                return emojis, folha
        except OSError:
            pass
        folha = _desenhar_modelos(emojis)
        try:
            base.mkdir(parents=True, exist_ok=True)
            for velho in base.glob("emojis-*.png"):
                velho.unlink(missing_ok=True)
            provisorio = arquivo.with_suffix(f".{os.getpid()}.tmp")
            folha.save(provisorio, "PNG", compress_level=3)
            provisorio.replace(arquivo)
        except OSError:
            pass
        return emojis, folha
    except Exception:
        return None


@functools.lru_cache(maxsize=16)
def _folha_sobre(fundo: tuple[int, int, int]):
    """Os modelos pintados sobre a cor de fundo da captura, e a força do desenho de cada um."""
    m = _modelos()
    if m is None:
        return None
    base = Image.new("RGBA", m[1].size, (*fundo, 255))
    folha = Image.alpha_composite(base, m[1]).convert("RGB").filter(_SUAVE)
    return folha, _medias(folha, Image.new("RGB", folha.size, fundo))


def _medias(a: Image.Image, b: Image.Image) -> list[float]:
    """A diferença média entre as duas imagens em cada quadrado de LADO pontos."""
    soma = ImageChops.difference(a, b).convert("L", (1 / 3, 1 / 3, 1 / 3, 0)).convert("F")
    return list(memoryview(soma.resize((a.width // LADO, a.height // LADO), Image.Resampling.BOX).tobytes()).cast("f"))


def combinar(im: Image.Image, fundo: tuple[int, int, int]) -> tuple[str, float]:
    """O emoji mais parecido com a figura, e a diferença (0 igual, 100 nada a ver)."""
    # a beirada clara de um emoji some no fundo branco: vale o melhor de dois recortes
    fora = _combinar(im, fundo)
    caixa = _tinta(im, fundo, 48).getbbox()
    if caixa is None or caixa == (0, 0, *im.size):
        return fora
    dentro = _combinar(im.crop(caixa), fundo)
    return min(fora, dentro, key=lambda r: r[1])


def _combinar(im: Image.Image, fundo: tuple[int, int, int]) -> tuple[str, float]:
    pronta = _folha_sobre(fundo)
    if pronta is None or min(im.size) < 6:
        return "", 255.0
    folha, forcas = pronta
    peca = _encaixar(im, fundo).filter(_SUAVE)
    forca = _medias(peca, Image.new("RGB", peca.size, fundo))[0]
    lado_a_lado = Image.new("RGB", folha.size)
    faixa = Image.new("RGB", (folha.width, LADO))
    for x in range(COLUNAS):
        faixa.paste(peca, (x * LADO, 0))
    for y in range(folha.height // LADO):
        lado_a_lado.paste(faixa, (0, y * LADO))
    emojis = _modelos()[0]        # a última fileira da folha pode ter casas vazias: não contam
    valores = [100 * d / (f + forca + 4) for d, f, _e in zip(_medias(folha, lado_a_lado), forcas, emojis)]
    menor = min(valores)      # entre quase iguais, vale o que vem antes na lista, que é o mais comum
    n = next(i for i, x in enumerate(valores) if x <= menor * 1.06 + 0.2)
    return emojis[n], valores[n]


# ------------------------------------------------------------------ figuras na imagem
def fundo_de(im: Image.Image) -> tuple[int, int, int]:
    cores = im.getcolors(im.width * im.height)
    return max(cores)[1] if cores else (255, 255, 255)


def _liso(im: Image.Image) -> bool:
    """Em cima de uma foto ou de um degradê não dá para separar a figura do fundo."""
    cores = im.getcolors(im.width * im.height)
    return bool(cores) and max(cores)[0] > 0.15 * im.width * im.height


def _tinta(im: Image.Image, fundo, corte: int = 16) -> Image.Image:
    """Branco onde há desenho, preto no fundo."""
    r, g, b = ImageChops.difference(im, Image.new("RGB", im.size, fundo)).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > corte else 0)


def vazia(im: Image.Image) -> bool:
    return min(im.size) < 1 or _tinta(im, fundo_de(im), 36).getbbox() is None


def _trechos(tinta: Image.Image, em_pe: bool = False) -> list[tuple[int, int]]:
    """Onde há tinta ao longo da largura (ou da altura)."""
    tam = (1, tinta.height) if em_pe else (tinta.width, 1)
    f = tinta.convert("F").resize(tam, Image.Resampling.BOX).tobytes()
    saida, inicio = [], None
    for i, v in enumerate(memoryview(f).cast("f")):
        if v > 0 and inicio is None:
            inicio = i
        elif v <= 0 and inicio is not None:
            saida.append((inicio, i))
            inicio = None
    if inicio is not None:
        saida.append((inicio, tam[1] if em_pe else tam[0]))
    return saida


def _colorida(im: Image.Image, fundo, letra) -> bool:
    """Tem cor que não é nem o fundo, nem a letra, nem a mistura dos dois?"""
    eixo = [a - b for a, b in zip(letra, fundo)]
    n = math.sqrt(sum(v * v for v in eixo)) or 1.0
    eixo = [v / n for v in eixo]
    # a tela suaviza as letras com franjas coloridas de um ponto; juntando três pontos elas se anulam
    p = im.resize((max(1, min(8, im.width // 3)), min(12, im.height)), Image.Resampling.BOX)
    fora = tinta = 0
    for cor in p.get_flattened_data() if hasattr(p, "get_flattened_data") else p.getdata():
        d = [a - b for a, b in zip(cor, fundo)]
        forca = sum(v * v for v in d)
        if forca < 900:
            continue
        tinta += 1
        ao_longo = sum(a * b for a, b in zip(d, eixo))
        fora += forca - ao_longo * ao_longo > 1600
    return tinta > 0 and fora / tinta > 0.3


def _cor_da_letra(im: Image.Image, fundo) -> tuple[int, int, int]:
    peso: Counter = Counter()
    for n, cor in im.quantize(32).convert("RGB").getcolors(256) or []:
        peso[cor] += n * sum((a - b) ** 2 for a, b in zip(cor, fundo)) ** 1.5
    return peso.most_common(1)[0][0] if peso else (0, 0, 0)


def plausivel(texto: str, confianca: float, certa) -> bool:
    """Um pedaço curto que faz sentido sozinho: número, sinal de pontuação, palavra."""
    letras = [c for c in texto if c.isalpha()]
    if _NUMERO.match(texto):
        return confianca >= 45
    if _ITEM.match(texto):
        return confianca >= 70
    if not letras:
        return confianca >= (55 if all(c in _SINAIS for c in texto) else 80)
    if len(letras) == 1 and len(texto) <= 2:
        return confianca >= (55 if texto[0].lower() in _LETRAS_SOLTAS else 88)
    miolo = re.sub(r"^\W+|\W+$", "", texto)
    if len(letras) == 2 and not miolo.islower():
        return confianca >= 75 and (certa(miolo) or confianca >= 88)
    return confianca >= 75 or (confianca >= 30 and bool(miolo) and certa(miolo))


def _marcador(corte: Image.Image, fundo, letra, altura: int, meio: float) -> bool:
    """A bolinha cheia de uma lista."""
    w, h = corte.size
    if not (0.25 * altura <= max(w, h) <= 0.6 * altura and 0.7 <= w / h <= 1.4 and 0.35 < meio < 0.7):
        return False
    miolo = corte.crop((round(w * 0.25), round(h * 0.25), math.ceil(w * 0.75), math.ceil(h * 0.75)))
    cor = miolo.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return math.dist(cor, fundo) > 0.8 * math.dist(letra, fundo)


def _quadrado(texto: str, confianca: float, caixa) -> bool:
    """Um algarismo é mais alto que largo; um "8" quadrado e incerto é um disquete."""
    return len(texto) == 1 and texto.isdigit() and confianca < 90 and caixa[2] - caixa[0] > 0.85 * (caixa[3] - caixa[1])


def palavra(texto: str, certa) -> bool:
    """Palavra do dicionário com quatro letras ou mais: ícone nenhum vira isso por acaso."""
    miolo = re.sub(r"^\W+|\W+$", "", texto)
    return len(miolo) >= 4 and miolo.isalpha() and certa(miolo)


def _toca(a0, a1, b0, b1) -> bool:
    return min(a1, b1) - max(a0, b0) > 0


def _na_faixa(im, y0, y1, x0, x1, altura, boas, curtas) -> list[Figura]:
    """As figuras de uma linha. `boas`: palavras que ninguém toca; `curtas`: pedaços duvidosos [(xa, xb, serve, confiança, tem letra)]."""
    faixa = im.crop((x0, y0, x1, y1))
    if not _liso(faixa):
        return []
    fundo = fundo_de(faixa)
    tinta = _tinta(faixa, fundo)
    letra = _cor_da_letra(faixa.crop((max(0, boas[0][0] - x0), 0, boas[0][1] - x0, faixa.height)), fundo) if boas else \
        tuple(255 - c for c in fundo)
    pecas = []
    for a, b in _trechos(tinta):
        c = tinta.crop((a, 0, b, tinta.height)).getbbox()
        pecas.append((a, c[1], b, c[3]))
    saida, i = [], 0
    while i < len(pecas):
        melhor = None
        for k in range(i, min(i + 5, len(pecas))):      # olhos, confete: um emoji pode ter pedaços soltos
            grupo = pecas[i:k + 1]
            a, b = grupo[0][0], grupo[-1][2]
            t, f = min(g[1] for g in grupo), max(g[3] for g in grupo)
            w, h = b - a, f - t
            if w > 2.2 * altura:
                break
            if k > i and grupo[-1][0] - grupo[-2][2] > 0.25 * altura:
                break
            if max(w, h) < 0.85 * altura or not 0.5 < w / h < 2.0:
                continue
            if any(_toca(a + x0, b + x0, p0, p1) for p0, p1 in boas):
                continue
            corte = faixa.crop((a, t, b, f))
            cor = _colorida(corte, fundo, letra)
            duvida = [s for s in curtas if _toca(a + x0, b + x0, s[0], s[1])]
            if duvida and all(s[2] for s in duvida) and h < 1.25 * altura and not cor:
                continue      # letra ou número normal
            emoji, nota = combinar(corte, fundo)
            # emoji fica a um espaço da palavra; ícone fica mais longe
            lados = [*boas, *((s[0], s[1]) for s in curtas if s[2] and not _toca(a + x0, b + x0, s[0], s[1])),
                     *((g.caixa[0], g.caixa[2]) for g in saida if g.emoji)]
            perto = any(-1 <= a + x0 - p1 <= 0.6 * altura or -1 <= p0 - b - x0 <= 0.6 * altura for p0, p1 in lados)
            firme = bool(duvida) and all(s[2] and s[3] >= 90 and s[4] for s in duvida)      # uma letra colorida, talvez
            if nota > (PARECE_SOZINHO + 2 if firme and w < 0.8 * altura else PARECE if perto else PARECE_SOZINHO):
                continue
            if firme and h < 1.15 * altura or emoji[:1] in _LISOS and not perto:
                continue
            # sem cor (copo de leite, fumaça) só vale o que o leitor não entendeu e está encostado no texto
            limite = PARECE_SOZINHO + 1.5 if perto and not any(s[2] and s[4] for s in duvida) else PARECE_SOZINHO * 0.7
            if (cor or nota < limite) and (melhor is None or nota < melhor[1]):
                melhor = ((a, t, b, f), nota, emoji, k)
        if melhor is not None:
            (a, t, b, f), _n, emoji, k = melhor
            saida.append(Figura((a + x0, t + y0, b + x0, f + y0), emoji))
            i = k + 1
            continue
        a, t, b, f = pecas[i]
        w, h = b - a, f - t
        livre = not any(_toca(a + x0, b + x0, p0, p1) for p0, p1 in boas)
        if livre and w > 1.5 * h and h > 0.85 * altura:       # emojis colados um no outro
            n = max(2, round(w / (h * 1.02)))
            partes = []
            for p in range(n):
                pa, pb = a + round(w * p / n), a + round(w * (p + 1) / n)
                emoji, nota = combinar(faixa.crop((pa, t, pb, f)), fundo)
                partes.append((pa, pb, emoji, nota))
            lisa = max(c for c, _cor in faixa.crop((a, t, b, f)).getcolors(w * h)) > 0.7 * w * h      # amostra de cor
            if sum(p[3] for p in partes) / n <= PARECE and not lisa and not any(p[2][:1] in _LISOS for p in partes):
                saida += [Figura((pa + x0, t + y0, pb + x0, f + y0), e) for pa, pb, e, _n in partes]
                i += 1
                continue
        i += 1
    # o que sobrou e o leitor não entendeu é ícone
    usadas = [f.caixa for f in saida]
    palavras = sorted([*boas, *((s[0], s[1]) for s in curtas)])
    vaos = sorted(b[0] - a[1] for a, b in zip(palavras, palavras[1:]))
    normal = vaos[(len(vaos) - 1) // 2] if vaos else 0
    for a, t, b, f in pecas:
        gx0, gx1 = a + x0, b + x0
        if any(_toca(gx0, gx1, c[0], c[2]) for c in usadas) or any(_toca(gx0, gx1, p0, p1) for p0, p1 in boas):
            continue
        w, h = b - a, f - t
        duvida = [s for s in curtas if _toca(gx0, gx1, s[0], s[1])]
        ponto = _marcador(faixa.crop((a, t, b, f)), fundo, letra, altura, (t + f) / 2 / faixa.height)
        primeira = not any(p1 <= gx0 for _p0, p1 in boas) and not any(s[1] <= gx0 for s in curtas)
        sozinha = all(s[1] - s[0] <= 1.5 * w + 2 for s in duvida)      # não é o ponto de "1."
        if ponto and sozinha and primeira and any(0 < p0 - gx1 < 1.5 * altura for p0, _p1 in [*boas, *((s[0], s[1]) for s in curtas)]):
            saida.append(Figura((gx0, t + y0, gx1, f + y0), "•"))
            continue
        if any(s[2] for s in duvida) and h < (1.6 if min(s[3] for s in duvida) >= 90 else 1.35) * altura:
            continue
        # no meio da frase, com espaços normais dos dois lados, é letra mal lida: fica
        todas = [*boas, *((s[0], s[1]) for s in curtas if s not in duvida)]
        ini, fim = min([gx0, *(s[0] for s in duvida)]), max([gx1, *(s[1] for s in duvida)])
        antes = min((ini - p1 for _p0, p1 in todas if p1 <= ini + 1), default=9 * altura)
        depois = min((p0 - fim for p0, _p1 in todas if p0 >= fim - 1), default=9 * altura)
        pintada = max(w, h) >= 0.85 * altura and 0.5 < w / max(1, h) < 2 and \
            _colorida(faixa.crop((a, t, b, f)), fundo, letra)
        if h < 1.35 * altura and max(antes, depois) < max(1.3 * altura, 1.8 * normal) and not (pintada and duvida):
            continue
        alta = h > 1.2 * altura and w > 0.5 * altura
        if alta or pintada or (duvida and not any(s[2] for s in duvida)):
            saida.append(Figura((gx0, t + y0, gx1, f + y0)))
    return saida


def vao_da_palavra(im: Image.Image, caixa, letras: int, minimo: float = 0.2) -> int | None:
    """Duas palavras lidas como uma: depois de qual letra há um espaço de verdade, ou None."""
    corte = im.crop((max(0, caixa[0]), max(0, caixa[1]), min(im.width, caixa[2]), min(im.height, caixa[3])))
    if min(corte.size) < 4:
        return None
    pecas = _trechos(_tinta(corte, fundo_de(corte)))
    vaos = sorted(((b[0] - a[1], n) for n, (a, b) in enumerate(zip(pecas, pecas[1:]))), reverse=True)
    if not vaos or vaos[0][0] < max(3, minimo * corte.height) or (len(vaos) > 1 and vaos[0][0] < 1.6 * vaos[1][0]):
        return None
    n = vaos[0][1]
    if len(pecas) == letras:
        return n + 1
    return round(letras * (pecas[n][1] + pecas[n + 1][0]) / 2 / corte.width)


def procurar(im: Image.Image, linhas: list[list[tuple]], certa) -> tuple[list[Figura], Image.Image]:
    """`linhas`: cada linha lida, como [(texto, confiança, (x0, y0, x1, y1))]. Devolve as figuras e a foto sem elas."""
    im = im.convert("RGB")
    ehboa = lambda t, c: c >= 20 and palavra(t, certa) or sum(x.isalnum() for x in t) >= 4 and c >= 60 or \
        sum(x.isalnum() for x in t) in (2, 3) and c >= 88 and (certa(t.strip(".,;:!?()\"")) or t.isdigit())  # noqa: E731
    alturas = sorted(p[2][3] - p[2][1] for li in linhas for p in li if ehboa(p[0], p[1]))
    geral = alturas[len(alturas) // 2] if alturas else 0
    achadas: list[Figura] = []
    ocupadas = []
    for li in linhas:
        boas = [p for p in li if ehboa(p[0], p[1])]
        base = boas or li
        y0, y1 = min(p[2][1] for p in base), max(p[2][3] for p in base)
        if not boas and geral and y1 - y0 > 2.2 * geral:
            continue      # uma coluna de ícones que o leitor tomou por uma linha em pé
        altura = sorted(p[2][3] - p[2][1] for p in boas)[len(boas) // 2] if boas else geral or (y1 - y0)
        folga = round(0.32 * altura)
        xs = (min(p[2][0] for p in li), max(p[2][2] for p in li))
        x0, x1 = max(0, xs[0] - 3 * altura), min(im.width, xs[1] + 3 * altura)
        y0, y1 = max(0, y0 - folga), min(im.height, y1 + folga)
        ocupadas.append((y0, y1))
        curtas = [(p[2][0], p[2][2], plausivel(p[0], p[1], certa) and not _quadrado(*p), p[1], any(c.isalnum() for c in p[0])) for p in li if p not in boas]
        achadas += _na_faixa(im, y0, y1, x0, x1, altura, [(p[2][0], p[2][2]) for p in boas], curtas)
    achadas += _soltos(im, ocupadas, geral)
    # nada que encoste numa palavra bem lida, de qualquer linha, é apagado
    def cobre(f, c):
        return min(f.caixa[2], c[2]) - max(f.caixa[0], c[0]) if _toca(f.caixa[1], f.caixa[3], c[1], c[3]) else 0

    firmes = [p[2] for li in linhas for p in li if ehboa(p[0], p[1])]
    curtos = [p[2] for li in linhas for p in li if (n := sum(x.isalnum() for x in p[0])) >= 4 and p[1] >= 40 or
              n >= 2 and p[1] >= 80 and plausivel(p[0], p[1], certa)]
    juntas = [p[2] for li in linhas for p in li if palavra(p[0], certa)]      # ícone colado numa palavra
    achadas = [f for f in dict.fromkeys(achadas) if not any(cobre(f, c) > 0 for c in firmes) and
               (f.emoji or not any(cobre(f, c) > 0 for c in curtos)) and
               not any(cobre(f, c) > 0.4 * (c[2] - c[0]) for c in juntas)]
    limpa = im.copy()
    lapis = ImageDraw.Draw(limpa)
    for f in achadas:
        a, t, b, d = f.caixa
        borda = im.crop((max(0, a - 3), max(0, t - 3), min(im.width, b + 3), min(im.height, d + 3)))
        lapis.rectangle((a - 2, t - 2, b + 1, d + 1), fill=_fundo_da_borda(borda))
    return achadas, limpa


def _fundo_da_borda(im: Image.Image) -> tuple[int, int, int]:
    c: Counter = Counter()
    for lado in ((0, 0, im.width, 1), (0, im.height - 1, im.width, im.height), (0, 0, 1, im.height),
                 (im.width - 1, 0, im.width, im.height)):
        for n, cor in im.crop(lado).getcolors(4096) or []:
            c[cor] += n
    return c.most_common(1)[0][0] if c else (255, 255, 255)


def _soltos(im, ocupadas, altura) -> list[Figura]:
    """Uma mensagem só com emojis não vira linha para o leitor: procura nos vãos."""
    if not altura:
        altura = 16
    livres, y = [], 0
    for a, b in sorted(ocupadas):
        if a - y >= 0.8 * altura:
            livres.append((y, a))
        y = max(y, b)
    if im.height - y >= 0.8 * altura:
        livres.append((y, im.height))
    saida = []
    for a, b in livres:
        vao = im.crop((0, a, im.width, b))
        if not _liso(vao):
            continue
        fundo = fundo_de(vao)
        tinta = _tinta(vao, fundo)
        for t, f in _trechos(tinta, True):
            if not 0.85 * altura <= f - t <= 4 * altura:
                continue
            da_linha, pedacos = [], _trechos(tinta.crop((0, t, im.width, f)))
            for x0, x1 in pedacos:
                n = max(1, round((x1 - x0) / ((f - t) * 1.02)))
                if n > 8 or not 0.6 < (x1 - x0) / n / (f - t) < 1.6:
                    continue
                for p in range(n):
                    pa, pb = x0 + round((x1 - x0) * p / n), x0 + round((x1 - x0) * (p + 1) / n)
                    c = tinta.crop((pa, t, pb, f)).getbbox()
                    if not c:
                        continue
                    caixa = (pa + c[0], t + c[1], pa + c[2], t + c[3])
                    emoji, nota = combinar(vao.crop(caixa), fundo)
                    if nota <= PARECE_SOZINHO + 1.5 and emoji[:1] not in _LISOS:
                        da_linha.append(Figura((caixa[0], caixa[1] + a, caixa[2], caixa[3] + a), emoji))
            if len(da_linha) > 0.6 * len(pedacos):      # numa barra de botões, um ou outro parece emoji por acaso
                saida += da_linha
    return saida
