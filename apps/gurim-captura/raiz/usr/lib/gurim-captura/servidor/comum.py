"""Dependências comuns: conexão, sessão, proteção CSRF, perfis e validação de entrada."""
from __future__ import annotations

import re
import unicodedata

from fastapi import Depends, HTTPException, Request

from . import db

COOKIE = "gurim-captura_sessao"
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}


def erro(status: int, msg: str):
    """Erros sempre com mensagem em português pronta para mostrar ao usuário ({"erro": "..."} na resposta)."""
    raise HTTPException(status, msg)


def conexao():
    conn = db.conectar()
    try:
        yield conn
    finally:
        conn.close()


def ip(request: Request) -> str:
    direto = request.client.host if request.client else ""
    fwd = request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip")
    if fwd and direto in LOOPBACK:              # atrás do Nginx: o IP real vem no cabeçalho
        return fwd.split(",")[0].strip()
    return direto


def acesso_local(request: Request) -> bool:
    """Só é "local" quando vem do próprio computador E não passou por proxy (o Nginx sempre manda X-Forwarded-For)."""
    direto = request.client.host if request.client else ""
    return direto in LOOPBACK and not (request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip"))


def usuario_atual(request: Request, conn=Depends(conexao)) -> dict:
    tok = request.cookies.get(COOKIE)
    if not tok:
        erro(401, "Faça login para continuar.")
    from .seguranca import hash_token

    u = db.linha(conn, "SELECT u.*, s.expira_em FROM sessoes s JOIN usuarios u ON u.id=s.usuario_id WHERE s.token_hash=?",
                 (hash_token(tok),))
    if not u or u["expira_em"] < db.agora() or not u["ativo"]:
        erro(401, "Sessão expirada. Entre novamente.")
    # CSRF: toda escrita exige o cabeçalho X-Painel, que formulários de outros sites não conseguem enviar
    if request.method not in ("GET", "HEAD") and request.headers.get("x-painel") != "1":
        erro(403, "Requisição recusada.")
    return u


def admin(u=Depends(usuario_atual)) -> dict:
    if u["tipo"] != "admin":
        erro(403, "Acesso exclusivo do administrador.")
    return u


# ── validação de entrada: o corpo chega como dict e cada campo é lido com limite ──
def texto(d: dict, k: str, maximo: int = 200, obrigatorio: str | None = None) -> str:
    v = str(d.get(k) or "").strip()[:maximo]
    if obrigatorio and not v:
        erro(422, f"Informe {obrigatorio}.")
    return v


def centavos(d: dict, k: str, minimo: int = 0, maximo: int = 100_000_000, obrigatorio: str | None = None) -> int:
    v = d.get(k)
    if v in (None, ""):
        if obrigatorio:
            erro(422, f"Informe {obrigatorio}.")
        return minimo
    try:
        n = int(v)
    except (TypeError, ValueError):
        erro(422, f"Valor inválido em {k}.")
    if not minimo <= n <= maximo:
        erro(422, f"Valor fora do limite em {k}.")
    return n


def booleano(d: dict, k: str, padrao: bool = False) -> int:
    return 1 if d.get(k, padrao) in (True, 1, "1", "true", "on") else 0


def slug(texto_: str) -> str:
    t = unicodedata.normalize("NFKD", texto_ or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:50] or "item"


def digitos(v) -> str:
    return re.sub(r"\D", "", str(v or ""))
