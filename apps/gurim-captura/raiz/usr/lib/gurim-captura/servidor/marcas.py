"""Marcas feitas ao vivo na tela de seleção (seta, caneta, texto...), aplicadas na foto depois.

O véu (`servidor.regiao`) guarda as marcas em coordenadas da tela (lógicas, globais) num arquivo
privado; o `cli` lê, apaga e desenha na imagem capturada, convertendo para os pixels dela.
Cada marca: {"f": ferramenta, "pts": [[x, y], ...], "cor": [r, g, b], "esp": n, "texto": str, "n": int}.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from PIL import Image

from . import desenho as D

FERRAMENTAS = D.FERRAMENTAS
CORES = D.CORES


def arquivo() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    pasta = Path(base) / "gurim-captura"
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    return pasta / "marcas.json"


def gravar(marcas: list[dict]) -> None:
    destino = arquivo()
    tmp = destino.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(marcas, f)
    os.replace(tmp, destino)


def ler() -> list[dict]:
    """Lê e apaga (as marcas valem para uma captura só)."""
    caminho = arquivo()
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = []
    caminho.unlink(missing_ok=True)
    return [m for m in dados if isinstance(m, dict) and m.get("f") in FERRAMENTAS and m.get("pts")]


def limpar() -> None:
    arquivo().unlink(missing_ok=True)


def aplicar_marcas(im: Image.Image, marcas: list[dict], origem: tuple[float, float], escala: float) -> Image.Image:
    """Desenha as marcas na foto. origem = canto da captura na tela; escala = pixels da foto por ponto da tela."""
    return D.queimar(im, marcas, origem, escala)
