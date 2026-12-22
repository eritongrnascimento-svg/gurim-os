"""Reconhecimento de código para ajudar a escrever.

A lista de funções segue a ideia do manual oficial do Notepad++
(https://npp-user-manual.org/docs/function-list/): o padrão acha a
função e o clique duplo leva até a linha. Os padrões são nossos, com
a expressão regular do Python, não o XML do Notepad++.

O completar e o realce ficam no editor, na hora da tecla. O conjunto
de palavras é curto de propósito. Não é o catálogo de 80 realces do
Scintilla.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends

from .comum import erro
from .notas import so_neste_pc

MAX_BYTES = 2 * 1024 * 1024
MAX_FUNCOES = 400

SUFIXOS = {
    ".py", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".css", ".xml", ".svg", ".json",
    ".sh", ".bash", ".sql", ".c", ".h", ".cpp", ".hpp", ".cc", ".java", ".go",
    ".rs", ".php", ".rb", ".lua", ".yml", ".yaml", ".toml", ".ini",
}

# Sufixo → linguagem. .html e .md já são notas; o modo decide se viram código.
_PELO_SUFIXO = {
    ".py": "python",
    ".js": "javascript", ".mjs": "javascript", ".jsx": "javascript",
    ".ts": "javascript", ".tsx": "javascript",
    ".css": "css",
    ".xml": "xml", ".svg": "xml",
    ".json": "json",
    ".sh": "shell", ".bash": "shell",
    ".sql": "sql",
    ".c": "c", ".h": "c",
    ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp", ".java": "java",
    ".go": "go", ".rs": "rust", ".php": "php", ".rb": "ruby", ".lua": "lua",
    ".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".ini": "ini",
    ".md": "markdown",
}

LINGUAGENS = {
    "python", "javascript", "css", "html", "xml", "json", "shell", "sql",
    "c", "cpp", "java", "go", "rust", "php", "ruby", "lua", "yaml", "toml",
    "ini", "markdown",
}

_TAGS_RICOS = {"p", "br", "b", "strong", "i", "em", "u", "span", "h2", "ul", "ol", "li", "div"}
_TAG = re.compile(r"<\s*/?\s*([A-Za-z][\w:-]*)")
_MARCA_HTML = ("<!doctype", "<html", "<head", "<script", "<style")

_PULAR_C = {"if", "for", "while", "switch", "catch", "else", "return", "sizeof", "throw", "new", "delete"}
_C = re.compile(
    r"^[ \t]*(?:(?:static|inline|virtual|explicit|constexpr|const|unsigned|signed|struct|enum|class|"
    r"extern|volatile|friend|public|private|protected|typename)[ \t]+)*"
    r"(?:[\w:*&<>,]+[ \t]+)+([A-Za-z_]\w*)[ \t]*\([^;]*\)[ \t]*(?:const[ \t]*)?\{?[ \t]*$"
)
_COMECO_C = re.compile(r"^[ \t]*(return|else|case|throw|new|delete)\b")

_REGRAS = {
    "python": (
        (re.compile(r"^[ \t]*class[ \t]+([A-Za-z_]\w*)"), "classe"),
        (re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+([A-Za-z_]\w*)[ \t]*\("), "funcao"),
    ),
    "javascript": (
        (re.compile(r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?class[ \t]+([A-Za-z_]\w*)"), "classe"),
        (re.compile(r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:async[ \t]+)?function[ \t*]+([A-Za-z_]\w*)"), "funcao"),
        (re.compile(
            r"^[ \t]*(?:export[ \t]+)?(?:const|let|var)[ \t]+([A-Za-z_]\w*)[ \t]*=[ \t]*"
            r"(?:async[ \t]+)?(?:\([^;\n]*\)|[A-Za-z_]\w*)[ \t]*=>"
        ), "funcao"),
    ),
    "go": (
        (re.compile(r"^[ \t]*func[ \t]+(?:\([^)\n]*\)[ \t]*)?([A-Za-z_]\w*)[ \t]*\("), "funcao"),
    ),
    "rust": (
        (re.compile(r"^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)*(?:async[ \t]+)?fn[ \t]+([A-Za-z_]\w*)"), "funcao"),
        (re.compile(r"^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)*(?:struct|enum|trait)[ \t]+([A-Za-z_]\w*)"), "classe"),
    ),
    "php": (
        (re.compile(
            r"^[ \t]*(?:(?:public|private|protected|static|final|abstract)[ \t]+)*function[ \t]+([A-Za-z_]\w*)"
        ), "funcao"),
        (re.compile(r"^[ \t]*(?:(?:abstract|final)[ \t]+)?class[ \t]+([A-Za-z_]\w*)"), "classe"),
    ),
    "ruby": (
        (re.compile(r"^[ \t]*class[ \t]+([A-Za-z_]\w*)"), "classe"),
        (re.compile(r"^[ \t]*def[ \t]+(?:self\.)?([A-Za-z_]\w*[?!]?)"), "funcao"),
    ),
    "lua": (
        (re.compile(r"^[ \t]*(?:local[ \t]+)?function[ \t]+([A-Za-z_][\w.:]*)"), "funcao"),
    ),
    "shell": (
        (re.compile(r"^[ \t]*function[ \t]+([A-Za-z_]\w+)\b"), "funcao"),
        (re.compile(r"^[ \t]*([A-Za-z_]\w*)[ \t]*\(\)[ \t]*\{?[ \t]*$"), "funcao"),
    ),
    "sql": (
        (re.compile(
            r"^[ \t]*create[ \t]+(?:or[ \t]+replace[ \t]+)?function[ \t]+([A-Za-z_]\w*)",
            re.IGNORECASE,
        ), "funcao"),
    ),
}

_FAMILIA = {
    "python": "hash", "shell": "hash", "ruby": "hash", "yaml": "hash", "toml": "hash",
    "javascript": "c", "c": "c", "cpp": "c", "java": "c", "go": "c", "rust": "c", "php": "php",
    "css": "css", "sql": "sql", "lua": "lua", "html": "html", "xml": "html",
    "ini": "ini",
}
_PULAR_SHELL = {"if", "for", "while", "case", "elif", "fi", "do", "done", "else", "in", "then"}
_ABRE = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
_PROXIMO_OK = set(")]}>\"',;:")

router = APIRouter(dependencies=[Depends(so_neste_pc)])


def parece_fonte_html(texto: str) -> bool:
    amostra = texto[:500].lstrip().lower()
    return any(marca in amostra for marca in _MARCA_HTML)


def html_de_codigo(texto: str) -> bool:
    """Nota formatada fica no editor rico. Fonte HTML abre como código."""
    if parece_fonte_html(texto):
        return True
    for achado in _TAG.finditer(texto[:8000]):
        if achado.group(1).lower() not in _TAGS_RICOS:
            return True
    return False


def linguagem_de(nome: str) -> str:
    sufixo = ""
    base = str(nome or "").strip().lower()
    if "." in base:
        sufixo = "." + base.rsplit(".", 1)[1]
    return _PELO_SUFIXO.get(sufixo, "")


def modo_codigo(nome: str, texto: str, escolha: str = "") -> str:
    """Linguagem do modo código, ou vazio quando a nota continua texto ou formato."""
    if escolha == "texto":
        return ""
    if escolha in LINGUAGENS:
        return escolha
    sufixo = linguagem_de(nome)
    if str(nome or "").lower().endswith(".html"):
        return "html" if parece_fonte_html(texto or "") else ""
    return sufixo


def pode_inserir(antes: str, depois: str, abre: str) -> bool:
    """Fecha o par quando o próximo caractere está livre.

    Aspas depois de letra ou número não fecham, para não partir um
    don't. O par abre no meio de print( porque o que vem depois está vazio.
    """
    if abre not in _ABRE:
        return False
    if abre in {'"', "'"} and antes and (antes[-1].isalnum() or antes[-1] == "_"):
        return False
    proximo = depois[:1]
    return proximo == "" or proximo.isspace() or proximo in _PROXIMO_OK


def _branco(chars: list[str], inicio: int, fim: int) -> None:
    for i in range(inicio, fim):
        if chars[i] != "\n":
            chars[i] = " "


def _apagar_comentarios(texto: str, linguagem: str) -> str:
    familia = _FAMILIA.get(linguagem, "")
    if not familia or familia == "html":
        return texto
    chars = list(texto)
    i = 0
    n = len(chars)
    while i < n:
        c = chars[i]
        d = chars[i + 1] if i + 1 < n else ""
        t = chars[i + 2] if i + 2 < n else ""
        if familia in {"hash", "php", "ini"} and c == "#":
            j = i
            while j < n and chars[j] != "\n":
                j += 1
            _branco(chars, i, j)
            i = j
            continue
        if familia == "ini" and c == ";":
            j = i
            while j < n and chars[j] != "\n":
                j += 1
            _branco(chars, i, j)
            i = j
            continue
        if familia == "lua" and c == "-" and d == "-":
            if t == "[" and i + 3 < n and chars[i + 3] == "[":
                j = texto.find("]]", i + 4)
                j = n if j < 0 else j + 2
            else:
                j = i
                while j < n and chars[j] != "\n":
                    j += 1
            _branco(chars, i, j)
            i = j
            continue
        if familia in {"c", "php", "css", "sql"} and c == "/" and d == "*":
            j = texto.find("*/", i + 2)
            j = n if j < 0 else j + 2
            _branco(chars, i, j)
            i = j
            continue
        if familia in {"c", "php", "sql"} and c == "/" and d == "/":
            j = i
            while j < n and chars[j] != "\n":
                j += 1
            _branco(chars, i, j)
            i = j
            continue
        if familia == "sql" and c == "-" and d == "-":
            j = i
            while j < n and chars[j] != "\n":
                j += 1
            _branco(chars, i, j)
            i = j
            continue
        if c in {'"', "'"} and familia != "css":
            aspas = c
            if d == aspas and t == aspas and familia == "hash":
                j = texto.find(aspas * 3, i + 3)
                j = n if j < 0 else j + 3
            else:
                j = i + 1
                while j < n and chars[j] != "\n":
                    if chars[j] == "\\":
                        j += 2
                        continue
                    if chars[j] == aspas:
                        j += 1
                        break
                    j += 1
            _branco(chars, i, j)
            i = j
            continue
        i += 1
    return "".join(chars)


def _acrescentar(saida: list[dict], nome: str, linha: int, tipo: str) -> bool:
    nome = nome.strip()
    if not nome:
        return False
    saida.append({"nome": nome[:120], "linha": linha, "tipo": tipo})
    return len(saida) >= MAX_FUNCOES


def _funcoes_markdown(texto: str) -> list[dict]:
    saida = []
    cerca = False
    for numero, linha in enumerate(texto.split("\n"), 1):
        if linha.lstrip().startswith("```"):
            cerca = not cerca
            continue
        if cerca:
            continue
        achado = re.match(r"(#{1,6})[ \t]+(\S.*?)\s*$", linha)
        if achado and _acrescentar(saida, achado.group(2), numero, "titulo"):
            break
    return saida


def _funcoes_c(texto: str) -> list[dict]:
    saida = []
    for numero, linha in enumerate(texto.split("\n"), 1):
        if _COMECO_C.match(linha):
            continue
        achado = _C.match(linha)
        if not achado or achado.group(1) in _PULAR_C:
            continue
        if _acrescentar(saida, achado.group(1), numero, "funcao"):
            break
    return saida


def _funcoes_regras(texto: str, linguagem: str) -> list[dict]:
    saida = []
    for numero, linha in enumerate(texto.split("\n"), 1):
        for padrao, tipo in _REGRAS[linguagem]:
            achado = padrao.match(linha)
            if not achado:
                continue
            nome = achado.group(1)
            if linguagem == "shell" and nome in _PULAR_SHELL:
                break
            if _acrescentar(saida, nome, numero, tipo):
                return saida
            break
    return saida


def listar_funcoes(linguagem: str, texto: str) -> list[dict]:
    if linguagem not in LINGUAGENS or not texto:
        return []
    if linguagem == "markdown":
        return _funcoes_markdown(texto)
    if linguagem in {"c", "cpp", "java"}:
        return _funcoes_c(_apagar_comentarios(texto, linguagem))
    if linguagem not in _REGRAS:
        return []
    return _funcoes_regras(_apagar_comentarios(texto, linguagem), linguagem)


@router.post("/api/codigo/funcoes")
def funcoes(corpo: dict):
    if not isinstance(corpo, dict):
        erro(422, "O pedido precisa ser um objeto.")
    texto = corpo.get("texto")
    if not isinstance(texto, str):
        erro(422, "O conteúdo precisa ser texto.")
    if "\x00" in texto:
        erro(422, "O texto tem um caractere que não é texto.")
    try:
        tamanho = len(texto.encode("utf-8"))
    except UnicodeEncodeError:
        erro(422, "O texto não cabe em UTF-8.")
    if tamanho > MAX_BYTES:
        erro(422, "O texto passa de 2 MB.")
    escolha = str(corpo.get("linguagem") or "")
    nome = str(corpo.get("nome") or "")
    linguagem = escolha if escolha in LINGUAGENS else modo_codigo(nome, texto)
    return {"linguagem": linguagem, "funcoes": listar_funcoes(linguagem, texto)}
