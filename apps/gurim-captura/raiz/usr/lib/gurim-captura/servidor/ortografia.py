"""Corretor do texto lido: usa os dicionários do Hunspell já instalados.

Só troca sozinho quando o leitor confundiu letras parecidas e existe uma única palavra certa possível.
O resto fica marcado como dúvida, com sugestões, para a pessoa decidir.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import functools
import re
import threading
import unicodedata
from pathlib import Path

PASTA = Path("/usr/share/hunspell")
DICS = {"por": ("pt_BR", "pt_PT"), "eng": ("en_US", "en_GB"), "spa": ("es_ES", "es"), "fra": ("fr", "fr_FR"),
        "deu": ("de_DE",), "ita": ("it_IT",), "nld": ("nl_NL", "nl"), "pol": ("pl_PL",), "cat": ("ca",), "glg": ("gl_ES",),
        "ron": ("ro_RO",), "swe": ("sv_SE",), "rus": ("ru_RU",), "ukr": ("uk_UA",)}
CERTEZA = 80        # acima disso o leitor tem razão, mesmo que o dicionário não conheça a palavra
_CONFUSOES = (("0", "o"), ("1", "l"), ("1", "i"), ("5", "s"), ("8", "b"), ("rn", "m"), ("m", "rn"), ("vv", "w"),
              ("cl", "d"), ("|", "l"), ("|", "i"), ("l", "i"), ("i", "l"), ("ii", "ü"))
_MIOLO = re.compile(r"^([^\w|]*)([\w|]+(?:[-'’][\w|]+)*)([^\w|]*)$")
_trava = threading.Lock()


class Dicionario:
    def __init__(self, base: Path) -> None:
        lib = ctypes.CDLL("libhunspell-1.7.so.0")
        lib.Hunspell_create.restype = ctypes.c_void_p
        lib.Hunspell_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        lib.Hunspell_spell.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.Hunspell_get_dic_encoding.restype = ctypes.c_char_p
        lib.Hunspell_get_dic_encoding.argtypes = [ctypes.c_void_p]
        lista = ctypes.POINTER(ctypes.c_char_p)
        lib.Hunspell_suggest.argtypes = [ctypes.c_void_p, ctypes.POINTER(lista), ctypes.c_char_p]
        lib.Hunspell_free_list.argtypes = [ctypes.c_void_p, ctypes.POINTER(lista), ctypes.c_int]
        self._lib, self._lista = lib, lista
        self._h = lib.Hunspell_create(str(base.with_suffix(".aff")).encode(), str(base.with_suffix(".dic")).encode())
        self._cod = (lib.Hunspell_get_dic_encoding(self._h) or b"UTF-8").decode()

    def certa(self, palavra: str) -> bool:
        try:
            crua = palavra.replace("’", "'").encode(self._cod)
        except (UnicodeEncodeError, LookupError):
            return False
        with _trava:
            return bool(self._lib.Hunspell_spell(self._h, crua))

    def sugerir(self, palavra: str, quantas: int = 5) -> list[str]:
        try:
            crua = palavra.replace("’", "'").encode(self._cod)
        except (UnicodeEncodeError, LookupError):
            return []
        saida = self._lista()
        with _trava:
            n = self._lib.Hunspell_suggest(self._h, ctypes.byref(saida), crua)
            achadas = [saida[i].decode(self._cod, "replace") for i in range(min(n, quantas))]
            self._lib.Hunspell_free_list(self._h, ctypes.byref(saida), n)
        return achadas


@functools.lru_cache(maxsize=None)
def dicionario(idioma: str) -> Dicionario | None:
    for nome in DICS.get(idioma, ()):
        if (PASTA / f"{nome}.dic").exists() and (PASTA / f"{nome}.aff").exists():
            try:
                return Dicionario(PASTA / nome)
            except OSError:
                return None
    return None


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def _ignorar(miolo: str, palavra: str) -> bool:
    """Números, siglas, endereços, caminhos e nomes de código não são erro de escrita."""
    letras = sum(c.isalpha() for c in miolo)
    return (letras < 2 or letras <= sum(c.isdigit() for c in miolo) or (miolo.isupper() and len(miolo) <= 5)
            or bool(re.search(r"[@/\\_=<>{}#$]|\w\.\w", palavra)) or bool(re.search(r"[a-z][A-Z]", miolo)))


def _parecidas(miolo: str, dic: Dicionario) -> list[str]:
    """Palavras certas a uma confusão de distância do que foi lido."""
    achadas = []
    for errado, certo in _CONFUSOES:
        i = miolo.lower().find(errado)
        while i >= 0:
            troca = certo.upper() if miolo.isupper() else certo
            nova = miolo[:i] + troca + miolo[i + len(errado):]
            if nova not in achadas and dic.certa(nova):
                achadas.append(nova)
            i = miolo.lower().find(errado, i + 1)
    return achadas


def revisar(texto: str, palavras: list, idioma: str, corrigir: bool = True) -> str:
    """Marca as dúvidas em `palavras`, troca o que é certo e devolve o texto com as posições em dia."""
    dic = dicionario(idioma)
    salto = 0
    for p in palavras:
        p.inicio += salto
        casa = _MIOLO.match(p.texto)
        if not casa:
            p.duvida = p.confianca < 45 and any(c.isalnum() for c in p.texto)
            continue
        antes, miolo, depois = casa.groups()
        if _ignorar(miolo, p.texto):
            p.duvida = p.confianca < 45
            continue
        if dic is None:
            p.duvida = p.confianca < 60
            continue
        if dic.certa(miolo):
            p.duvida = p.confianca < 35
            continue
        parecidas = _parecidas(miolo, dic)
        tem_sinal = any(c.isdigit() or c == "|" for c in miolo)
        if not parecidas:
            sugestoes = dic.sugerir(miolo)
            acento = [s for s in sugestoes if " " not in s and _sem_acento(s) == _sem_acento(miolo)]
            if len(acento) == 1 and p.confianca < CERTEZA:
                parecidas = acento
        else:
            sugestoes = dic.sugerir(miolo)
        p.sugestoes = [antes + s + depois for s in dict.fromkeys([*parecidas, *sugestoes])][:6]
        nome_proprio = miolo[0].isupper() and not miolo.isupper()
        if corrigir and len(parecidas) == 1 and (tem_sinal or p.confianca < CERTEZA) and not (nome_proprio and not tem_sinal):
            nova = antes + parecidas[0] + depois
            texto = texto[:p.inicio] + nova + texto[p.inicio + len(p.texto):]
            salto += len(nova) - len(p.texto)
            p.lido, p.texto = p.texto, nova
            continue
        p.duvida = p.confianca < CERTEZA or not nome_proprio
    return texto
