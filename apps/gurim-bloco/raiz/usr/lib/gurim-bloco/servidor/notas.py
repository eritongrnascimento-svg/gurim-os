"""Notas de texto puro. Só lê e grava arquivos dentro da pasta de notas deste computador."""
from __future__ import annotations

import html
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from . import config
from .comum import acesso_local, erro

router = APIRouter()

EXTENSOES = {
    ".txt", ".md", ".log", ".csv", ".text", ".html",
    ".py", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".css", ".xml", ".svg", ".json",
    ".sh", ".bash", ".sql", ".c", ".h", ".cpp", ".hpp", ".cc", ".java", ".go",
    ".rs", ".php", ".rb", ".lua", ".yml", ".yaml", ".toml", ".ini",
}
MAX_BYTES = 2 * 1024 * 1024


def so_neste_pc(request: Request) -> None:
    """A API não responde para outra máquina. Escrita ainda exige o cabeçalho que o nosso JavaScript manda."""
    if not acesso_local(request):
        erro(403, "O Bloco de Notas só abre neste computador.")
    if request.method not in ("GET", "HEAD") and request.headers.get("x-painel") != "1":
        erro(403, "Requisição recusada.")


def validar_nome(nome: str) -> str:
    nome = str(nome or "").strip()
    if not nome:
        erro(422, "Informe o nome do arquivo.")
    if nome in {".", ".."} or "/" in nome or "\\" in nome or "\x00" in nome:
        erro(422, "Use um nome de arquivo simples, sem pastas.")
    if nome.startswith("."):
        erro(422, "O nome não pode começar com ponto.")
    if any(ord(c) < 32 for c in nome):
        erro(422, "O nome tem um caractere que não pode ir num arquivo.")
    sufixo = Path(nome).suffix.lower()
    if sufixo not in EXTENSOES:
        if sufixo:
            erro(422, "Esse tipo de arquivo não é texto.")
        nome += ".txt"
    if len(nome) > 120:
        erro(422, "O nome passa de 120 caracteres.")
    return nome


def caminho_de(nome: str) -> tuple[Path, Path]:
    raiz = config.pasta_notas()
    alvo = raiz / nome
    if alvo.is_symlink():
        erro(422, "Atalhos não são abertos por aqui.")
    real = alvo.resolve()
    if real.parent != raiz:
        erro(422, "Esse arquivo está fora da pasta de notas.")
    return raiz, real


def normalizar(texto: str) -> str:
    return texto.replace("\r\n", "\n").replace("\r", "\n")


_TAGS = {"p", "br", "b", "strong", "i", "em", "u", "span", "h2", "ul", "ol", "li", "div"}
_COR = re.compile(r"#[0-9a-fA-F]{3,8}|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)")
_FONTE = re.compile(r"[A-Za-z0-9 ,\"'-]{1,80}")
_TAMANHO = re.compile(r"(\d{1,3}(\.\d+)?(px|pt|em|rem|%)|x{0,2}-?large|medium|small|smaller|larger)")


def _estilo_seguro(estilo: str) -> str:
    ok = []
    for parte in estilo.split(";"):
        if ":" not in parte:
            continue
        chave, valor = (p.strip() for p in parte.split(":", 1))
        chave = chave.lower()
        if chave in {"color", "background-color"} and _COR.fullmatch(valor):
            ok.append(f"{chave}: {valor}")
        elif chave == "font-size" and _TAMANHO.fullmatch(valor):
            ok.append(f"{chave}: {valor}")
        elif chave == "font-family" and _FONTE.fullmatch(valor):
            ok.append(f"{chave}: {valor}")
        elif chave == "font-weight" and valor.lower() in {"bold", "normal", "700", "400"}:
            ok.append(f"{chave}: {valor.lower()}")
        elif chave == "font-style" and valor.lower() in {"italic", "normal"}:
            ok.append(f"{chave}: {valor.lower()}")
    return "; ".join(ok)


