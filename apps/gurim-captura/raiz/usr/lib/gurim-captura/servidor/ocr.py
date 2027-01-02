"""Leitura do texto de uma foto com o Tesseract do sistema. Nada sai do computador."""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import statistics
import subprocess
import threading
from dataclasses import dataclass, field

from PIL import Image, ImageOps, ImageStat

from . import figuras, ortografia

NOMES = {
    "por": "Português", "eng": "Inglês", "spa": "Espanhol", "fra": "Francês", "deu": "Alemão", "ita": "Italiano",
    "nld": "Holandês", "pol": "Polonês", "rus": "Russo", "ukr": "Ucraniano", "jpn": "Japonês", "kor": "Coreano",
    "chi_sim": "Chinês simplificado", "chi_tra": "Chinês tradicional", "ara": "Árabe", "heb": "Hebraico",
    "tur": "Turco", "cat": "Catalão", "glg": "Galego", "ron": "Romeno", "swe": "Sueco", "ell": "Grego",
}
# código do Tesseract para o código do tradutor
CURTO = {
    "por": "pt", "eng": "en", "spa": "es", "fra": "fr", "deu": "de", "ita": "it", "nld": "nl", "pol": "pl",
    "rus": "ru", "ukr": "uk", "jpn": "ja", "kor": "ko", "chi_sim": "zh", "chi_tra": "zh-Hant", "ara": "ar",
    "heb": "he", "tur": "tr", "cat": "ca", "glg": "gl", "ron": "ro", "swe": "sv", "ell": "el",
}
_COMUNS = {
    "por": "de a o que e do da em um para é com não uma os no se na por mais as dos como mas ao ele das à seu sua ou quando muito nos já eu também só pelo pela até isso ela entre depois sem mesmo aos seus quem nas me esse eles você foi são está ser tem",
    "eng": "the of and to in is you that it he was for on are as with his they i at be this have from or one had by but not what all were we when your can said there use an each which she do how their if will up other about out many then them these so",
    "spa": "de la que el en y a los del se las por un para con no una su al lo como más pero sus le ya o este sí porque esta entre cuando muy sin sobre también me hasta hay donde quien desde todo nos durante todos uno les ni contra otros ese eso",
    "fra": "de la le et les des en un du une que est pour qui dans a par plus pas au sur ne se ce il sont avec son mais comme on ou si leur elle nous vous je cette aux été ces être fait sans",
    "deu": "der die und in den von zu das mit sich des auf für ist im dem nicht ein eine als auch es an werden aus er hat dass sie nach wird bei einer um am sind noch wie einem über einen so zum war haben nur oder aber vor zur bis mehr durch",
    "ita": "di e il la che in a per un è del non una i le con si da sono come al dei nel alla più anche ma ha o della gli questo se lo ci delle suo sua",
}
_COMUNS = {k: frozenset(v.split()) for k, v in _COMUNS.items()}
_LETRAS = re.compile(r"[^\W\d_]+")
BORDA = 20
RELEITURAS = 24         # cada uma custa uns 0,15 s; uma tela cheia de botões não pode demorar
_LISTA = ("-", "–", "—", "•", "*", ">", "+", "#", "$", "{", "}", "[", "(", "/", "//", "\"", "“", "R$")      # começam linha de verdade
_PONTUACAO = ",.;:!?"
FIGURA = 1000.0         # no lugar da confiança: emoji achado na imagem
_trava = threading.Lock()
_proc: subprocess.Popen | None = None


@dataclass
class Palavra:
    texto: str
    confianca: float
    inicio: int = 0
    lido: str = ""          # o que estava na foto, quando o corretor trocou
    duvida: bool = False
    figura: bool = False    # emoji achado na imagem, não lido
    sugestoes: list[str] = field(default_factory=list)


@dataclass
class Leitura:
    texto: str
    idioma: str
    confianca: int | None
    palavras: list[Palavra]


def recortar(im: Image.Image, a, b, folga: int = 8) -> Image.Image | None:
    """Recorte do parágrafo marcado. A folga evita cortar a borda das letras."""
    x1, y1 = a
    x2, y2 = b
    x, y = int(min(x1, x2)), int(min(y1, y2))
    largura, altura = int(abs(x2 - x1)), int(abs(y2 - y1))
    if largura < 8 or altura < 8:
        return None
    x0 = max(0, x - folga)
    y0 = max(0, y - folga)
    x1b = min(im.width, x + largura + folga)
    y1b = min(im.height, y + altura + folga)
    if x1b - x0 < 8 or y1b - y0 < 8:
        return None
    return im.crop((x0, y0, x1b, y1b))


