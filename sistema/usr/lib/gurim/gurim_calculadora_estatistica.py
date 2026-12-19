"""Gurim Calculadora: estatística de uma lista de números (em Decimal) e regressão linear.

Entrada livre: um valor por linha, ou separados por ";", espaço ou tabulação (vírgula é decimal).
Cada valor pode ser uma expressão (2^10, 15%, 1/3). Com dois valores por linha (x e y, separados
por ";", tabulação ou espaço), calcula também a regressão linear y = a·x + b e a correlação.
Frequência: "7x3" (x minúsculo colado no número de vezes) conta o 7 três vezes; "7*3" é a conta 21.
"""
import re
from collections import Counter
from decimal import Decimal, localcontext

import gurim_calculadora_avaliador as A

_SEP = re.compile(r"[;\t]+|\s{1,}")
_REPETE = re.compile(r"^(.+?)\s*x(\d+)$")
LIMITE = 100000


def _valores_da_linha(linha):
    linha = linha.strip()
    if not linha:
        return []
    if ";" in linha or "\t" in linha:
        partes = [p for p in re.split(r"[;\t]+", linha) if p.strip()]
    else:
        partes = [p for p in linha.split() if p]
    return partes


def ler(texto, av=None):
    """Texto -> (lista de Decimal, lista de pares (x, y) ou None). Erro com o número da linha."""
    av = av or A.Avaliador()
    valores, pares, linhas_dois = [], [], 0
    linhas = [l for l in (texto or "").splitlines() if l.strip()]
    for nl, linha in enumerate(linhas, 1):
        partes = _valores_da_linha(linha)
        nums = []
        for p in partes:
            vezes = 1
            m = _REPETE.match(p.strip())
            if m:
                p, vezes = m.group(1), int(m.group(2))
            try:
                v = av.calcular(p)
            except A.ErroCalculo as e:
                raise A.ErroCalculo(f"Linha {nl}: {e}") from None
            except (ArithmeticError, ValueError, RecursionError):
                raise A.ErroCalculo(f"Linha {nl}: valor inválido") from None
            nums.extend([v] * vezes)
            if len(valores) + len(nums) > LIMITE:
                raise A.ErroCalculo(f"No máximo {LIMITE} valores")
        if len(partes) == 2 and len(nums) == 2:
            linhas_dois += 1
            pares.append((nums[0], nums[1]))
        valores.extend(nums)
    usar_pares = len(linhas) >= 2 and linhas_dois == len(linhas)
    return valores, (pares if usar_pares else None)


def _mediana(ordenados):
    n = len(ordenados)
    meio = n // 2
    return ordenados[meio] if n % 2 else (ordenados[meio - 1] + ordenados[meio]) / 2


def _quartil(ordenados, q):
    """Quartil pelo método das planilhas (interpolação linear, como QUARTIL/QUARTILE.INC)."""
    n = len(ordenados)
    pos = Decimal(n - 1) * q
    i = int(pos)
    frac = pos - i
    if i + 1 < n:
        return ordenados[i] + (ordenados[i + 1] - ordenados[i]) * frac
    return ordenados[i]


def resumo(valores):
    """Medidas de uma lista não vazia. Devolve dict de Decimal (moda é lista)."""
    n = len(valores)
    if n == 0:
        raise A.ErroCalculo("Digite alguns números")
    with localcontext() as c:
        c.prec = A.PRECISAO
        ordenados = sorted(valores)
        soma = sum(valores, Decimal(0))
        media = soma / n
        desvios2 = sum(((v - media) ** 2 for v in valores), Decimal(0))
        var_pop = desvios2 / n
        var_am = desvios2 / (n - 1) if n > 1 else None
        cont = Counter(valores)
        maior = max(cont.values())
        moda = sorted(v for v, k in cont.items() if k == maior) if maior > 1 else []
        r = {
            "n": Decimal(n), "soma": soma, "media": media, "mediana": _mediana(ordenados),
            "minimo": ordenados[0], "maximo": ordenados[-1], "amplitude": ordenados[-1] - ordenados[0],
            "var_pop": var_pop, "desvio_pop": var_pop.sqrt(),
            "var_am": var_am, "desvio_am": var_am.sqrt() if var_am is not None else None,
            "q1": _quartil(ordenados, Decimal("0.25")), "q3": _quartil(ordenados, Decimal("0.75")),
            "moda": moda, "soma_quadrados": sum((v * v for v in valores), Decimal(0)),
        }
        r["iqr"] = r["q3"] - r["q1"]
        r["cv"] = (r["desvio_am"] if r["desvio_am"] is not None else r["desvio_pop"]) / abs(media) * 100 \
            if not media.is_zero() else None
        r["media_geo"] = (sum((v.ln() for v in valores), Decimal(0)) / n).exp() \
            if all(v > 0 for v in valores) else None
        r["media_harm"] = n / sum((1 / v for v in valores), Decimal(0)) if all(v > 0 for v in valores) else None
        return r


def regressao(pares):
    """Mínimos quadrados: y = a·x + b, com r e r². Precisa de 2+ pares e x não todos iguais."""
    n = len(pares)
    if n < 2:
        raise A.ErroCalculo("Regressão precisa de pelo menos 2 pares")
    with localcontext() as c:
        c.prec = A.PRECISAO
        sx = sum((x for x, _ in pares), Decimal(0))
        sy = sum((y for _, y in pares), Decimal(0))
        mx, my = sx / n, sy / n
        sxx = sum(((x - mx) ** 2 for x, _ in pares), Decimal(0))
        syy = sum(((y - my) ** 2 for _, y in pares), Decimal(0))
        sxy = sum(((x - mx) * (y - my) for x, y in pares), Decimal(0))
        if sxx.is_zero():
            raise A.ErroCalculo("Todos os x são iguais: não dá para traçar a reta")
        a = sxy / sxx
        b = my - a * mx
        r = sxy / (sxx * syy).sqrt() if not syy.is_zero() else Decimal(1)
        return {"a": a, "b": b, "r": r, "r2": r * r, "n": n}
