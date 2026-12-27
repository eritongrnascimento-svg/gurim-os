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

from . import ortografia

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
_trava = threading.Lock()
_proc: subprocess.Popen | None = None


@dataclass
class Palavra:
    texto: str
    confianca: float
    inicio: int = 0
    lido: str = ""          # o que estava na foto, quando o corretor trocou
    duvida: bool = False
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
    escala = min(3.0, (24_000_000 / max(1, cinza.width * cinza.height)) ** 0.5)
    if escala > 1.1:
        cinza = cinza.resize((int(cinza.width * escala), int(cinza.height * escala)), Image.Resampling.LANCZOS)
    return ImageOps.expand(cinza, 20, fill=255)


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


def montar(tsv: str) -> tuple[str, list[Palavra]]:
    """Refaz as linhas e anota onde cada palavra começa. Linha em branco só onde a foto tem um vão."""
    linhas: dict[tuple, list] = {}
    for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        t = (r.get("text") or "").strip()
        if r.get("level") == "5" and t:
            linhas.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append(
                (t, float(r["conf"]), int(r["top"]), int(r["top"]) + int(r["height"])))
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
        for m, (t, conf, *_x) in enumerate(itens):
            texto += " " if m else ""
            palavras.append(Palavra(t, conf, len(texto)))
            texto += t
    return texto, palavras


def media(palavras: list[Palavra]) -> int | None:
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


def ler(im: Image.Image, idioma: str = "auto", corrigir: bool = True) -> Leitura:
    temos = idiomas()
    if not temos:
        raise RuntimeError("O leitor de texto não está instalado. Instale o pacote tesseract-ocr.")
    if idioma != "auto" and idioma not in temos:
        raise RuntimeError(f"A leitura em {nome(idioma)} não está instalada.")
    pronta = preparar(im)
    saida = io.BytesIO()
    pronta.save(saida, "PNG", compress_level=1)
    png = saida.getvalue()
    psm = 7 if im.width > im.height * 12 else 3
    if idioma == "auto":
        texto, palavras = montar(_rodar(png, "+".join(temos[:6]), psm))
        usado = detectar(texto, temos) or temos[0]
        if len(temos) > 1 and palavras:
            # com um idioma só o leitor erra menos; fica o que saiu com mais certeza
            t2, p2 = montar(_rodar(png, usado, psm))
            if (media(p2) or 0) >= (media(palavras) or 0):
                texto, palavras = t2, p2
    else:
        usado = idioma
        texto, palavras = montar(_rodar(png, idioma, psm))
    if not palavras and psm == 3:
        texto, palavras = montar(_rodar(png, usado, 6))
    confianca = media(palavras)
    texto = ortografia.revisar(texto, palavras, usado, corrigir)
    return Leitura(texto, usado, confianca, palavras)


def encerrar() -> None:
    with _trava:
        proc = _proc
    if proc is not None and proc.poll() is None:
        proc.kill()
