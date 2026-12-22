"""Tema compartilhado entre o bloco e as notas adesivas."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from . import aparencia_dados as dados
from .comum import erro
from .notas import so_neste_pc

router = APIRouter(dependencies=[Depends(so_neste_pc)])


@router.get("/api/aparencia")
def ver():
    return {"tema": dados.ler()}


@router.put("/api/aparencia")
def definir(corpo: dict):
    tema = str(corpo.get("tema") or "")
    try:
        dados.gravar(tema)
    except ValueError:
        erro(422, "Escolha Gurim, claro do sistema ou vidro.")
    return {"tema": tema}