def nome(codigo: str) -> str:
    return NOMES.get(codigo, codigo)


def idiomas() -> list[str]:
    """Os idiomas de leitura instalados, com o português na frente."""
    if not shutil.which("tesseract"):
        return []
    saida = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10, check=False).stdout
    achados = [x.strip() for x in saida.splitlines()[1:]]
    achados = [x for x in achados if re.fullmatch(r"[a-z]{3}(_[a-z]+)?", x) and x not in ("osd", "equ")]
    return sorted(achados, key=lambda c: (c != "por", c != "eng", nome(c)))


def preparar(im: Image.Image) -> Image.Image:
    """Letra de tela é pequena demais para o leitor: aumenta, tira a cor e deixa escuro sobre claro."""
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fundo = Image.new("RGBA", im.size, "white")
        im = Image.alpha_composite(fundo, im)
    cinza = im.convert("L")
    if ImageStat.Stat(cinza).median[0] < 128:
        cinza = ImageOps.invert(cinza)
    cinza = ImageOps.autocontrast(cinza, cutoff=1)
    escala = _escala(cinza)
    if escala > 1.1:
        cinza = cinza.resize((int(cinza.width * escala), int(cinza.height * escala)), Image.Resampling.LANCZOS)
    return ImageOps.expand(cinza, BORDA, fill=255)


def _escala(im: Image.Image) -> float:
    return min(3.0, (24_000_000 / max(1, im.width * im.height)) ** 0.5)


