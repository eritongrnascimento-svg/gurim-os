"""Gurim Emojis: dados (lista, categorias, tons de pele, busca e recentes). Sem GTK: dá para testar sozinho.

Os emojis e os nomes em português vêm do dicionário do IBus (/usr/share/ibus/dicts/emoji-pt.dict,
pacote ibus-data), lido pelo GObject do IBus. Nada de arquivo próprio para manter atualizado.
"""
import json
import os
import unicodedata

DICIONARIOS = ["/usr/share/ibus/dicts/emoji-pt.dict", "/usr/share/ibus/dicts/emoji-en.dict"]
ESTADO = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "gurim",
                      "emojis.json")
TONS = ["\U0001F3FB", "\U0001F3FC", "\U0001F3FD", "\U0001F3FE", "\U0001F3FF"]
NOMES_TONS = ["Pele clara", "Pele morena clara", "Pele morena", "Pele morena escura", "Pele escura"]
VS16 = "️"
MAX_RECENTES = 40

# (id, rótulo, emoji do botão)
CATEGORIAS = [("recentes", "Recentes", "🕘"), ("Smileys & Emotion", "Carinhas e emoções", "😀"),
              ("People & Body", "Pessoas e corpo", "👋"), ("Animals & Nature", "Animais e natureza", "🐶"),
              ("Food & Drink", "Comidas e bebidas", "🍔"), ("Travel & Places", "Viagens e lugares", "✈️"),
              ("Activities", "Atividades", "⚽"), ("Objects", "Objetos", "💡"), ("Symbols", "Símbolos", "❤️"),
              ("Flags", "Bandeiras", "🏳️")]


def normalizar(texto):
    t = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _chave(e):
    """Mesmo emoji com ou sem o seletor de variação e sem tom de pele."""
    for t in TONS:
        e = e.replace(t, "")
    return e.replace(VS16, "")


class Emoji:
    __slots__ = ("texto", "nome", "categoria", "busca", "tons")

    def __init__(self, texto, nome, categoria, palavras):
        self.texto, self.nome, self.categoria = texto, nome, categoria
        self.busca = normalizar(" ".join([nome, *palavras]))
        self.tons = {}   # índice do tom (0..4) → emoji com o tom

    def com_tom(self, tom):
        return self.tons.get(tom, self.texto) if tom is not None else self.texto


def _carregar_ibus(caminho):
    import gi
    gi.require_version("IBus", "1.0")
    from gi.repository import IBus
    return [(d.get_emoji(), d.get_description(), d.get_category(), list(d.get_annotations()))
            for d in IBus.EmojiData.load(caminho)]


def montar(entradas):
    """entradas: [(emoji, nome, categoria, palavras)] na ordem do Unicode → (lista, por_categoria)."""
    base, ordem, tons = {}, [], {}
    validas = {c for c, _r, _i in CATEGORIAS}
    for texto, nome, cat, palavras in entradas:
        if cat not in validas:
            continue   # "" = símbolos de texto e formas antigas; "Component" = tons e cabelos soltos
        k = _chave(texto)
        tom = next((i for i, t in enumerate(TONS) if t in texto), None)
        if tom is not None:
            atual = tons.setdefault(k, {}).get(tom)
            if atual is None or (VS16 in texto and VS16 not in atual):
                tons[k][tom] = texto
            continue
        if k in base:
            if VS16 in texto and VS16 not in base[k].texto:   # prefere a forma completa (com FE0F)
                base[k].texto = texto
            continue
        base[k] = Emoji(texto, nome, cat, palavras)
        ordem.append(k)
    lista = []
    for k in ordem:
        e = base[k]
        e.tons = tons.get(k, {})
        lista.append(e)
    por_cat = {}
    for e in lista:
        por_cat.setdefault(e.categoria, []).append(e)
    return lista, por_cat


def carregar():
    for caminho in DICIONARIOS:
        if os.path.exists(caminho):
            return montar(_carregar_ibus(caminho))
    return [], {}


def procurar(lista, consulta, limite=400):
    """Todas as palavras da consulta precisam aparecer; quem começa com a 1ª palavra vem antes."""
    palavras = normalizar(consulta).split()
    if not palavras:
        return []
    achados = [e for e in lista if all(p in e.busca for p in palavras)]
    achados.sort(key=lambda e: (not normalizar(e.nome).startswith(palavras[0]),
                                not (" " + palavras[0]) in (" " + e.busca)))
    return achados[:limite]


# ------------------------------------------------------------------ estado do usuário
def ler_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    tom = d.get("tom")
    return {"recentes": [x for x in d.get("recentes", []) if isinstance(x, str)][:MAX_RECENTES],
            "tom": tom if isinstance(tom, int) and 0 <= tom < len(TONS) else None,
            "manter": bool(d.get("manter", False))}


def gravar_estado(estado):
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    tmp = ESTADO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ESTADO)


def usar(estado, chave_base):
    """Coloca o emoji (chave da forma base, sem tom) no começo dos recentes."""
    r = [x for x in estado["recentes"] if x != chave_base]
    estado["recentes"] = ([chave_base] + r)[:MAX_RECENTES]
    return estado


def chave_de(emoji):
    return _chave(emoji.texto)
