"""Tradução no próprio computador, no estilo do Firefox.

O app lista os idiomas. A rede só entra quando a pessoa pede para baixar um.
O texto traduzido não sai da máquina. O motor fica num Python 3.10 separado.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.request
from pathlib import Path

CDN = "https://firefox-settings-attachments.cdn.mozilla.net/"
BASE = Path.home() / ".local/share/gurim-captura/traducao"
PYTHON = BASE / ".venv" / "bin" / "python"
WORKER = Path(__file__).with_name("traducao_worker.py")
CATALOGO = Path(__file__).with_name("catalogo_bergamot.json")
_CODIGO = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z]+)?$")
_NOME_ARQUIVO = re.compile(r"^[A-Za-z0-9._-]+$")

NOMES = {
    "af": "Africâner",
    "ar": "Árabe",
    "az": "Azerbaijano",
    "be": "Bielorrusso",
    "bg": "Búlgaro",
    "bn": "Bengali",
    "bs": "Bósnio",
    "ca": "Catalão",
    "cs": "Tcheco",
    "da": "Dinamarquês",
    "de": "Alemão",
    "el": "Grego",
    "en": "Inglês",
    "es": "Espanhol",
    "et": "Estoniano",
    "eu": "Basco",
    "fa": "Persa",
    "fi": "Finlandês",
    "fr": "Francês",
    "gl": "Galego",
    "gu": "Guzerate",
    "he": "Hebraico",
    "hi": "Hindi",
    "hr": "Croata",
    "hu": "Húngaro",
    "id": "Indonésio",
    "is": "Islandês",
    "it": "Italiano",
    "ja": "Japonês",
    "kn": "Canarês",
    "ko": "Coreano",
    "lt": "Lituano",
    "lv": "Letão",
    "ml": "Malaiala",
    "mr": "Marata",
    "ms": "Malaio",
    "mt": "Maltês",
    "nb": "Norueguês",
    "nl": "Holandês",
    "nn": "Novo norueguês",
    "pl": "Polonês",
    "pt": "Português",
    "ro": "Romeno",
    "ru": "Russo",
    "sk": "Eslovaco",
    "sl": "Esloveno",
    "sq": "Albanês",
    "sr": "Sérvio",
    "sv": "Sueco",
    "ta": "Tâmil",
    "te": "Telugo",
    "th": "Tailandês",
    "tl": "Filipino",
    "tr": "Turco",
    "ug": "Uigur",
    "uk": "Ucraniano",
    "ur": "Urdu",
    "vi": "Vietnamita",
    "zh-Hans": "Chinês simplificado",
    "zh-Hant": "Chinês tradicional",
}

_trava = threading.Lock()
_proc: subprocess.Popen | None = None
_catalogo: dict | None = None


def nome(codigo: str) -> str:
    return NOMES.get(codigo, codigo)


def catalogo() -> dict:
    global _catalogo
    if _catalogo is None:
        _catalogo = json.loads(CATALOGO.read_text(encoding="utf-8"))
    return _catalogo


def pares() -> dict[tuple[str, str], dict]:
    return {(item["de"], item["para"]): item for item in catalogo()["pares"]}


def url_segura(caminho: str) -> str:
    partes = caminho.split("/")
    if not caminho or caminho.startswith("/") or ".." in partes or any(not parte for parte in partes):
        raise RuntimeError("A origem do modelo foi recusada.")
    url = CDN + caminho
    if not url.startswith(CDN):
        raise RuntimeError("A origem do modelo foi recusada.")
    return url


def roteiro(de: str, para: str) -> list[tuple[str, str]]:
    """Um par direto ou, como no Firefox, o caminho pelos dois modelos do inglês."""
    if not de or not para or de == para:
        return []
    temos = pares()
    if (de, para) in temos:
        return [(de, para)]
    if de != "en" and para != "en" and (de, "en") in temos and ("en", para) in temos:
        return [(de, "en"), ("en", para)]
    raise RuntimeError(f"Não há modelo de {nome(de)} para {nome(para)}.")


def texto_config(pasta: Path, par: dict) -> str:
    por = {arquivo["papel"]: arquivo["nome"] for arquivo in par["arquivos"]}
    for papel in ("model", "lex"):
        if not _NOME_ARQUIVO.fullmatch(por[papel]):
            raise RuntimeError("O catálogo trouxe um nome de arquivo inesperado.")
    origem = por.get("srcvocab") or por["vocab"]
    destino = por.get("trgvocab") or por["vocab"]
    for arquivo in (origem, destino):
        if not _NOME_ARQUIVO.fullmatch(arquivo):
            raise RuntimeError("O catálogo trouxe um nome de arquivo inesperado.")
    modelo = pasta / por["model"]
    return "\n".join(
        [
            "relative-paths: false",
            "models:",
            f"  - {modelo}",
            "vocabs:",
            f"  - {pasta / origem}",
            f"  - {pasta / destino}",
            "shortlist:",
            f"  - {pasta / por['lex']}",
            "  - false",
            "beam-size: 1",
            "normalize: 1.0",
            "word-penalty: 0",
            "max-length-break: 128",
            "mini-batch-words: 1024",
            "workspace: 128",
            "max-length-factor: 2.0",
            "skip-cost: true",
            "cpu-threads: 2",
            "quiet: true",
            "quiet-translation: true",
            "gemm-precision: int8shiftAlphaAll",
            "alignment: soft",
            "ssplit-mode: paragraph",
            "",
        ]
    )


def direcoes_do(codigo: str) -> list[dict]:
    """Os dois sentidos entre o idioma e o inglês. O inglês em si não é um pacote."""
    if codigo == "en" or not _CODIGO.fullmatch(codigo):
        raise RuntimeError("Idioma desconhecido.")
    return [
        par
        for par in catalogo()["pares"]
        if codigo in (par["de"], par["para"]) and "en" in (par["de"], par["para"])
    ]


def pasta_par(de: str, para: str) -> Path:
    if not _CODIGO.fullmatch(de) or not _CODIGO.fullmatch(para):
        raise RuntimeError("Idioma desconhecido.")
    return BASE / "modelos" / f"{de}-{para}"


def _par_pronto(par: dict) -> bool:
    pasta = pasta_par(par["de"], par["para"])
    if not (pasta / "config.yml").is_file():
        return False
    return all((pasta / arquivo["nome"]).is_file() and (pasta / arquivo["nome"]).stat().st_size == arquivo["tamanho"] for arquivo in par["arquivos"])


def idioma_pronto(codigo: str) -> bool:
    direcoes = direcoes_do(codigo)
    return bool(direcoes) and all(_par_pronto(par) for par in direcoes)


def idiomas() -> list[dict]:
    vistos: dict[str, dict] = {}
    for par in catalogo()["pares"]:
        codigo = par["para"] if par["de"] == "en" else par["de"] if par["para"] == "en" else ""
        if not codigo:
            continue
        item = vistos.setdefault(codigo, {"codigo": codigo, "nome": nome(codigo), "bytes": 0})
        item["bytes"] += sum(arquivo["tamanho"] for arquivo in par["arquivos"])
    for item in vistos.values():
        item["pronto"] = idioma_pronto(item["codigo"])
    return sorted(vistos.values(), key=lambda item: (item["codigo"] != "pt", item["nome"].casefold()))


def idiomas_instalados() -> list[tuple[str, str]]:
    prontos = [("en", nome("en"))]
    prontos.extend((item["codigo"], item["nome"]) for item in idiomas() if item["pronto"])
    return prontos


def interpretar_resposta(linha: str) -> str:
    dados = json.loads(linha)
    if dados.get("erro"):
        raise RuntimeError(str(dados["erro"]))
    return str(dados.get("texto") or "")


def _sha256(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def _baixar_arquivo(url: str, destino: Path, sha: str, tamanho: int, avisar) -> None:
    if destino.is_file() and destino.stat().st_size == tamanho and _sha256(destino) == sha:
        avisar(tamanho)
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(destino.suffix + ".parte")
    pedido = urllib.request.Request(url, headers={"User-Agent": "GurimCaptura"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            final = resposta.geturl()
            if not final.startswith(CDN):
                raise RuntimeError("A origem do modelo foi recusada.")
            with parcial.open("wb") as saida:
                while True:
                    bloco = resposta.read(1 << 20)
                    if not bloco:
                        break
                    saida.write(bloco)
                    avisar(saida.tell() if parcial.stat().st_size <= tamanho else tamanho)
    except RuntimeError:
        parcial.unlink(missing_ok=True)
        raise
    except Exception as exc:
        parcial.unlink(missing_ok=True)
        raise RuntimeError(f"Não consegui baixar o idioma. {exc.__class__.__name__}.") from exc
    if parcial.stat().st_size != tamanho or _sha256(parcial) != sha:
        parcial.unlink(missing_ok=True)
        raise RuntimeError("O arquivo do idioma veio diferente do esperado e foi descartado.")
    parcial.replace(destino)


def baixar_idioma(codigo: str, progresso=None) -> None:
    direcoes = direcoes_do(codigo)
    if not direcoes:
        raise RuntimeError("Idioma desconhecido.")
    total = sum(arquivo["tamanho"] for par in direcoes for arquivo in par["arquivos"])
    feito = 0
    ultimo = {"pct": -1}

    def avisar(neste: int) -> None:
        if progresso is None or total <= 0:
            return
        pct = int((feito + min(neste, total - feito)) * 100 / total)
        if pct == ultimo["pct"]:
            return
        ultimo["pct"] = pct
        progresso(pct / 100, f"Baixando… {pct}%")

    for par in direcoes:
        pasta = pasta_par(par["de"], par["para"])
        for arquivo in par["arquivos"]:
            if not _NOME_ARQUIVO.fullmatch(arquivo["nome"]) or not re.fullmatch(r"[0-9a-f]{64}", arquivo["sha256"]):
                raise RuntimeError("O catálogo do idioma está incompleto.")
            _baixar_arquivo(url_segura(arquivo["caminho"]), pasta / arquivo["nome"], arquivo["sha256"], arquivo["tamanho"], avisar)
            feito += arquivo["tamanho"]
            avisar(0)
        (pasta / "config.yml").write_text(texto_config(pasta, par), encoding="utf-8")
    if progresso is not None:
        progresso(1, "Pronto")


def remover_idioma(codigo: str) -> None:
    direcoes = direcoes_do(codigo)
    if not direcoes:
        raise RuntimeError("Idioma desconhecido.")
    encerrar()
    for par in direcoes:
        pasta = pasta_par(par["de"], par["para"])
        if pasta.is_dir():
            shutil.rmtree(pasta)


def _ambiente() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _abrir() -> subprocess.Popen:
    if not PYTHON.is_file():
        raise RuntimeError("O motor de tradução ainda não está instalado.")
    proc = subprocess.Popen(
        [str(PYTHON), str(WORKER)],
        cwd=str(BASE),
        env=_ambiente(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )
    assert proc.stdout is not None
    linha = proc.stdout.readline()
    if proc.poll() is not None or not linha:
        raise RuntimeError("O tradutor não iniciou.")
    dados = json.loads(linha)
    if dados.get("erro"):
        raise RuntimeError(str(dados["erro"]))
    return proc


def _motor() -> subprocess.Popen:
    global _proc
    with _trava:
        if _proc is None or _proc.poll() is not None:
            _proc = _abrir()
        return _proc


def traduzir(texto: str, de: str, para: str) -> str:
    if not texto.strip() or de == para:
        return texto
    caminhos = []
    for origem, destino in roteiro(de, para):
        par = pares()[(origem, destino)]
        if not _par_pronto(par):
            falta = origem if origem != "en" else destino
            raise RuntimeError(f"Baixe {nome(falta)} em Idiomas antes de traduzir.")
        caminhos.append(str(pasta_par(origem, destino) / "config.yml"))
    proc = _motor()
    assert proc.stdin is not None and proc.stdout is not None
    pedido = json.dumps({"op": "traduzir", "texto": texto, "modelos": caminhos}, ensure_ascii=False)
    with _trava:
        proc.stdin.write(pedido + "\n")
        proc.stdin.flush()
        linha = proc.stdout.readline()
    if not linha:
        raise RuntimeError("O tradutor fechou antes de responder.")
    return interpretar_resposta(linha)


def encerrar() -> None:
    global _proc
    with _trava:
        proc = _proc
        _proc = None
    if proc is None or proc.poll() is not None:
        return
    try:
        if proc.stdin is not None:
            proc.stdin.write(json.dumps({"op": "sair"}) + "\n")
            proc.stdin.flush()
            proc.wait(timeout=3)
    except Exception:
        proc.kill()
