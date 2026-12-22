"""Notas adesivas: nascem no bloco e ficam na área de trabalho, com prazo."""
from __future__ import annotations

import os
import subprocess
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends

from . import adesivas_dados as dados
from .comum import erro
from .notas import so_neste_pc

router = APIRouter(dependencies=[Depends(so_neste_pc)])
RAIZ = Path(__file__).resolve().parents[1]


def _tema(valor) -> str:
    texto = str(valor or "")
    return texto if texto in dados.ACABAMENTOS else "gurim"


def _ficha(nota: dict) -> dict:
    nivel = dados.urgencia(nota.get("vence_em"))
    tema = _tema(nota.get("tema"))
    return {**nota, "tema": tema, "urgencia": nivel, "cor": dados.cor_de(nivel, tema),
            "aberta": dados.viva(nota), "prazo_texto": dados.data_brasil(nota.get("vence_em"))}


def _abrir_janela(ident: str) -> None:
    if os.environ.get("GURIM_SEM_JANELA") == "1":
        return
    subprocess.Popen(
        ["/usr/bin/python3", str(RAIZ / "gurim-bloco"), "--adesiva", ident],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@router.get("/api/adesivas")
def listar():
    return {"adesivas": [_ficha(n) for n in dados.ler()]}


@router.post("/api/adesivas")
def criar(corpo: dict):
    texto = str(corpo.get("texto") or "").strip()
    if not texto:
        erro(422, "Escreva a nota.")
    if len(texto) > 4000:
        erro(422, "A nota adesiva passa de 4 mil caracteres.")
    prazo = str(corpo.get("vence_em") or "").strip()
    if prazo and dados.instante(prazo) is None:
        erro(422, "A data de vencimento não vale.")
    nota = {
        "id": uuid.uuid4().hex[:12],
        "texto": texto,
        "vence_em": prazo or None,
        "avisos": [],
        "x": None,
        "y": None,
        "pid": None,
        "na_mesa": True,
        "tema": _tema(corpo.get("tema")),
        "criada_em": datetime.now().isoformat(timespec="minutes"),
    }
    notas = dados.ler()
    notas.append(nota)
    dados.gravar(notas)
    _abrir_janela(nota["id"])
    return _ficha(nota)


@router.post("/api/adesivas/{ident}/mesa")
def por_na_mesa(ident: str):
    """Volta a nota para a área de trabalho (fechar a nota só a tira de lá; ela continua na lista)."""
    notas = dados.ler()
    nota = next((n for n in notas if n.get("id") == ident), None)
    if nota is None:
        erro(404, "Nota adesiva não encontrada.")
    nota["na_mesa"] = True
    dados.gravar(notas)
    if not dados.viva(nota):
        _abrir_janela(ident)
    return _ficha(nota)


@router.delete("/api/adesivas/{ident}")
def apagar(ident: str):
    notas = dados.ler()
    restantes = [n for n in notas if n.get("id") != ident]
    if len(restantes) == len(notas):
        erro(404, "Nota adesiva não encontrada.")
    dados.gravar(restantes)
    for n in notas:
        if n.get("id") == ident and dados.viva(n):
            try:
                os.kill(n["pid"], 15)
            except OSError:
                pass
    return {"ok": True}
