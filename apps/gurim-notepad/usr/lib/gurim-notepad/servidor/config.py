"""Pasta das notas, porta e tipos de arquivo. Só biblioteca padrão: a janela (GTK) também lê daqui."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

EXTENSOES = {
    ".txt", ".md", ".log", ".csv", ".text", ".html",
    ".py", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".css", ".xml", ".svg", ".json",
    ".sh", ".bash", ".sql", ".c", ".h", ".cpp", ".hpp", ".cc", ".java", ".go",
    ".rs", ".php", ".rb", ".lua", ".yml", ".yaml", ".toml", ".ini",
}


def porta() -> int:
    """Uma por usuário: dois usuários com a sessão aberta não dividem o mesmo servidor."""
    return int(os.environ.get("PORTA") or 18772 + os.getuid() % 1000)


def pasta_notas() -> Path:
    """A mesma pasta do antigo Bloco de Notas: nada muda de lugar para quem já tem notas."""
    bruto = os.environ.get("NOTAS_DIR", "").strip()
    if bruto:
        p = Path(bruto).expanduser()
    else:
        docs = Path.home() / "Documentos"
        if not docs.is_dir():
            docs = Path.home() / "Documents"
        p = docs / "Gurim Bloco de Notas"
    p.mkdir(parents=True, exist_ok=True)
    return p.resolve()