def _rodar(png: bytes, idioma: str, psm: int) -> str:
    global _proc
    env = {**os.environ, "OMP_THREAD_LIMIT": "2", "LC_ALL": "C.UTF-8"}
    proc = subprocess.Popen(["tesseract", "stdin", "stdout", "-l", idioma, "--psm", str(psm), "--dpi", "300", "tsv"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    with _trava:
        _proc = proc
    try:
        saida, erro = proc.communicate(png, timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise RuntimeError("A leitura demorou demais. Marque um pedaço menor da foto.") from None
    finally:
        with _trava:
            _proc = None
    if proc.returncode:
        raise RuntimeError("O leitor de texto falhou. " + erro.decode("utf-8", "replace").strip()[-200:])
    return saida.decode("utf-8", "replace")


def separar(tsv: str) -> dict[tuple, list]:
    """As palavras de cada linha: {(bloco, parágrafo, linha): [(texto, confiança, topo, base, esquerda, direita)]}."""
    linhas: dict[tuple, list] = {}
    for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        t = (r.get("text") or "").strip()
        if r.get("level") == "5" and t:
            topo, esquerda = int(r["top"]), int(r["left"])
            linhas.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append(
                (t, float(r["conf"]), topo, topo + int(r["height"]), esquerda, esquerda + int(r["width"])))
    return linhas


def montar(linhas: dict[tuple, list]) -> tuple[str, list[Palavra]]:
    """Refaz as linhas e anota onde cada palavra começa. Linha em branco só onde a foto tem um vão."""
    if not linhas:
        return "", []
    caixas = [(k[0], min(p[2] for p in v), max(p[3] for p in v)) for k, v in linhas.items()]
    altura = statistics.median(b - a for _b, a, b in caixas)
    texto, palavras = "", []
    for n, itens in enumerate(linhas.values()):
        if n:
            vao = caixas[n][1] - caixas[n - 1][2]
            coluna_nova = vao < -altura and caixas[n][0] != caixas[n - 1][0]
            texto += "\n\n" if vao > altura * 1.1 or coluna_nova else "\n"
        for m, (t, conf, *lugar) in enumerate(itens):
            figura = conf == FIGURA
            colado = m and figura and itens[m - 1][1] == FIGURA and lugar[2] - itens[m - 1][5] < altura * 0.35
            colado = colado or m and itens[m - 1][1] == FIGURA and all(c in _PONTUACAO for c in t)
            texto += " " if m and not colado else ""
            palavras.append(Palavra(t, 100 if figura else conf, len(texto), figura=figura))
            texto += t
    return texto, palavras


def media(palavras: list[Palavra]) -> int | None:
    palavras = [p for p in palavras if not p.figura]
    peso = sum(len(p.texto) for p in palavras)
    return round(sum(p.confianca * len(p.texto) for p in palavras) / peso) if peso else None


def detectar(texto: str, candidatos: list[str]) -> str:
    """O idioma pelo que se repete em cada um; no empate, pelo dicionário instalado."""
    termos = [t.lower() for t in _LETRAS.findall(texto)]
    if not termos or not candidatos:
        return ""
    amostra = [t for t in termos if len(t) > 2][:80]
    notas = {}
    for c in candidatos:
        comuns = sum(t in _COMUNS.get(c, ()) for t in termos) / len(termos)
        dic = ortografia.dicionario(c)
        certas = sum(dic.certa(t) for t in amostra) / len(amostra) if dic and amostra else 0
        notas[c] = comuns + certas
    melhor = max(candidatos, key=lambda c: notas[c])
    return melhor if notas[melhor] > 0.15 else ""


def _png(im: Image.Image) -> bytes:
    saida = io.BytesIO()
    preparar(im).save(saida, "PNG", compress_level=1)
    return saida.getvalue()


def _na_foto(linhas: dict[tuple, list], escala: float) -> list[list[tuple]]:
    """As caixas do leitor, que vê a foto ampliada, de volta aos pontos da captura."""
    f = lambda v: round((v - BORDA) / escala)  # noqa: E731
    return [[(t, c, (f(e), f(a), f(d), f(b))) for t, c, a, b, e, d in li] for li in linhas.values()]


def _refazer(im: Image.Image, linhas: dict[tuple, list], achadas: list, escala: float, idioma: str,
             certa) -> dict[tuple, list]:
    """Tira das linhas o que era figura. A palavra que saiu misturada com uma é lida de novo, sozinha, sem ela.

    O resto do texto fica exatamente como foi lido: apagar uma figura não pode mudar a leitura do que está longe.
    """
    v = lambda x: x * escala + BORDA  # noqa: E731
    f = lambda x: round((x - BORDA) / escala)  # noqa: E731
    saida, restam = {}, RELEITURAS
    for k, li in linhas.items():
        nova = []
        for p in li:
            _t, _c, topo, base, x0, x1 = p
            livre = [(x0, x1)]
            for a in achadas:
                a0, y0, a1, y1 = (v(c) for c in a.caixa)
                if min(y1, base) - max(y0, topo) < 0.3 * min(y1 - y0, base - topo):
                    continue
                livre = [q for s0, s1 in livre for q in ((s0, min(s1, a0)), (max(s0, a1), s1)) if q[1] - q[0] > 4] \
                    if any(min(a1, s1) - max(a0, s0) > 4 for s0, s1 in livre) else livre
            if livre == [(x0, x1)]:
                # um ícone colado pode ter levado o começo da palavra seguinte ("Gurim" lido "curim")
                perto = [v(a.caixa[2]) for a in achadas if not a.emoji and v(a.caixa[1]) < base and v(a.caixa[3]) > topo
                         and 0 < x0 - v(a.caixa[2]) < 1.3 * (base - topo)]
                if perto and _t.isalpha() and len(_t) > 2 and not certa(_t):
                    livre = [(max(perto) + 2, x1)]
                else:
                    nova.append(p)
                    continue
                inteira = True
            else:
                inteira = figuras.palavra(_t, certa)
            antes = len(nova)
            for s0, s1 in livre:
                if s1 - s0 < 0.25 * (base - topo):
                    continue
                corte = im.crop((max(0, f(s0) - 1), max(0, f(topo) - 3), min(im.width, f(s1) + 2), min(im.height, f(base) + 3)))
                if figuras.vazia(corte) or restam <= 0:
                    continue
                restam -= 1
                for lida in separar(_rodar(_png(corte), idioma, 7)).values():
                    e = _escala(corte) if _escala(corte) > 1.1 else 1.0
                    nova += [(t, c, topo, base, round(s0 + (a - BORDA) / e * escala), round(s0 + (b - BORDA) / e * escala))
                             for t, c, _y0, _y1, a, b in lida if c >= 40]
            novas = nova[antes:]
            if inteira and (sum(len(q[0]) for q in novas) < len(_t) * 0.8 or min(q[1] for q in novas) < _c - 5):
                nova[antes:] = [p]       # a nova leitura piorou: fica a palavra como estava
            elif not novas and _t[-1] in _PONTUACAO and len(_t) > 1 and livre and livre[-1][1] == x1 and x1 - livre[-1][0] > 4:
                nova.append((_t[-1], 80, topo, base, round(livre[-1][0]), x1))
        if nova:
            saida[k] = nova
    return saida


def _limpar(linhas: dict[tuple, list], achadas: list, escala: float, certa) -> dict[tuple, list]:
    """Tira os pedaços sem sentido que sobraram e põe cada emoji no lugar dele."""
    limpas = {}
    curta = lambda t: sum(c.isalnum() for c in t) <= 2 and not t.strip("()[].,:;%").isdigit()  # noqa: E731
    cheias = [li for li in linhas.values() if any(sum(c.isalnum() for c in p[0]) > 2 and p[1] >= 60 for p in li)]
    for k, li in linhas.items():
        fica = []
        if cheias and li not in cheias and all(curta(p[0]) for p in li):
            # letras soltas ao lado de uma linha de texto: era a coluna de ícones
            topo, base = min(p[2] for p in li), max(p[3] for p in li)
            if any(min(base, max(p[3] for p in c)) - max(topo, min(p[2] for p in c)) > 0 for c in cheias) and \
                    not all(len(p[0]) > 1 and p[1] >= 88 and certa(p[0]) for p in li):
                continue
        altura = sorted(p[3] - p[2] for p in li)[len(li) // 2]
        vaos = sorted(b[4] - a[5] for a, b in zip(li[1:], li[2:]))
        normal = vaos[(len(vaos) - 1) // 2] if vaos else 0
        longe = max(1.3 * altura, 1.8 * normal)
        if len(li) == 2 and curta(li[0][0]) and li[0][0] not in _LISTA and \
                sum(c.isalpha() for c in li[1][0]) > 2 and li[1][4] - li[0][5] > 0.65 * altura and \
                (li[0][1] < 90 or not li[0][0].isalnum()):
            li = li[1:]
        if len(li) > 2 and curta(li[0][0]) and li[1][4] - li[0][5] > max(0.65 * altura, 1.5 * normal) and \
                not (len(li[0][0]) > 1 and li[0][1] >= 90) and li[0][0] not in _LISTA:
            li = li[1:]
        for n, p in enumerate(li):
            t, conf = p[0], p[1]
            antes = p[4] - li[n - 1][5] if n else 0
            depois = li[n + 1][4] - p[5] if n < len(li) - 1 else 0
            if len(li) == 1:
                antes = 9 * altura
            # só sai o que está na ponta ou longe das outras palavras e não faz sentido sozinho
            if max(antes, depois) > longe and sum(c.isalnum() for c in t) <= 3 and \
                    not figuras.plausivel(t, conf, certa):
                continue
            fica.append(p)
        if fica:
            limpas[k] = fica
    v = lambda x: x * escala + BORDA  # noqa: E731
    # o contorno que sobra de uma figura apagada vira um traço
    for k in list(limpas):
        limpas[k] = [p for p in limpas[k] if p[0] not in ("|", "¦", "'", "`", "´") or not any(
            v(a.caixa[1]) < p[3] and v(a.caixa[3]) > p[2] and v(a.caixa[0]) - 12 < p[5] and p[4] < v(a.caixa[2]) + 12
            for a in achadas)]
        if not limpas[k]:
            del limpas[k]
    novas: list[list[tuple]] = []
    for a in sorted((a for a in achadas if a.emoji), key=lambda a: a.caixa[0]):
        x0, y0, x1, y1 = (v(c) for c in a.caixa)
        item = (a.emoji, FIGURA, int(y0), int(y1), int(x0), int(x1))
        meio = (y0 + y1) / 2
        def perto(li, meio=meio, x0=x0, x1=x1):
            topo, base = min(p[2] for p in li), max(p[3] for p in li)
            vao = max(min(p[4] for p in li) - x1, x0 - max(p[5] for p in li), 0)
            return vao if topo <= meio <= base and vao < 4 * (base - topo) else None
        casam = [(perto(li), n) for n, li in enumerate([*limpas.values(), *novas]) if perto(li) is not None]
        if casam:
            n = min(casam)[1]
            li = [*limpas.values(), *novas][n]
            dona = list(limpas)[n] if n < len(limpas) else None
            li.append(item)
            # o leitor partiu a linha em duas por causa do emoji: junta de novo
            for k, outra in list(limpas.items()):
                if outra is li or dona is None:
                    continue
                vao = max(min(p[4] for p in outra) - x1, x0 - max(p[5] for p in outra), 0)
                if min(p[2] for p in outra) <= meio <= max(p[3] for p in outra) and vao < 1.2 * (y1 - y0):
                    li += outra
                    chaves = list(limpas)
                    primeira, segunda = sorted((dona, k), key=chaves.index)
                    limpas[primeira] = li
                    del limpas[segunda]
                    dona = primeira
            li.sort(key=lambda p: p[4])
        else:
            novas.append([item])
    if not novas:
        return limpas
    juntas = list(limpas.items()) + [(("figura", "0", str(n)), li) for n, li in enumerate(novas)]
    for chave, li in juntas[len(limpas):]:       # a linha só de emojis entra pela altura
        topo = li[0][2]
        antes = [i for i, (k, x) in enumerate(juntas) if k[0] != "figura" and x[0][2] < topo]
        onde = max(antes) + 1 if antes else 0
        ja = list(limpas.items())
        ja.insert(min(onde, len(ja)), (chave, li))
        limpas = dict(ja)
        juntas = ja + [x for x in juntas if x[0][0] == "figura" and x[0] not in limpas]
    return limpas


def _espacos(im: Image.Image, linhas: dict[tuple, list], escala: float, certa) -> dict[tuple, list]:
    """O leitor às vezes cola duas palavras ("Ameio presente"). Separa quando a foto mostra o espaço."""
    f = lambda v: round((v - BORDA) / escala)  # noqa: E731
    saida = {}
    for k, li in linhas.items():
        nova = []
        for p in li:
            t, conf, topo, base, x0, x1 = p
            n = None
            if 2 <= len(t) <= 24 and t.isalpha():
                n = figuras.vao_da_palavra(im, (f(x0), f(topo), f(x1), f(base)), len(t),
                                           0.3 if certa(t) else 0.2)
                n = next((m for m in (n, n - 1, n + 1) if 0 < m < len(t) and all(
                    certa(x) and (len(x) > 1 or x.lower() in "aeoéà") for x in (t[:m], t[m:]))), None) if n else None
            if n:
                meio = x0 + round((x1 - x0) * n / len(t))
                nova += [(t[:n], conf, topo, base, x0, meio), (t[n:], conf, topo, base, meio, x1)]
            else:
                nova.append(p)
        saida[k] = nova
    return saida


def _certa(idiomas_lidos: list[str]):
    """A palavra existe em algum dos idiomas instalados?"""
    dics = [d for d in map(ortografia.dicionario, idiomas_lidos) if d]
    return lambda t: any(d.certa(t) for d in dics)


def ler(im: Image.Image, idioma: str = "auto", corrigir: bool = True, limpar: bool = True) -> Leitura:
    temos = idiomas()
    if not temos:
        raise RuntimeError("O leitor de texto não está instalado. Instale o pacote tesseract-ocr.")
    if idioma != "auto" and idioma not in temos:
        raise RuntimeError(f"A leitura em {nome(idioma)} não está instalada.")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    im = im.convert("RGB")
    psm = 7 if im.width > im.height * 12 else 3
    todos = "+".join(temos[:6]) if idioma == "auto" else idioma
    linhas = separar(_rodar(_png(im), todos, psm))
    if not linhas and psm == 3:
        linhas = separar(_rodar(_png(im), todos, 6))
    texto, palavras = montar(linhas)
    usado = idioma if idioma != "auto" else detectar(texto, temos) or temos[0]
    if idioma == "auto" and len(temos) > 1 and linhas:
        # com um idioma só o leitor erra menos; fica o que saiu com mais certeza
        outras = separar(_rodar(_png(im), usado, psm))
        if (media(montar(outras)[1]) or 0) >= (media(palavras) or 0):
            linhas = outras
    achadas: list = []
    certa = _certa(temos)
    escala = _escala(im) if _escala(im) > 1.1 else 1.0
    if limpar:
        achadas, sem_figuras = figuras.procurar(im, _na_foto(linhas, escala), certa)
        if achadas:
            linhas = _refazer(sem_figuras, linhas, achadas, escala, usado, certa)
            im = sem_figuras
    if usado == "eng":      # "I can't" lido "| can't"
        linhas = {k: [("I", *p[1:]) if p[0] == "|" and len(li) > 1 else p for p in li] for k, li in linhas.items()}
    linhas = _espacos(im, linhas, escala, certa)
    if limpar:
        linhas = _limpar(linhas, achadas, escala, certa)
    texto, palavras = montar(linhas)
    confianca = media(palavras)
    texto = ortografia.revisar(texto, palavras, usado, corrigir)
    return Leitura(texto, usado, confianca, palavras)


def encerrar() -> None:
    with _trava:
        proc = _proc
    if proc is not None and proc.poll() is None:
        proc.kill()
