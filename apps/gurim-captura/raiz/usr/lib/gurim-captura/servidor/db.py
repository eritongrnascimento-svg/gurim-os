"""SQLite: esquema, migração sem perda de dados e utilidades de consulta.

- Uma conexão por requisição (dependência `conexao` em comum.py), WAL ligado: leitura e escrita convivem.
- Dinheiro sempre em centavos (INTEGER). Datas em ISO 8601 UTC (texto). IDs aleatórios em hexadecimal.
- Coluna nova numa tabela que já existe: acrescente em COLUNAS_NOVAS (o CREATE TABLE só vale para bancos novos).
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS usuarios (
    id TEXT PRIMARY KEY,
    tipo TEXT NOT NULL,                       -- admin (e outros perfis do projeto)
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessoes (
    token_hash TEXT PRIMARY KEY,              -- só o resumo do token fica no banco
    usuario_id TEXT NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_em TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

-- exemplo de conteúdo do site: troque pelo que o projeto precisar
CREATE TABLE IF NOT EXISTS itens (
    id TEXT PRIMARY KEY,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL DEFAULT '',
    preco_centavos INTEGER NOT NULL DEFAULT 0,
    publicado INTEGER NOT NULL DEFAULT 1,
    ordem INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
"""

# tabela -> [(coluna, tipo SQL)] acrescentadas depois da primeira versão (ALTER TABLE só se faltar)
COLUNAS_NOVAS: dict[str, list[tuple[str, str]]] = {
    # "itens": [("imagem_url", "TEXT NOT NULL DEFAULT ''")],
}


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def novo_id() -> str:
    return secrets.token_hex(8)


def caminho() -> Path:
    return config.dados() / "site.db"


def conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(caminho(), timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def migrar() -> None:
    conn = conectar()
    try:
        conn.executescript(SCHEMA)
        for tabela, cols in COLUNAS_NOVAS.items():
            tem = {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})").fetchall()}
            for nome, tipo in cols:
                if nome not in tem:
                    conn.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}")
    finally:
        conn.close()


@contextmanager
def tx(conn: sqlite3.Connection):
    """Transação explícita (BEGIN IMMEDIATE): use em toda escrita que mexe em mais de uma linha ou tabela."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def linhas(conn, sql: str, params: Iterable[Any] = ()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]


def linha(conn, sql: str, params: Iterable[Any] = ()) -> dict | None:
    r = conn.execute(sql, tuple(params)).fetchone()
    return dict(r) if r else None


def valor(conn, sql: str, params: Iterable[Any] = (), padrao=None):
    r = conn.execute(sql, tuple(params)).fetchone()
    return r[0] if r and r[0] is not None else padrao


def inserir(conn, tabela: str, dados: dict) -> dict:
    conn.execute(f"INSERT INTO {tabela} ({','.join(dados)}) VALUES ({','.join('?' * len(dados))})", tuple(dados.values()))
    return dados


def atualizar(conn, tabela: str, onde: dict, dados: dict) -> int:
    if not dados:
        return 0
    sets = ",".join(f"{k}=?" for k in dados)
    conds = " AND ".join(f"{k}=?" for k in onde)
    return conn.execute(f"UPDATE {tabela} SET {sets} WHERE {conds}", (*dados.values(), *onde.values())).rowcount


def cfg_get(conn, chave: str, padrao=None):
    v = valor(conn, "SELECT valor FROM config WHERE chave=?", (chave,))
    return json.loads(v) if v is not None else padrao


def cfg_put(conn, chave: str, v) -> None:
    conn.execute("INSERT INTO config(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
                 (chave, json.dumps(v, ensure_ascii=False)))
