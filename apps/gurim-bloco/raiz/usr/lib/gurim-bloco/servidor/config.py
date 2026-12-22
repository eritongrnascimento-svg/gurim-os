"""Configuração por variáveis de ambiente (ou arquivo servidor/.env). Lida a cada uso: os testes podem trocar."""
from __future__ import annotations

import os
from pathlib import Path

PASTA = Path(__file__).resolve().parent          # <site>/servidor
RAIZ = PASTA.parent                              # <site>/  (só as pastas públicas são servidas)


def carregar_env(arquivo: Path = PASTA / ".env") -> None:
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def get(chave: str, padrao: str = "") -> str:
    return os.environ.get(chave, padrao)


def dados() -> Path:
    """Pasta do banco, da chave de criptografia e dos arquivos enviados. Nunca é servida."""
    p = Path(get("SITE_DADOS") or (PASTA / "dados"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def pasta_notas() -> Path:
    """Pasta dos arquivos de texto. Fica fora do que o servidor publica."""
    bruto = get("NOTAS_DIR", "").strip()
    if bruto:
        p = Path(bruto).expanduser()
    else:
        docs = Path.home() / "Documentos"
        if not docs.is_dir():
            docs = Path.home() / "Documents"
        p = docs / "Gurim Bloco de Notas"
    p.mkdir(parents=True, exist_ok=True)
    return p.resolve()


def site_url() -> str:
    """Endereço público (ex.: https://www.seudominio.com.br). Usado em links enviados por e-mail e em webhooks."""
    return get("SITE_URL", "http://localhost:8771").rstrip("/")


def https() -> bool:
    return site_url().startswith("https://")
