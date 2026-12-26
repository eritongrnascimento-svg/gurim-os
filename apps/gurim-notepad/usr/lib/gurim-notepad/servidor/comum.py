"""Peças comuns das rotas: mensagem de erro pronta e a trava de "só neste computador"."""
from __future__ import annotations

from fastapi import HTTPException, Request

LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}


def erro(status: int, msg: str):
    raise HTTPException(status, msg)


def acesso_local(request: Request) -> bool:
    direto = request.client.host if request.client else ""
    return direto in LOOPBACK and not (request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip"))
