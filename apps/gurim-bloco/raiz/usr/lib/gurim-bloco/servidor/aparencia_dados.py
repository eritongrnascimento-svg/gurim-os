"""Tema gravado neste computador, sem depender do servidor web."""
from __future__ import annotations

import json
import os
from pathlib import Path

TEMAS = ("gurim", "claro", "vidro")


def arquivo() -> Path:
    bruto = os.environ.get("APARENCIA_ARQUIVO", "").strip()
    if bruto:
        caminho = Path(bruto).expanduser()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        return caminho
    pasta = Path.home() / ".local/share/gurim-bloco"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "aparencia.json"


def ler() -> str:
    caminho = arquivo()
    if not caminho.is_file():
        return "gurim"
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "gurim"
    tema = dados.get("tema") if isinstance(dados, dict) else None
    return tema if tema in TEMAS else "gurim"


def gravar(tema: str) -> str:
    if tema not in TEMAS:
        raise ValueError(tema)
    caminho = arquivo()
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps({"tema": tema}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, caminho)
    return tema
