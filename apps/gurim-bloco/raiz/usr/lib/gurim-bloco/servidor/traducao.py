"""Tradução no próprio computador, usando o motor local do Gurim Captura."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from fastapi import APIRouter, Depends

from .comum import erro
from .notas import so_neste_pc

router = APIRouter(dependencies=[Depends(so_neste_pc)])
MOTOR = Path.home() / "Documentos/Gurim OS - APPs/01 - Gurim Captura/gurim-captura/servidor/traducao.py"
_ACENTO = re.compile(r"[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]")
_PALAVRAS_PT = re.compile(r"\b(que|não|nao|para|com|uma|isso|esta|esse|você|voce|prazo|nota)\b", re.I)


def destino_de(texto: str) -> tuple[str, str]:
    """Texto em português vai para o inglês. O resto volta para o português."""
    if _ACENTO.search(texto) or len(_PALAVRAS_PT.findall(texto)) >= 2:
        return "pt", "en"
    return "en", "pt"


def _motor():
    if not MOTOR.is_file():
        erro(503, "O tradutor do Gurim não está neste computador.")
    spec = importlib.util.spec_from_file_location("gurim_captura_traducao", MOTOR)
    if spec is None or spec.loader is None:
        erro(503, "O tradutor do Gurim não está neste computador.")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def traduzir_texto(texto: str) -> dict:
    de, para = destino_de(texto)
    try:
        saida = _motor().traduzir(texto, de, para)
    except RuntimeError as exc:
        erro(422, str(exc))
    return {"texto": saida, "de": de, "para": para}


@router.post("/api/traduzir")
def traduzir(corpo: dict):
    texto = corpo.get("texto")
    if not isinstance(texto, str) or not texto.strip():
        erro(422, "Escreva um texto para traduzir.")
    if len(texto) > 20_000:
        erro(422, "O trecho passa de 20 mil caracteres.")
    return traduzir_texto(texto)
