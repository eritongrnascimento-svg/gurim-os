"""Rotas das operações de edição e da busca nas notas."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from . import config
from .comum import erro
from .edicao_texto import EdicaoErro, aplicar, buscar_notas
from .notas import EXTENSOES, so_neste_pc

router = APIRouter(dependencies=[Depends(so_neste_pc)])


@router.post("/api/edicao")
def editar(corpo: dict):
    try:
        return aplicar(corpo)
    except EdicaoErro as exc:
        erro(422, str(exc))


@router.post("/api/edicao/notas")
def buscar(corpo: dict):
    try:
        return buscar_notas(config.pasta_notas(), EXTENSOES, corpo)
    except EdicaoErro as exc:
        erro(422, str(exc))