def sanitizar_html(bruto: str) -> str:
    """Guarda só a formatação do editor. Tira script e o resto."""
    from html.parser import HTMLParser

    class Limpador(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.partes: list[str] = []
            self.ignorar = 0

        def handle_starttag(self, tag, attrs):
            tag = tag.lower()
            if tag in {"script", "style"}:
                self.ignorar += 1
                return
            if tag not in _TAGS:
                return
            estilo = ""
            for chave, valor in attrs:
                if chave.lower() == "style":
                    estilo = _estilo_seguro(valor or "")
            extra = f' style="{html.escape(estilo, quote=True)}"' if estilo else ""
            if tag == "br":
                self.partes.append("<br>")
                return
            self.partes.append(f"<{tag}{extra}>")

        def handle_endtag(self, tag):
            tag = tag.lower()
            if tag in {"script", "style"} and self.ignorar:
                self.ignorar -= 1
                return
            if tag in _TAGS and tag != "br":
                self.partes.append(f"</{tag}>")

        def handle_data(self, data):
            if not self.ignorar:
                self.partes.append(html.escape(data))

    parser = Limpador()
    parser.feed(bruto)
    parser.close()
    return "".join(parser.partes)


def ler_texto(data: dict) -> str:
    v = data.get("texto")
    if not isinstance(v, str):
        erro(422, "O conteúdo precisa ser texto.")
    if "\x00" in v:
        erro(422, "O arquivo tem um caractere que não é texto.")
    v = normalizar(v)
    try:
        bruto = v.encode("utf-8")
    except UnicodeEncodeError:
        erro(422, "O texto não cabe em UTF-8.")
    if len(bruto) > MAX_BYTES:
        erro(422, "O texto passa de 2 MB.")
    return v


def gravar(caminho: Path, texto: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f".{caminho.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(texto, encoding="utf-8", newline="\n")
        os.replace(tmp, caminho)
    finally:
        if tmp.exists():
            tmp.unlink()


def ficha(caminho: Path) -> dict:
    st = caminho.stat()
    quando = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
    return {"nome": caminho.name, "bytes": st.st_size, "atualizado_em": quando}


@router.get("/api/notas", dependencies=[Depends(so_neste_pc)])
def listar():
    raiz = config.pasta_notas()
    notas = []
    for caminho in raiz.iterdir():
        if caminho.is_symlink() or not caminho.is_file() or caminho.name.startswith("."):
            continue
        if caminho.suffix.lower() not in EXTENSOES:
            continue
        notas.append(ficha(caminho))
    notas.sort(key=lambda item: item["nome"].casefold())
    return {"pasta": str(raiz), "notas": notas}


@router.get("/api/notas/arquivo", dependencies=[Depends(so_neste_pc)])
def abrir(nome: str):
    nome = validar_nome(nome)
    _, caminho = caminho_de(nome)
    if not caminho.is_file():
        erro(404, "Arquivo não encontrado.")
    if caminho.stat().st_size > MAX_BYTES:
        erro(422, "O arquivo passa de 2 MB.")
    try:
        texto = normalizar(caminho.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        erro(422, "Este arquivo não é texto em UTF-8.")
    if "\x00" in texto:
        erro(422, "Este arquivo não é texto puro.")
    codigo = False
    fonte = None
    if nome.endswith(".html"):
        from .codigo import html_de_codigo

        # texto da nota formatada sai limpo. A fonte, quando existe, vai no campo fonte.
        codigo = html_de_codigo(texto)
        if codigo:
            fonte = texto
        texto = sanitizar_html(texto)
    ficha_arquivo = {**ficha(caminho), "texto": texto, "codigo": codigo}
    if fonte is not None:
        ficha_arquivo["fonte"] = fonte
    return ficha_arquivo


@router.put("/api/notas/arquivo", dependencies=[Depends(so_neste_pc)])
def salvar(data: dict):
    nome = validar_nome(str(data.get("nome") or ""))
    texto = ler_texto(data)
    # codigo true grava a fonte HTML. Sem isso, a nota formatada continua limpa.
    if nome.endswith(".html") and data.get("codigo") is not True:
        texto = sanitizar_html(texto)
    _, caminho = caminho_de(nome)
    gravar(caminho, texto)
    return ficha(caminho)


@router.delete("/api/notas/arquivo", dependencies=[Depends(so_neste_pc)])
def apagar(nome: str):
    nome = validar_nome(nome)
    _, caminho = caminho_de(nome)
    if caminho.is_symlink() or not caminho.is_file():
        erro(404, "Arquivo não encontrado.")
    caminho.unlink()
    return {"ok": True}
