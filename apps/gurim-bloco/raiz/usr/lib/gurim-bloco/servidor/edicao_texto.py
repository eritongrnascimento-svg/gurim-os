"""Operações de texto do menu Edit e do menu Search do Notepad++.

A descrição de cada ação segue o manual oficial:
https://npp-user-manual.org/docs/editing/
https://npp-user-manual.org/docs/searching/

O motor de expressão regular aqui é o da biblioteca padrão do Python, não o Boost
que o Notepad++ usa. A pasta de notas grava sempre LF; a conversão de fim de
linha fica registrada para o download.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
TAB = 4
MAX_BUSCA = 2000
MAX_RESULTADOS = 300

# Equivalente curto do commentLine / commentStart / commentEnd do langs.xml.
# Texto puro não tem linguagem no manual; usamos # , o comentário de linha mais comum.
_JS = ("// ", "/* ", " */")
_C = ("// ", "/* ", " */")
_HASH = ("# ", "", "")
COMENTARIO = {
    ".py": _HASH,
    ".sh": _HASH,
    ".bash": _HASH,
    ".rb": ("# ", "=begin ", " =end"),
    ".yml": _HASH,
    ".yaml": _HASH,
    ".toml": _HASH,
    ".ini": ("# ", "", ""),
    ".js": _JS,
    ".mjs": _JS,
    ".jsx": _JS,
    ".ts": _JS,
    ".tsx": _JS,
    ".php": _JS,
    ".css": ("", "/* ", " */"),
    ".html": ("", "<!-- ", " -->"),
    ".xml": ("", "<!-- ", " -->"),
    ".svg": ("", "<!-- ", " -->"),
    ".md": ("", "<!-- ", " -->"),
    ".c": _C,
    ".h": _C,
    ".cpp": _C,
    ".hpp": _C,
    ".cc": _C,
    ".java": _C,
    ".go": _C,
    ".rs": _C,
    ".sql": ("-- ", "/* ", " */"),
    ".lua": ("-- ", "--[[ ", " ]]"),
    ".json": ("", "", ""),
    ".txt": _HASH,
    ".log": _HASH,
    ".text": _HASH,
    ".csv": _HASH,
}


class EdicaoErro(ValueError):
    pass


def _texto(valor) -> str:
    if not isinstance(valor, str):
        raise EdicaoErro("O conteúdo precisa ser texto.")
    if "\x00" in valor:
        raise EdicaoErro("O texto tem um caractere que não é texto.")
    try:
        bruto = valor.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise EdicaoErro("O texto não cabe em UTF-8.") from exc
    if len(bruto) > MAX_BYTES:
        raise EdicaoErro("O texto passa de 2 MB.")
    return valor


def _faixa(texto: str, inicio, fim) -> tuple[int, int]:
    n = len(texto)
    try:
        a = int(inicio)
        b = int(fim)
    except (TypeError, ValueError) as exc:
        raise EdicaoErro("A seleção não é um número.") from exc
    a = max(0, min(a, n))
    b = max(0, min(b, n))
    if b < a:
        a, b = b, a
    return a, b


def _linhas(texto: str, inicio: int, fim: int, vazio: str) -> tuple[list[str], int, int]:
    linhas = texto.split("\n")
    if inicio == fim:
        if vazio == "documento":
            return linhas, 0, len(linhas)
        i = texto[:inicio].count("\n")
        return linhas, i, min(i + 1, len(linhas))
    a = texto[:inicio].count("\n")
    if fim > 0 and texto[fim - 1] == "\n":
        b = texto[:fim].count("\n") - 1
    else:
        b = texto[:fim].count("\n")
    if b < a:
        b = a
    return linhas, a, min(b + 1, len(linhas))


def _fim_faixa(linhas: list[str], b: int) -> int:
    if b <= 0:
        return 0
    return sum(len(x) + 1 for x in linhas[: b - 1]) + len(linhas[b - 1])


def _inicio_faixa(linhas: list[str], a: int) -> int:
    return sum(len(x) + 1 for x in linhas[:a])


def _trocar(linhas: list[str], a: int, b: int, novas: list[str]) -> tuple[str, int, int]:
    tudo = linhas[:a] + novas + linhas[b:]
    ini = _inicio_faixa(tudo, a)
    if not novas:
        return "\n".join(tudo), ini, ini
    fim = _fim_faixa(tudo, a + len(novas))
    return "\n".join(tudo), ini, fim


def _resposta(texto: str, inicio: int, fim: int, aviso: str = "", **extra) -> dict:
    base = {
        "texto": texto,
        "inicio": inicio,
        "fim": fim,
        "aviso": aviso,
        "contagem": extra.pop("contagem", 0),
        "encontrado": extra.pop("encontrado", True),
        "trechos": extra.pop("trechos", []),
        "eol": extra.pop("eol", ""),
    }
    base.update(extra)
    return base


def _caixa(texto: str, inicio: int, fim: int, fn) -> dict:
    if inicio == fim:
        raise EdicaoErro("Selecione o trecho que vai mudar de caixa.")
    novo = texto[:inicio] + fn(texto[inicio:fim]) + texto[fim:]
    return _resposta(novo, inicio, fim)


def _frase(trecho: str, mistura: bool) -> str:
    base = list(trecho if mistura else trecho.lower())
    comecar = True
    for i, ch in enumerate(base):
        if comecar and ch.isalpha():
            base[i] = ch.upper()
            comecar = False
        if ch in ".!?":
            comecar = True
    return "".join(base)


def _titulo(trecho: str, mistura: bool) -> str:
    base = list(trecho if mistura else trecho.lower())
    comecar = True
    for i, ch in enumerate(base):
        if ch.isalnum():
            if comecar:
                base[i] = ch.upper()
                comecar = False
        else:
            comecar = True
    return "".join(base)


def _aleatorio(trecho: str, semente) -> str:
    rng = random.Random(semente)
    return "".join(ch.upper() if ch.isalpha() and rng.randrange(2) else ch.lower() if ch.isalpha() else ch for ch in trecho)


def expandir_tab(linha: str, tab: int = TAB) -> str:
    coluna = 0
    saida = []
    for ch in linha:
        if ch == "\t":
            n = tab - (coluna % tab)
            saida.append(" " * n)
            coluna += n
        else:
            saida.append(ch)
            coluna += 1 if ch != "\n" else 0
    return "".join(saida)


def comprimir_espacos(linha: str, tab: int = TAB, so_inicio: bool = False) -> str:
    saida = []
    i = 0
    coluna = 0
    while i < len(linha):
        ch = linha[i]
        if ch == " ":
            j = i
            while j < len(linha) and linha[j] == " ":
                j += 1
            while i < j:
                falta = tab - (coluna % tab)
                if j - i >= falta:
                    saida.append("\t")
                    i += falta
                    coluna += falta
                else:
                    saida.append(linha[i:j])
                    coluna += j - i
                    i = j
            if so_inicio:
                saida.append(linha[i:])
                break
            continue
        if ch == "\t":
            falta = tab - (coluna % tab)
            saida.append("\t")
            coluna += falta
            i += 1
            if so_inicio and (i >= len(linha) or linha[i] not in " \t"):
                saida.append(linha[i:])
                break
            continue
        if so_inicio:
            saida.append(linha[i:])
            break
        saida.append(ch)
        coluna += 1
        i += 1
    return "".join(saida)


def _aparar(linha: str, lado: str) -> str:
    if lado == "fim":
        return linha.rstrip(" \t")
    if lado == "inicio":
        return linha.lstrip(" \t")
    return linha.strip(" \t")


def chave_inteiro(linha: str):
    achou = re.search(r"-?\d+", linha)
    if not achou:
        return (3, linha)
    antes = linha[: achou.start()]
    if antes.strip(" \t") == "":
        grupo = 0 if achou.start() > 0 else 1
        return (grupo, achou.start(), int(achou.group()), linha[achou.end() :])
    return (2, antes, int(achou.group()), linha[achou.end() :])


def chave_decimal(linha: str, sep: str):
    achou = re.search(r"-?\d[\d.,]*", linha)
    if not achou:
        return (1, linha)
    token = achou.group()
    if sep == ",":
        token = token.replace(".", "").replace(",", ".")
    else:
        token = token.replace(",", "")
    try:
        return (0, float(token), linha)
    except ValueError:
        return (1, linha)


def _pedacos_locale(linha: str):
    partes = []
    for numero, resto in re.findall(r"(\d+)|(\D+)", linha):
        if numero:
            partes.append((0, int(numero)))
        else:
            partes.append((1, resto.casefold()))
    return tuple(partes)


def ordenar_linhas(linhas: list[str], modo: str, semente=None) -> list[str]:
    reverso = modo.endswith("-desc")
    base = modo[: -len("-desc")] if reverso else modo[: -len("-asc")] if modo.endswith("-asc") else modo

    def estavel(chave):
        return sorted(linhas, key=chave, reverse=reverso)

    if base == "lex":
        return estavel(lambda s: s)
    if base == "lex-ci":
        return estavel(lambda s: s.casefold())
    if base == "local":
        return estavel(_pedacos_locale)
    if base == "int":
        return estavel(chave_inteiro)
    if base == "dec-virgula":
        return estavel(lambda s: chave_decimal(s, ","))
    if base == "dec-ponto":
        return estavel(lambda s: chave_decimal(s, "."))
    if base == "tamanho":
        return estavel(len)
    if base == "aleatorio":
        copia = list(linhas)
        random.Random(semente).shuffle(copia)
        return copia
    raise EdicaoErro("Escolha um modo de ordenação.")


def _estilo(nome: str) -> tuple[str, str, str]:
    sufixo = Path(str(nome or "")).suffix.lower()
    return COMENTARIO.get(sufixo, COMENTARIO[".txt"])


def _sem_marca(linha: str, prefixo: str, sufixo: str) -> str:
    if prefixo and linha.startswith(prefixo):
        linha = linha[len(prefixo) :]
    if sufixo and linha.endswith(sufixo):
        linha = linha[: -len(sufixo)]
    return linha


def _todas_marcadas(linhas: list[str], prefixo: str, sufixo: str) -> bool:
    if not linhas:
        return False
    for linha in linhas:
        if prefixo and not linha.startswith(prefixo):
            return False
        if sufixo and not linha.endswith(sufixo):
            return False
        if not prefixo and not sufixo:
            return False
    return True


def decodificar_estendido(bruto: str) -> str:
    if len(bruto) > MAX_BUSCA:
        raise EdicaoErro("A busca passa do limite.")
    saida = []
    i = 0
    while i < len(bruto):
        if bruto[i] != "\\" or i + 1 >= len(bruto):
            saida.append(bruto[i])
            i += 1
            continue
        c = bruto[i + 1]
        if c in "nrt\\":
            saida.append({"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}[c])
            i += 2
            continue
        if c == "0" and (i + 2 >= len(bruto) or not bruto[i + 2].isdigit()):
            raise EdicaoErro("O caractere nulo não entra numa nota.")
        if c == "x" and i + 3 < len(bruto) and re.fullmatch(r"[0-9A-Fa-f]{2}", bruto[i + 2 : i + 4]):
            saida.append(chr(int(bruto[i + 2 : i + 4], 16)))
            i += 4
            continue
        if c == "u" and i + 5 < len(bruto) and re.fullmatch(r"[0-9A-Fa-f]{4}", bruto[i + 2 : i + 6]):
            saida.append(chr(int(bruto[i + 2 : i + 6], 16)))
            i += 6
            continue
        if c == "d" and i + 4 < len(bruto) and bruto[i + 2 : i + 5].isdigit():
            valor = int(bruto[i + 2 : i + 5])
            if valor > 255:
                raise EdicaoErro("O código estendido passa de um byte.")
            saida.append(chr(valor))
            i += 5
            continue
        if c == "o" and i + 4 < len(bruto) and re.fullmatch(r"[0-7]{3}", bruto[i + 2 : i + 5]):
            saida.append(chr(int(bruto[i + 2 : i + 5], 8)))
            i += 5
            continue
        if c == "b" and i + 9 < len(bruto) and re.fullmatch(r"[01]{8}", bruto[i + 2 : i + 10]):
            saida.append(chr(int(bruto[i + 2 : i + 10], 2)))
            i += 10
            continue
        saida.append("\\")
        saida.append(c)
        i += 2
    if any(ch == "\x00" for ch in saida):
        raise EdicaoErro("O caractere nulo não entra numa nota.")
    return "".join(saida)


def _palavra(ch: str) -> bool:
    return ch == "_" or ch.isalnum()


def _vizinho(borda_palavra: bool, vizinho: str, na_borda: bool) -> bool:
    if na_borda or vizinho in " \t":
        return True
    if borda_palavra:
        return not _palavra(vizinho)
    return _palavra(vizinho)


def _palavra_inteira(texto: str, inicio: int, fim: int, termo: str) -> bool:
    if not termo:
        return False
    return _vizinho(_palavra(termo[0]), "" if inicio == 0 else texto[inicio - 1], inicio == 0) and _vizinho(
        _palavra(termo[-1]), "" if fim >= len(texto) else texto[fim], fim >= len(texto)
    )


def _compilado(busca: str, modo: str, caixa: bool):
    if not busca:
        raise EdicaoErro("Informe o texto a localizar.")
    if len(busca) > MAX_BUSCA:
        raise EdicaoErro("A busca passa do limite.")
    if modo == "regex":
        try:
            return "regex", re.compile(busca, 0 if caixa else re.IGNORECASE)
        except re.error as exc:
            raise EdicaoErro("Expressão regular inválida.") from exc
    termo = decodificar_estendido(busca) if modo == "estendido" else busca
    try:
        return "literal", re.compile(re.escape(termo), 0 if caixa else re.IGNORECASE), termo
    except re.error as exc:
        raise EdicaoErro("Não deu para montar essa busca.") from exc


def _ocorrencias(texto: str, busca: str, modo: str, caixa: bool, palavra: bool) -> list[tuple[int, int, re.Match | None]]:
    comp = _compilado(busca, modo, caixa)
    if comp[0] == "regex":
        expr = comp[1]
        termo = busca
        usar_palavra = False
    else:
        _, expr, termo = comp
        usar_palavra = palavra
    achados = []
    for encontrado in expr.finditer(texto):
        if encontrado.end() == encontrado.start():
            continue
        if usar_palavra and not _palavra_inteira(texto, encontrado.start(), encontrado.end(), termo):
            continue
        achados.append((encontrado.start(), encontrado.end(), encontrado if comp[0] == "regex" else None))
        if len(achados) > 10000:
            raise EdicaoErro("Há ocorrências demais. Afine a busca.")
    return achados


def _troca_de(modelo: str, modo: str, encontrado: re.Match | None) -> str:
    if modo == "estendido":
        return decodificar_estendido(modelo)
    if modo != "regex" or encontrado is None:
        return modelo
    saida = []
    i = 0
    while i < len(modelo):
        ch = modelo[i]
        if ch == "\\" and i + 1 < len(modelo):
            nxt = modelo[i + 1]
            if nxt in "nrt\\":
                saida.append({"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}[nxt])
                i += 2
                continue
            if nxt.isdigit():
                saida.append(encontrado.group(int(nxt)) or "")
                i += 2
                continue
        if ch == "$" and i + 1 < len(modelo) and modelo[i + 1].isdigit():
            j = i + 1
            while j < len(modelo) and modelo[j].isdigit():
                j += 1
            saida.append(encontrado.group(int(modelo[i + 1 : j])) or "")
            i = j
            continue
        saida.append(ch)
        i += 1
    return "".join(saida)


def _intervalo(texto: str, inicio: int, fim: int, opcoes: dict, tudo: bool) -> tuple[int, int]:
    if opcoes.get("na_selecao") and inicio != fim:
        return inicio, fim
    if not tudo:
        return 0, len(texto)
    if opcoes.get("volta"):
        return 0, len(texto)
    if opcoes.get("tras"):
        return 0, fim if inicio != fim else inicio
    return inicio, len(texto)


def _opcoes_busca(opcoes: dict) -> tuple[str, bool, bool]:
    modo = str(opcoes.get("modo") or "normal")
    if modo not in {"normal", "estendido", "regex"}:
        raise EdicaoErro("O modo de busca é normal, estendido ou expressão regular.")
    return modo, bool(opcoes.get("caixa")), bool(opcoes.get("palavra")) and modo != "regex"


def localizar_proxima(texto: str, inicio: int, fim: int, opcoes: dict) -> dict:
    modo, caixa, palavra = _opcoes_busca(opcoes)
    busca = str(opcoes.get("busca") or "")
    achados = _ocorrencias(texto, busca, modo, caixa, palavra)
    de = fim if inicio != fim else inicio
    if opcoes.get("tras"):
        candidatos = [item for item in achados if item[1] <= inicio]
        if not candidatos and opcoes.get("volta"):
            candidatos = [item for item in achados if item[0] >= inicio]
            aviso = "A busca voltou ao fim do texto." if candidatos else ""
        else:
            aviso = ""
        escolhido = candidatos[-1] if candidatos else None
    else:
        candidatos = [item for item in achados if item[0] >= de]
        if not candidatos and opcoes.get("volta"):
            candidatos = [item for item in achados if item[1] <= de]
            aviso = "A busca voltou ao início do texto." if candidatos else ""
        else:
            aviso = ""
        escolhido = candidatos[0] if candidatos else None
    if not escolhido:
        return _resposta(texto, inicio, fim, "Não encontrei esse trecho.", encontrado=False)
    return _resposta(texto, escolhido[0], escolhido[1], aviso, encontrado=True, contagem=1)


def contar(texto: str, inicio: int, fim: int, opcoes: dict) -> dict:
    modo, caixa, palavra = _opcoes_busca(opcoes)
    a, b = _intervalo(texto, inicio, fim, opcoes, True)
    total = sum(1 for ini, fim_item, _ in _ocorrencias(texto, str(opcoes.get("busca") or ""), modo, caixa, palavra) if ini >= a and fim_item <= b)
    aviso = f"{total} {'correspondência' if total == 1 else 'correspondências'}."
    return _resposta(texto, inicio, fim, aviso, contagem=total, encontrado=total > 0)


def substituir(texto: str, inicio: int, fim: int, opcoes: dict, todas: bool) -> dict:
    modo, caixa, palavra = _opcoes_busca(opcoes)
    busca = str(opcoes.get("busca") or "")
    modelo = str(opcoes.get("troca") if opcoes.get("troca") is not None else "")
    achados = _ocorrencias(texto, busca, modo, caixa, palavra)
    if not todas:
        atual = next((item for item in achados if item[0] == inicio and item[1] == fim), None)
        if atual is None:
            return localizar_proxima(texto, inicio, fim, opcoes)
        ini, fim_item, encontrado = atual
        peca = _troca_de(modelo, modo, encontrado)
        novo = texto[:ini] + peca + texto[fim_item:]
        cursor = ini + len(peca)
        seguinte = localizar_proxima(novo, cursor, cursor, opcoes)
        aviso = "Substituí 1 ocorrência."
        if seguinte["encontrado"]:
            return _resposta(novo, seguinte["inicio"], seguinte["fim"], aviso, contagem=1)
        return _resposta(novo, cursor, cursor, aviso, contagem=1)
    a, b = _intervalo(texto, inicio, fim, opcoes, True)
    partes = []
    ultimo = 0
    n = 0
    for ini, fim_item, encontrado in achados:
        if ini < a or fim_item > b or ini < ultimo:
            continue
        partes.append(texto[ultimo:ini])
        peca = _troca_de(modelo, modo, encontrado)
        partes.append(peca)
        ultimo = fim_item
        n += 1
    partes.append(texto[ultimo:])
    novo = "".join(partes)
    if "\x00" in novo:
        raise EdicaoErro("O resultado teria um caractere nulo.")
    aviso = f"Substituí {n} {'ocorrência' if n == 1 else 'ocorrências'}."
    return _resposta(novo, 0, 0, aviso, contagem=n, encontrado=n > 0)


def marcar_linhas(texto: str, inicio: int, fim: int, opcoes: dict) -> dict:
    modo, caixa, palavra = _opcoes_busca(opcoes)
    a, b = _intervalo(texto, inicio, fim, opcoes, True)
    linhas = set()
    for ini, fim_item, _ in _ocorrencias(texto, str(opcoes.get("busca") or ""), modo, caixa, palavra):
        if ini < a or fim_item > b:
            continue
        primeira = texto[:ini].count("\n")
        ultima = texto[:fim_item].count("\n")
        linhas.update(range(primeira, ultima + 1))
    marcas = sorted(linhas)
    aviso = f"{len(marcas)} {'linha marcada' if len(marcas) == 1 else 'linhas marcadas'}."
    return _resposta(texto, inicio, fim, aviso, contagem=len(marcas), marcas=marcas, encontrado=bool(marcas))


def _numero(valor: str, base: int) -> int:
    bruto = str(valor or "").strip()
    if bruto.lower().startswith("0x") and base == 16:
        bruto = bruto[2:]
    if bruto == "":
        return 0
    try:
        return int(bruto, base)
    except ValueError as exc:
        raise EdicaoErro("O número não cabe nesse formato.") from exc


def sequencia_numeros(opcoes: dict, quantidade: int) -> list[str]:
    formato = str(opcoes.get("formato") or "dec")
    base = {"dec": 10, "hex": 16, "oct": 8, "bin": 2}.get(formato)
    if base is None:
        raise EdicaoErro("O formato é decimal, hexadecimal, octal ou binário.")
    atual = _numero(opcoes.get("inicial") or "1", base)
    passo = _numero(opcoes.get("passo") if opcoes.get("passo") is not None else "1", base)
    try:
        repetir = int(opcoes.get("repetir") or 1)
    except (TypeError, ValueError) as exc:
        raise EdicaoErro("A repetição precisa ser um número.") from exc
    if repetir < 1:
        repetir = 1
    if quantidade < 1:
        raise EdicaoErro("Não há linhas para numerar.")
    valores = []
    feitos = 0
    for _ in range(quantidade):
        if atual < 0 and base != 10:
            raise EdicaoErro("Número negativo só no formato decimal.")
        valores.append(atual)
        feitos += 1
        if feitos >= repetir:
            atual += passo
            feitos = 0
    textos = []
    for valor in valores:
        if base == 10:
            textos.append(str(valor))
        elif base == 16:
            textos.append(format(valor, "x"))
        elif base == 8:
            textos.append(format(valor, "o"))
        else:
            textos.append(format(valor, "b"))
    if opcoes.get("maiusculo") and base == 16:
        textos = [item.upper() for item in textos]
    leading = str(opcoes.get("leading") or "nada")
    if leading not in {"nada", "zeros", "espacos"}:
        raise EdicaoErro("O preenchimento é nada, zeros ou espaços.")
    if leading == "nada":
        return textos
    largura = max(len(item[1:] if item.startswith("-") else item) for item in textos)
    saida = []
    for item in textos:
        sinal = ""
        corpo = item
        if item.startswith("-"):
            sinal = "-"
            corpo = item[1:]
        cheio = corpo.rjust(largura, "0" if leading == "zeros" else " ")
        saida.append(sinal + cheio)
    return saida


def inserir_na_coluna(linhas: list[str], a: int, b: int, coluna: int, pecas: list[str]) -> list[str]:
    if coluna < 0:
        raise EdicaoErro("A coluna começa em 0.")
    novas = []
    for indice, linha in enumerate(linhas[a:b]):
        peca = pecas[indice] if indice < len(pecas) else pecas[-1]
        if len(linha) < coluna:
            linha = linha + (" " * (coluna - len(linha)))
        novas.append(linha[:coluna] + peca + linha[coluna:])
    return novas


def dividir_linha(linha: str, coluna: int) -> list[str]:
    if coluna < 1:
        raise EdicaoErro("A coluna da divisão começa em 1.")
    if len(linha) <= coluna:
        return [linha]
    pedacos = []
    while len(linha) > coluna:
        pedacos.append(linha[:coluna])
        linha = linha[coluna:]
    pedacos.append(linha)
    return pedacos


def casa_filtro(nome: str, filtros: str) -> bool:
    partes = str(filtros or "").split()
    if not partes:
        return True
    inclui = []
    exclui = []
    for parte in partes:
        if parte.startswith("!\\") or parte.startswith("!/") or parte.startswith("!+"):
            continue
        if parte.startswith("!"):
            exclui.append(parte[1:])
        else:
            inclui.append(parte)
    if not inclui:
        inclui = ["*"]

    def um(padrao: str) -> bool:
        if padrao in {"*.*", "*"}:
            return True
        alvo = nome.casefold()
        regra = padrao.casefold()
        return alvo == regra or Path(alvo).match(regra)

    if any(um(padrao) for padrao in exclui):
        return False
    return any(um(padrao) for padrao in inclui)


def ir_para(texto: str, opcoes: dict) -> dict:
    modo = str(opcoes.get("destino") or "linha")
    try:
        numero = int(opcoes.get("numero"))
    except (TypeError, ValueError) as exc:
        raise EdicaoErro("Informe o número da linha ou do deslocamento.") from exc
    if modo == "linha":
        if numero < 1:
            raise EdicaoErro("A primeira linha é a 1.")
        linhas = texto.split("\n")
        numero = min(numero, len(linhas))
        pos = _inicio_faixa(linhas, numero - 1)
        return _resposta(texto, pos, pos, f"Linha {numero}.")
    if modo == "deslocamento":
        if numero < 0:
            raise EdicaoErro("O deslocamento começa em 0.")
        pos = min(numero, len(texto))
        return _resposta(texto, pos, pos, f"Posição {pos}.")
    raise EdicaoErro("O destino é uma linha ou um deslocamento.")


def chave_correspondente(texto: str, inicio: int, selecionar: bool) -> dict:
    pares = {"(": ")", "[": "]", "{": "}"}
    fecha = {valor: chave for chave, valor in pares.items()}
    candidatos = []
    if inicio < len(texto) and texto[inicio] in "()[]{}":
        candidatos.append(inicio)
    if inicio > 0 and texto[inicio - 1] in "()[]{}":
        candidatos.append(inicio - 1)
    for i in candidatos:
        ch = texto[i]
        nivel = 0
        if ch in pares:
            alvo = pares[ch]
            for j in range(i, len(texto)):
                if texto[j] == ch:
                    nivel += 1
                elif texto[j] == alvo:
                    nivel -= 1
                    if nivel == 0:
                        if selecionar:
                            return _resposta(texto, i, j + 1, "")
                        return _resposta(texto, j, j, "")
        elif ch in fecha:
            alvo = fecha[ch]
            for j in range(i, -1, -1):
                if texto[j] == ch:
                    nivel += 1
                elif texto[j] == alvo:
                    nivel -= 1
                    if nivel == 0:
                        if selecionar:
                            return _resposta(texto, j, i + 1, "")
                        return _resposta(texto, j, j, "")
    raise EdicaoErro("Não há par de (), [] ou {} ao lado do cursor.")


def _coluna(opcoes: dict, padrao: int) -> int:
    if opcoes.get("coluna") is None or opcoes.get("coluna") == "":
        return padrao
    try:
        return int(opcoes.get("coluna"))
    except (TypeError, ValueError) as exc:
        raise EdicaoErro("A coluna precisa ser um número.") from exc


def aplicar(pedido: dict) -> dict:
    if not isinstance(pedido, dict):
        raise EdicaoErro("O pedido precisa ser um objeto.")
    acao = str(pedido.get("acao") or "")
    texto = _texto(pedido.get("texto") if pedido.get("texto") is not None else "")
    inicio, fim = _faixa(texto, pedido.get("inicio") or 0, pedido.get("fim") if pedido.get("fim") is not None else pedido.get("inicio") or 0)
    opcoes = pedido.get("opcoes") if isinstance(pedido.get("opcoes"), dict) else {}
    semente = opcoes.get("semente")

    caixas = {
        "maiusculas": str.upper,
        "minusculas": str.lower,
        "inverter": str.swapcase,
        "titulo": lambda s: _titulo(s, False),
        "titulo-mistura": lambda s: _titulo(s, True),
        "frase": lambda s: _frase(s, False),
        "frase-mistura": lambda s: _frase(s, True),
        "aleatorio": lambda s: _aleatorio(s, semente),
    }
    if acao in caixas:
        return _caixa(texto, inicio, fim, caixas[acao])

    if acao in {"localizar", "contar", "substituir", "substituir-tudo", "marcar"}:
        if acao == "localizar":
            return localizar_proxima(texto, inicio, fim, opcoes)
        if acao == "contar":
            return contar(texto, inicio, fim, opcoes)
        if acao == "marcar":
            return marcar_linhas(texto, inicio, fim, opcoes)
        return substituir(texto, inicio, fim, opcoes, acao == "substituir-tudo")

    if acao == "ir":
        return ir_para(texto, opcoes)
    if acao == "chave":
        return chave_correspondente(texto, inicio, False)
    if acao == "selecionar-chave":
        return chave_correspondente(texto, inicio, True)
    if acao in {"eol-windows", "eol-unix", "eol-mac"}:
        codigo = {"eol-windows": "crlf", "eol-unix": "lf", "eol-mac": "cr"}[acao]
        return _resposta(texto, inicio, fim, "O download usa esse fim de linha. A pasta de notas continua gravando LF.", eol=codigo)

    documento = acao in {
        "remover-vazias", "remover-em-branco", "aparar-fim", "aparar-inicio", "aparar-ambos",
        "fim-para-espaco", "aparar-e-espaco", "tab-para-espaco", "espaco-para-tab", "espaco-para-tab-inicio",
    }
    vazio = "documento" if (documento and inicio == fim) or acao in {
        "remover-duplicadas", "remover-seguidas", "inverter-ordem", "aleatorizar", "ordenar",
    } and inicio == fim else "atual"
    if acao in {"remover-duplicadas", "remover-seguidas", "inverter-ordem", "aleatorizar", "ordenar"} and inicio == fim:
        vazio = "documento"
    linhas, a, b = _linhas(texto, inicio, fim, "documento" if vazio == "documento" else "atual")
    trecho = linhas[a:b]

    if acao == "duplicar":
        i = texto[:inicio].count("\n")
        linhas, a, b = texto.split("\n"), i, i + 1
        return _resposta(*_trocar(linhas, a, b, [linhas[a], linhas[a]]))
    if acao == "remover-duplicadas":
        vistas = set()
        novas = []
        for linha in trecho:
            if linha in vistas:
                continue
            vistas.add(linha)
            novas.append(linha)
        aviso = "As linhas repetidas saíram. Os marcadores precisam ser refeitos." if len(novas) != len(trecho) else ""
        return _resposta(*_trocar(linhas, a, b, novas), aviso)
    if acao == "remover-seguidas":
        novas = []
        for linha in trecho:
            if novas and novas[-1] == linha:
                continue
            novas.append(linha)
        return _resposta(*_trocar(linhas, a, b, novas))
    if acao == "dividir":
        try:
            coluna = int(opcoes.get("coluna") or 80)
        except (TypeError, ValueError) as exc:
            raise EdicaoErro("A coluna precisa ser um número.") from exc
        novas = []
        for linha in trecho:
            novas.extend(dividir_linha(linha, coluna))
        return _resposta(*_trocar(linhas, a, b, novas))
    if acao == "juntar":
        if b - a < 2:
            raise EdicaoErro("Selecione pelo menos duas linhas para juntar.")
        return _resposta(*_trocar(linhas, a, b, [" ".join(trecho)]))
    if acao == "remover-vazias":
        return _resposta(*_trocar(linhas, a, b, [linha for linha in trecho if linha != ""]))
    if acao == "remover-em-branco":
        return _resposta(*_trocar(linhas, a, b, [linha for linha in trecho if linha.strip(" \t") != ""]))
    if acao == "subir":
        if a == 0:
            return _resposta(texto, inicio, fim, "A linha já está no topo.")
        bloco = linhas[a - 1 : b]
        bloco = bloco[1:] + bloco[:1]
        return _resposta(*_trocar(linhas, a - 1, b, bloco))
    if acao == "descer":
        if b >= len(linhas):
            return _resposta(texto, inicio, fim, "A linha já está no fim.")
        bloco = linhas[a : b + 1]
        bloco = bloco[-1:] + bloco[:-1]
        return _resposta(*_trocar(linhas, a, b + 1, bloco))
    if acao == "inverter-ordem":
        return _resposta(*_trocar(linhas, a, b, list(reversed(trecho))))
    if acao == "aleatorizar":
        copia = list(trecho)
        random.Random(semente).shuffle(copia)
        return _resposta(*_trocar(linhas, a, b, copia))
    if acao == "ordenar":
        modo = str(opcoes.get("modo") or "lex-asc")
        return _resposta(*_trocar(linhas, a, b, ordenar_linhas(trecho, modo, semente)))
    if acao in {"aumentar", "diminuir"}:
        novas = []
        for linha in trecho:
            if acao == "aumentar":
                novas.append((" " * TAB) + linha)
            elif linha.startswith("\t"):
                novas.append(linha[1:])
            elif linha.startswith(" "):
                novas.append(linha[min(TAB, len(linha) - len(linha.lstrip(" "))) :])
            else:
                novas.append(linha)
        return _resposta(*_trocar(linhas, a, b, novas))
    if acao in {"comentar", "descomentar"}:
        prefixo, abre, fecha = _estilo(str(opcoes.get("nome") or ""))
        if prefixo:
            marca, sufixo = prefixo, ""
        elif abre:
            marca, sufixo = abre, fecha
        else:
            raise EdicaoErro("Esse tipo de arquivo não tem comentário de linha.")
        if acao == "comentar":
            novas = [marca + linha + sufixo for linha in trecho]
        else:
            if not _todas_marcadas(trecho, marca, sufixo):
                raise EdicaoErro("Essas linhas não estão comentadas desse jeito.")
            novas = [_sem_marca(linha, marca, sufixo) for linha in trecho]
        return _resposta(*_trocar(linhas, a, b, novas))
    if acao in {"comentar-bloco", "descomentar-bloco"}:
        _, abre, fecha = _estilo(str(opcoes.get("nome") or ""))
        if not abre:
            prefixo, _, _ = _estilo(str(opcoes.get("nome") or ""))
            if not prefixo:
                raise EdicaoErro("Esse tipo de arquivo não tem comentário.")
            return aplicar({**pedido, "acao": "comentar" if acao == "comentar-bloco" else "descomentar"})
        miolo = texto[inicio:fim]
        if acao == "descomentar-bloco":
            if not (miolo.startswith(abre) and miolo.endswith(fecha)):
                raise EdicaoErro("A seleção não está dentro desse comentário de bloco.")
            novo = texto[:inicio] + miolo[len(abre) : len(miolo) - len(fecha)] + texto[fim:]
            return _resposta(novo, inicio, inicio + len(miolo) - len(abre) - len(fecha))
        novo = texto[:inicio] + abre + miolo + fecha + texto[fim:]
        return _resposta(novo, inicio, inicio + len(abre) + len(miolo) + len(fecha))
    if acao in {"aparar-fim", "aparar-inicio", "aparar-ambos"}:
        lado = {"aparar-fim": "fim", "aparar-inicio": "inicio", "aparar-ambos": "ambos"}[acao]
        return _resposta(*_trocar(linhas, a, b, [_aparar(linha, lado) for linha in trecho]))
    if acao == "fim-para-espaco":
        if inicio == fim:
            return _resposta(" ".join(linhas), 0, 0)
        return _resposta(*_trocar(linhas, a, b, [" ".join(trecho)]))
    if acao == "aparar-e-espaco":
        limpas = [_aparar(linha, "ambos") for linha in trecho]
        return _resposta(*_trocar(linhas, a, b, [" ".join(limpas)]))
    if acao == "tab-para-espaco":
        return _resposta(*_trocar(linhas, a, b, [expandir_tab(linha) for linha in trecho]))
    if acao in {"espaco-para-tab", "espaco-para-tab-inicio"}:
        so = acao == "espaco-para-tab-inicio"
        return _resposta(*_trocar(linhas, a, b, [comprimir_espacos(linha, TAB, so) for linha in trecho]))
    if acao in {"coluna-texto", "coluna-numeros"}:
        coluna = _coluna(opcoes, len(texto[:inicio].rsplit("\n", 1)[-1]))
        if acao == "coluna-texto":
            peca = str(opcoes.get("peca") if opcoes.get("peca") is not None else "")
            pecas = [peca] * (b - a)
        else:
            pecas = sequencia_numeros(opcoes, b - a)
        novas = inserir_na_coluna(linhas, a, b, coluna, pecas)
        return _resposta(*_trocar(linhas, a, b, novas))
    raise EdicaoErro("Essa ação não existe neste editor.")


def fim_de_linha(texto: str, codigo: str) -> str:
    corpo = texto.replace("\r\n", "\n").replace("\r", "\n")
    if codigo == "crlf":
        return corpo.replace("\n", "\r\n")
    if codigo == "cr":
        return corpo.replace("\n", "\r")
    if codigo == "lf":
        return corpo
    raise EdicaoErro("O fim de linha é Windows, Unix ou Macintosh.")


def buscar_notas(pasta: Path, extensoes: set[str], pedido: dict) -> dict:
    if not isinstance(pedido, dict):
        raise EdicaoErro("O pedido precisa ser um objeto.")
    opcoes = pedido.get("opcoes") if isinstance(pedido.get("opcoes"), dict) else pedido
    modo, caixa, palavra = _opcoes_busca(opcoes)
    busca = str(opcoes.get("busca") or "")
    _ocorrencias(" ", busca, modo, caixa, palavra)
    filtros = str(opcoes.get("filtros") or "")
    resultados = []
    arquivos = 0
    if not pasta.is_dir():
        return {"resultados": [], "arquivos": 0, "aviso": "A pasta de notas ainda não existe."}
    for caminho in sorted(pasta.iterdir(), key=lambda item: item.name.casefold()):
        if caminho.is_symlink() or not caminho.is_file() or caminho.name.startswith("."):
            continue
        if caminho.suffix.lower() not in extensoes:
            continue
        if not casa_filtro(caminho.name, filtros):
            continue
        if caminho.stat().st_size > MAX_BYTES:
            continue
        try:
            bruto = caminho.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
        except (UnicodeDecodeError, OSError):
            continue
        arquivos += 1
        for ini, _, _ in _ocorrencias(bruto, busca, modo, caixa, palavra):
            linha = bruto[:ini].count("\n")
            conteudo = bruto.split("\n")[linha].strip()
            if len(conteudo) > 180:
                conteudo = conteudo[:180] + "…"
            resultados.append({"nome": caminho.name, "linha": linha + 1, "trecho": conteudo})
            if len(resultados) >= MAX_RESULTADOS:
                return {
                    "resultados": resultados,
                    "arquivos": arquivos,
                    "aviso": f"Mostro as primeiras {MAX_RESULTADOS} ocorrências.",
                }
    aviso = f"{len(resultados)} {'ocorrência' if len(resultados) == 1 else 'ocorrências'} em {arquivos} {'arquivo' if arquivos == 1 else 'arquivos'}."
    return {"resultados": resultados, "arquivos": arquivos, "aviso": aviso}
