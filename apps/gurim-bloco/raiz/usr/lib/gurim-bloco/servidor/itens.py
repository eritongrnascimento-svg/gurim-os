"""Exemplo de recurso: itens exibidos no site (lista pública) e mantidos no painel (CRUD do administrador).

Copie este arquivo como ponto de partida de cada recurso novo: um módulo por assunto, um APIRouter,
rotas públicas em /api/publico/... e rotas protegidas em /api/admin/... (ou /api/<perfil>/...).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from . import db
from .comum import admin, booleano, centavos, conexao, erro, texto

router = APIRouter()
CAMPOS_PUBLICOS = ("id", "titulo", "descricao", "preco_centavos")


def _ler(data: dict, atual: dict | None = None) -> dict:
    d = {**(atual or {}), **data}
    return {"titulo": texto(d, "titulo", 120, "o título"), "descricao": texto(d, "descricao", 600),
            "preco_centavos": centavos(d, "preco_centavos", 0, 100_000_000), "publicado": booleano(d, "publicado", True),
            "ordem": centavos(d, "ordem", 0, 100_000)}


@router.get("/api/publico/itens")
def itens_publicos(conn=Depends(conexao)):
    ls = db.linhas(conn, "SELECT * FROM itens WHERE publicado=1 ORDER BY ordem, titulo")
    return {"itens": [{k: i[k] for k in CAMPOS_PUBLICOS} for i in ls]}   # só o que o visitante pode ver


@router.get("/api/admin/itens")
def listar(_=Depends(admin), conn=Depends(conexao)):
    return db.linhas(conn, "SELECT * FROM itens ORDER BY ordem, titulo")


@router.post("/api/admin/itens")
def criar(data: dict, _=Depends(admin), conn=Depends(conexao)):
    item = {"id": db.novo_id(), **_ler(data), "criado_em": db.agora(), "atualizado_em": db.agora()}
    with db.tx(conn):
        db.inserir(conn, "itens", item)
    return item


@router.put("/api/admin/itens/{iid}")
def editar(iid: str, data: dict, _=Depends(admin), conn=Depends(conexao)):
    atual = db.linha(conn, "SELECT * FROM itens WHERE id=?", (iid,))
    if not atual:
        erro(404, "Item não encontrado.")
    with db.tx(conn):
        db.atualizar(conn, "itens", {"id": iid}, {**_ler(data, atual), "atualizado_em": db.agora()})
    return db.linha(conn, "SELECT * FROM itens WHERE id=?", (iid,))


@router.delete("/api/admin/itens/{iid}")
def apagar(iid: str, _=Depends(admin), conn=Depends(conexao)):
    with db.tx(conn):
        if not conn.execute("DELETE FROM itens WHERE id=?", (iid,)).rowcount:
            erro(404, "Item não encontrado.")
    return {"ok": True}
