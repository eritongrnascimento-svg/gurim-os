"""Login, saída, "quem sou eu" e primeiro acesso (cria o administrador uma única vez)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from . import config, db, seguranca
from .comum import COOKIE, acesso_local, conexao, erro, ip, texto, usuario_atual

router = APIRouter()


def _abrir_sessao(conn, resp: Response, usuario_id: str) -> None:
    tok = seguranca.novo_token()
    db.inserir(conn, "sessoes", {"token_hash": seguranca.hash_token(tok), "usuario_id": usuario_id,
                                 "expira_em": seguranca.expira(), "criado_em": db.agora()})
    resp.set_cookie(COOKIE, tok, max_age=seguranca.DIAS_SESSAO * 86400, httponly=True, samesite="lax",
                    secure=config.https(), path="/")


def _publico(u: dict) -> dict:
    return {k: u[k] for k in ("id", "tipo", "nome", "email")}


@router.get("/api/publico/primeiro-acesso")
def primeiro_acesso_status(request: Request, conn=Depends(conexao)):
    precisa = not db.valor(conn, "SELECT COUNT(*) FROM usuarios WHERE tipo='admin'", (), 0)
    return {"precisa_criar": bool(precisa), "precisa_codigo": bool(precisa) and not acesso_local(request)}


@router.post("/api/publico/primeiro-acesso")
def primeiro_acesso(data: dict, request: Request, resp: Response, conn=Depends(conexao)):
    nome = texto(data, "nome", 80, "o seu nome")
    email = texto(data, "email", 120, "o e-mail").lower()
    senha = str(data.get("senha") or "")
    if "@" not in email:
        erro(422, "E-mail inválido.")
    if msg := seguranca.senha_fraca(senha):
        erro(422, msg)
    # pela internet, só com o código impresso no log do servidor (ninguém de fora "toma" o site recém-instalado)
    if not acesso_local(request) and str(data.get("codigo") or "").strip() != seguranca.codigo_configuracao():
        erro(403, "Código de primeiro acesso incorreto. Ele aparece no log do servidor.")
    with db.tx(conn):
        if db.valor(conn, "SELECT COUNT(*) FROM usuarios WHERE tipo='admin'", (), 0):
            erro(409, "O administrador já foi criado. Use Entrar.")
        uid = db.novo_id()
        db.inserir(conn, "usuarios", {"id": uid, "tipo": "admin", "nome": nome, "email": email,
                                      "senha_hash": seguranca.hash_senha(senha), "ativo": 1, "criado_em": db.agora()})
        _abrir_sessao(conn, resp, uid)
    seguranca.apagar_codigo_configuracao()
    return {"ok": True}


@router.post("/api/auth/login")
def login(data: dict, request: Request, resp: Response, conn=Depends(conexao)):
    email = texto(data, "email", 120).lower()
    if not seguranca.falhas_login.permitido(f"{ip(request)}|{email}"):
        erro(429, "Muitas tentativas. Aguarde alguns minutos e tente de novo.")
    u = db.linha(conn, "SELECT * FROM usuarios WHERE email=?", (email,))
    if not u or not u["ativo"] or not seguranca.confere_senha(str(data.get("senha") or ""), u["senha_hash"]):
        erro(401, "E-mail ou senha incorretos.")
    with db.tx(conn):
        _abrir_sessao(conn, resp, u["id"])
    return _publico(u)


@router.post("/api/auth/logout")
def logout(request: Request, resp: Response, conn=Depends(conexao)):
    tok = request.cookies.get(COOKIE)
    if tok:
        conn.execute("DELETE FROM sessoes WHERE token_hash=?", (seguranca.hash_token(tok),))
    resp.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/api/auth/eu")
def eu(u=Depends(usuario_atual)):
    return _publico(u)
