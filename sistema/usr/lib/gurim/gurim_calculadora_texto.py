"""Gurim Calculadora: colar inteligente e resultado em fração.

colar(texto): o que vem da área de transferência vira uma expressão que o avaliador entende:
    "R$ 1.234,56"        -> "1.234,56"
    "US$ 10 + € 5"       -> "10 + 5"
    "2 × 3 = "           -> "2 × 3"
    "1 234,56" (espaço fino de milhar) -> "1234,56"
    uma coluna de planilha (um número por linha) ou valores separados por tabulação -> soma (a + b + c)
    "−5", "–5", aspas e espaços nas pontas, "x" entre números (2 x 3) -> 2 × 3

fracao(v): Decimal -> (numerador, denominador) quando o valor é uma fração "bonita"
(denominador até 10⁶) ou None.
"""
import re
from decimal import Decimal
from fractions import Fraction

import gurim_calculadora_avaliador as A

_MOEDA = re.compile(r"(R\$|US\$|U\$|A\$|C\$|\$|€|£|¥|₿|BRL|USD|EUR|GBP)", re.I)
_ESPACO_MILHAR = re.compile(r"(?<=\d)[    ](?=\d{3}(?!\d))")
_X_ENTRE_NUMEROS = re.compile(r"(?<=[\d)])\s*[xX]\s*(?=[\d(])")
_IGUAL_NO_FIM = re.compile(r"\s*=\s*\S*\s*$")
LIMITE = 5000


def colar(texto):
    if not texto:
        return ""
    t = texto[:LIMITE].strip().strip("\"'“”‘’`")
    t = _MOEDA.sub("", t)
    t = t.replace("\r", "")
    linhas = [l.strip() for l in re.split(r"[\n\t]+", t) if l.strip()]
    if len(linhas) > 1:
        # coluna ou linha de planilha: soma os valores (descarta cabeçalhos sem número)
        linhas = [l for l in linhas if re.search(r"\d", l)]
        linhas = [_limpar(l) for l in linhas]
        t = " + ".join(f"({l})" if re.search(r"[+\-−×÷*/^]", l.lstrip("-−")) else l for l in linhas)
    else:
        t = _limpar(t)
    return t


def _limpar(t):
    t = _IGUAL_NO_FIM.sub("", t) if t.count("=") == 1 else t.replace("=", "")
    t = _ESPACO_MILHAR.sub("", t)
    t = _X_ENTRE_NUMEROS.sub(" × ", t)
    t = t.replace("–", "−").replace("—", "−").replace("−", "−")
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def fracao(v, max_den=10 ** 6):
    """(n, d) se v for (até a precisão em uso) uma fração com denominador > 1 e <= max_den."""
    if not isinstance(v, Decimal) or not v.is_finite() or v == v.to_integral_value():
        return None
    exato = Fraction(v)
    f = exato.limit_denominator(max_den)
    if f.denominator == 1:
        return None
    tolerancia = Fraction(1, 10 ** (A.DIGITOS_EXIBIDOS + 3)) * max(1, abs(f))
    if abs(exato - f) > tolerancia:
        return None
    return f.numerator, f.denominator


def texto_fracao(v):
    """'1/3', '−7/4 = −1 3/4' ou ''."""
    fr = fracao(v)
    if not fr:
        return ""
    n, d = fr
    if d > 10 and str(d).strip("0") == "1":      # 123/1000 não ajuda: o decimal já é exato
        return ""
    sinal = "−" if n < 0 else ""
    n = abs(n)
    txt = f"{sinal}{n}/{d}"
    if n > d:
        txt += f" = {sinal}{n // d} {n % d}/{d}"
    return txt
